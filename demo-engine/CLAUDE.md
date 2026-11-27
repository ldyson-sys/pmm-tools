# Maximizer Demo Engine

This folder generates and maintains demo data for Maximizer's demo tenant via
the Octopus API. The user is typically a PMM or seller, not a developer:
explain in plain language, report results, don't make them read code. The
engine is Lewis Dyson's; teammates run it from their own clone with their
own PAT.

## Hard rules

1. **Demo tenant only.** If anything suggests production (real customer
   names, unexpected volumes), STOP and say so.
2. **API-first.** All creation/updates via Octopus API by key. Never use the
   CSV import wizard for opportunities, notes, activities, or interactions —
   validated July 2026: the wizard creates orphan Individual records and
   fails on re-import. CSV import is acceptable only for bulk refreshes of
   the persistent cast, match-on-IDentification.
3. **Manifest discipline.** Every created key goes in `manifests/`. Never
   seed a story whose manifest exists. Cleanup deletes in reverse order.
4. **Never invent keys or IDentification values.**
5. **Sweep audit notes.** Maximizer auto-logs field changes as notes stamped
   "now". After update runs, delete the audit notes the run generated
   (search Notes by creator + time window) or the tenant fills with
   same-day "changed from X to Y" entries.
6. **Fictional data only.** @mail.test / @demo.test emails, 555 phones,
   Canadian realism (two-letter provinces, A1A 1A1 postal codes, milestone
   ages 65/71/18).
7. **Dates are relative, never hardcoded.** Stories are seeded the morning
   of a recording and must be true that day.
7b. **Times are Pacific, converted to UTC before sending.** The API stores
   naive datetimes as UTC and the tenant displays Pacific; unconverted
   times show hours early (validated 2026-07-15: a 10:00 call displayed as
   3am). Always convert via zoneinfo America/Vancouver -> UTC (see `d()`
   in the seeder) — never hardcode an offset: B.C. adopted PERMANENT
   daylight time in 2026 (UTC-7 year-round from Nov 1, 2026; no more
   fall-back), and zoneinfo already knows this.
   WATCH ITEM (first week of Nov 2026): if Maximizer's tenant timezone
   follows US Pacific (which still falls back), all displayed times will
   drift 1h early after Nov 1. Check one appointment time in the UI then.
8. **Python 3.9 compatible** (Lewis's Mac runs 3.9, so scripts must too):
   `Optional[str]`, never `str | None`.
9. No absolutist claims in value props: no every, all, never, zero. Claims must be plausible to a skeptical buyer. Punchy school.
10. **No real staff names in demo data** (rule added on Lewis's
   feedback, 2026-07-22). The same leak applies to any teammate's PAT
   user; the LDYSON case below is the one validated. Owner-type fields left to default fall back to
   the PAT user LDYSON, whose First/Last name is Lewis Dyson — and some
   surfaces render First+Last, not the display name. So every seeder
   sets these EXPLICITLY on create: Opportunity `Leader`, Task
   `AssignedTo`, InteractionLog `User`. Correct owner = the persona of
   the door: **Adam the Advisor** (wealth/FA stories) or **Ingrid the
   Insurance Advisor** (insurance stories) — per the Notion persona
   pages (Personas and ICPs). Until Adam/Ingrid user accounts exist in
   the tenant, use **MASTER** (`VXNlcglNQVNURVI=`, displays "Barb
   Smith"). Note creators and record Creator stamps cannot be reassigned
   — mitigate via the LDYSON account rename (Lewis's call) and audit
   sweeps. Appointments stay owned by whichever login records the demo
   (they must appear on that calendar).

## Auth & environments

TWO demo tenants, one env file each at the REPO ROOT (both gitignored,
both hold MAXIMIZER_PAT + optional MAXIMIZER_BASE_URL). Never ask the user
to paste a token into chat; never commit one.

- **FSE tenant** (default): `.env` — `set -a; source .env; set +a`.
  Everything under "Validated tenant knowledge" below is THIS tenant.
- **Business+ tenant**: `bizplus.env` — `set -a; source bizplus.env;
  set +a`. Its knowledge lives in `docs/bizplus-tenant.md`, NOT here —
  do not assume any FSE field ID, pick-list value, user, or module
  exists there. First contact is always the read-only probe
  (`engine/probe-bizplus-tenant.py`).

Cross-tenant safety: record keys are tenant-specific. Business+ work
uses `manifests/bizplus/` and `stories/bizplus/`; never point an FSE
seeder, refresher, or cleanup at the Business+ env (or vice versa) —
whichever env file was sourced last decides where writes land, so
source the right one in the SAME command as the run.

## Layout

- `engine/` — seeders and validation scripts
- `stories/` — one spec per story slot (aha moments, not screen detail)
- `manifests/` — created-record keys per seeded story (gitignored)
- `cast/` — persistent cast registry: `cast.json`, 77 records with real
  Maximizer IDs and date RULES (canonical since 2026-07; the
  maximizer-demo-data-generator skill bundles a fallback copy — when the
  cast changes, update BOTH and re-upload the skill). Its meta lists
  engine_protected_records the CSV refresh must never touch.
- `docs/` — validation findings and API notes
- `skills/` — source of truth for the two claude.ai skills:
  `maximizer-demo-engine` (stories, API seeding — this repo's front end)
  and `maximizer-demo-data-generator` (bulk cast-refresh CSV only).
  Edit here, commit, then re-upload to claude.ai so they stay in lockstep.

## Validated tenant knowledge (tested July 2026)

Works:
- Opportunity CRUD by key. Tenant-mandatory: AbEntryKey, Leader, SalesTeam
  (Leader/SalesTeam default to PAT user). Sales processes: "Default
  Accounts Process", "Group Benefits", "Individual Insurance".
- Note create with back-dated DateTime (stored AND displayed).
- Appointment create with back-dated StartDate (verified on calendar).
- InteractionLog create for PHONE CALLS (type 60001), back-dated, with
  Direction and Duration.
- Household create: `{"Type": "Household", "CompanyName": "<name>"}`.
- Contact create with ParentKey linking to household.
- Opportunity on a Contact: household in AbEntryKey, contact in ContactKey —
  search both when counting.

- **Birthdate** = UDF `Udf/$TYPEID(124)` ("WM_KYC etc.\Personal\Birthdate"),
  validated on update. $NAME notation requires the FULL folder path
  (`Udf/$NAME(WM_KYC etc.\Personal\Birthdate)`), not the bare field name.
  DOB Month / 65th / 71st Birthday Date are formula UDFs (Assignable=False)
  — never write them. Discover any UDF via Schema read: $TREE /AbEntry.
- **Addresses (validated 2026-07-16):** AbEntry address fields are a
  sub-object. READS of `Address/City` etc. through AbEntry Scope are
  UNRELIABLE (return null even when set) — the only trustworthy read is
  the Address object itself: Read `{"Address": {..., "Criteria":
  {"SearchQuery": {"ParentKey": {"$EQ": <abentry key>}}}}}`. Entries can
  hold several address variants (Description "*Main Address" Default=true
  plus household copies); the UI shows the default. WRITES work via
  AbEntry Update with nested `"Address": {"Key": <address key>, ...fields}`
  (Code 0 means stored even though an immediate AbEntry-scope read may
  show null — verify via the Address-object read).
- **Segmentation** = enum UDF `Udf/$TAG(WME_CLIENTINFO_SEGMENTATION)`,
  values 1=A Client, 2=B, 3=C, 4=D, 5=Gold. Write the key as a plain
  string ("2"); reads return a list (["2"]).
- **Next KYC Review** = date UDF `Udf/$TAG(WME_CLIENTINFO_REV_NEXTKYC)`,
  accepts "YYYY-MM-DD". refresh-story.py rolls it (and Opportunity
  CloseDate) wherever set. No Last KYC Review UDF tag is validated yet, so
  it does not roll.
- **Record Type** = enum UDF `Udf/$NAME(WM_Client Info\Record Type -
  Mandatory)`: 1=Client, 2=Prospect, 3=Referral Source, 4=Other
  Professional, 7=Corporate, 8=Leads (validated 2026-08-14; stores on
  households AND contacts). Distinct from "Client Type" (entity-form
  enum in the same folder).
- **Type queries:** searching Type=Household returns ALL entries (the
  tenant's ~82 dedupe to Individual/Contact/Company); households are
  Company-typed internally (Sokolov Family). Count by deduped keys, never
  by summing type queries.
- **Insurance/coverage surface on AbEntry (validated 2026-07-22):**
  **Life Insurance** = enum `Udf/$NAME(WM_Client Info\Additional
  Info\Life Insurance)` (2=Yes, 1=No). **RESP balance** = currency
  `Udf/$NAME(WM_KYC etc.\Balance Sheet\Liquid\RESP)` Write a NUMBER (91400); a string is
  rejected with Code -1024 (validated 2026-09-28). **Named
  beneficiary for life policies** = enum (Estate Planning folder, 2=Yes).
  **Evaluate/initiate insurance plan** = enum 1-5 (Financial Planning
  objectives). There is NO critical-illness or disability UDF — a CI/DI
  "gap" is shown by absence plus recorded history (notes). Policy rows
  (amounts, terms, conversion windows) remain the API-invisible Accounts
  module: manual UI entry only.
- **Person-level vs household UDFs:** Next/Last Insurance Needs Review
  ($TYPEID(550)/$TYPEID(842)) write Code 0 on a household but store
  NOTHING; they only persist on Individuals/Contacts (validated
  2026-07-22). Segmentation, RESP balance, Date Last Contacted DO store
  on households. Also person-level only (validated 2026-09-28): Next
  Portfolio Review $TYPEID(1120), Financial Objectives 1-5 enums
  ($TYPEID(1014)/(1019)/(1020)/(1021)), and the financial-planning
  questions ($TYPEID(1032), (1041)). Balance-sheet currency UDFs, Client
  Since, Referred by, Wills, Life Insurance, Family and Relatives,
  Recreation DO store on households. Some short text UDFs cap at 29
  characters ("Referred by" $TYPEID(113), "Last Education Institute"
  $TYPEID(142)); an over-length value fails the WHOLE Update. When a household UDF write matters, always read back.
- **Household create requires `CompanyName`** — `LastName` shapes fail
  with "mandatory field" (ErrorCode -10010); the CLAUDE.md shape is the
  only validated one.
- **Rate limit:** the API returns 429 on fast loops. Pace bulk runs at
  ~0.35s per call and honor Retry-After (see call() in
  seed-busy-calendar.py). Budget ~1 min per 100 calls.
- **Partial reads lie.** Address/City, Address/Default, and other
  sub-object fields can return null/false on one read and the real value
  on the next depending on the Scope requested. NEVER conclude data is
  missing from a single AbEntry-scope read; confirm via the sub-object
  read (Address by ParentKey) before writing "fixes".
- **Task create shape:** `Activity` + `DateTime` + `AbEntryKey`.
  Subject, DueDate, and Description are NOT Task properties.
  Other assignable Task fields: AssignedTo, Priority, Completed, Alarm.
  Full validated payload (this is the single source of truth — do not
  re-specify it elsewhere):
  `{"Task": {"Data": {"Key": null, "Activity": "<text>", "DateTime":
  "<ISO datetime>", "AbEntryKey": "<key>"}}, "Compatibility":
  {"AbEntryKey": "2.0"}}` posted to /Create.

- **IQ Boost 2.0 book questions (validated 2026-11-16, ai-early-access):**
  "Which clients do not have an RRSP or a TFSA" is answered from the
  balance-sheet UDFs RSP `$TYPEID(33)`, RSP Spousal `$TYPEID(436)` and TFSA
  `$TYPEID(36)` on the household AND its linked contacts. It scans
  **Individual-typed entries only**: Company-typed households (everything
  made with the `{"Type":"Household"}` shape: Sokolov, Halloran, Renaud,
  Chen, Tremblay Family...) are invisible to it. It ignores Record Type
  (prospects are listed). To put a household on such a list, create it as an
  Individual-typed HOUSEHOLD (`{"Type":"Individual", "LastName":"<X>
  Household"}`) and put the person under it as a Contact (`Type: Contact`,
  `ParentKey`), as the cast does (validated on FSE 2026-11-16, DuPont
  Household). Do NOT create the person as a bare Individual with
  First/Last name: the UI shows them as a household, not a contact (Lewis,
  2026-11-16). On a Contact, `CompanyName` is the parent's name; put the
  employer in `Udf/$TYPEID(121)` ("Employer"). To keep a household off the
  list, give it BOTH an RRSP and a TFSA on the HOUSEHOLD record, or make it
  Company-typed. The same question was read as "missing both" on one run
  and "missing either" on the next, and one run ignored a member-level RSP
  (2026-11-16). Full household-level pairs make every reading agree. The answer carries an on-screen caveat that it shows
  missing records, not confirmed absence (DataHub Investments not installed).
- **Appointment read by attendee** (`AbEntries` in SearchQuery) returns an
  error; find appointments by Key from the manifest.
- **Demo cast fields (validated 2026-11-25, FSE, write + read-back via
  engine/cast-sync.py):** the full map is `cast/fields.yaml`. Newly proven:
  Client Status `$TYPEID(653)` (2=Active, 4=Deceased), Marital Status
  `$TYPEID(128)`, Language `$TYPEID(650)` (2=English), Source `$TYPEID(742)`,
  Referred By `$TYPEID(225)`, Spouse's Full Name `$TYPEID(222)`, Names of
  Children `$TYPEID(549)`, Corporation Name `$TYPEID(820)`, Category (base
  enum, 11=Partner), Mail ID `$TYPEID(922)` (holds the CAST- key), Box
  `$TYPEID(923)` (holds the CAST-ENV- marker), and balances RIF `(34)`, Non
  registered `(432)`, Savings `(32)`, Pension `(1024)`. Pick-list options are
  read with `{"AbEntry": {"FieldOptions": {"<field>": [{"Key":1,"DisplayValue":1}]}}}`;
  the Schema read returns `Items: null`. "Identification" in the Address Book
  is the record Key, not a writable field. Date Last Contacted `$TYPEID(60059)`
  is absent from the `$TREE /AbEntry` listing though writes work.
  UDF/balance updates do not log audit notes; task and opportunity creates do.
- **AE demo environments (2026-11-25):** MaximizerFSEVH/DH/SE/LM and
  IQBoost2Demo share the API host and FSE's field IDs, but are an OLDER FSE
  copy (69 Individuals, identical keys across all five). The FSE/Futureproof
  name fingerprints do not match them; cast-sync uses the CAST-ENV- marker
  instead. See `environments/` and `cast/config.yaml`.
- **Outlook loop, what an approval writes (live test, Lou, FSE, 2026-11-26):**
  the approved new cell goes to **Phone2**, not Phone1; the approved address
  overwrites the contact's existing default address in place, and household
  members' addresses follow it (they are linked); scenario 2 creates an
  Appointment (found by StartDate window, not by attendee). The filled RRSP
  form wrote no RSP balance. `engine/reset-pool.py` restores Phone1/address,
  clears Phone2-4 and Email2-3, and deletes non-manifest children.
  ACCEPTANCE PASSED 2026-11-26: after reset-pool.py --apply, re-sending
  scenario 1 produced a new proposed change. Timings not yet recorded.
- **Appointment window read works** (2026-11-26): `{"$AND": [{"StartDate":
  {"$GE": ...}}, {"StartDate": {"$LE": ...}}]}` returns `AbEntries` as
  AbEntry-form keys; compare on the decoded id part (`cast_lib.key_id`).

Blocked:
- **Emails cannot be fabricated.** InteractionLog rejects types 60002
  (email), 60003 (appointment), 60004 (task) on create/update. Email
  history only enters via real Outlook capture. Design stories around
  calls + notes, or send real emails between demo mailboxes.
- **Document create: shape unknown (probed 2026-07-17).** DocumentObject
  rejects properties `AbEntryKey`, `DocData` (ErrorCode -1023,
  "doesn't support property"); `ParentKey`+`DocData` also rejected.
  Three shapes tried in seed-sail-through-audits.py's probe_documents().
  Next step if documents become story-critical: Schema read $TREE
  /Document to discover assignable properties before trying again.
  Until then, story trails carry "documents" via notes.

- **FA Intelligence renewal tiles (probed 2026-07-21):** NO Account /
  Policy / Holding / Asset / Investment / InsurancePolicy /
  FinancialAccount schema roots exist — the "Accounts - Upcoming
  Renewals" tiles read AbEntry UDFs where they read anything writable.
  Writable: **GIC Expiry Date** = `Udf/$TYPEID(575)` ("WM_Client
  Info\GIC Expiry Date", date). **Group Benefits renewal** =
  `Udf/$TYPEID(1082)` ("WME_Group Benefits - Companies\If yes, when is
  their renewal date?", date, lives on Company entries). **Next / Last
  Insurance Needs Review** = `Udf/$TYPEID(550)` / `Udf/$TYPEID(842)`
  (dates, assignable). Formula, never write: Insurance Age $TYPEID(837),
  Days Since Last Insurance Review $TYPEID(1003). Managed Segregated
  Funds / Managed Mortgages / Annuities: no matching AbEntry UDFs —
  likely the FSE Accounts module with no exposed API surface. CLOSED
  2026-07-21: full schema enumeration (84 roots) has no Accounts-style
  object, and /Custom, /CustomChild, /UdoDefinition are empty shells
  (0 rows). The Accounts module is API-invisible, period. Feeding the
  renewal tiles = manual UI entry only (see
  docs/fa-intelligence-manual-accounts.md). Do not probe this again.
  The report's "This Fiscal Year" filter: fiscal year = CALENDAR year
  (inferred 2026-07-21 from KYC chart bucketing ending in December).
  Keep seeded renewal/review dates inside the current calendar year or
  the tiles drop them.
- **Bill Graham: DELETED 2026-11-16** with John Smith, Jameson Thomas and
  the loose Lou Cameron Individual (wizard-test orphans; backup in
  manifests/leftover-records-backup-2026-11-16.json). History below.
- **Bill Graham was a broken record (2026-07-21):** AbEntry Update on him
  returns Code 0 but UDF values read back null (confirmed twice, two
  runs). He was already a suspected May-2026 wizard-test orphan (see
  handoff). Never target him for stories or report seeding; candidate
  for deletion after Lewis verifies nothing real hangs off him.
- **Date Last Contacted** = assignable UDF `Udf/$TYPEID(60059)` — set it
  directly with a date string ("2026-06-10"). It does NOT populate from
  back-dated interactions (validated 2026-07-15: Marina's stayed blank
  despite her June call), but same-day actions CAN auto-set it (the
  household picked up the seed date, likely from appointment/task
  creation). The refresh script rolls it wherever set. "Days Since Last
  Contacted" ($TYPEID(838)) is a formula off it — never write.
- **Email write (validated 2026-09-28):** AbEntry Update with nested
  `"Email1": {"Address": "<x>", "Default": true, "Description": "Home"}`
  stores and becomes the default (`Email/Address` reads it back).
- **Advisor pick-lists:** Primary Advisor `Udf/$TYPEID(437)` = 1 Steven,
  2 Rikki, 3 B. Smith, 4 S Wilson; a second "Advisor" enum
  `Udf/$TYPEID(1178)` = 1 Candace, 2 John. Adding options is admin-only.
- **Note RichText (validated 2026-09-28):** Note has TWO text fields,
  `Text` (plain) and `RichText` (HTML, one `<div>` per line; this is what
  the UI renders). After a UI edit, `Text` reads back flattened to one
  line even though `RichText` keeps the breaks, so check line breaks via
  `RichText`, not `Text`. To control formatting, write `RichText` as
  `<div>line</div>\r\n<div>line</div>`.
- **Note queries:** link field is `ParentKey` (NOT AbEntryKey); Note has no
  CreationDate property and DateTime rejects $GT — read all notes for the
  parent and filter client-side.
- **Audit notes observed** (auto-logged on the parent entry, stamped now):
  "Hotlist Task Created/Modified: ...", "Opportunity created for: ...".
  Sweep these after every seed/update run (rule 5).
- **PAT user is LDYSON: DisplayName "Barb Smith", but FirstName/LastName
  are Lewis Dyson** — which is why his real name leaks on surfaces that
  render First+Last (validated 2026-07-22, user-list read). Tenant users
  (enabled): MASTER "Barb Smith" (the clean demo identity), DDENNIS
  "David Dennis", DJACKSON "Deb Jackson", JYIM "David Carter", plus
  service accounts. NO Adam or Ingrid users yet (see rule 10). User list
  read: `{"User": {..., "Criteria": {"SearchQuery": {"LastName":
  {"$LIKE": "%"}}}}}` — Key $NE null and Disabled filters are rejected.

## Workflow for "set up story X"

1. Read the story spec in `stories/` (or write one from the user's tour script).
2. Check no manifest exists for it.
3. Run/adapt the seeder; report in plain language.
4. Tell the user exactly what to eyeball in the Maximizer UI before recording.
5. After recording: offer cleanup, or note permanent additions in `cast/`.
