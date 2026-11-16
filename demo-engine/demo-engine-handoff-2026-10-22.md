# Maximizer Demo Engine — Handoff
Updated: 2026-10-22 · Session: Claude Code

Full session history (Jul 15 to Oct 21) is archived verbatim in
`docs/handoff-archive-2026-07-to-10.md`. Read it only when an item below
points there; this file and `CLAUDE.md` win where they disagree.

## Context
Internal tool that seeds, refreshes and cleans up demo stories in
Maximizer's demo tenants via the Octopus API, so demos and Demo Centre /
Storylane recordings have believable, current data. Owner: Lewis Dyson
(PMM); manager Meena confirmed the need (2026-07-07). Repo:
`~/Claude Code/demo-engine/` (git root is `~/Claude Code`, remote
`dysonmaximizer-sys/claude`). **Read `demo-engine/CLAUDE.md` first**: hard
rules, validated payload shapes, blocked operations, field IDs. The
claude.ai skill `maximizer-demo-engine` is sourced from
`skills/maximizer-demo-engine/SKILL.md` (claude.ai copy is v3, uploaded
2026-09-23). Tenants: **FSE** (`.env`, default), **Business+**
(`bizplus.env`, `docs/bizplus-tenant.md`), **Futureproof**
(`futureproof.env`, `docs/futureproof-tenant.md`), and new FSE-FR work in
progress (see Open items).

## Story inventory (FSE unless noted)
| Story | Manifest | State |
|---|---|---|
| walk-in-ready (Sokolov, KEPT, Lewis's) | walk-in-ready-manifest.json | Stale since mid-Aug; refresh before capture |
| busy-calendar | busy-calendar-manifest.json | Week of Jul 13; RESEED, never refresh (weekday drift) |
| sail-through-audits (Renaud, FA door) | sail-through-audits-manifest.json | Stale |
| sail-through-audits-insurance (Chen) | sail-through-audits-insurance-manifest.json | Stale; manual policy rows + docs |
| find-the-coverage-gaps (Tremblay) | find-the-coverage-gaps-manifest.json | Stale; manual policy rows |
| see-your-whole-book | see-your-whole-book-manifest.json | Five quiet households are the aha; never freshen them |
| webinar-mcgill-catch (Halloran) | webinar-mcgill-catch-manifest.json | Built for Oct 1 Continuum webinar; never refresh-story.py |
| Business+: monday-pipeline-review, sales-intelligence-history, after-the-yes | manifests/bizplus/ | See docs/bizplus-tenant.md |
| Futureproof: Cameron + book | manifests/futureproof/ | See docs/futureproof-tenant.md |

## Decisions
- **API-first, by key.** Rejected: CSV import wizard for opportunities,
  notes, activities (creates orphan Individuals, fails on re-import). CSV
  only for bulk cast refreshes matched on IDentification.
- **Interface = this repo + Claude Code / the claude.ai skill.** Rejected:
  terminal scripts as the UX (users are not developers).
- **Manifest per story**, gitignored; cleanup is exact, double-seeding
  blocked.
- **Phased rollout:** P1 Lewis only → P2 nightly refresh + library → P3
  enablement (Mark) → P4 sales self-serve → P5 recording-analysis loop.
  **2026-09-23: Lewis-only gate lifted** — teammates drive from their own
  clone and own PAT. Refresh stays ON DEMAND. Rejected for now: a
  scheduled book-wide roll (it would age stories whose staleness is the
  aha).
- **Rule 10, no real staff names in demo data** (2026-07-22, widened
  2026-09-23). Owner fields set explicitly to MASTER "Barb Smith" until
  Adam (wealth) / Ingrid (insurance) users exist.
- **Email history cannot be faked** — story beats use calls + notes, or
  real emails between demo mailboxes.
- **Never run refresh-story.py on webinar-mcgill-catch** (2026-09-28): the
  script quotes "March" and "June" literally. Bring it current by ADDING
  records.
- **Focal summary note deleted, not rebranded** (2026-09-28). Rejected: a
  Continuum-branded backup; add one only if a dry run shows the push
  failing.
- **Group-benefits company form left blank on households** (2026-09-28):
  households are Company-typed, filled answers look fake. Fix is an admin
  layout change.
- **IQ Boost is steered by enriching real records, never by instruction
  text in data** (anything on a record can appear on screen).

## Open items & blockers
- **FSE PAT expires ~2026-10-28** (renewed 2026-09-28). Lewis creates it
  in Maximizer user preferences as LDYSON; in the repo root:
  `read -s "PAT?Paste the token, then press Return: " && printf 'MAXIMIZER_PAT=%s\n' "$PAT" > .env && unset PAT`.
- **Oct 1 Continuum webinar outcome unknown** [verify]: did IQ Boost cite
  the Sep 28 RESP note; were the manual items done (page in Documents,
  dealer accounts, real email); was the TFSA task mapped to a female
  associate (Deb Jackson exists).
- **Halloran dates now past:** Next KYC 2026-10-15, Next Portfolio Review
  2026-10-22. Re-date deliberately if the story is reused.
- **"Advisor" label** on the Halloran household [verify]: Primary Advisor
  `$TYPEID(437)` = B. Smith is set; the other enum `$TYPEID(1178)` only
  offers Candace/John (adding options is admin-only).
- **Uncommitted FSE-FR work in the repo** (not from a logged session):
  modified `engine/tenant_guard.py`; new `engine/probe-fse-fr-tenant.py`,
  `seed-fse-fr-book.py`, `seed-fse-fr-iq-boost.py`; `manifests/fse-fr/`.
  Undocumented here and not in CLAUDE.md [verify owner and state].
- **Persona users Adam / Ingrid don't exist**; Creator and note stamps
  leak whoever's PAT ran. LDYSON First/Last still "Lewis Dyson" on FSE and
  Business+ (rename attempts incomplete as of 2026-07-23 [verify]).
- **Seeder owner retrofit outstanding:** walk-in-ready,
  sail-through-audits, see-your-whole-book, busy-calendar seeders still
  default owners (confirmed 2026-10-22). Fix before any re-seed.
- **GitHub sharing not done:** decide private repo + invites vs a
  separate demo-engine repo under a Maximizer org.
- **refresh-story.py Opportunity CloseDate write untested live**; first
  real refresh will show it (read-back flags failures).
- Older items still open (details in the archive):
  - Business+ Opportunity delete still Access Denied for the PAT.
  - "Client Onboarding" instances on the 6 Business+ cohort companies:
    started? [verify]
  - Céline (sail-through-audits) birthdate is ~40 days past 65 but a call
    says "ahead of turning 65". Fold the patch call into the seeder before
    re-seeding.
  - "Account up since April" (Walk In Ready step 4) is dealer-feed data;
    not fabricable.
  - Insurance tour "Catch the Next Renewal" needs a Workflow triggering on
    a POLICY date field in FSE: unproven.
  - See Your Whole Book script implies ~300 households; FSE book is ~82.
  - Carlos Quentin is not in the cast; Bill Roberts unconfirmed.
  - Bill Graham (FSE) is a broken record; wizard-test orphans may remain.
  - Futureproof: children for Peter and Mary Cameron unnamed;
    InteractionLog budget 72 of the connector's 100-row cap.
  - Stale spare `~/Desktop/walk-in-ready-manifest.json`; the real one is in
    `manifests/`. Delete the Desktop copy once Lewis agrees.
  - `demo-engine/Claude outputs/` is untracked (Futureproof scripts, spec,
    QA).

## Next steps (in order)
1. Ask Lewis how the Oct 1 webinar went and whether the Halloran story is
   retired or reused. Renew the PAT before ~Oct 28 if tenant work is
   coming.
2. Find out who owns the FSE-FR work; get it committed and documented
   (here + CLAUDE.md) before anyone else touches `tenant_guard.py`.
3. Retrofit owners in the four older seeders.
4. Decide the GitHub sharing route; then send teammates the link.
5. Before ANY FSE capture: refresh (refresh-story.py) or reseed the story;
   reseed busy-calendar.
6. Meena one-pager from `docs/` + validation results [verify still wanted].

## Tool knowledge & gotchas
- Everything API-level is in `CLAUDE.md`; don't re-test what it records.
- `engine/refresh-story.py --story <slug> [--dry-run] [--as-of DATE]`
  rolls InteractionLog/Note/Appointment/Task dates, Opportunity CloseDate,
  and Date Last Contacted + Next KYC Review; warns on calendar-year
  crossings. Not rolled: Last KYC (no validated tag), Opportunity
  StartDate, birthdates, Business+ manifests.
- **Expired PAT = HTTP 200 with `Code -2`** (ErrorCode -20003). Check
  `Code` on every response; refresh-story.py now exits on it.
- **IQ Boost has no API**; every test is manual in the UI and reads only
  the record you are on. Retrieval is vocabulary-sensitive: ask in the
  record's own words, for list- or date-shaped answers. Rejected phrasing:
  "agree/agreed", "commit", "what did we say about".
- Field facts from 2026-09-28 (in CLAUDE.md): currency UDFs take a NUMBER;
  Note `RichText` is what the UI renders (one `<div>` per line), `Text`
  can read flattened; Email write = nested `Email1` object; planning UDFs
  ($TYPEID 1014/1019/1020/1021/1032/1041/1120) are person-level only; some
  text UDFs cap at 29 chars and an over-length value fails the WHOLE
  Update.
- Future-dated notes store but HIDE on the timeline.
- claude.ai skill update: Customize > Skills > Add > Upload skill; same
  name offers "Upload and replace" (history kept). Zip the folder
  `skills/maximizer-demo-engine/`.
- Git: never `git add -A` from inside demo-engine (stages the parent
  repo). Scope adds to demo-engine paths.
- Lewis's Mac runs Python 3.9 (`Optional[str]`); the urllib3 LibreSSL
  warning is noise.
- Repo is `~/Claude Code/demo-engine`, NOT `~/Desktop/Claude Code`.
- OneDrive files are blocked to Bash by macOS; ask for a copy in
  Downloads.
- Cowork's sandbox cannot reach api.maximizer.com; engine runs happen on
  Lewis's Mac.
- **2026-11-16 (ai-early-access story):** PAT renewed. SEEDED section 3
  via `engine/seed-ai-early-access.py`: DuPont Household (Individual-typed)
  with Gail DuPont as its Contact (rebuilt the same day: the first version
  made Gail a bare Individual, which showed as a household), first-contact
  note (2024-11-12), appointment Thu 2026-11-19 09:30 PT "Meeting with Gail
  DuPont" (on LDYSON's calendar), RSP/TFSA balances on 11 cast households (Harris,
  Hartfield, Lewis, Roberts, Robertson, Rogers, 2x Smith Household, Thomas,
  Vincent, Margaret Tremblay). LDYSON First/Last renamed to Barb Smith by
  Lewis 2026-11-16. Deleted the four wizard-test orphans (Bill Graham, John
  Smith, Jameson Thomas, loose Lou Cameron Individual) plus their one
  opportunity and note each, on Lewis's instruction; backup in manifests/.
  Expected IQ Boost 2.0 list (computed from live data): DuPont Household,
  Jones, Myles, Poulin, Quentin. 18 Individual households in FSE now.
  Pair-completion pass (same day): every off-list household now holds BOTH an
  RRSP and a TFSA on the household (Roberts, both Smith Households, Smith
  Celine and Pete got the missing half). IQ Boost 2.0 confirmed the five
  in the UI. tenant_guard FSE marker moved from "Cameron" (deleted orphan)
  to "Cameron Family".
  Cameron baseline in manifests/ (unchanged after seed). Luke Tremblay
  (Margaret's household) may collide with the transcript's Luc Tremblay.
  Section 5 not started. Never refresh-story.py this story: dates are
  anchored to the transcript (M). The Maximizer MCP connector in Claude Code (id 9df022c7...)
  is NOT a demo tenant: DATABASE_VERTICAL = BASE, no wealth template, no
  Investments integration, thousands of real-looking business contacts.
  Read-only only; never seed through it.
- MCP: the per-tenant Maximizer servers disconnected 2026-10-21. Another
  Maximizer MCP server lists `document_create`, `household_read`,
  `timeline_read` — may unblock "page in Documents" if it targets FSE
  [verify tenant before any write]. Futureproof connector fails on
  filtered reads (see docs/futureproof-tenant.md).
- PAT lives in `.env` (gitignored); never in chat or commits.

## Session preferences
- Step-by-step, zero-knowledge instructions for anything in a terminal or
  the Maximizer UI; failures pasted back verbatim.
- Plain-language results; code invisible unless asked.
- Commit after tenant or engine changes; push only on the user's OK.
