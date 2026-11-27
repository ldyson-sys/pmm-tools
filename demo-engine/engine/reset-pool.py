#!/usr/bin/env python3
"""Nightly reset: put every cast character back to its before state so the demos run again.

Dry run by default. --apply writes.

  python3 engine/reset-pool.py                    # dry run, every enabled environment
  python3 engine/reset-pool.py --env fse --apply

Method (brief v3.1 section 5, option b; phase 1 decision 2026-11-25): write the
locked fields back, then delete what demos created. Deleting and re-seeding the
contact (option a) was rejected: nothing shows that a contact delete removes its
children, and it would churn every key and audit note nightly.

Per character:
  clean    locked fields match and nothing new hangs off the person or household
  reset    something differed; locked fields rewritten and demo records deleted
  reseeded the character was missing; cast-sync recreated it
  FAILED   read-back still differs after the reset

Never deleted: the seeded timeline (manifest), the baseline captured at sync
(pre-existing history on adopted records), anything without a CAST- key owner.
Not reachable by the API, so reported for manual cleanup: filled forms /
documents, processed meetings, Actions items, IQ Boost conversations, emails.

Report: reports/<date>-<env>.md (gitignored) and, on GitHub, a counts-only job
summary (the repo is public: no names, addresses or emails in the summary).
Exit 1 on any FAILED character, token problem or STOP.
"""

import argparse
import importlib.util
import os
import sys
from datetime import date, datetime
from typing import Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cast_lib as L  # noqa: E402

_spec = importlib.util.spec_from_file_location("cast_sync", os.path.join(HERE, "cast-sync.py"))
cast_sync = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cast_sync)

DELETABLE = ("Note", "Task", "InteractionLog", "Opportunity", "Appointment")


class Reset(cast_sync.Sync):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.status: Dict[str, str] = {}
        self.detail: Dict[str, List[str]] = {}
        self.undeletable: Dict[str, int] = {}

    # ---------------------------------------------------------- locked-only values
    def locked_fields(self, c: dict, target: str) -> Dict[str, object]:
        lk = c.get("locked") or {}
        out = {}
        for name, v in lk.items():
            if name in ("balances_absent", "address", "phone", "email", "preferred_name",
                        "first_name", "middle_name", "last_name") or name not in self.fields:
                continue
            if self.fields[name]["group"] == "balances":
                continue
            hh_only = name in cast_sync.HOUSEHOLD_FIELDS and name not in cast_sync.BOTH
            if target == "household" and name not in cast_sync.HOUSEHOLD_FIELDS:
                continue
            if target == "person" and hh_only:
                continue
            out[name] = v
        return out

    def locked_balances(self, c: dict, level: str) -> Dict[str, object]:
        return {a["kind"]: a["balance"] for a in c.get("accounts") or []
                if a.get("lock") and a.get("level") == level and a.get("balance") and a["kind"] in self.fields}

    # ---------------------------------------------------------- one character
    def reset_character(self, c: dict) -> None:
        slug = c["slug"]
        owner = c["household"].get("owner", slug)
        oc = self.all_chars[owner]
        person = self.m["records"].get(c["cast_key"])
        hh = self.m["records"].get(oc["household"]["key"])
        if not person or not self.read(person["key"], ["Type"]):
            self.reseed(c)
            return
        lk = c.get("locked") or {}
        before = dict(self.counts)
        notes: List[str] = []

        # 1. locked fields (person), names included
        names = {n: lk[n] for n in ("first_name", "middle_name", "last_name") if lk.get(n)}
        fields = self.locked_fields(c, "person")
        absent = [b for b in lk.get("balances_absent", []) if b in self.fields]
        absent += [b for b in c.get("blank_on_purpose") or [] if b in self.fields]
        self.write_locked(person["key"], c["display_name"], c["cast_key"], fields, names,
                          lk.get("phone"), self.email_for(c) if c["role"] == "pool" else lk.get("email"),
                          self.locked_balances(c, "person"), absent)
        self.restore_address(c["cast_key"], person["key"], c["display_name"], lk.get("address"))

        # household (owner only, so each household is handled once)
        if owner == slug and hh:
            self.write_locked(hh["key"], oc["household"]["name"], oc["household"]["key"],
                              self.locked_fields(c, "household"), {}, None, None,
                              self.locked_balances(c, "household"),
                              [b for b in lk.get("balances_absent", []) if b in self.fields])
            if oc["household"].get("entry_type") != "company":
                self.restore_address(oc["household"]["key"], hh["key"], oc["household"]["name"], lk.get("address"))

        # 2. records demos created on the person (and household, owner only)
        keys = [(c["cast_key"], person["key"])]
        if owner == slug and hh:
            keys.append((oc["household"]["key"], hh["key"]))
        ours = {v["key"] for tl in self.m["timeline"].values() for v in tl.values()}
        for ck, key in keys:
            base = self.m.get("baseline", {}).get(ck, {})
            for kind, found in L.children(self.env, key).items():
                if kind == "Address":
                    continue
                for k in found:
                    if k not in ours and k not in base.get(kind, []):
                        notes.append(self.remove(kind, k, c["display_name"]))
        for a in L.appointments_for(self.env, [k for _, k in keys]):
            if a["Key"] not in ours:
                notes.append(self.remove("Appointment", a["Key"], c["display_name"],
                                         f"{a.get('Subject')} {str(a.get('StartDate'))[:10]}"))

        moved = lambda x: (x["updated"], x["deleted"], x["created"])
        changed = moved(self.counts) != moved(before) or any(notes)
        if not changed:
            self.status[slug] = "clean"
            return
        self.detail[slug] = [n for n in notes if n]
        if not self.apply:
            self.status[slug] = "would reset"
            return
        # 3. read back: a second pass must find nothing to change
        self.apply, saved = False, dict(self.counts)
        self.write_locked(person["key"], c["display_name"], c["cast_key"], fields, names, lk.get("phone"),
                          self.email_for(c) if c["role"] == "pool" else lk.get("email"),
                          self.locked_balances(c, "person"), absent)
        clean_after = moved(self.counts) == moved(saved)
        self.counts, self.apply = saved, True
        self.status[slug] = "reset" if clean_after else "FAILED"
        if not clean_after:
            self.problems.append(f"{c['display_name']}: read-back still differs after reset")

    def write_locked(self, key, label, cast_key, fields, names, phone, email, balances, absent) -> None:
        apis_names = {}
        if names:
            cur = self.read(key, ["FirstName", "MiddleName", "LastName"])
            want = {"FirstName": names.get("first_name"), "MiddleName": names.get("middle_name"),
                    "LastName": names.get("last_name")}
            apis_names = {k: v for k, v in want.items() if v and not L.same(cur.get(k), v)}
        if apis_names:
            self.say(f"UPDATE {label}: name")
            self.counts["updated"] += 1
            if self.apply:
                self.touch(key)
                self.env.update(dict({"Key": key}, **apis_names))
        self.write_fields(key, label, dict(fields, **{"__cast_key": cast_key}), None, phone, email,
                          balances, absent)
        if phone or email:
            self.clear_extra_contact_fields(key, label, phone, email)

    def clear_extra_contact_fields(self, key: str, label: str, phone, email) -> None:
        """The Outlook add-in writes an approved new cell to Phone2, not Phone1
        (validated 2026-11-26, Lou live test). If it stays, the next scenario 1
        email finds the number already on file and proposes nothing. Locked
        characters carry one phone and one email, so the extra slots must be empty."""
        slots = (["Phone2", "Phone3", "Phone4"] if phone else []) + (["Email2", "Email3"] if email else [])
        cur = self.read(key, slots)
        stale = [x for x in slots if L.flat(cur.get(x))]
        if not stale:
            return
        self.say(f"UPDATE {label}: clear {', '.join(stale)} ({', '.join(str(L.flat(cur.get(x))) for x in stale)})")
        self.counts["updated"] += 1
        if not self.apply:
            return
        self.touch(key)
        data = {"Key": key}
        for x in stale:
            data[x] = {"Number": ""} if x.startswith("Phone") else {"Address": ""}
        res = self.env.update(data)
        if res.get("Code", 0) != 0:
            self.problems.append(f"{label}: could not clear {stale} (Code {res.get('Code')})")

    def restore_address(self, cast_key: str, key: str, label: str, addr: Optional[dict]) -> None:
        if not addr:
            return
        want = self.addr(addr)
        base = set(self.m.get("baseline", {}).get(cast_key, {}).get("Address", []))
        current = self.env.addresses(key)
        keep = [a for a in current if a["Key"] in base]
        target = ([a for a in keep if a.get("Default")] or keep or [None])[0]
        extra = [a for a in current if a["Key"] not in base]
        needs = (not target or not target.get("Default") or extra
                 or any(not L.same(target.get(k), v) for k, v in want.items()))
        if not needs:
            return
        self.say(f"UPDATE {label}: address back to {want['City']}" + (f", remove {len(extra)} added" if extra else ""))
        self.counts["updated"] += 1
        if not self.apply:
            return
        self.touch(key)
        if target:
            res = self.env.update({"Key": key, "Address": dict({"Key": target["Key"], "Default": True}, **want)})
            if res.get("Code", 0) != 0:
                self.problems.append(f"{label}: address restore failed {res.get('Code')}")
        for a in extra:
            if target or a is not extra[0]:
                self.env.delete("Address", a["Key"])
            else:   # no baseline address left: reuse the first one rather than leave none
                self.env.update({"Key": key, "Address": dict({"Key": a["Key"], "Default": True}, **want)})

    def remove(self, kind: str, key: str, who: str, label: str = "") -> str:
        self.say(f"DELETE {kind} on {who}" + (f": {label}" if label else ""))
        self.counts["deleted"] += 1
        if not self.apply:
            return f"{kind} {label}".strip()
        res = self.env.delete(kind, key)
        if res.get("Code", 0) != 0:
            self.undeletable[kind] = self.undeletable.get(kind, 0) + 1
            return f"{kind} NOT deleted (Code {res.get('Code')})"
        return f"{kind} deleted {label}".strip()

    def reseed(self, c: dict) -> None:
        self.say(f"RESEED {c['display_name']} (missing from this environment)")
        self.status[c["slug"]] = "would reseed" if not self.apply else "reseeded"
        if not self.apply:
            return
        s = cast_sync.Sync(self.ecfg, self.cfg, self.fields, [c], True, {})
        s.m = self.m
        s.first_sync = False
        owner = c["household"].get("owner", c["slug"])
        hh = s.sync_household(c) if owner == c["slug"] else s.find_household_key(owner)
        person = s.sync_person(c, hh)
        s.sync_timeline(c, person, hh)
        s.sweep()
        self.m = s.m
        if s.problems:
            self.status[c["slug"]] = "FAILED"
            self.problems += s.problems

    # ---------------------------------------------------------- run
    def run(self) -> None:
        print(f"\n=== reset {self.env.slug} ({'APPLY' if self.apply else 'dry run'}) ===")
        if not self.env.has_pat:
            self.problems.append(f"no token: {self.ecfg['local_env_file']} missing")
            return
        if self.first_sync:
            self.problems.append("no manifest: run cast-sync first")
            return
        try:
            if not self.guard():
                return
            for c in self.chars:
                if c.get("locked"):
                    self.reset_character(c)
            if self.apply:
                self.sweep()
            self.report_list()
        except L.PatError as e:
            self.problems.append(f"TOKEN: {e}")
        except L.ApiError as e:
            self.problems.append(f"STOP: {e}")

    def write_report(self) -> str:
        today = date.today().isoformat()
        lines = [f"# Demo reset {today} · {self.env.slug} · {'applied' if self.apply else 'dry run'}", ""]
        for c in self.chars:
            st = self.status.get(c["slug"], "-")
            lines.append(f"- {c['display_name']}: **{st}**" +
                         (f" ({'; '.join(self.detail[c['slug']])})" if self.detail.get(c["slug"]) else ""))
        if self.undeletable:
            lines += ["", "Could not delete: " + ", ".join(f"{k} x{v}" for k, v in self.undeletable.items())]
        lines += ["", "Manual (no API): filled forms / documents, processed meetings, Actions items, "
                      "IQ Boost conversations, captured emails.",
                  "Form template: not checkable through the API. Confirm the RRSP application PDF is in "
                  "Office Files > Form Template by hand."]
        for w in self.warnings:
            lines.append(f"- note: {w}")
        for p in self.problems:
            lines.append(f"- PROBLEM: {p}")
        path = os.path.join(L.ROOT, "reports", f"{today}-{self.env.slug}.md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").write("\n".join(lines) + "\n")
        return path

    def summary_row(self) -> str:
        counts: Dict[str, int] = {}
        for st in self.status.values():
            counts[st] = counts.get(st, 0) + 1
        token = "token problem" if any(p.startswith("TOKEN") or p.startswith("no token") for p in self.problems) else "ok"
        return (f"| {self.env.slug} | {counts.get('clean', 0)} | {counts.get('reset', 0) + counts.get('would reset', 0)} "
                f"| {counts.get('reseeded', 0) + counts.get('would reseed', 0)} | {counts.get('FAILED', 0)} | {token} "
                f"| {len(self.problems)} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", action="append")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    cfg, fields, chars = L.load_config(), L.load_fields(), L.load_characters()
    rows, bad = [], 0
    for e in L.load_environments(a.env):
        r = Reset(e, cfg, fields, chars, a.apply, {})
        r.run()
        path = r.write_report()
        print(f"  status: " + ", ".join(f"{k}={v}" for k, v in sorted(
            {s: list(r.status.values()).count(s) for s in set(r.status.values())}.items())))
        for w in r.warnings:
            print(f"  note: {w}")
        for p in r.problems:
            print(f"  PROBLEM: {p}")
        print(f"  report: {os.path.relpath(path, L.ROOT)} · {r.env.calls} API calls")
        rows.append(r.summary_row())
        bad += len(r.problems)
    gh = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh:
        with open(gh, "a") as f:
            f.write(f"## Demo reset {datetime.utcnow():%Y-%m-%d %H:%M} UTC\n\n"
                    "| Environment | Clean | Reset | Reseeded | FAILED | Token | Problems |\n"
                    "|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n\n"
                    "Details are in each run's local report (not published: this repo is public).\n")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
