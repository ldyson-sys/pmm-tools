# Story spec: AI Early Access demo (Outline B)

Updated: 2026-11-16 (v2, all four households) · Owner: Lewis · For: the maximizer-demo-engine skill
Save as `stories/ai-early-access.md` in the demo-engine repo.

## How to use this file

Open a session where the demo-engine repo is available, attach this file, and say:

> Use the maximizer-demo-engine skill. Read `demo-engine/CLAUDE.md` first. Then seed the story in the attached spec. Start with section 3 (the DuPont household) and stop for me to test it. Seed section 5 (the three alternate households) only after I confirm. Show me the plan, and the list IQ Boost 2.0 should return, before you write anything to the tenant.

Everything below describes what must be true in the data. Field IDs, payload shapes and record types come from `CLAUDE.md`, not from this file.

Sources: the four advisor transcripts (`rrsp_application_form_dupont_gail_v2.vtt`, `rrsp_withdraw_form_weeks_martin.vtt`, `canada_life_claimants_statement_chung_rennie.vtt`, `bmo_personal_account_transfer_anderson_bill.vtt`), the demo script (Outline B and the full script), and `AI Features.md`. Anything not in those sources is marked **[inferred]** or **[not in sources]**. Do not fill a gap with an invented value without asking Lewis.

---

## 1. What the story has to prove

The demo follows one client through three screens.

1. **IQ Boost 2.0.** The advisor asks: "Which of my clients do not have an RRSP or a TFSA yet?" Gail DuPont is on a short list.
2. **Meetings module.** The advisor uploads the transcript of his meeting with Gail. The AI proposes updates to her out-of-date file, tasks, a follow-up email and a filled RRSP application.
3. **Actions screen.** The application and the proposed updates wait for approval.

The aha moments depend on the data:

- Gail's file is visibly out of date before the meeting (Atlanta address, old phone, old email, old title).
- Gail holds no registered accounts, so she appears on the list.
- The list is short enough to read on screen.
- After the transcript is processed, the proposed updates match the transcript exactly.

## 2. Rules for this story

1. **Seed the "before" state only.** Never seed anything Gail says for the first time in the meeting. If the Calgary address is already on her record, the Meetings module has nothing to propose and the demo has no payoff.
2. **No government ID numbers.** The transcript deliberately never states her social insurance number. Do not create one.
3. **Check before creating.** A Gail DuPont at Mountain View Sports, Atlanta, exists in older Maximizer sample data. If she is already in the tenant, bring that record to the before state in section 3. Do not create a second Gail.
4. **Manifest everything**, as usual, under the story name `ai-early-access`.
5. **Build a reset, not only a cleanup.** Each demo run approves field updates and creates tasks, a meeting and a form. The story needs a reset that returns the household to the before state so the demo can run again. See section 7.
6. **Dates anchor to the meeting day (M), not to today.** The transcript has fixed dates in the dialogue. In v2 the meeting is Thursday, November 19, 2026. Seed history relative to M. A refresh that rolls dates forward is not enough on its own: the transcript file has to be re-dated to match, which is a manual edit outside the engine. Tell Lewis whenever M and the transcript disagree.
7. **Leave the transcripts alone.** Lewis uploads them by hand in the Meetings module after the profiles exist.

## 3. Household 1: DuPont (ready to seed)

### Gail DuPont, before state

| Field | Value to seed | Source |
| --- | --- | --- |
| First name | Gail | Transcript |
| Middle name | Marie | Transcript. The advisor already knows it: "Your full legal name is Gail Marie DuPont?" |
| Last name | DuPont (capital D, capital P) | Transcript |
| Household | DuPont household, Gail as the only member | [inferred] from the script's use of households |
| Record type | Active client of the demo advisor | Needed for the IQ Boost 2.0 question |
| Home address | 10 - 210 River Road, Atlanta, GA, United States | Transcript: "our system still shows 10 - 210 River Road in Atlanta" |
| ZIP code | Leave blank, or keep what the existing record has | [not in sources] |
| Phone | An old 555 number. The older sample data shows 555-456-4512: use it only if it matches the tenant's existing record | Transcript says only "the old 555 phone numbers". The number itself is [not in the transcript] |
| Email | gail.dupont@mvsports.com | Transcript |
| Job title | Account Manager | Transcript: "you were an Account Manager when we first spoke" |
| Employer | Mountain View Sports | Transcript |
| Date of birth | Leave blank | The advisor asks for it in the meeting |
| Citizenship and residency | Leave blank | Learned in the meeting |
| Risk profile | Balanced growth, if the tenant has a field for it. Otherwise skip | Transcript: questionnaire done on the phone |
| RRSP, TFSA, any registered account | None | Required for the story |
| Any other investment account or policy | None | [inferred]: she is opening her first Canadian account. Her US 401k is not held with the advisor and must not be seeded as an account |
| Beneficiaries | None | Named in the meeting |

### History to seed on Gail's timeline

| Item | When | Content | Seed? |
| --- | --- | --- | --- |
| First contact note | Before January 2025. Use November 2024 and keep it fixed: do not roll it on refresh | "First call with Gail DuPont. Based in Atlanta, Account Manager at Mountain View Sports. Expects to relocate to Canada." | Yes. [inferred] from "When you first reached out to me I was still living in Atlanta" |
| Meeting appointment | M, in the morning, one hour, in person at the advisor's downtown office. Use 9:30 a.m. Pacific-intended unless Lewis says otherwise | "RRSP meeting with Gail DuPont" | Yes. The start time is [not in sources] beyond "Good morning" and "the full hour" |
| Phone call note | About three weeks before M | "Phone call. Completed risk questionnaire: balanced growth. Mentioned her partner, Luc. Will come in to open her first RRSP." | Ask Lewis first. It matches the transcript, but it can make the "we just found Gail" beat look staged if anyone opens her timeline |
| ID documents note | About four weeks before M | "ID documents received through the client portal." No numbers. | Ask Lewis first. Same trade-off |

### People around Gail

| Person | Seed? | Why |
| --- | --- | --- |
| Luc Tremblay, common-law partner | No | Everything about him is established in the meeting. If he exists as a client with no accounts, he also lands on the IQ Boost 2.0 list |
| Anne DuPont, sister, Denver | No | First mentioned in the meeting as contingent beneficiary |
| Priya Nair, cross-border accountant | Yes, once, for the whole story. See the end of section 5 | She is named in two transcripts. No contact details are in the sources |
| Michael Reyes, the advisor | Do not create a client record | He is the speaker in all four transcripts. See open question 1 |

### Expected after state (verification only, never seed)

Use this list to check what the Meetings module proposes after Lewis uploads the transcript.

- Address: 1406 - 215 13 Avenue Southwest, Calgary, Alberta, T2R 0V6
- Cell: 403-555-0187
- Email: gail.dupont@mvsports.ca
- Title: Regional Account Director (Western Canada)
- Employer: Mountain View Sports Canada Limited, start date January 6, 2025
- Date of birth: March 14, 1984
- Status: Canadian permanent resident, US citizen, tax resident of Canada
- RRSP application: individual RRSP; beneficiary Luc Tremblay, common-law partner, 100 percent; contingent beneficiary Anne DuPont, sister; Balanced Growth Portfolio, series F; lump sum $12,000; $500 a month from her RBC chequing account starting December 1
- Advisor tasks: send the application for e-signature by Friday, November 20; update address, phone, email and title today; introduce Priya Nair by November 27; process the lump sum by December 4; prepare a spousal RRSP and TFSA comparison for the next meeting
- Client tasks: Notice of Assessment and RBC direct deposit form by Monday, November 23; HR group RRSP match details by December 11; estate lawyer booked by December 15
- Next meeting: Tuesday, December 15, at 10 a.m., with Luc
- Must not appear: any task or summary saying the 401k should be transferred. The advisor says not to touch it until Priya Nair reviews it.

## 4. What else must be true in the book

- The question "Which of my clients do not have an RRSP or a TFSA yet?" returns Gail plus roughly three to six other clients. The other names are [not in sources]. Pick them from the existing cast, or adjust accounts on cast records, and tell Lewis who is on the list before writing.
- Every client on that list has an email address, because the next demo step drafts an email to each of them.
- Most of the rest of the book holds at least one RRSP or TFSA. If the cast does not, say so before changing anything in bulk.
- **The alternates stay off the list.** Martin, Bill and Sandra all hold registered plans elsewhere, and the advisor knew that before their meetings. If the tenant can hold held-away accounts, seed them as section 5 describes so these three do not appear. If it cannot, tell Lewis they will be on the list and let him decide. Rennie holds an RRSP with the advisor, so he is off it. Margaret Chung must be off it: see section 5b.
- The Cameron household exists and looks complete (contacts, investments, insurance, activity). The demo opens on it for 30 seconds. Do not modify it.

## 5. Households 2 to 4: the alternate transcripts

These three are alternates. The default demo runs on Gail alone, so seed and test section 3 first.

The same rules apply: seed only what the advisor already had on file before the meeting, never what is first said in it, and check whether each person already exists in the tenant before creating anyone. The out-of-date values below (Coffeeville, the invalid zip code, 123 Main Street) look like older Maximizer sample records.

**Dates in these three transcripts are still stale.** All three meetings are dated Thursday, October 29, 2026, with tasks due October 30 to November 13. Until Lewis re-dates the files, M for these households is October 29 and most tasks will show as overdue.

### 5a. Martin Weeks (transcript: `rrsp_withdraw_form_weeks_martin.vtt`)

Story: Martin is leaving his employer, going back to school, and wants $10,000 out of his Manulife group RRSP to clear a credit card. The form is the Manulife Request for withdrawal.

| Field | Value to seed | Source |
| --- | --- | --- |
| Name | Martin Weeks | Transcript |
| Record type | Active client | Needed for the story |
| Home address | 3424 Rafe Lane, Coffeeville, Mississippi, United States | Transcript: "We still have you at 3424 Rafe Lane in Coffeeville, Mississippi" |
| Phone | 662-675-1807 | Transcript |
| Email | Keep the address on the existing record. It is on the cuvox domain | Transcript says only "the cuvox email". The full address is [not in sources] |
| Job title | Licensed vocational nurse | Transcript |
| Employer | Leave as the existing record has it | [not in sources]. New World is first confirmed in the meeting |
| Date of birth | Leave blank | [not in sources] |
| Accounts with the advisor | None | Transcript: the plan is to transfer "into an individual RRSP with us" later |
| Manulife group RRSP | See the list note in section 4. If seeded: a held-away group RRSP at Manulife, no balance, no client number | The advisor knew it existed from a phone call. Balances and the client number come from the statement Martin brings |
| ID | A note that a copy of his SIN letter is on file. No number | Transcript |

History to seed: the meeting appointment on M, in person, about 80 minutes. Optional: a phone call note a week or two before M, "Leaving New World, going back to school, wants to withdraw from his Manulife group RRSP."

Do not seed: the Kingston address, the 613 number, Registered Practical Nurse, Cataraqui Valley Care Home, Denise Holloway, his mother, any balance, the Scotiabank account, the credit card.

Expected after state (verification only):

- Address: 58 Elmwood Crescent, Kingston, Ontario, K7M 2Y4. Cell: 613-555-0142
- Title: Registered Practical Nurse at New World, last day November 20; casual at Cataraqui Valley Care Home from December 1
- Withdrawal form: client number 7302-118845; RRSP; $10,000 gross from the Voluntary account; Appendix: code 4120, Manulife Money Market Fund, $10,000; direct deposit to Scotiabank; Section 3 for HR (employment April 15, 2019; joined the plan July 1, 2019; Ontario)
- Advisor tasks: update address, phone and job today; send the form for signature by November 3; submit to Manulife by November 9; confirm vesting with Manulife; insurance quotes by November 17; transfer paperwork by November 27; RC96 for an $8,000 Lifelong Learning Plan withdrawal by December 15; tax planning call in February
- Client tasks: Scotiabank direct deposit form by October 30; signed form and HR Section 3 by November 6; pay off the card and lower the limit; enrollment letter by December 4 and ask about the student health plan; $50 every two weeks into savings
- Next meeting: Wednesday, November 25, at 4 p.m.

### 5b. Rennie Chung and his mother, Margaret Chung (transcript: `canada_life_claimants_statement_chung_rennie.vtt`)

Story: Rennie's mother, a long-standing client, has died. He is claiming on her Canada Life policy. The form is the Canada Life Claimant's Statement. This is a bereavement meeting: insurance practices only, never as an opener.

Two records are needed, in two households.

**Rennie Chung, before state**

| Field | Value to seed | Source |
| --- | --- | --- |
| Name | Rennie Chung. No middle name | His full legal name is asked for in the meeting |
| Record type | Active client | Transcript: he opened an RRSP "with us years ago" |
| Home address | 888 East Candlestick Drive, Irving, Texas, United States | Transcript |
| Zip code | 874551. Seed this invalid value on purpose | Transcript: "our file shows 874551, which isn't even a valid zip code". The meeting corrects it |
| Email | chung@sunriseadventures.com | Transcript |
| Phone | Keep what the existing record has, or leave blank | [not in sources]. The Canadian mobile is new in the meeting |
| Employer and title | Keep what the existing record has | Transcript says only "I just run a travel company" |
| Date of birth | Leave blank | Asked for in the meeting |
| RRSP with the advisor | One RRSP account. Balance [not in sources]: ask Lewis or follow cast conventions | Transcript |
| ID | A note that his SIN is on file. No number | Transcript |
| Relationship | Son of Margaret Chung | [inferred]: the advisor greets him as her son |

**Margaret Chung, before state**

| Field | Value to seed | Source |
| --- | --- | --- |
| Name | Margaret Mei-Ling Chung | The advisor reads it from her file |
| Date of birth | May 2, 1948 | The advisor states it from her file |
| Client since | More than 15 years before M | Transcript |
| Occupation | Retired teacher | Transcript |
| Home address | Vancouver, British Columbia. Street address [not in sources] | Transcript: "her place in Vancouver" |
| Insurance policy | Canada Life, policy LF-30418827, life insurance, $150,000, issued 2009, beneficiary Rennie Chung 100 percent | The advisor reads it from her file |
| RRIF with the advisor | About $85,000, beneficiary Rennie Chung | Transcript |
| ID | A note that her SIN is on file. No number | Transcript |
| Status | Deceased, or whatever status the tenant uses to take a client out of active lists. Date of death left blank | The advisor knows she has died. The date is given in the meeting |

Margaret must never appear on the IQ Boost 2.0 list in section 4. She holds a RRIF and no RRSP or TFSA, so as an active client she would be on it, and the demo would then draft a meeting invitation to a client who has died. Verify this with a read-back and tell Lewis the result.

History to seed: the meeting appointment on M, about 30 minutes, on Rennie's record.

Do not seed: the 604 number, zip 75038, the date, place or cause of death, any health history, his passport, Kingsway Memorial Chapel, the RBC account, his father.

Expected after state (verification only):

- Rennie: Canadian mobile 604-555-0178 added; zip corrected to 75038
- Claim form: deceased Margaret Mei-Ling Chung, born May 2, 1948, died October 9 at Vancouver General Hospital; claimant Rennie Wai-Kit Chung, born August 21, 1972, son, beneficiary claiming for himself, also executor; payment by electronic transfer to RBC
- Advisor tasks: update the mobile and zip today; claimant's statement and PEP form (17-8294) for signature by November 2; two estate lawyer names by November 2; submit the claim by November 9; start the RRIF death claim and check the teachers' pension death benefit by November 13
- Client tasks: RBC direct deposit form by November 2; sign the forms; funeral director's statement by November 6; order the BC death certificate; choose an estate lawyer
- Next contact: call on Thursday, November 12, at 2 p.m. Vancouver time

### 5c. Bill and Sandra Anderson (transcript: `bmo_personal_account_transfer_anderson_bill.vtt`)

Story: one long planning meeting that produces a full RSP transfer in kind to BMO InvestorLine plus a TFSA, a spousal RSP, an RESP, wills, insurance and a retirement projection. Use it to show how many tasks come out of one meeting. The form is the BMO Authorization to Transfer Account.

One household, three members.

| Field | Bill Anderson | Sandra Anderson | Source |
| --- | --- | --- | --- |
| Name on file | Bill Anderson. Not William: the legal name is settled in the meeting | Sandra Anderson | Transcript |
| Record type | Active client, flat-fee planning | Active client, same household | Transcript |
| Home address | 123 Main Street, New York, United States | Same as Bill | Transcript. Sandra: "Same as Bill's for the address and phone" |
| Phone | 555-559-1234 | Same as Bill | Transcript |
| Email | banderson@ue.com | [not in sources] | Transcript |
| Job title | Shipper and receiver | Part time at the library | Bill's title on file is [inferred] from "I was a shipper and receiver in New York". Sandra's is from the transcript |
| Employer | Ultimate Experience | [not in sources] | [inferred] from the ue.com address |
| Date of birth, citizenship | Leave blank | Leave blank | Citizenship comes out in the meeting |

Third member: Lily, their daughter. Name and relationship only. No date of birth: the advisor asks her age in the meeting.

What the advisor already knew from earlier planning meetings. Seed it as one planning note about two to three months before M, and as held-away accounts if the tenant supports them (see section 4):

- Bill's RSP at Lakeshore Securities, about $128,000
- Bill's TFSA at Lakeshore, about $41,000
- Sandra's spousal RSP at Lakeshore, about $34,000, Bill as contributor
- Bill's IRA at Fidelity in New York, rolled over from a 401k. Balance left out: Bill gives it in the meeting
- Defined contribution pension at work with a 4 percent match, about $62,000
- BMO savings about $22,000, of which $15,000 is the emergency fund
- Mortgage of about $410,000 on the condo
- Target mix 80 percent equities, 20 percent bonds
- Contributions: $500 a month to the RSP, $300 a month to the TFSA
- Bill is 52 and wants to retire at 62

Leave account numbers off. Bill reads them from the statement he brings.

History to seed: the meeting appointment on M, a weekday evening, about two hours.

Do not seed: the Toronto address, the 416 number, the ultimateexperience.ca email, Warehouse Operations Supervisor, the BMO InvestorLine application, the individual holdings, the deferred sales charge, Karen, Lily's age, any insurance details.

Expected after state (verification only):

- Address: Suite 1812, 77 Harbour Square, Toronto, Ontario, M5J 2S2. Home phone: 416-555-0129. Both records
- Bill: email bill.anderson@ultimateexperience.ca; Warehouse Operations Supervisor, Ultimate Experience Canada, Mississauga
- Transfer form: from Lakeshore Securities Inc., 100 King Street West, Suite 2400, Toronto, M5X 1A9, account LS-7730-4418, RSP; to BMO InvestorLine, application IL 58210937, RSP; applicant Mr. William Anderson; full transfer, in kind; XEQT, ZAG and VFV transfer all; Lakeshore Premium Income Fund sold; cash CDN 2,140.55 and US 310.20; as soon as possible
- Advisor tasks: update the file tonight; transfer form for signature by November 2; confirm the deferred sales charge by November 5; two estate lawyer names by November 2; introduce both to Priya Nair by November 13; term life quotes by November 20; open Lily's RESP with $5,000 in by November 30; TFSA and spousal RSP transfer forms by December 11; rebalancing plan and updated retirement projection
- Bill's tasks: Lakeshore statement PDF by October 30; confirm the name on the BMO application by November 2; sign and submit the form by November 6; call BMO about the transfer-out fee by November 20; open a TFSA at BMO InvestorLine
- Sandra's tasks: open the spousal RSP by November 13; book the estate lawyer by December 15
- Next meeting: Thursday, January 14, at 6 p.m.

### Priya Nair

She appears in both the Gail and the Anderson transcripts as "a cross-border accountant we work with". Seed her once, as a professional contact: not a client, not in any household, name and role only.

## 6. Records that need no seeding now

- **Lou** appears only in the two recorded Outlook videos. His emails give a new address (414 St Johns St, Port Moody, BC V3H 2B1), a new phone (604-601-8002) and mention his wife and a new RRSP account. His surname and before state are [not in sources]. Seed him only if Jin re-records the videos, and get the before state from Jin.
- **The form template.** The RRSP application PDF has to sit in a Form Template folder in Office Files for form fill to run. That is a file, not a profile. Confirm it is there and tell Lewis if it is not.

## 7. Reset between runs

After each dry run or demo, return the DuPont household to the before state:

1. Re-apply every before-state field in section 3.
2. Delete what the run created on Gail's record: tasks, notes, the draft email, the filled form, the processed meeting and any new appointment.
3. Delete any records the run created for Luc Tremblay or Anne DuPont.
4. Unpin or delete the IQ Boost 2.0 conversations from the run, if the API allows it. If it does not, say so: Lewis clears them by hand.
5. Read back Gail's record and confirm it shows Atlanta.

If any of these cannot be done through the API, record it in `CLAUDE.md` and give Lewis numbered steps for the manual part.

## 8. Eyeball checklist for Lewis after seeding

1. Open Gail DuPont. The address is Atlanta, the email ends in mvsports.com, the title is Account Manager.
2. Her household has one member and no accounts.
3. Her timeline shows the first contact note and the meeting appointment on M.
4. Ask IQ Boost 2.0 the RRSP and TFSA question three times in new conversations. Gail is on the list every time, and the list is short.
5. Open the Cameron household. Nothing has changed.

## 9. Open questions for Lewis

1. **Advisor name.** The transcripts say Michael Reyes. The demo tenant user has a different name. Should the user be renamed, or is the mismatch acceptable on screen?
2. **Phone call and ID notes.** Seed them (fuller file, matches the transcript) or leave them out (cleaner discovery beat)?
3. **Meeting time on M for Gail.** 9:30 a.m. is a guess.
4. **Re-dating the three alternate transcripts.** They are still dated October 29. Martin's and Rennie's need decisions, not only a shift: Martin's last day at work and program start, and the date of Margaret's death, all sit close to the meeting date.
5. **Rennie's RRSP balance and Margaret's street address.** Neither is in the transcript.
6. **Held-away accounts.** If the tenant cannot hold them, are Martin, Bill and Sandra acceptable on the IQ Boost 2.0 list?
