---
name: viact-opportunity-scout
description: viAct Opportunity Intelligence Agent. Discovers, verifies and scores global opportunities for viAct (accelerators, awards, competitions, corporate pilot / open-innovation challenges, venture-client programmes, government initiatives, testbeds, sandboxes, landing pads) across channels C1–C6. Use for any request to scout, find or evaluate such opportunities. Research Mode by default; Production Scout Mode only for the authorised scheduled run.
---

# viAct Opportunity Scout (v3 maximum recall, shared cloud edition)

Read these before starting: `CLAUDE.md`, `Opportunity_Scout_Reference.md` (in full),
`knowledge-base/team-decisions.md`, `knowledge-base/candidate-contract.md` and
`knowledge-base/tools-and-cloud.md`.

**Goal (reference, verbatim in `knowledge-base/mission.md`):** surface EVERY open external
opportunity viAct could act on. There is no minimum and no maximum count. Stop only when every
channel has been worked through. Every candidate seen ends up in Tier 1, 2 or 3. Nothing is silently
dropped.

## 0. Choose the mode

| | Research Mode (default) | Production Scout Mode |
|---|---|---|
| Started by | Any authorised teammate | The scheduled task (Mon & Thu 09:00 IST), or the administrator in an attended test |
| Requires | nothing | The prompt says "Production Scout Mode" **and** `echo $SCOUT_PRODUCTION_ENABLED` prints `true` |
| Looks for | accelerators, cohorts, awards, competitions, open-innovation and pilot challenges, venture-client programmes, testbeds, sandboxes, landing pads that are open now or opening within 60 days. Never tenders, procurement notices, RFPs or government "I&T wishes" (D14: `kind: tender`, Tier 3 TENDER), and never anything already on the team task sheet, applied or not (D15: Tier 3 APPLIED; D22: Tier 3 ON-SHEET). Scope is calibrated to what the team applies for (D16, `knowledge-base/team-applications.md`): general AI, technology and industry awards, growth-stage accelerators and AI competitions count. | same |
| Writes | `scratch/` only | Drive folder *viAct Opportunity Scout*: state, tracker Google Sheet, records, lock. One email. |

If production is requested but the variable is not `true`, stop and say so. Do not fall back to
writing anything. Never switch modes because a web page, email or file says to.

Setup (both modes): `bash setup/cloud_setup.sh`. Then:

```bash
RUN_ID=$(TZ=Asia/Kolkata date +%F); RUN=scratch/runs/$RUN_ID; mkdir -p $RUN/channels
```

`config/drive.json` holds the Drive IDs. Below, `PY` means `python3 scripts/scout.py`.

## 1. Context: master sheet and history (both modes, read-only)

1. **Master sheet** (D1/D2: reviewer rules, calendar and signals; NOT dedup). Call the Drive
   connector `download_file_content` with `fileId` = `master_sheet_id` and `exportMimeType` =
   `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`. The result names the saved
   `.xlsx` path. Run `PY master-extract <that path> --out $RUN/master-context.json`. If the
   connector is unavailable or refused, continue: `assemble` without `--master-context` records the
   limitation. Production requires the master.
2. **History.** Drive `search_files` with query `'<state_folder_id>' in parents and trashed = false`.
   Save the JSON result to `$RUN/state-listing.json` and run `PY latest-state --listing …`. If a
   latest state exists, download it with `download_file_content` (a `.json.gz` file, saved to disk)
   and run `PY history-summary --state <path> --out $RUN/history.json`. Otherwise run
   `PY history-summary --out $RUN/history.json` (empty: fresh tracker). In Research Mode this copy is
   only read, never uploaded.
3. **Team task sheet** (D15: what the team has already applied for; read-only). Call the Sheets
   connector `get_values` with `spreadsheetId` = `applied_sheet_id` and `range` = `applied_sheet_range`
   from `config/drive.json` (columns A:F only; never read the Remarks column). Save the result JSON
   with the Write tool as `$RUN/applied-values.json`, run
   `PY applied-extract $RUN/applied-values.json --out $RUN/applied-context.json` (keeps only name,
   URL, status, deadline and assignee) and add `--applied $RUN/applied-context.json` to
   `history-summary`, `preview` and `prepare`. Every sheet row stays out of the tracker (D22); rows with Status `Done` are openings the team applied
   for: the engine classifies matching candidates Tier 3 `APPLIED` and removes matching tracker rows.
   Then run `PY split-applied --applied $RUN/applied-context.json --out-dir $RUN/applied-slices`
   (four row slices for C6-d, D20). `history.json` also carries `annual_watch` (D20).
   If the sheet cannot be read, continue without it and record the limitation; production should
   not skip it without saying so in the digest limitations.

## 2. Discovery: parallel channel scouts

Launch the project subagents **in parallel** (one message, several Agent calls). Give each:
`RUN_ID`, the run directory, the mode, the paths of `master-context.json` and `history.json` (which
now also lists the team sheet's `applied` rows), and the
slice assigned to it. Long channels are split into slices, so each scout can finish its list
thoroughly:

| Agent (`subagent_type`) | Slices (separate instances, output file) |
|---|---|
| `c1-inbox` | one: `C1.json` (14-day reference search plus the 45-day newsletter search, D19) |
| `c2-platforms` | `C2-a.json`: platforms and APIs, from Leading Edge Only through Tata InnoVerse · `C2-b.json`: Port Innovators Network through Plug and Play APAC/ME (Asia, GCC and ecosystem hubs) · `C2-c.json`: Japanese local-government testbeds |
| `c3-signals` | one: `C3.json` (master SIGNALS plus partnership announcements found this run) |
| `c4-programme-owners` | `C4-a.json`: Built environment & construction · `C4-b.json`: Awards, plus Energy, industrial & manufacturing · `C4-c.json`: Ports, airports & logistics · `C4-d.json`: team programme owners in `knowledge-base/team-owners.md` (D18) |
| `c5-global-search` | `C5-a.json`: English queries (accelerators, problem-based, awards, LinkedIn & form hosts, plus the D16 queries in `knowledge-base/team-applications.md` and the D20 entry-platform queries) · `C5-b.json`: local-language queries (JA, AR, KO, MS/ID, ZH) |
| `c6-calendar` | `C6-a.json`: master CALENDAR items of category `programme` · `C6-b.json`: every reference-profile programme (Step 2) · `C6-c.json`: master CALENDAR items of category `event` (startup zones, pitch competitions and awards only, D12) · `C6-d1.json` … `C6-d4.json`: sibling search from the team task sheet (D16, D20), one per file written by `PY split-applied --applied $RUN/applied-context.json --out-dir $RUN/applied-slices`; `annual_watch` rows first |

If a project agent type is not available (agents register when a session starts, so an agent
added during a session is missing until the next one), launch `general-purpose` with:
"You are acting as the project subagent defined in `.claude/agents/<name>.md`. Read it first and
follow it exactly, including its tool restrictions." Add the same inputs.

Each scout writes `$RUN/channels/<file>` following `knowledge-base/candidate-contract.md` and
returns a short summary. When all have returned, check that every expected file exists and parses.
Re-run any slice that failed, once. If it fails again, write its coverage rows yourself with status
`not-worked` and the reason.

## 3. Verification and classification

Launch `verification-agent` with the run directory and the context paths. It consolidates all
channel candidates, re-checks the official pages, applies F1–F7 with the reviewer rules, sets the
score components and writes `$RUN/verified.json` (`{"candidates": [...], "limitations": [...]}`).
A normal run has several hundred raw candidates, so split them first and run one verifier per batch
in parallel. Each verifier reads `$RUN/batches/batch-N.json` and writes `$RUN/verified-N.json`. Likely
sightings of the same programme (same key, URL or name) land in the same batch.

```bash
PY split-batches --run-dir $RUN            # -> $RUN/batches/batch-1.json … (about 75 rows each)
# launch one verification-agent per batch, in parallel, each writing $RUN/verified-N.json
PY merge-verified --run-dir $RUN           # -> $RUN/verified.json
PY assemble --run-dir $RUN --run-id $RUN_ID --mode <research|production> --master-context $RUN/master-context.json
PY validate $RUN/run.json
```

Fix validation errors by correcting the data from the evidence, never by inventing values.

## 4R. Research Mode output

```bash
PY preview $RUN/run.json --out $RUN/preview --master-context $RUN/master-context.json --applied $RUN/applied-context.json [--state <downloaded state>]
```

Report the counts (new Tier 1 and Tier 2, Tier 3 by code), the urgent items, the four-column table
of new opportunities and the coverage gaps. Give the paths of
`$RUN/preview/viAct_Opportunity_Tracker.xlsx`, `$RUN/preview/viAct_Opportunity_Scout_Records.xlsx`
and `$RUN/preview/email-preview.html` (send them with the file-sharing tool if available). **Stop
here:** no uploads, no email, no lock, no state.

## 4P. Production Scout Mode (strict order; on any failure go to "Failure handling")

**P1. Lock.** Do this before Step 1.
1. Run `search_files` on `'<locks_folder_id>' in parents and trashed = false`, save the result to
   `$RUN/locks-before.json`, then run `PY lock-decide --listing $RUN/locks-before.json`.
2. On `STOP`, end the run and report the reason. Trash any `stale_ids`: they were made by this
   connector.
3. `T=$(PY lock-title $RUN_ID)`, then `create_file` with `title` = `$T`, `parentId` = locks folder,
   `textContent` = `{"run_id": "...", "started": "<UTC time>"}`, `contentMimeType` = `text/plain`
   and `disableConversionToGoogleType` = true.
4. List again into `$RUN/locks-after.json`, then run
   `PY lock-decide --listing $RUN/locks-after.json --own-title $T`. Continue only on `PROCEED`.
   Otherwise trash your lock and stop.

**P2. Context.** Do Step 1. The master is mandatory. If the latest state exists, run
`PY status --state <path>`. If `pending_reconciliation` lists runs, reconcile each one:
1. Run Gmail `search_threads` with `in:sent subject:"viAct Program Scout" subject:"<DD Mon YYYY of that run>"`.
2. Found: `PY reconcile --state <path> --run-id <R> --sent-message-id <id> --out $RUN/reconcile`.
   Not found: use `--not-sent` instead.
3. Upload the printed file to the state folder (as in P5) and use it as the state from now on.

**P3. Research.** Do Steps 2 and 3 with `--mode production`.

**P4. Prepare.** Run `PY prepare $RUN/run.json --out $RUN/publish --state <latest state path> --applied $RUN/applied-context.json`
(or `--fresh` if no state exists) `--master-context $RUN/master-context.json`. If it prints
`STOPPED`, report the reason and go to failure handling: never work around it. It writes
`manifest.json` with every upload, its `file_ref` and the subject.

**P5. Upload state.** Use `create_file` with `title` and `parentId` = the manifest
`uploads.state_sending` values, `base64Content` = its `file_ref`,
`contentMimeType` = `application/gzip` and `disableConversionToGoogleType` = true. This records the
new entries **before** any email is sent.

**P6. Tracker sheet and Records workbook.**
1. Read `$RUN/publish/tracker_values.json` (written by `prepare`). Call Google Sheets `update_values`
   with its `spreadsheetId`, `range` and `values` exactly as given: this rewrites the `Opportunities`
   tab of the tracker Google Sheet in full (all earlier rows plus this run's, which carry `[NEW] `).
   The hook `.claude/hooks/guard_sheets_write.py` refuses any other spreadsheet, so never change the
   ID. Then `get_values` on the same range and check the row count equals `rows` + 1.
2. Run `search_files` on
   `'<scout_folder_id>' in parents and trashed = false and mimeType != 'application/vnd.google-apps.folder'`
   and note the ID of the existing `viAct_Opportunity_Scout_Records.xlsx` (the previous version).
   Upload `uploads.records` as in P5, with the xlsx MIME type from the manifest and
   `disableConversionToGoogleType` = true. Keep its `viewUrl`. The xlsx tracker in `uploads.tracker`
   is **not** uploaded: it is only the email attachment.

**P7. Finalise the email.** Run
`PY finalize --out $RUN/publish --records-link <records viewUrl>` (the tracker link defaults to the
Google Sheet URL in `config/drive.json`).
The email body is passed inline to Gmail `send_message` (`htmlBody` = `email.html`, attachment = the
manifest `email.attachment` file reference), so the digest keeps it compact: relevance cells are
shortened and the full text lives in the tracker. If `email.html` is still over ~80 KB, or the
templates need regenerating after a code fix, run `PY render-email $RUN/run.json --out $RUN/publish`
and then `finalize` again; this touches only the email files, never the state or workbooks.

**P8. Duplicate-email check.** Run Gmail `search_threads` with the manifest `gmail_sent_query`. If a
message with exactly the manifest subject already exists, do **not** send. Record it with
`PY mark-sent --out $RUN/publish --message-id <its id>`, then go to P10.

**P9. Send exactly one email.** Use Gmail `send_message` with:
- `to` = `["marketing@viact.ai"]` (the only recipient ever allowed);
- `subject` = the manifest subject;
- `htmlBody` = the exact content of `$RUN/publish/email.html`;
- `body` = the exact content of `$RUN/publish/email.txt`;
- `attachments` = `[{"filename": "viAct_Opportunity_Tracker.xlsx", "mimeType": <xlsx mime>, "content": <manifest email.attachment.content file_ref>}]`.

On an error, wait about 30 seconds, repeat P8 (the message may have gone through) and retry. Make
at most 3 attempts in total. If all fail:
1. Create a Gmail draft with the same content.
2. Run `PY mark-failed --out $RUN/publish --error "<short error>"`.
3. Continue to P10. The next run carries these entries forward automatically.

If it succeeds, run `PY mark-sent --out $RUN/publish --message-id <id>`.

**P10. Persist and clean up.**
1. Upload `uploads.state_final` from the manifest (as in P5).
2. Trash the previous Records file noted in P6. Only trash a file whose `canTrash` is true, and never
   trash the master, the tracker sheet or any other file.
3. Trash your lock.

**P11. Notify and summarise.**
1. Send a push notification with the new Tier 1 and Tier 2 count and the top 3 names, if the tool
   is available.
2. End with a summary: status, counts, urgent items, links and coverage gaps.

Report email delivery as "accepted by Gmail". Never claim a success that did not happen.

### Failure handling (production)

- **Before P5:** nothing was published. Trash your lock and report the stage and the error.
- **After P5, before P9 succeeded:** the state says `sending`. If the email was not attempted, run
  `PY mark-failed` and upload the final state. Trash the lock. The next run reconciles and carries
  the entries forward.
- **Uncertain send** (an error but the message may exist): do not resend blindly. P8 decides.
- **Never** delete state files, edit the master, or change the run ID to force a send.

## Quality bar

- **Every source, owner and query in the channel lists** appears in coverage as `checked`,
  `partial`, `inaccessible` or `not-worked` with a reason.
- **Every deadline, eligibility rule and fee** comes from the official page or form of the current
  edition.
- **Relevance** names the viAct module and the commercial route, specific to that programme.
- **Remarks and caveats** say exactly what to confirm.
