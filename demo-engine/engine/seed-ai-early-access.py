#!/usr/bin/env python3
"""
AI Early Access (Outline B) - DuPont household + IQ Boost 2.0 list shaping.
Spec: stories/ai-early-access.md (section 3). FSE tenant (.env).

What it does (--apply):
  1. Creates Gail DuPont as an INDIVIDUAL-typed entry. IQ Boost 2.0 (validated
     2026-11-16) only counts Individual-typed households; the CLAUDE.md
     {"Type":"Household"} shape is Company-typed and would keep her off the list.
  2. Seeds her "before" state: Atlanta address, old 555 phone, old email,
     Account Manager at Mountain View Sports, Record Type Client, B. Smith.
     Never anything first said in the meeting (DOB, citizenship, Calgary...).
  3. First-contact note (fixed: November 2024) and the meeting appointment on
     M = Thu 2026-11-19 09:30-10:30 Pacific. Both live under "fixed_records" so
     refresh-story.py never rolls them: M is anchored to the transcript.
  4. Writes RSP/TFSA balances on 11 cast households so the IQ Boost 2.0 list
     drops to Gail + Jones, Myles, Poulin, Quentin (plus any junk rows).
  5. Sweeps audit notes, reads everything back.

--reset    Between demo runs: restore Gail's before-state fields, delete
           notes/tasks/calls/appointments on Gail that the seed did not make,
           delete Luc Tremblay / Anne DuPont records created after the seed.
           Balances stay. Add --dry-run to list without deleting.
--cleanup  Remove the whole story: delete Gail and her records, restore the
           11 households' prior balances, delete the manifest.

Run:  cd "$HOME/Claude Code/demo-engine"
      set -a; source ../.env; set +a; python3 engine/seed-ai-early-access.py           # dry run
      set -a; source ../.env; set +a; python3 engine/seed-ai-early-access.py --apply
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from typing import Optional

try:
    import requests
except ImportError:
    sys.exit("pip3 install requests --break-system-packages")

from tenant_guard import assert_tenant

BASE = os.environ.get("MAXIMIZER_BASE_URL", "https://api.maximizer.com/octopus").rstrip("/")
PAT = os.environ.get("MAXIMIZER_PAT")
HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(HERE, "..", "manifests", "ai-early-access-manifest.json")
COMPAT = {"AbEntryKey": "2.0"}
MASTER = "VXNlcglNQVNURVI="
LDYSON = "VXNlcglMRFlTT04="

RECORD_TYPE = "Udf/$NAME(WM_Client Info\\Record Type - Mandatory)"
PRIMARY_ADVISOR = "Udf/$TYPEID(437)"
RSP, TFSA = "Udf/$TYPEID(33)", "Udf/$TYPEID(36)"

M_DATE = "2026-11-19"  # meeting day; the transcript is dated to this. Change only with the .vtt.

HOUSEHOLD_NAME = "DuPont Household"  # Individual-typed household, Gail is its Contact
EMPLOYER = "Udf/$TYPEID(121)"
GAIL_BEFORE = {
    "FirstName": "Gail", "MiddleName": "Marie", "LastName": "DuPont",
    "Position": "Account Manager",
}
GAIL_UDFS = {RECORD_TYPE: "1", PRIMARY_ADVISOR: "3", EMPLOYER: "Mountain View Sports"}
HOUSEHOLD_UDFS = {RECORD_TYPE: "1", PRIMARY_ADVISOR: "3"}
GAIL_ADDRESS = {"AddressLine1": "10 - 210 River Road", "City": "Atlanta",
                "StateProvince": "GA", "Country": "United States", "ZipCode": ""}
GAIL_PHONE = "555-456-4512"
GAIL_EMAIL = "gail.dupont@mail.test"

NOTE_FIRST_CONTACT = ("First call with Gail DuPont. Based in Atlanta, Account Manager at "
                      "Mountain View Sports. Expects to relocate to Canada.")
NOTE_FIRST_CONTACT_AT = ("2024-11-12", "10:00")
APPT_SUBJECT = "Meeting with Gail DuPont"
APPT_START, APPT_END = "09:30", "10:30"

# LastName on the Individual record -> (RSP, TFSA). Two "Smith Household" rows
# exist; they are resolved by key order (first gets TFSA only, second RSP only).
BALANCES = [
    ("Harris", 210000, 48000),  # FirstName "Household", LastName "Harris"
    ("Hartfield Family", 385000, 92000),
    ("Lewis Household", 65000, 22000),
    ("Roberts Household", 140000, 36000),
    ("Robertson Household", 96000, 31000),
    ("Rogers Household", 520000, 95000),
    ("Smith Household#1", 118000, 38000),
    ("Smith Household#2", 72000, 27000),
    # RSP sits on member Jessica (250k, cast data); IQ Boost missed member values
    # once, so the household gets its own TFSA + spousal RSP (no double count).
    ("Smith, Celine and Pete", None, 71000),
    ("Thomas Household", 260000, 60000),
    ("Vincent  Household", 180000, 54000),
    ("Tremblay", 310000, 88000),  # Margaret Tremblay (FirstName Margaret)
]
# Every household OFF the list holds BOTH an RRSP and a TFSA: IQ Boost 2.0 reads the
# demo question as "missing both" on one run and "missing either" on the next
# (validated 2026-11-16), and full pairs make both readings return the same five.
SPOUSAL_RSP = "Udf/$TYPEID(436)"
SPOUSAL = {"Smith, Celine and Pete": 60000}
FIRST_NAME = {"Tremblay": "Margaret", "Harris": "Household"}  # disambiguate by FirstName
STAY_ON_LIST =["Jones Family", "Myles, Rick and Melissa", "Poulin, Jennifer and Wil", "Quentin Household"]


# ------------------------------------------------------------------ plumbing

def pac_utc(date_str: str, hm: str) -> str:
    from zoneinfo import ZoneInfo
    local = datetime.strptime(date_str + " " + hm, "%Y-%m-%d %H:%M").replace(
        tzinfo=ZoneInfo("America/Vancouver"))
    return local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S")


def call(endpoint: str, payload: dict, quiet: bool = False) -> dict:
    for _ in range(6):
        time.sleep(0.4)
        r = requests.post(f"{BASE}/{endpoint}",
                          headers={"Authorization": f"Bearer {PAT}", "Content-Type": "application/json"},
                          json=payload, timeout=60)
        if r.status_code == 429:
            time.sleep(float(r.headers.get("Retry-After", "2")) or 5)
            continue
        r.raise_for_status()
        data = r.json()
        if data.get("Code") == -2:
            sys.exit("Token rejected (Code -2): the FSE PAT expired. Renew .env.")
        if data.get("Code", 0) != 0 and not quiet:
            print(f"  !! Code={data.get('Code')} on {endpoint}: {json.dumps(data)[:500]}")
        return data
    raise RuntimeError("rate-limited after 6 tries on %s" % endpoint)


def ckey(data: dict, obj: str) -> Optional[str]:
    return data.get(obj, {}).get("Data", {}).get("Key")


def save(m: dict) -> None:
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, "w") as f:
        json.dump(m, f, indent=2)


def remember(m: dict, bucket: str, kind: str, key: Optional[str], label: str) -> None:
    if key:
        m.setdefault(bucket, []).append({"kind": kind, "key": key, "label": label})
        save(m)
        print(f"  + {kind}: {label}")
    else:
        print(f"  - FAILED {kind}: {label}")


def read_entries(query: dict, fields: list) -> list:
    sc = {"Key": 1}
    for f in fields:
        sc[f] = 1
    data = call("Read", {"AbEntry": {"Scope": {"Fields": sc}, "Criteria": {"SearchQuery": query},
                                     "Options": {"Limit": 1000}}, "Compatibility": COMPAT})
    return data.get("AbEntry", {}).get("Data", []) or []


def read_address(parent: str) -> list:
    data = call("Read", {"Address": {"Scope": {"Fields": {"Key": 1, "AddressLine1": 1, "City": 1,
                                                          "StateProvince": 1, "Country": 1,
                                                          "ZipCode": 1, "Default": 1}},
                                     "Criteria": {"SearchQuery": {"ParentKey": {"$EQ": parent}}}}},
                quiet=True)
    return data.get("Address", {}).get("Data", []) or []


def note_keys(parents: list) -> set:
    keys = set()
    for p in parents:
        data = call("Read", {"Note": {"Scope": {"Fields": {"Key": 1}},
                                      "Criteria": {"SearchQuery": {"ParentKey": {"$EQ": p}}}}}, quiet=True)
        keys |= {n["Key"] for n in data.get("Note", {}).get("Data", []) or []}
    return keys


def sweep(parents: list, before: set, ours: set) -> int:
    stray = note_keys(parents) - before - ours
    for k in stray:
        call("Delete", {"Note": {"Data": {"Key": k}}}, quiet=True)
    return len(stray)


def flat(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def resolve_balance_targets() -> list:
    rows = read_entries({"Type": {"$EQ": "Individual"}}, ["FirstName", "LastName", RSP, TFSA, SPOUSAL_RSP])
    by_last = {}
    for r in sorted(rows, key=lambda r: r["Key"]):
        by_last.setdefault(r.get("LastName") or "", []).append(r)
    out = []
    for name, rsp, tfsa in BALANCES:
        base, _, idx = name.partition("#")
        cands = by_last.get(base, [])
        if base in FIRST_NAME:
            cands = [c for c in cands if c.get("FirstName") == FIRST_NAME[base]]
        i = int(idx) - 1 if idx else 0
        if len(cands) <= i or (not idx and len(cands) != 1):
            sys.exit(f"STOP: could not resolve exactly one household for {name!r} "
                     f"(found {len(cands)}). Nothing written.")
        out.append((name, cands[i], rsp, tfsa))
    return out


def check_display_name() -> None:
    data = call("Read", {"User": {"Scope": {"Fields": {"Key": 1, "DisplayName": 1, "FirstName": 1,
                                                       "LastName": 1}},
                                  "Criteria": {"SearchQuery": {"LastName": {"$LIKE": "%"}}}}})
    for u in data.get("User", {}).get("Data", []):
        if u.get("Key") == LDYSON:
            shown = " / ".join(str(u.get(f)) for f in ("DisplayName", "FirstName", "LastName"))
            print(f"  PAT user LDYSON shows as: {shown}")
            return shown
    return ""


# ------------------------------------------------------------------ modes

def dry_run() -> None:
    assert_tenant("fse", call)
    print("\nDRY RUN - nothing is written.\n")
    print("Gail DuPont (new Individual entry):")
    for k, v in {**GAIL_BEFORE, "Address": GAIL_ADDRESS, "Phone": GAIL_PHONE,
                 "Email": GAIL_EMAIL, "Record Type": "Client", "Primary Advisor": "B. Smith"}.items():
        print(f"  {k}: {v}")
    print(f"  Note [{NOTE_FIRST_CONTACT_AT[0]} {NOTE_FIRST_CONTACT_AT[1]} PT]: {NOTE_FIRST_CONTACT}")
    print(f"  Appointment [{M_DATE} {APPT_START}-{APPT_END} PT, UTC {pac_utc(M_DATE, APPT_START)}]: {APPT_SUBJECT}")
    existing = read_entries({"LastName": {"$EQ": "DuPont"}}, ["FirstName"])
    print(f"  existing DuPont entries: {len(existing)}")
    print("\nBalances (household -> RSP / TFSA, current values in brackets):")
    for name, row, rsp, tfsa in resolve_balance_targets():
        print(f"  {name:22} {rsp} / {tfsa}   [{flat(row.get(RSP))} / {flat(row.get(TFSA))}]")
    print("\nExpected IQ Boost 2.0 list: DuPont Household + " + ", ".join(STAY_ON_LIST))
    check_display_name()


def apply() -> None:
    assert_tenant("fse", call)
    if os.path.exists(MANIFEST):
        sys.exit(f"Manifest exists ({MANIFEST}). Run --cleanup first.")
    if read_entries({"LastName": {"$EQ": "DuPont"}}, ["FirstName"]):
        sys.exit("STOP: a DuPont entry already exists. Nothing written.")
    targets = resolve_balance_targets()
    shown = check_display_name()
    real_name = "Lewis" in shown or "Dyson" in shown

    m = {"story": "ai-early-access", "tenant": "fse", "created": datetime.now().isoformat(),
         "M": M_DATE}
    save(m)

    gail = create_gail(m, real_name)
    before_notes = note_keys([gail, m["household"]])

    print("3) RSP/TFSA balances on 11 households ...")
    hh_keys = [row["Key"] for _, row, _, _ in targets]
    before_notes |= note_keys(hh_keys)
    for name, row, rsp, tfsa in targets:
        new = {}
        if rsp is not None:
            new[RSP] = rsp
        if tfsa is not None:
            new[TFSA] = tfsa
        if name in SPOUSAL:
            new[SPOUSAL_RSP] = SPOUSAL[name]
        m.setdefault("modified", []).append({"key": row["Key"], "label": name,
                                             "prior": {k: flat(row.get(k)) for k in new},
                                             "new": new})
        save(m)
        res = call("Update", {"AbEntry": {"Data": dict({"Key": row["Key"]}, **new)}, "Compatibility": COMPAT})
        back = read_entries({"Key": {"$EQ": row["Key"]}}, [RSP, TFSA])
        back = back[0] if back else {}
        bad = [f for f, v in new.items() if flat(back.get(f)) is None or float(flat(back.get(f))) != float(v)]
        print(f"  {'~' if res.get('Code') == 0 and not bad else '!! CHECK'} {name}: {new}"
              f"{'  read-back mismatch ' + str(bad) if bad else ''}")

    print("4) Sweep audit notes ...")
    ours = {r["key"] for r in m.get("fixed_records", [])}
    print(f"  swept: {sweep([gail, m['household']] + hh_keys, before_notes, ours)}")
    save(m)
    verify(m)


def create_gail(m: dict, real_name: bool) -> str:
    """DuPont Household (Individual-typed, so IQ Boost 2.0 sees it) with Gail as its
    only Contact. All of Gail's before-state lives on the Contact."""
    print("1) DuPont Household + Gail DuPont (Contact) ...")
    data = call("Create", {"AbEntry": {"Data": {"Key": None, "Type": "Individual",
                                                "LastName": HOUSEHOLD_NAME, "Address": GAIL_ADDRESS,
                                                "Phone1": {"Number": GAIL_PHONE}}},
                           "Compatibility": COMPAT})
    hh = ckey(data, "AbEntry")
    remember(m, "records", "AbEntry", hh, HOUSEHOLD_NAME + " (Individual-typed household)")
    if not hh:
        sys.exit("Household create failed - paste this output to Claude.")
    upd = call("Update", {"AbEntry": {"Data": dict({"Key": hh}, **HOUSEHOLD_UDFS)}, "Compatibility": COMPAT})
    print(f"  household udfs: Code {upd.get('Code')}")
    data = call("Create", {"AbEntry": {"Data": dict({"Key": None, "Type": "Contact", "ParentKey": hh,
                                                     "Address": GAIL_ADDRESS,
                                                     "Phone1": {"Number": GAIL_PHONE},
                                                     "Email": {"Address": GAIL_EMAIL}},
                                                    **GAIL_BEFORE)}, "Compatibility": COMPAT})
    gail = ckey(data, "AbEntry")
    remember(m, "records", "AbEntry", gail, "Gail DuPont (Contact)")
    if not gail:
        sys.exit("Gail contact create failed - paste this output to Claude.")
    upd = call("Update", {"AbEntry": {"Data": dict({"Key": gail}, **GAIL_UDFS)}, "Compatibility": COMPAT})
    print(f"  contact udfs (Record Type, Advisor, Employer): Code {upd.get('Code')}")
    m["household"] = hh
    m["gail"] = {"key": gail, "address_keys": [a["Key"] for a in read_address(gail)]}
    m["preexisting"] = {"luc_anne": [r["Key"] for r in
                                     read_entries({"FirstName": {"$IN": ["Luc", "Anne"]}}, ["LastName"])]}
    save(m)

    print("2) History ...")
    if real_name:
        print("  SKIPPED first-contact note: LDYSON still shows a real name (rule 10). "
              "Rename LDYSON, then run --add-note.")
    else:
        add_note(m, gail)
    data = call("Create", {"Appointment": {"Data": {
        "Key": None, "Subject": APPT_SUBJECT,
        "StartDate": pac_utc(M_DATE, APPT_START), "EndDate": pac_utc(M_DATE, APPT_END),
        "AbEntries": [gail]}}, "Compatibility": COMPAT})
    remember(m, "fixed_records", "Appointment", ckey(data, "Appointment"), f"{APPT_SUBJECT} ({M_DATE}, fixed)")
    return gail


def add_note(m: dict, gail: str) -> None:
    data = call("Create", {"Note": {"Data": {"Key": None, "ParentKey": gail,
                                             "DateTime": pac_utc(*NOTE_FIRST_CONTACT_AT),
                                             "Text": NOTE_FIRST_CONTACT,
                                             "RichText": "<div>%s</div>" % NOTE_FIRST_CONTACT}}})
    remember(m, "fixed_records", "Note", ckey(data, "Note"), "First contact note (Nov 2024, fixed)")


def verify(m: dict) -> None:
    gail = m["gail"]["key"]
    print("\nRead-back, household:")
    row = read_entries({"Key": {"$EQ": m["household"]}}, ["Type", "LastName", "Phone", RECORD_TYPE,
                                                          PRIMARY_ADVISOR, RSP, TFSA])
    print("  " + json.dumps(row[0] if row else {}, default=str))
    kids = read_entries({"ParentKey": {"$EQ": m["household"]}}, ["FirstName", "LastName"])
    print(f"  members: {[(k.get('FirstName'), k.get('LastName')) for k in kids]}")
    print("Read-back, Gail:")
    row = read_entries({"Key": {"$EQ": gail}},
                       ["Type", "ParentKey", "FirstName", "MiddleName", "LastName", "Position",
                        "Email", "Phone", RECORD_TYPE, PRIMARY_ADVISOR, EMPLOYER])
    print("  " + json.dumps(row[0] if row else {}, default=str))
    for a in read_address(gail):
        print("  address: " + json.dumps(a))
    notes = call("Read", {"Note": {"Scope": {"Fields": {"Key": 1, "DateTime": 1, "Text": 1}},
                                   "Criteria": {"SearchQuery": {"ParentKey": {"$EQ": gail}}}}}, quiet=True)
    for n in notes.get("Note", {}).get("Data", []) or []:
        print(f"  note {n.get('DateTime')}: {str(n.get('Text'))[:70]}")
    for r in m.get("fixed_records", []):
        if r["kind"] == "Appointment":
            a = call("Read", {"Appointment": {"Scope": {"Fields": {"Key": 1, "Subject": 1, "StartDate": 1,
                                                                    "EndDate": 1}},
                                              "Criteria": {"SearchQuery": {"Key": {"$EQ": r["key"]}}}},
                              "Compatibility": COMPAT}, quiet=True)
            print("  appointment: " + json.dumps(a.get("Appointment", {}).get("Data")))


def gail_activity(gail: str) -> list:
    """Every note/task/call/appointment currently attached to Gail."""
    found = []
    n = call("Read", {"Note": {"Scope": {"Fields": {"Key": 1, "Text": 1}},
                               "Criteria": {"SearchQuery": {"ParentKey": {"$EQ": gail}}}}}, quiet=True)
    found += [("Note", x["Key"], str(x.get("Text"))[:60]) for x in n.get("Note", {}).get("Data", []) or []]
    t = call("Read", {"Task": {"Scope": {"Fields": {"Key": 1, "Activity": 1}},
                               "Criteria": {"SearchQuery": {"AbEntryKey": {"$EQ": gail}}}},
                      "Compatibility": COMPAT}, quiet=True)
    found += [("Task", x["Key"], str(x.get("Activity"))[:60]) for x in t.get("Task", {}).get("Data", []) or []]
    il = call("Read", {"InteractionLog": {"Scope": {"Fields": {"Key": 1, "Subject": 1}},
                                          "Criteria": {"SearchQuery": {"AbEntryKey": {"$EQ": gail}}}},
                       "Compatibility": COMPAT}, quiet=True)
    found += [("InteractionLog", x["Key"], str(x.get("Subject"))[:60])
              for x in il.get("InteractionLog", {}).get("Data", []) or []]
    ap = call("Read", {"Appointment": {"Scope": {"Fields": {"Key": 1, "Subject": 1}},
                                       "Criteria": {"SearchQuery": {"AbEntries": {"$EQ": gail}}}},
                       "Compatibility": COMPAT}, quiet=True)
    if ap.get("Code", 0) != 0:
        print("  (appointment lookup by attendee not supported - check Gail's calendar by hand)")
    found += [("Appointment", x["Key"], str(x.get("Subject"))[:60])
              for x in ap.get("Appointment", {}).get("Data", []) or []]
    return found


def reset(dry: bool) -> None:
    assert_tenant("fse", call)
    m = json.load(open(MANIFEST))
    gail = m["gail"]["key"]
    keep = {r["key"] for r in m.get("records", []) + m.get("fixed_records", [])}
    print(("DRY RUN - " if dry else "") + "Reset Gail DuPont to the before state")
    extra = [x for x in gail_activity(gail) if x[1] not in keep]
    for kind, key, label in extra:
        if not dry:
            res = call("Delete", {kind: {"Data": {"Key": key}}, "Compatibility": COMPAT}, quiet=True)
            label = ("deleted " if res.get("Code", 0) == 0 else "FAILED ") + label
        print(f"  {kind}: {label}")
    spawned = [r for r in read_entries({"FirstName": {"$IN": ["Luc", "Anne"]}}, ["FirstName", "LastName", "Type"])
               if r["LastName"] in ("Tremblay", "DuPont") and r["Key"] not in m["preexisting"]["luc_anne"]]
    for r in spawned:
        if not dry:
            call("Delete", {"AbEntry": {"Data": {"Key": r["Key"]}}, "Compatibility": COMPAT}, quiet=True)
        print(f"  {'would delete' if dry else 'deleted'} {r['FirstName']} {r['LastName']} ({r['Type']})")
    if dry:
        print("  would restore: name, employer, title, Atlanta address, 555 phone, mail.test email")
        return
    before = note_keys([gail])
    addrs = read_address(gail)
    data = dict({"Key": gail}, **GAIL_BEFORE, **GAIL_UDFS,
                Phone1={"Number": GAIL_PHONE},
                Email1={"Address": GAIL_EMAIL, "Default": True})
    if addrs:
        default = [a for a in addrs if a.get("Default")] or addrs
        data["Address"] = dict({"Key": default[0]["Key"]}, **GAIL_ADDRESS)
    res = call("Update", {"AbEntry": {"Data": data}, "Compatibility": COMPAT})
    print(f"  before-state fields restored: Code {res.get('Code')}")
    for a in addrs:
        if a["Key"] not in m["gail"]["address_keys"]:
            call("Delete", {"Address": {"Data": {"Key": a["Key"]}}}, quiet=True)
            print(f"  removed added address: {a.get('AddressLine1')}, {a.get('City')}")
    print(f"  audit notes swept: {sweep([gail], before, keep)}")
    verify(m)
    print("\nManual (no API): delete the processed meeting and the filled RRSP form in the "
          "Meetings module, and clear the IQ Boost 2.0 conversations.")


def cleanup() -> None:
    assert_tenant("fse", call)
    m = json.load(open(MANIFEST))
    for rec in reversed(m.get("fixed_records", []) + m.get("records", [])):
        res = call("Delete", {rec["kind"]: {"Data": {"Key": rec["key"]}}, "Compatibility": COMPAT}, quiet=True)
        print(f"  {'deleted' if res.get('Code', 0) == 0 else 'FAILED'} {rec['kind']}: {rec['label']}")
    keys = [x["key"] for x in m.get("modified", [])]
    before = note_keys(keys)
    for mod in reversed(m.get("modified", [])):
        prior = {k: (mod["prior"].get(k) if mod["prior"].get(k) is not None else "") for k in mod["new"]}
        res = call("Update", {"AbEntry": {"Data": dict({"Key": mod["key"]}, **prior)}, "Compatibility": COMPAT},
                   quiet=True)
        print(f"  {'restored' if res.get('Code', 0) == 0 else 'FAILED'} {mod['label']}")
    print(f"  audit notes swept: {sweep(keys, before, set())}")
    os.remove(MANIFEST)
    print("Manifest removed.")


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--apply", action="store_true")
    g.add_argument("--reset", action="store_true")
    g.add_argument("--cleanup", action="store_true")
    g.add_argument("--verify", action="store_true")
    g.add_argument("--add-note", action="store_true", help="add the first-contact note after LDYSON rename")
    ap.add_argument("--dry-run", action="store_true", help="with --reset: list only")
    a = ap.parse_args()
    if not PAT:
        sys.exit("Load the token first: set -a; source ../.env; set +a")
    if a.apply:
        apply()
    elif a.reset:
        reset(a.dry_run)
    elif a.cleanup:
        cleanup()
    elif a.add_note:
        assert_tenant("fse", call)
        m = json.load(open(MANIFEST))
        shown = check_display_name()
        if "Lewis" in shown or "Dyson" in shown:
            sys.exit("LDYSON still shows a real name. Rename it first. Nothing written.")
        if any(r["kind"] == "Note" for r in m.get("fixed_records", [])):
            sys.exit("Note already in manifest.")
        add_note(m, m["gail"]["key"])
    elif a.verify:
        assert_tenant("fse", call)
        verify(json.load(open(MANIFEST)))
    else:
        dry_run()


if __name__ == "__main__":
    main()
