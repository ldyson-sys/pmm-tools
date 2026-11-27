#!/usr/bin/env python3
"""Compare every demo environment against the reference (fse). READ-ONLY.

For each environment in environments/*.yaml it:
  1. Loads the PAT from the environment's local_env_file (never prints it).
  2. Checks the token works (expired PAT = HTTP 200 with Code -2).
  3. Checks every field in cast/fields.yaml exists with the same ID and name,
     and that every pick-list the cast uses has the same options.
  4. Reports identity signals: Individual count, shared record keys with the
     reference (clones share keys), cast markers already present, and the
     names tenant_guard uses (Cameron Family, DuPont Household).

Nothing is written. Paste the output back to Claude.

Run:  cd "$HOME/Claude Code/demo-engine" && python3 engine/compare-environments.py [--env ae-victoria ...]
"""

import argparse
import glob
import os
import sys
import time
from typing import Dict, List, Optional

try:
    import requests
    import yaml
except ImportError:
    sys.exit("pip3 install requests pyyaml")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPAT = {"AbEntryKey": "2.0"}
REFERENCE = "fse"
MAX_INDIVIDUALS = 500   # more than this in a demo book = STOP and ask


def load_pat(path: str) -> Dict[str, str]:
    out = {}
    if not os.path.exists(path):
        return out
    for line in open(path):
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


class Env:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.slug = cfg["slug"]
        creds = load_pat(os.path.join(ROOT, cfg["local_env_file"]))
        self.pat = creds.get("MAXIMIZER_PAT")
        self.base = (creds.get("MAXIMIZER_BASE_URL") or cfg["api_base_url"]).rstrip("/")

    def read(self, payload: dict) -> dict:
        time.sleep(0.35)
        r = requests.post(f"{self.base}/Read", json=payload, timeout=30,
                          headers={"Authorization": f"Bearer {self.pat}", "Content-Type": "application/json"})
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", "5")))
            return self.read(payload)
        if r.status_code != 200:
            return {"Code": -999, "Msg": f"HTTP {r.status_code}"}
        return r.json()


def schema(env: Env) -> Optional[Dict[str, dict]]:
    res = env.read({"Schema": {"Scope": {"Fields": {"Key": 1, "Name": 1, "Alias": 1, "Type": 1, "Assignable": 1}},
                               "Criteria": {"SearchQuery": {"Key": {"$TREE": "/AbEntry"}}}},
                    "Compatibility": {"SchemaObject": "1.0"}})
    if res.get("Code", 0) != 0:
        return None
    return {f["Key"]: f for f in res.get("Schema", {}).get("Data", []) or []}


def resolve(api: str, tree: Dict[str, dict]) -> Optional[dict]:
    """Find the schema row for a field written as $TYPEID, $NAME, $TAG or a base name."""
    if api.startswith("Udf/$TYPEID"):
        return tree.get(f"/AbEntry/{api}")
    if api.startswith("Udf/"):
        for f in tree.values():
            if api in (f.get("Alias") or []):
                return f
        return None
    return tree.get(f"/AbEntry/{api}")


def options(env: Env, api: str) -> Optional[Dict[str, str]]:
    res = env.read({"AbEntry": {"FieldOptions": {api: [{"Key": 1, "DisplayValue": 1}]}}, "Compatibility": COMPAT})
    if res.get("Code", 0) != 0:
        return None
    opts = res.get("AbEntry", {}).get("FieldOptions", {}).get(api) or []
    return {str(o.get("Key")): str(o.get("DisplayValue")) for o in opts}


def individuals(env: Env) -> List[dict]:
    res = env.read({"AbEntry": {"Scope": {"Fields": {"Key": 1, "LastName": 1}},
                                "Criteria": {"SearchQuery": {"Type": {"$EQ": "Individual"}}},
                                "Options": {"Limit": 2000}}, "Compatibility": COMPAT})
    return res.get("AbEntry", {}).get("Data", []) or []


def cast_markers(env: Env, key_field: str) -> Optional[List[str]]:
    res = env.read({"AbEntry": {"Scope": {"Fields": {"Key": 1, key_field: 1}},
                                "Criteria": {"SearchQuery": {key_field: {"$LIKE": "CAST-%"}}}}, "Compatibility": COMPAT})
    if res.get("Code", 0) != 0:
        return None
    return sorted(str(x.get(key_field)) for x in res.get("AbEntry", {}).get("Data", []) or [])


def flatten_fields(fields: dict) -> Dict[str, dict]:
    out = {}
    for group in ("entry", "balances"):
        for name, spec in fields.get(group, {}).items():
            out[name] = spec
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", action="append", help="environment slug (repeatable); default all enabled")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(os.path.join(ROOT, "cast", "config.yaml")))
    fields = flatten_fields(yaml.safe_load(open(os.path.join(ROOT, "cast", "fields.yaml"))))
    fields["cast_key"] = {"api": cfg["cast_key_field"]}
    env_cfgs = [yaml.safe_load(open(p)) for p in sorted(glob.glob(os.path.join(ROOT, "environments", "*.yaml")))
                if not os.path.basename(p).startswith("_")]
    env_cfgs = [e for e in env_cfgs if e.get("enabled")]
    wanted = set(args.env or []) | {REFERENCE}
    if args.env:
        env_cfgs = [e for e in env_cfgs if e["slug"] in wanted]
    env_cfgs.sort(key=lambda e: e["slug"] != REFERENCE)   # reference first

    ref_tree, ref_opts, ref_keys = None, {}, set()
    summary = []
    for ec in env_cfgs:
        env = Env(ec)
        print(f"\n=== {env.slug} ({ec.get('database') or 'reference'}) ===")
        if not env.pat:
            print(f"  NO PAT: {ec['local_env_file']} missing or has no MAXIMIZER_PAT")
            summary.append((env.slug, "no PAT file", "", "", ""))
            continue
        tree = schema(env)
        if tree is None:
            probe = env.read({"AbEntry": {"Scope": {"Fields": {"Key": 1}}, "Options": {"Limit": 1}},
                              "Compatibility": COMPAT})
            why = "PAT expired or revoked" if probe.get("Code") == -2 else f"Code {probe.get('Code')} {probe.get('Msg')}"
            print(f"  CANNOT READ: {why}")
            summary.append((env.slug, why, "", "", ""))
            continue

        # fields
        missing, renamed = [], []
        for name, spec in fields.items():
            row = resolve(spec["api"], tree)
            if row is None and spec.get("schema_hidden"):
                continue
            if row is None:
                missing.append(f"{name} ({spec['api']})")
            elif ref_tree is not None:
                ref_row = resolve(spec["api"], ref_tree)
                if ref_row and (ref_row.get("Name") != row.get("Name") or ref_row["Key"] != row["Key"]):
                    renamed.append(f"{name}: {ref_row.get('Name')} -> {row.get('Name')}")
        # pick-lists
        opt_diff = []
        for name, spec in fields.items():
            if "options" not in spec:
                continue
            got = options(env, spec["api"])
            if env.slug == REFERENCE:
                ref_opts[name] = got
            elif got != ref_opts.get(name):
                opt_diff.append(name)
            want = {str(v) for v in spec["options"].values()}
            if got is not None and not want <= set(got):
                opt_diff.append(f"{name} (fields.yaml values not all present)")
        # identity
        ind = individuals(env)
        keys = {x["Key"] for x in ind}
        names = {str(x.get("LastName") or "").strip() for x in ind}
        if env.slug == REFERENCE:
            ref_tree, ref_keys = tree, keys
            shared = "-"
        else:
            shared = f"{len(keys & ref_keys)} of {len(keys)}"
        markers = cast_markers(env, cfg["cast_key_field"])

        print(f"  schema fields: {len(tree)} (reference {len(ref_tree) if ref_tree else len(tree)})")
        print(f"  cast fields missing: {', '.join(missing) or 'none'}")
        print(f"  cast fields renamed or re-keyed vs {REFERENCE}: {', '.join(renamed) or 'none'}")
        print(f"  pick-lists differing vs {REFERENCE}: {', '.join(sorted(set(opt_diff))) or 'none'}")
        print(f"  Individual entries: {len(ind)}"
              + ("   ** MORE THAN EXPECTED FOR A DEMO BOOK: STOP **" if len(ind) > MAX_INDIVIDUALS else ""))
        print(f"  record keys shared with {REFERENCE}: {shared}")
        print(f"  'Cameron Family' present: {'Cameron Family' in names} · 'DuPont Household' present: {'DuPont Household' in names}")
        print(f"  CAST- markers already present: {markers if markers is not None else 'read failed'}")
        ok = not missing and not renamed and not opt_diff and len(ind) <= MAX_INDIVIDUALS
        summary.append((env.slug, "OK" if ok else "CHECK", str(len(ind)), shared,
                        str(len(markers)) if markers is not None else "?"))

    print("\n=== summary ===")
    print(f"{'environment':<18} {'status':<26} {'individuals':>11}  {'keys shared w/ fse':>18}  {'CAST- markers':>13}")
    for row in summary:
        print(f"{row[0]:<18} {row[1]:<26} {row[2]:>11}  {row[3]:>18}  {row[4]:>13}")


if __name__ == "__main__":
    main()
