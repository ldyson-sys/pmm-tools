#!/usr/bin/env python3
"""Add or update the demo cast in every demo environment, from cast/characters/*.yaml.

Dry run by default: reads each environment and prints exactly what it would
create, change, delete and leave alone. --apply writes.

  python3 engine/cast-sync.py --env fse                       # dry run, FSE only
  python3 engine/cast-sync.py --env fse --apply
  python3 engine/cast-sync.py --env fse --character gail-dupont --apply
  python3 engine/cast-sync.py --env fse --stand-in lou-castellano=<address> --apply   # phase 4 only

Per environment, in order:
  1. Safety: token works; demo-sized book; FSE name fingerprint (fse only);
     environment marker matches (or, on a first sync, no CAST- key exists yet).
  2. First-sync deletions Lewis approved (AE environments only, config.yaml).
  3. Households and people: find by CAST- key; adopt a matching sample-data
     record if the YAML allows; otherwise create. Write locked + profile fields
     that differ. Never fill a blank_on_purpose field.
  4. List shaping (config.yaml): RRSP + TFSA pairs on non-cast households.
  5. Timeline items not already in the manifest.
  6. Sweep audit notes, read everything back, run the IQ Boost 2.0 list check.

Manifest: manifests/<env>/cast.json (gitignored). Every created or adopted key
goes there before anything else touches it.
"""

import argparse
import json
import os
import sys
from datetime import date, datetime
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cast_lib as L  # noqa: E402

TODAY = date.today().isoformat()
HOUSEHOLD_FIELDS = {"record_type", "primary_advisor", "client_since", "segmentation", "family_and_relatives",
                    "recreation"}
BOTH = {"record_type", "primary_advisor", "recreation"}
IDENTITY = {"address", "phone", "email", "first_name", "middle_name", "last_name"}
NO_FIELD_NOTED = set()


class Sync:
    def __init__(self, env_cfg: dict, cfg: dict, fields: dict, chars: List[dict], apply: bool,
                 stand_in: Dict[str, str]):
        self.env = L.Env(env_cfg)
        self.ecfg = env_cfg
        self.cfg = cfg
        self.fields = fields
        self.chars = chars
        self.all_chars = {c["slug"]: c for c in L.load_characters()}
        self.apply = apply
        self.stand_in = stand_in
        self.key_field = cfg["cast_key_field"]
        self.marker_field = cfg["marker_field"]
        self.m = L.load_manifest(self.env.slug) or {"env": self.env.slug, "created": TODAY, "records": {},
                                                    "timeline": {}, "synced": {}, "list_shaping": {},
                                                    "deletions": [], "stand_in": {}}
        self.first_sync = not os.path.exists(L.manifest_path(self.env.slug))
        self.notes_before: Dict[str, set] = {}
        self.created_notes = set()
        self.problems: List[str] = []
        self.warnings: List[str] = []
        self.counts = {"created": 0, "adopted": 0, "updated": 0, "unchanged": 0, "deleted": 0}

    # -------------------------------------------------------------- output
    def say(self, msg: str) -> None:
        print(("  " if self.apply else "  [dry] ") + msg)

    def save(self) -> None:
        if self.apply:
            L.save_manifest(self.env.slug, self.m)

    def touch(self, key: Optional[str]) -> None:
        """Snapshot notes on a record before its first write (audit-note sweep)."""
        if self.apply and key and key not in self.notes_before:
            self.notes_before[key] = {n["Key"] for n in self.env.notes(key)}

    # -------------------------------------------------------------- safety
    def guard(self) -> bool:
        ind = self.env.entries({"Type": {"$EQ": "Individual"}}, ["LastName"])
        if len(ind) > L.MAX_INDIVIDUALS:
            self.problems.append(f"STOP: {len(ind)} Individual entries; more than a demo book. Nothing written.")
            return False
        if self.env.slug == "fse":
            from tenant_guard import assert_tenant
            assert_tenant("fse", lambda ep, p, **kw: self.env.call(ep, p))
        tagged = self.env.entries({self.key_field: {"$LIKE": "CAST-%"}}, [self.key_field, self.marker_field])
        markers = {L.flat(r.get(self.marker_field)) for r in tagged if L.flat(r.get(self.marker_field))}
        mine = self.ecfg["marker_key"]
        others = {x for x in markers if x and x.startswith("CAST-ENV-") and x != mine}
        if others:
            self.problems.append(f"STOP: this token reaches an environment marked {sorted(others)}, not {mine}. "
                                 f"Check {self.ecfg['local_env_file']}. Nothing written.")
            return False
        if self.first_sync:
            if tagged:
                self.problems.append(f"STOP: no manifest for {self.env.slug}, but {len(tagged)} CAST- records "
                                     "already exist here. Another sync or a wrong token. Nothing written.")
                return False
            print(f"  first sync of {self.env.slug}: no manifest, no CAST- records (expected)")
        elif mine not in markers:
            self.problems.append(f"STOP: manifest exists but marker {mine} not found. Nothing written.")
            return False
        print(f"  safety checks passed ({len(ind)} Individual entries)")
        return True

    # -------------------------------------------------------------- lookups
    def find(self, cast_key: str) -> Optional[dict]:
        rows = self.env.entries({self.key_field: {"$EQ": cast_key}}, ["Type", "ParentKey"])
        if len(rows) > 1:
            raise L.ApiError(f"{len(rows)} records carry {cast_key}")
        return rows[0] if rows else None

    def read(self, key: str, apis: List[str]) -> dict:
        rows = self.env.entries({"Key": {"$EQ": key}}, apis)
        return rows[0] if rows else {}

    def value(self, c: dict, name: str, raw):
        if isinstance(raw, str) and raw[:1] in ("M", "R") and name in ("client_since",):
            return L.resolve_when(raw, c.get("meeting_day"), self.r_day(c))
        return raw

    def r_day(self, c: dict) -> str:
        return self.m["synced"].get(c["slug"], TODAY)

    # -------------------------------------------------------------- desired values
    def desired(self, c: dict, target: str) -> Dict[str, object]:
        """Logical field -> value for 'person' or 'household'. Locked wins over profile."""
        # profile None = no value (skip); locked None = must be blank (clear)
        merged = {k: v for k, v in (c.get("profile") or {}).items() if v is not None}
        merged.update(c.get("locked") or {})
        out = {}
        for name, raw in merged.items():
            if name in ("balances_absent", "address", "phone", "email", "preferred_name"):
                continue
            if name not in self.fields:
                if name not in NO_FIELD_NOTED:
                    NO_FIELD_NOTED.add(name)
                    self.warnings.append(f"no tenant field for '{name}' (kept in YAML only)")
                continue
            if self.fields[name]["group"] == "balances":
                continue
            hh_only = name in HOUSEHOLD_FIELDS and name not in BOTH
            if target == "household" and name not in HOUSEHOLD_FIELDS:
                continue
            if target == "person" and hh_only:
                continue
            if name == "primary_advisor":
                raw = self.cfg["primary_advisor_option"]
                out[name] = raw
                continue
            out[name] = self.value(c, name, raw)
        return out

    def email_for(self, c: dict) -> Optional[str]:
        if c["role"] == "pool":
            if c["slug"] in self.m.get("stand_in", {}):
                return self.m["stand_in"][c["slug"]]
            return L.client_mailbox(c, self.cfg)
        return (c.get("locked") or {}).get("email") or (c.get("profile") or {}).get("email")

    # -------------------------------------------------------------- write one entry
    def ensure_entry(self, cast_key: str, label: str, create: dict, adopt_query: Optional[dict],
                     fields: Dict[str, object], address: Optional[dict], phone: Optional[str],
                     email: Optional[str], balances: Dict[str, object], absent: List[str]) -> Optional[str]:
        rec = self.m["records"].get(cast_key)
        key = rec["key"] if rec else None
        if key and not self.read(key, ["Type"]):
            self.problems.append(f"{label}: manifest key no longer exists; will recreate")
            key = None
        if not key:
            found = self.find(cast_key)
            key = found["Key"] if found else None
        if not key and adopt_query:
            cands = self.env.entries(adopt_query, ["Type", "FirstName", "LastName", self.key_field])
            cands = [x for x in cands if not L.flat(x.get(self.key_field))]
            if len(cands) == 1:
                key = cands[0]["Key"]
                self.say(f"ADOPT {label} (existing sample-data record, adds {cast_key})")
                self.counts["adopted"] += 1
                self.m["records"][cast_key] = {"key": key, "kind": "AbEntry", "label": label, "origin": "adopted"}
                self.save()
            elif len(cands) > 1:
                self.problems.append(f"{label}: {len(cands)} matching records, adopt refused. Skipped.")
                return None
        if not key:
            self.say(f"CREATE {label}")
            self.counts["created"] += 1
            if not self.apply:
                return "(new)"
            data = dict(create)
            if address:
                data["Address"] = address
            if phone:
                data["Phone1"] = {"Number": phone}
            if email:
                data["Email"] = {"Address": email}
            key, res = self.env.create("AbEntry", data)
            if not key:
                self.problems.append(f"{label}: create failed {res.get('Code')} {str(res.get('Msg'))[:200]}")
                return None
            self.m["records"][cast_key] = {"key": key, "kind": "AbEntry", "label": label, "origin": "created"}
            self.save()
            self.touch(key)
            address, phone, email = None, None, None   # already written on create
        else:
            self.m["records"].setdefault(cast_key, {"key": key, "kind": "AbEntry", "label": label,
                                                    "origin": "found"})
        self.write_fields(key, label, dict(fields, **{"__cast_key": cast_key}), address, phone, email,
                          balances, absent)
        return key

    def write_fields(self, key: str, label: str, fields: Dict[str, object], address, phone, email,
                     balances: Dict[str, object], absent: List[str]) -> None:
        cast_key = fields.pop("__cast_key")
        apis = {self.key_field: cast_key}
        for name, v in fields.items():
            try:
                apis[self.fields[name]["api"]] = L.encode(name, v, self.fields)
            except ValueError as e:
                self.problems.append(f"{label}: {e}")
        for name, v in balances.items():
            apis[self.fields[name]["api"]] = float(v)
        for name in absent:
            apis.setdefault(self.fields[name]["api"], None)

        if key == "(new)":
            shown = {k: v for k, v in apis.items() if v is not None}
            self.say(f"   set {len(shown)} fields" + (f", clear {len(apis) - len(shown)}" if len(shown) < len(apis) else ""))
            return
        cur = self.read(key, list(apis) + ["Phone1", "Email1"])
        diff = {}
        for api, v in apis.items():
            if v is None:
                if L.flat(cur.get(api)) not in (None, "", 0, "0"):
                    diff[api] = None
            elif not L.same(cur.get(api), v):
                diff[api] = v
        if phone and not L.same(cur.get("Phone1"), phone):
            diff["Phone1"] = {"Number": phone}
        if email and not L.same(cur.get("Email1"), email):
            diff["Email1"] = {"Address": email, "Default": True, "Description": "Home"}
        addr_note = ""
        if address:
            addrs = self.env.addresses(key)
            default = ([a for a in addrs if a.get("Default")] or addrs or [None])[0]
            if not default or any(not L.same(default.get(k), v) for k, v in address.items()):
                diff["Address"] = dict({"Key": default["Key"]} if default else {}, **address)
                addr_note = " (address)"
        if not diff:
            self.counts["unchanged"] += 1
            return
        names = [self.label_of(a) for a in diff]
        self.say(f"UPDATE {label}: {', '.join(names)}{addr_note}")
        self.counts["updated"] += 1
        if not self.apply:
            for a, v in diff.items():
                if a not in ("Address",):
                    print(f"           {self.label_of(a)}: {L.flat(cur.get(a))!r} -> {L.flat(v) if not isinstance(v, dict) else v.get('Address') or v.get('Number')!r}")
            return
        self.touch(key)
        clears = {a for a, v in diff.items() if v is None}
        res = self.env.update(dict({"Key": key}, **{a: ("" if v is None else v) for a, v in diff.items()}))
        if res.get("Code", 0) != 0 and clears:
            # currency/date clears may reject "", retry without them and report
            res = self.env.update(dict({"Key": key}, **{a: v for a, v in diff.items() if v is not None}))
            self.problems.append(f"{label}: could not clear {[self.label_of(a) for a in clears]}")
        if res.get("Code", 0) != 0:
            self.problems.append(f"{label}: update failed {res.get('Code')} {str(res.get('Msg'))[:200]}")

    def label_of(self, api: str) -> str:
        if api == self.key_field:
            return "cast key"
        if api == self.marker_field:
            return "environment marker"
        for n, s in self.fields.items():
            if s["api"] == api:
                return n
        return api

    # -------------------------------------------------------------- characters
    @staticmethod
    def addr(a: Optional[dict]) -> Optional[dict]:
        if not a:
            return None
        out = {"AddressLine1": a.get("line1") or "", "City": a.get("city") or "",
               "StateProvince": a.get("province") or "", "ZipCode": str(a.get("postal") or ""),
               "Country": a.get("country") or ""}
        return out

    def balances_for(self, c: dict, level: str) -> Dict[str, object]:
        out = {}
        for a in c.get("accounts") or []:
            if a.get("level") == level and a.get("balance") and a["kind"] in self.fields:
                out[a["kind"]] = a["balance"]
                if a.get("placeholder"):
                    self.warnings.append(f"{c['display_name']}: {a['kind']} ${a['balance']:,} is a PLACEHOLDER")
        return out

    def sync_household(self, c: dict) -> Optional[str]:
        hh = c["household"]
        company = hh.get("entry_type") == "company"
        create = ({"Type": "Company", "CompanyName": hh["name"]} if company
                  else {"Type": "Individual", "LastName": hh["name"]})
        adopt = None
        if c.get("may_exist_in_sample_data"):
            adopt = ({"CompanyName": {"$EQ": hh["name"]}, "Type": {"$EQ": "Company"}} if company else
                     {"LastName": {"$EQ": hh["name"]}, "Type": {"$EQ": "Individual"}})
        locked, prof = c.get("locked") or {}, c.get("profile") or {}
        addr = None if company else self.addr(locked.get("address") or prof.get("address"))
        phone = None if company else (locked.get("phone") or prof.get("phone"))
        fields = self.desired(c, "household")
        key = self.ensure_entry(hh["key"], hh["name"], create, adopt, fields, addr, phone, None,
                                self.balances_for(c, "household"),
                                [b for b in locked.get("balances_absent", []) if b in self.fields])
        return key

    def sync_person(self, c: dict, hh_key: Optional[str]) -> Optional[str]:
        locked, prof = c.get("locked") or {}, c.get("profile") or {}
        first, last = locked["first_name"], locked["last_name"]
        create = {"Type": "Contact", "ParentKey": hh_key, "FirstName": first, "LastName": last}
        if locked.get("middle_name"):
            create["MiddleName"] = locked["middle_name"]
        adopt = None
        if c.get("may_exist_in_sample_data"):
            adopt = {"$AND": [{"FirstName": {"$EQ": first}}, {"LastName": {"$EQ": last}},
                              {"Type": {"$EQ": "Contact"}}]}
        email = self.email_for(c)
        if c["role"] == "pool" and not email:
            self.warnings.append(f"{c['display_name']}: email not written (client_email_domain is PENDING_IT "
                                 "and no stand-in for this environment)")
        fields = self.desired(c, "person")
        for n in ("first_name", "middle_name", "last_name"):
            fields.pop(n, None)
        blanks = [b for b in c.get("blank_on_purpose") or [] if b in self.fields]
        for b in blanks:
            fields.pop(b, None)
        key = self.ensure_entry(c["cast_key"], c["display_name"], create, adopt, fields,
                                self.addr(locked.get("address") or prof.get("address")),
                                locked.get("phone") or prof.get("phone"), email,
                                self.balances_for(c, "person"),
                                blanks + [b for b in locked.get("balances_absent", []) if b in self.fields])
        if key and key != "(new)" and hh_key and hh_key != "(new)":
            cur = self.read(key, ["ParentKey"])
            if cur.get("ParentKey") != hh_key:
                self.problems.append(f"{c['display_name']}: not under {c['household'].get('name') or 'household'}")
        return key

    def sync_extra_members(self, c: dict, hh_key: Optional[str]) -> None:
        for mbr in (c["household"].get("extra_members") or []):
            ck = f"{c['cast_key']}-{mbr['first_name'].lower()}"
            fields = {}
            if mbr.get("birthdate"):
                fields["birthdate"] = mbr["birthdate"]
            if mbr.get("job_title"):
                fields["job_title"] = mbr["job_title"]
            bal = {"tfsa": mbr["tfsa"]} if mbr.get("tfsa") else {}
            self.ensure_entry(ck, f"{mbr['first_name']} {mbr['last_name']} ({mbr['relationship']})",
                              {"Type": "Contact", "ParentKey": hh_key, "FirstName": mbr["first_name"],
                               "LastName": mbr["last_name"]}, None, fields, None, None, None, bal, [])

    # -------------------------------------------------------------- timeline
    def adopt_from_story(self, c: dict, item: dict) -> Optional[str]:
        for name in self.ecfg.get("adopt_story_manifests") or []:
            p = os.path.join(L.ROOT, "manifests", name)
            if not os.path.exists(p):
                continue
            story = json.load(open(p))
            if story.get("gail", {}).get("key") != self.m["records"].get(c["cast_key"], {}).get("key"):
                continue
            for r in story.get("fixed_records", []) + story.get("records", []):
                if item["type"] == "note" and r["kind"] == "Note" and "first contact" in r["label"].lower() \
                        and item["id"] == "first-call":
                    return r["key"]
                # one appointment per story; match on the day (the subject may differ slightly)
                if item["type"] == "appointment" and r["kind"] == "Appointment" and item["day"] in r["label"]:
                    self.warnings.append(f"{c['display_name']}: adopted the existing appointment "
                                         f"'{r['label']}' (YAML subject '{item.get('subject')}' not applied)")
                    return r["key"]
        return None

    def sync_timeline(self, c: dict, person: Optional[str], hh_key: Optional[str]) -> None:
        done = self.m["timeline"].setdefault(c["slug"], {})
        items = L.expand_timeline(c, self.r_day(c))
        if c.get("profile_note"):
            since = (c.get("profile") or {}).get("client_since")
            day = self.value(c, "client_since", since) if since else self.r_day(c)
            items.insert(0, {"id": "profile-note", "type": "note", "day": str(day), "time": "09:00",
                             "text": c["profile_note"].strip(), "source": "I"})
        if self.apply and person not in (None, "(new)"):
            self.touch(person)      # tasks log "Hotlist Task Created" notes on the parent
            self.touch(hh_key if hh_key != "(new)" else None)   # opportunities log on the household
        for it in items:
            if it["id"] in done:
                continue
            if it.get("stage"):
                self.warnings.append(f"{c['display_name']}: opportunity stage '{it['stage']}' not set "
                                     "(stage names unvalidated); set it in the UI or validate first")
            if it.get("optional") and not it.get("decided"):
                self.warnings.append(f"{c['display_name']}: skipped optional '{it['id']}' (no decision)")
                continue
            if it["day"] > TODAY and it["type"] in ("note", "call"):
                self.warnings.append(f"{c['display_name']}: '{it['id']}' is dated {it['day']} (future); "
                                     "future notes store but hide on the timeline")
            adopted = self.adopt_from_story(c, it) if person not in (None, "(new)") else None
            if adopted:
                self.say(f"ADOPT {c['display_name']} {it['type']} '{it['id']}' from the existing story")
                if self.apply:
                    done[it["id"]] = {"kind": it["type"], "key": adopted, "day": it["day"], "origin": "adopted"}
                    self.save()
                continue
            text = " ".join(str(it.get("text") or it.get("subject") or "").split())
            self.say(f"CREATE {it['type']} {it['day']} {c['display_name']}: {text[:70]}")
            self.counts["created"] += 1
            if not self.apply or person in (None, "(new)"):
                continue
            key, res = self.create_item(it, person, hh_key)
            if key:
                done[it["id"]] = {"kind": it["type"], "key": key, "day": it["day"], "origin": "seeded"}
                if it["type"] == "note":
                    self.created_notes.add(key)
                self.save()
            else:
                self.problems.append(f"{c['display_name']} {it['id']}: create failed {res.get('Code')} "
                                     f"{str(res.get('Msg'))[:200]}")
        if self.apply and c["slug"] not in self.m["synced"]:
            self.m["synced"][c["slug"]] = TODAY
            self.save()

    def create_item(self, it: dict, person: str, hh_key: Optional[str]):
        day, hm = it["day"], it.get("time") or "10:00"
        text = (it.get("text") or "").strip()
        if it["type"] == "note":
            rich = "\r\n".join(f"<div>{line}</div>" for line in text.splitlines() if line.strip())
            return self.env.create("Note", {"ParentKey": person, "DateTime": L.pac_utc(day, hm),
                                            "Text": " ".join(text.split()), "RichText": rich})
        if it["type"] == "call":
            dur = int(it.get("duration_min") or 15)
            h, mi = map(int, hm.split(":"))
            end = f"{h + (mi + dur) // 60:02d}:{(mi + dur) % 60:02d}"
            return self.env.create("InteractionLog", {
                "Subject": it.get("subject") or text[:60], "Description": text,
                "Type": self.call_type(), "StartDate": L.pac_utc(day, hm), "EndDate": L.pac_utc(day, end),
                "User": L.MASTER, "AbEntryKey": person, "Direction": 2})
        if it["type"] == "appointment":
            dur = int(it.get("duration_min") or 60)
            h, mi = map(int, hm.split(":"))
            end = f"{h + (mi + dur) // 60:02d}:{(mi + dur) % 60:02d}"
            return self.env.create("Appointment", {"Subject": it["subject"], "StartDate": L.pac_utc(day, hm),
                                                   "EndDate": L.pac_utc(day, end), "AbEntries": [person]})
        if it["type"] == "task":
            return self.env.create("Task", {"Activity": text, "DateTime": L.pac_utc(day, it.get("time") or "17:00"),
                                            "AbEntryKey": person, "AssignedTo": L.MASTER})
        if it["type"] == "opportunity":
            close = L.resolve_when(it["close"], None, self.r_day({"slug": ""})) if it.get("close") else day
            return self.env.create("Opportunity", {"AbEntryKey": hh_key or person, "ContactKey": person,
                                                   "Objective": it["subject"], "Status": 2, "Leader": L.MASTER,
                                                   "CloseDate": L.pac_utc(close, "12:00") + "Z"})
        return None, {"Code": -1, "Msg": f"unknown type {it['type']}"}

    _call_type = None

    def call_type(self) -> str:
        if not self._call_type:
            self._call_type = self.env.interaction_type("phone") or "60001"
        return self._call_type

    # -------------------------------------------------------------- deletions / shaping
    def first_sync_deletions(self) -> None:
        spec = self.cfg.get("first_sync_deletions") or {}
        if self.env.slug not in spec.get("applies_to", []) or self.m.get("deletions_done"):
            return
        backup = os.path.join(L.ROOT, "manifests", "leftover-records-backup-2026-11-16.json")
        known = {}
        if os.path.exists(backup):
            def walk(o):
                if isinstance(o, dict):
                    if o.get("Key") and o.get("LastName"):
                        known[f"{o.get('FirstName')} {o.get('LastName')}"] = o["Key"]
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            walk(json.load(open(backup)))
        before = len(self.problems)
        for r in spec.get("records", []):
            first, last = r["name"].split(" ", 1)
            if r.get("key") == "from_backup" and r["name"] in known:
                rows = self.env.entries({"Key": {"$EQ": known[r["name"]]}}, ["Type", "FirstName", "LastName"])
            else:
                rows = self.env.entries({"$AND": [{"FirstName": {"$EQ": first}}, {"LastName": {"$EQ": last}},
                                                  {"Type": {"$EQ": r["type"]}}]}, ["Type", "FirstName", "LastName"])
            rows = [x for x in rows if x.get("Type") == r["type"] and x.get("FirstName") == first
                    and x.get("LastName") == last]
            if not rows:
                self.say(f"nothing to delete: {r['name']} ({r['type']}) not here")
                continue
            if len(rows) > 1:
                self.problems.append(f"delete {r['name']}: {len(rows)} matches, refused")
                continue
            key = rows[0]["Key"]
            attached = (len(self.env.notes(key)) + len(self.env.linked("Opportunity", key, "Objective"))
                        + len(self.env.linked("Task", key, "Activity"))
                        + len(self.env.linked("InteractionLog", key, "Subject")))
            if attached:
                self.problems.append(f"delete {r['name']}: {attached} records attached, refused")
                continue
            self.say(f"DELETE {r['name']} ({r['type']}): {r['why']}")
            self.counts["deleted"] += 1
            if self.apply:
                full = self.read(key, ["Type", "FirstName", "LastName", "CompanyName", "ParentKey", "Phone1",
                                       "Email1"])
                res = self.env.delete("AbEntry", key)
                ok = res.get("Code", 0) == 0
                self.m["deletions"].append({"name": r["name"], "key": key, "backup": full, "ok": ok, "on": TODAY})
                self.save()
                if not ok:
                    self.problems.append(f"delete {r['name']} failed {res.get('Code')}")
        # Only close the deletion step when every record was deleted or absent; a refused or
        # failed delete must be retried on the next sync, not silently forgotten.
        if self.apply and len(self.problems) == before:
            self.m["deletions_done"] = TODAY
            self.save()

    def list_shaping(self) -> None:
        shp = self.cfg.get("list_shaping") or {}
        rsp_f, tfsa_f = self.fields["rsp"]["api"], self.fields["tfsa"]["api"]
        sp_f = self.fields["rsp_spousal"]["api"]
        rows = self.env.entries({"Type": {"$EQ": "Individual"}}, ["FirstName", "LastName", rsp_f, tfsa_f, sp_f,
                                                                   self.key_field, "CreationDate"])
        targets = []
        if self.env.slug == "fse":
            for h in shp.get("households", []):
                match = [r for r in rows if (r.get("LastName") or "").strip() == h["name"]]
                if len(match) != 1:
                    self.problems.append(f"list shaping: {len(match)} households named '{h['name']}', skipped")
                    continue
                targets.append((match[0], h["add"]["rsp"], h["add"]["tfsa"]))
        elif self.env.slug in (shp.get("ae_environments") or {}).get("applies_to", []):
            cast_keys = {v["key"] for v in self.m["records"].values()}
            skip = set((shp.get("ae_environments") or {}).get("skip_households") or [])
            # Records an AE creates after the cast went in are theirs (e.g. an Outlook add-in
            # "create contact"): never top them up. Cutoff = earliest cast household creation.
            cast_ids = {L.key_id(k) for k in cast_keys if k}
            cast_created = [str(r.get("CreationDate") or "") for r in rows if L.key_id(r["Key"]) in cast_ids]
            cutoff = min([c for c in cast_created if c] or [""])
            for r in rows:
                if r["Key"] in cast_keys or L.flat(r.get(self.key_field)) or (r.get("LastName") or "").strip() in skip:
                    continue
                if cutoff and str(r.get("CreationDate") or "") >= cutoff:
                    continue
                targets.append((r, L.pick_amount(r["Key"], 20000, 180000, "rsp"),
                                L.pick_amount(r["Key"], 8000, 60000, "tfsa")))
        n = 0
        for r, rsp, tfsa in targets:
            new = {}
            if not L.flat(r.get(rsp_f)) and not L.flat(r.get(sp_f)):
                new[rsp_f] = float(rsp)
            if not L.flat(r.get(tfsa_f)):
                new[tfsa_f] = float(tfsa)
            if not new:
                continue
            n += 1
            name = " ".join(x for x in (r.get("FirstName"), r.get("LastName")) if x)
            if not self.apply:
                continue
            self.touch(r["Key"])
            self.m["list_shaping"].setdefault(r["Key"], {"name": name, "prior": {k: L.flat(r.get(k)) for k in new},
                                                         "new": new, "on": TODAY})
            self.save()
            res = self.env.update(dict({"Key": r["Key"]}, **new))
            if res.get("Code", 0) != 0:
                self.problems.append(f"list shaping {name}: update failed {res.get('Code')}")
        self.say(f"LIST SHAPING: RRSP/TFSA pairs completed on {n} non-cast households" if n else
                 "list shaping: nothing to do")
        self.counts["updated"] += n

    # -------------------------------------------------------------- run
    def run(self) -> None:
        print(f"\n=== {self.env.slug} ({'APPLY' if self.apply else 'dry run'}) ===")
        if not self.env.has_pat:
            self.problems.append(f"no token: {self.ecfg['local_env_file']} missing")
            return
        try:
            if not self.guard():
                return
            for slug, addr in self.stand_in.items():
                self.say(f"stand-in email for {slug} recorded for this environment only")
                self.m.setdefault("stand_in", {})[slug] = addr
            self.save()
            self.first_sync_deletions()
            hh_keys: Dict[str, Optional[str]] = {}
            people: Dict[str, Optional[str]] = {}
            # households first (owners), then people, then members
            for c in self.chars:
                owner = c["household"].get("owner", c["slug"])
                if owner == c["slug"]:
                    hh_keys[owner] = self.sync_household(c)
                    if owner == "gail-dupont" and hh_keys[owner] not in (None, "(new)"):
                        self.write_marker(hh_keys[owner])
            for c in self.chars:
                owner = c["household"].get("owner", c["slug"])
                if owner not in hh_keys:
                    hh_keys[owner] = self.find_household_key(owner)
                people[c["slug"]] = self.sync_person(c, hh_keys.get(owner))
                if owner == c["slug"]:
                    self.sync_extra_members(c, hh_keys.get(owner))
            self.list_shaping()
            for c in self.chars:
                owner = c["household"].get("owner", c["slug"])
                self.sync_timeline(c, people.get(c["slug"]), hh_keys.get(owner))
            if self.apply:
                self.sweep()
                self.capture_baseline()
            self.report_list()
        except L.PatError as e:
            self.problems.append(str(e))
        except L.ApiError as e:
            self.problems.append(f"STOP: {e}")

    def find_household_key(self, owner: str) -> Optional[str]:
        oc = self.all_chars.get(owner)
        if not oc:
            return None
        rec = self.m["records"].get(oc["household"]["key"])
        if rec:
            return rec["key"]
        f = self.find(oc["household"]["key"])
        return f["Key"] if f else None

    def write_marker(self, hh_key: str) -> None:
        cur = self.read(hh_key, [self.marker_field])
        mine = self.ecfg["marker_key"]
        if L.same(cur.get(self.marker_field), mine):
            return
        self.say(f"MARK environment: {mine} on the DuPont household")
        if self.apply:
            self.touch(hh_key)
            res = self.env.update({"Key": hh_key, self.marker_field: mine})
            if res.get("Code", 0) != 0:
                self.problems.append(f"marker write failed {res.get('Code')}")
            self.m["marker"] = mine
            self.save()

    def capture_baseline(self) -> None:
        """Record what already hangs off each cast record (sample-data history on
        adopted records, our addresses). Reset deletes only what is in neither the
        baseline nor the seeded timeline. Taken once per record, right after sync."""
        base = self.m.setdefault("baseline", {})
        ours = {v["key"] for tl in self.m["timeline"].values() for v in tl.values()}
        n = 0
        for ck, rec in self.m["records"].items():
            if ck in base:
                continue
            kids = L.children(self.env, rec["key"])
            base[ck] = {k: [x for x in v if x not in ours] for k, v in kids.items()}
            n += 1
        if n:
            self.save()
            print(f"  baseline captured for {n} records")

    def sweep(self) -> None:
        swept = 0
        for key, before in self.notes_before.items():
            for n in self.env.notes(key):
                if n["Key"] not in before and n["Key"] not in self.created_notes:
                    self.env.delete("Note", n["Key"])
                    swept += 1
        print(f"  audit notes swept: {swept}")

    def report_list(self) -> None:
        if not self.apply and self.first_sync:
            print("  IQ Boost 2.0 list: computed after --apply (most cast records do not exist yet)")
            return
        res = L.iq_list(self.env, self.cfg, self.m)
        print("  IQ Boost 2.0 list ('has neither'):")
        for x in res["neither"]:
            print(f"    - {x}")
        if res["missing_expected"]:
            self.problems.append(f"IQ list missing expected: {res['missing_expected']}")
        if res["unexpected"]:
            self.problems.append(f"IQ list has unexpected names: {res['unexpected']}")
        if res["margaret_listed"]:
            self.problems.append("IQ list: Margaret Chung is listed")
        if res["either_extra"]:
            self.warnings.append(f"only under 'missing either': {', '.join(res['either_extra'])}")
        if res["no_email"]:
            self.problems.append(f"on the list without an email: {res['no_email']}")

    def summary(self) -> None:
        c = self.counts
        print(f"  --- {self.env.slug}: created {c['created']}, adopted {c['adopted']}, updated {c['updated']}, "
              f"unchanged {c['unchanged']}, deleted {c['deleted']} · {self.env.calls} API calls")
        for w in self.warnings:
            print(f"  note: {w}")
        for p in self.problems:
            print(f"  PROBLEM: {p}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", action="append")
    ap.add_argument("--character", action="append")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--stand-in", action="append", default=[], help="pool-slug=address (one environment only)")
    a = ap.parse_args()
    cfg, fields = L.load_config(), L.load_fields()
    chars = L.load_characters(a.character)
    envs = L.load_environments(a.env)
    stand_in = dict(s.split("=", 1) for s in a.stand_in)
    if stand_in and (not a.env or len(a.env) != 1):
        sys.exit("--stand-in needs exactly one --env (the stand-in test runs in one environment only)")
    for slug in stand_in:
        if slug not in {c["slug"] for c in chars if c["role"] == "pool"}:
            sys.exit(f"--stand-in: {slug} is not a pool client")
    bad = 0
    for e in envs:
        s = Sync(e, cfg, fields, chars, a.apply, stand_in)
        s.run()
        s.summary()
        bad += len(s.problems)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
