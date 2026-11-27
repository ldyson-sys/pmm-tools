#!/usr/bin/env python3
"""Shared plumbing for the demo cast: cast-sync.py, reset-pool.py, export-pool-list.py.

Knowledge lives in CLAUDE.md and cast/fields.yaml; this file only applies it.
Python 3.9 compatible (CLAUDE.md rule 8).
"""

import calendar
import glob
import hashlib
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

try:
    import requests
    import yaml
except ImportError:
    sys.exit("pip3 install requests pyyaml")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPAT = {"AbEntryKey": "2.0"}
MASTER = "VXNlcglNQVNURVI="           # "Barb Smith" (CLAUDE.md rule 10)
MAX_INDIVIDUALS = 500
REGISTERED = ("rsp", "rsp_spousal", "tfsa")


# ------------------------------------------------------------------ loading

def load_yaml(*parts) -> dict:
    with open(os.path.join(ROOT, *parts)) as f:
        return yaml.safe_load(f)


def load_config() -> dict:
    return load_yaml("cast", "config.yaml")


def load_fields() -> Dict[str, dict]:
    raw = load_yaml("cast", "fields.yaml")
    out = {}
    for group in ("entry", "balances"):
        for name, spec in raw.get(group, {}).items():
            spec = dict(spec)
            spec["group"] = group
            out[name] = spec
    return out


def load_characters(only: Optional[List[str]] = None) -> List[dict]:
    chars = []
    for path in sorted(glob.glob(os.path.join(ROOT, "cast", "characters", "*.yaml"))):
        if os.path.basename(path).startswith("_"):
            continue
        with open(path) as f:
            c = yaml.safe_load(f)
        if only and c["slug"] not in only:
            continue
        chars.append(c)
    chars.sort(key=lambda c: c.get("order", 99))
    return chars


def load_environments(only: Optional[List[str]] = None) -> List[dict]:
    envs = []
    for path in sorted(glob.glob(os.path.join(ROOT, "environments", "*.yaml"))):
        if os.path.basename(path).startswith("_"):
            continue
        with open(path) as f:
            e = yaml.safe_load(f)
        if only:
            if e["slug"] in only:
                envs.append(e)
        elif e.get("enabled"):
            envs.append(e)
    return envs


# ------------------------------------------------------------------ dates

def pac_utc(day: str, hm: str) -> str:
    """Intended-Pacific wall time -> UTC string (CLAUDE.md rule 7b)."""
    from zoneinfo import ZoneInfo
    local = datetime.strptime(f"{day} {hm}", "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("America/Vancouver"))
    return local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S")


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def resolve_when(when: str, m_day: Optional[str], r_day: str) -> str:
    """'2024-11-12' | 'M' | 'M-21d' | 'M-4mo' | 'R' | 'R+14d' -> 'YYYY-MM-DD'."""
    when = str(when).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", when):
        return when
    mt = re.match(r"^([MR])(?:([+-])(\d+)(d|mo))?$", when)
    if not mt:
        raise ValueError(f"bad date '{when}'")
    anchor_s = m_day if mt.group(1) == "M" else r_day
    if not anchor_s:
        raise ValueError(f"'{when}' needs a meeting day (M) and the character has none")
    anchor = datetime.strptime(str(anchor_s), "%Y-%m-%d").date()
    if not mt.group(2):
        return anchor.isoformat()
    n = int(mt.group(3)) * (1 if mt.group(2) == "+" else -1)
    out = anchor + timedelta(days=n) if mt.group(4) == "d" else add_months(anchor, n)
    return out.isoformat()


def expand_timeline(c: dict, r_day: str) -> List[dict]:
    """Flatten series into one item per year; resolve every date."""
    out = []
    for t in c.get("timeline") or []:
        if t.get("series"):
            s = t["series"]
            first = datetime.strptime(resolve_when(s["first"], c.get("meeting_day"), r_day), "%Y-%m-%d").date()
            last = datetime.strptime(resolve_when(s["last"], c.get("meeting_day"), r_day), "%Y-%m-%d").date()
            d = first
            while d <= last:
                item = dict(t, id=f"{t['id']}-{d.year}", day=d.isoformat())
                item.pop("series", None)
                out.append(item)
                d = add_months(d, 12 * int(s.get("every_years", 1)))
        else:
            out.append(dict(t, day=resolve_when(t["when"], c.get("meeting_day"), r_day)))
    return out


# ------------------------------------------------------------------ API client

class Env:
    """One demo environment. Never prints or returns the PAT."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.slug = cfg["slug"]
        creds = {}
        path = os.path.join(ROOT, cfg["local_env_file"])
        if os.path.exists(path):
            for line in open(path):
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    creds[k.strip()] = v.strip().strip('"').strip("'")
        self._pat = creds.get("MAXIMIZER_PAT") or os.environ.get(cfg.get("pat_secret_name", "-"))
        self.base = (creds.get("MAXIMIZER_BASE_URL") or cfg["api_base_url"]).rstrip("/")
        self.calls = 0

    @property
    def has_pat(self) -> bool:
        return bool(self._pat)

    def call(self, endpoint: str, payload: dict) -> dict:
        for _ in range(6):
            time.sleep(0.4)
            self.calls += 1
            r = requests.post(f"{self.base}/{endpoint}", json=payload, timeout=60,
                              headers={"Authorization": f"Bearer {self._pat}", "Content-Type": "application/json"})
            if r.status_code == 429:
                time.sleep(float(r.headers.get("Retry-After", "5") or 5))
                continue
            if r.status_code != 200:
                return {"Code": -999, "Msg": f"HTTP {r.status_code}"}
            data = r.json()
            if data.get("Code") == -2:
                raise PatError(f"{self.slug}: token rejected (expired or revoked)")
            return data
        raise RuntimeError(f"{self.slug}: rate-limited six times on {endpoint}")

    # reads
    def entries(self, query: dict, fields: List[str], limit: int = 2000) -> List[dict]:
        scope = {"Key": 1}
        for f in fields:
            scope[f] = 1
        res = self.call("Read", {"AbEntry": {"Scope": {"Fields": scope}, "Criteria": {"SearchQuery": query},
                                             "Options": {"Limit": limit}}, "Compatibility": COMPAT})
        if res.get("Code", 0) != 0:
            raise ApiError(f"{self.slug}: AbEntry read failed: {res.get('Code')} {str(res.get('Msg'))[:200]}")
        return res.get("AbEntry", {}).get("Data", []) or []

    def addresses(self, parent: str) -> List[dict]:
        res = self.call("Read", {"Address": {"Scope": {"Fields": {"Key": 1, "AddressLine1": 1, "City": 1,
                                                                  "StateProvince": 1, "Country": 1, "ZipCode": 1,
                                                                  "Default": 1}},
                                             "Criteria": {"SearchQuery": {"ParentKey": {"$EQ": parent}}}}})
        return res.get("Address", {}).get("Data", []) or []

    def notes(self, parent: str) -> List[dict]:
        res = self.call("Read", {"Note": {"Scope": {"Fields": {"Key": 1, "Text": 1, "DateTime": 1}},
                                          "Criteria": {"SearchQuery": {"ParentKey": {"$EQ": parent}}}}})
        return res.get("Note", {}).get("Data", []) or []

    def linked(self, kind: str, abentry: str, label_field: str) -> List[dict]:
        res = self.call("Read", {kind: {"Scope": {"Fields": {"Key": 1, label_field: 1}},
                                        "Criteria": {"SearchQuery": {"AbEntryKey": {"$EQ": abentry}}}},
                                 "Compatibility": COMPAT})
        return res.get(kind, {}).get("Data", []) or []

    def interaction_type(self, contains: str) -> Optional[str]:
        res = self.call("Read", {"InteractionLog": {"FieldOptions": {"Type": [{"Key": 1, "DisplayValue": 1}]}},
                                 "Compatibility": {"SchemaObject": "1.0"}})
        for o in res.get("InteractionLog", {}).get("FieldOptions", {}).get("Type", []) or []:
            if contains.lower() in str(o.get("DisplayValue", "")).lower():
                return str(o.get("Key"))
        return None

    # writes
    def create(self, kind: str, data: dict) -> Tuple[Optional[str], dict]:
        payload = {kind: {"Data": dict({"Key": None}, **data)}}
        if kind != "Note":
            payload["Compatibility"] = COMPAT
        res = self.call("Create", payload)
        return res.get(kind, {}).get("Data", {}).get("Key") if res.get("Code", 0) == 0 else None, res

    def update(self, data: dict) -> dict:
        return self.call("Update", {"AbEntry": {"Data": data}, "Compatibility": COMPAT})

    def delete(self, kind: str, key: str) -> dict:
        payload = {kind: {"Data": {"Key": key}}}
        if kind not in ("Note", "Address"):
            payload["Compatibility"] = COMPAT
        return self.call("Delete", payload)


class PatError(Exception):
    pass


class ApiError(Exception):
    pass


# ------------------------------------------------------------------ values

def flat(v):
    if isinstance(v, list):
        return v[0] if v else None
    if isinstance(v, dict) and "Address" in v:
        return v["Address"]
    if isinstance(v, dict) and "Number" in v:
        return v["Number"]
    return v


def same(a, b) -> bool:
    a, b = flat(a), flat(b)
    if a in (None, "", 0, "0") and b in (None, "", 0, "0"):
        return True
    if a is None or b is None:
        return False
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        pass
    sa, sb = str(a).strip(), str(b).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", sa) and re.match(r"^\d{4}-\d{2}-\d{2}", sb):
        return sa[:10] == sb[:10]
    return sa.lower() == sb.lower()


def encode(name: str, value, fields: Dict[str, dict]):
    """Logical value -> what the API takes for that field."""
    spec = fields[name]
    if value is None:
        return None
    if "options" in spec:
        if value is True:
            value = "yes"
        if value is False:
            value = "no"
        key = str(value).lower()
        opts = {str(k).lower().replace("true", "yes").replace("false", "no"): v for k, v in spec["options"].items()}
        spec = dict(spec, options=opts)
        if key not in spec["options"]:
            raise ValueError(f"{name}: '{value}' is not an option ({', '.join(spec['options'])})")
        return str(spec["options"][key])
    if spec["group"] == "balances":
        return float(value)
    return str(value).strip()


def pick_amount(key: str, lo: int, hi: int, salt: str) -> int:
    """Deterministic invented amount from a record key: same everywhere, stable across runs."""
    h = int(hashlib.sha256(f"{salt}:{key}".encode()).hexdigest(), 16)
    return lo + (h % ((hi - lo) // 1000 + 1)) * 1000


def client_mailbox(c: dict, cfg: dict) -> Optional[str]:
    """Pool client's shared mailbox address, built from config. None while the domain is pending."""
    dom = cfg.get("client_email_domain")
    if c.get("role") != "pool" or not dom or dom == "PENDING_IT":
        return None
    lk = c.get("locked") or {}
    first = lk.get("preferred_name") or lk["first_name"]
    local = cfg.get("client_mailbox_pattern", "{first}.{last}").format(
        First=first, Last=lk["last_name"], first=first.lower(), last=lk["last_name"].lower())
    return f"{local}@{dom}"


def key_id(key: str) -> str:
    """Record keys are base64 'Type\tid\tn'. Appointment AbEntries use the AbEntry
    form of a Contact/Individual key, so compare on 'id\tn' only."""
    import base64
    try:
        parts = base64.b64decode(key).decode("utf-8", "replace").split("\t")
        return "\t".join(parts[1:]) if len(parts) > 1 else key
    except Exception:
        return key


def children(env: "Env", key: str) -> Dict[str, List[str]]:
    """Everything hanging off one entry that the API can see (appointments excluded)."""
    return {
        "Note": [n["Key"] for n in env.notes(key)],
        "Task": [x["Key"] for x in env.linked("Task", key, "Activity")],
        "InteractionLog": [x["Key"] for x in env.linked("InteractionLog", key, "Subject")],
        "Opportunity": [x["Key"] for x in env.linked("Opportunity", key, "Objective")],
        "Address": [a["Key"] for a in env.addresses(key)],
    }


def appointments_for(env: "Env", entry_keys: List[str], days_back: int = 120, days_ahead: int = 240) -> List[dict]:
    """Appointments in a window whose attendees include any of entry_keys.
    Validated 2026-11-26: a StartDate range read works and returns AbEntries;
    reading by attendee does not. Which users' calendars it covers is unverified."""
    start = (date.today() - timedelta(days=days_back)).isoformat() + "T00:00:00"
    end = (date.today() + timedelta(days=days_ahead)).isoformat() + "T00:00:00"
    res = env.call("Read", {"Appointment": {"Scope": {"Fields": {"Key": 1, "Subject": 1, "StartDate": 1, "AbEntries": 1}},
                                            "Criteria": {"SearchQuery": {"$AND": [{"StartDate": {"$GE": start}},
                                                                                  {"StartDate": {"$LE": end}}]}}},
                            "Compatibility": COMPAT})
    if res.get("Code", 0) != 0:
        raise ApiError(f"{env.slug}: appointment window read failed {res.get('Code')}")
    want = {key_id(k) for k in entry_keys}
    return [a for a in res.get("Appointment", {}).get("Data", []) or []
            if any(key_id(x) in want for x in a.get("AbEntries") or [])]


# ------------------------------------------------------------------ manifest

def manifest_path(slug: str) -> str:
    return os.path.join(ROOT, "manifests", slug, "cast.json")


def load_manifest(slug: str) -> Optional[dict]:
    p = manifest_path(slug)
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


def save_manifest(slug: str, m: dict) -> None:
    p = manifest_path(slug)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    m["updated"] = datetime.now().isoformat(timespec="seconds")
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(m, f, indent=2)
    os.replace(tmp, p)


# ------------------------------------------------------------------ IQ Boost 2.0 list check

def iq_list(env: Env, cfg: dict, manifest: Optional[dict]) -> dict:
    """Compute who IQ Boost 2.0 would list, from live data, under both readings.

    Rules (CLAUDE.md 2026-11-16): Individual-typed households only; RSP, RSP
    Spousal and TFSA on the household AND its contacts.
    """
    f_rsp, f_sp, f_tfsa = "Udf/$TYPEID(33)", "Udf/$TYPEID(436)", "Udf/$TYPEID(36)"
    key_field = cfg["cast_key_field"]
    fields = ["Type", "FirstName", "LastName", "ParentKey", "Email", f_rsp, f_sp, f_tfsa, key_field]
    hh = env.entries({"Type": {"$EQ": "Individual"}}, fields)
    kids = env.entries({"Type": {"$EQ": "Contact"}}, fields)
    by_parent: Dict[str, List[dict]] = {}
    for k in kids:
        by_parent.setdefault(k.get("ParentKey"), []).append(k)

    def has(x, f):
        v = flat(x.get(f))
        try:
            return v not in (None, "") and float(v) != 0
        except (TypeError, ValueError):
            return bool(v)

    def label(h: dict) -> str:
        ck = flat(h.get(key_field)) or ""
        name = " ".join(str(x) for x in (h.get("FirstName"), h.get("LastName")) if x).strip()
        return f"{name} [{ck}]" if ck else name

    neither, either, no_email = [], [], []
    for h in hh:
        group = [h] + by_parent.get(h["Key"], [])
        r = any(has(x, f_rsp) or has(x, f_sp) for x in group)
        t = any(has(x, f_tfsa) for x in group)
        if not r and not t:
            neither.append(h)
            if not any(flat(x.get("Email")) for x in group):
                no_email.append(h)      # only the real list needs emails (brief section 6)
        if not (r and t):
            either.append(h)

    expected_keys = {f"CAST-hh-{s.split('-')[-1]}" for s in cfg["iq_boost_list"]["expected"]}
    got_keys = {flat(h.get(key_field)) for h in neither}
    return {
        "neither": [label(h) for h in neither],
        "either_extra": [label(h) for h in either if h not in neither],
        "no_email": [label(h) for h in no_email],
        "expected_keys": sorted(expected_keys),
        "missing_expected": sorted(expected_keys - got_keys),
        "unexpected": [label(h) for h in neither if flat(h.get(key_field)) not in expected_keys],
        "margaret_listed": any("Margaret" in str(h.get("FirstName")) and "Chung" in str(h.get("LastName"))
                               for h in either),
    }
