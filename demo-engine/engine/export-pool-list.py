#!/usr/bin/env python3
"""Export the Outlook-loop pool clients to exports/demo-pool-clients.csv.

One row per pool character (role: pool), read only from the cast YAML and
cast/config.yaml. No API calls, no tokens. The CSV feeds the client-mailbox
side of the demo (who sends the "I moved" email, and what the new details are).

Columns: Slot, ClientName, FirstName, SpouseFirstName, ClientMailbox,
NewAddress, NewPhone, Active.

Active is "Yes" when the slot number is within the largest pool_size of any
enabled environment and the client has a mailbox; otherwise "No".

Usage: python3 engine/export-pool-list.py [--out PATH]
"""
import argparse
import csv
import os
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cast_lib as L  # noqa: E402

COLUMNS = ["Slot", "ClientName", "FirstName", "SpouseFirstName", "ClientMailbox", "NewAddress", "NewPhone",
           "Active"]


def spouse_first(c: dict) -> str:
    for m in (c.get("household") or {}).get("extra_members") or []:
        if str(m.get("relationship", "")).lower() == "spouse":
            return m.get("first_name") or ""
    return ""


def address_line(a: Optional[dict]) -> str:
    if not a:
        return ""
    tail = " ".join(x for x in (a.get("province"), a.get("postal")) if x)
    return ", ".join(x for x in (a.get("line1"), a.get("city"), tail) if x)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(L.ROOT, "exports", "demo-pool-clients.csv"))
    args = ap.parse_args()

    cfg = L.load_config()
    envs = L.load_environments()
    pool_size = max([int(e.get("pool_size") or 0) for e in envs] or [0])
    pool = [c for c in L.load_characters() if c.get("role") == "pool"]
    pool.sort(key=lambda c: str(c.get("pool_slot", "99")))

    rows, problems = [], []
    for c in pool:
        lk = c.get("locked") or {}
        after = c.get("after_state") or {}
        mailbox = L.client_mailbox(c, cfg) or ""
        slot = str(c.get("pool_slot") or "")
        first = lk.get("preferred_name") or lk.get("first_name") or ""
        if not mailbox:
            problems.append(f"{c['slug']}: no client mailbox (client_email_domain pending?)")
        if not after.get("address") or not after.get("phone"):
            problems.append(f"{c['slug']}: after_state address or phone missing")
        active = bool(mailbox) and slot.isdigit() and int(slot) <= pool_size
        rows.append({
            "Slot": slot,
            "ClientName": c.get("display_name") or f"{first} {lk.get('last_name', '')}".strip(),
            "FirstName": first,
            "SpouseFirstName": spouse_first(c),
            "ClientMailbox": mailbox,
            "NewAddress": address_line(after.get("address")),
            "NewPhone": after.get("phone") or "",
            "Active": "Yes" if active else "No",
        })

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} pool clients to {os.path.relpath(args.out, L.ROOT)} (pool size {pool_size})")
    for p in problems:
        print(f"PROBLEM: {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
