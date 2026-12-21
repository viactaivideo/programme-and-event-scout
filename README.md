# viAct Opportunity Intelligence Agent

A shared Claude Code agent that finds global business development opportunities for viAct:
accelerators, awards, competitions, corporate pilot and open-innovation challenges,
venture-client programmes, government initiatives, testbeds, sandboxes and landing pads.
It does **not** surface tenders, procurement notices, RFPs or government "I&T wishes" (D14): those
are bids for supply contracts, not programmes, and the engine drops them as Tier 3 `TENDER` and
removes any that an earlier run had tracked (patterns in `config/exclusions.json`).
It also reads the team's task sheet *Events Task Assigned* (read-only, D15) and skips every
opening the team has already applied for (Status `Done`), removing such rows from the tracker.

- Runs entirely in **Claude Code on the web** (cloud). Nobody's computer needs to be on.
- Runs **automatically every Monday and Thursday at 09:00 IST**, and **manually** by any
  authorised teammate.
- Follows `Opportunity_Scout_Reference.md` (v3 maximum recall): six discovery channels C1–C6,
  filters F1–F7, scoring /100, and Tiers 1–3.

**Contents:** [For teammates](#1-for-teammates-run-it-yourself-research-mode) ·
[What each run does](#2-what-each-run-does) · [Outputs](#3-outputs) ·
[Production schedule](#4-production-scout-mode-scheduled) · [Administrator setup](#5-administrator-setup) ·
[Recovery](#6-recovery-and-troubleshooting) · [Repository layout](#7-repository-layout) ·
[Changing the agent](#8-changing-the-agent)

---

## 1. For teammates: run it yourself (Research Mode)

Research Mode is read-only. It never emails, never changes the shared tracker, and never applies to
anything. Use it freely.

1. Open <https://claude.ai/code> and sign in with your viAct account.
2. Select the repository **viactaivideo/programme-and-event-scout**, branch `main`.
3. Pick an environment. For full coverage of C1 (inbox) and the master sheet, your own Google
   Drive and Gmail connectors must be connected. Without them, the run still works and reports
   those sources as not read.
4. Paste the prompt from [`config/research-prompt.md`](config/research-prompt.md), or type:

   > Run the viact-opportunity-scout skill in Research Mode. Focus on Saudi construction pilots.

5. Expect a full scan to take a while: six channels run in parallel, then verification. You get a
   summary in the chat plus three files in `scratch/runs/<date>/preview/`:
   - `viAct_Opportunity_Tracker.xlsx`: the four-column table.
   - `viAct_Opportunity_Scout_Records.xlsx`: scoring, eligibility, rejections, evidence, upcoming,
     learning.
   - `email-preview.html`: what the digest would look like.

   Download them from the session if you want to keep them. Cloud sessions are temporary.

A focused run (one region or sector) is ad hoc research, not a full scan. The agent says so.

## 2. What each run does

```
master sheet (read-only) ─┐                       ┌─ C1 Inbox (marketing@ Gmail, 14 days)
history (Drive state) ────┤                       ├─ C2 Platforms & APIs (3 slices)
                          ├─► parallel scouts ───►├─ C3 Corporate signals
                          │                       ├─ C4 Priority programme owners (3 slices)
                          │                       ├─ C5 Search, EN + JA/AR/KO/MS/ZH (2 slices)
                          │                       └─ C6 Calendar & next cycles (2 slices)
                          ▼
              verification agent: official page, F1–F7, reviewer rules, score, new-cycle check
                          ▼
     scripts/scout.py: validate ► tier ► dedup vs history ► workbooks ► email
```

- **Nothing is dropped.** Every candidate ends up Tier 1, 2 or 3 with a reason code, and every
  source appears in the coverage report.
- **Fresh tracker (team decision D1).** The old master sheet is not used for de-duplication. It is
  read only for reviewer rules (past Rejected/Skip remarks), calendar items (Monitor, next cycles)
  and corporate signals. It is never modified.
- **No duplicates across runs.** New Tier 1 and Tier 2 items are checked against the agent's own
  history by programme key, URL and name/owner. A **new edition** of a tracked programme is added
  again, labelled `NEW CYCLE — …`, only with evidence that the new edition is open now.
- The decisions that adapt the reference are in
  [`knowledge-base/team-decisions.md`](knowledge-base/team-decisions.md).

## 3. Outputs

All shared outputs live in the Google Drive folder **viAct Opportunity Scout**
(<https://drive.google.com/drive/folders/1mpw-1i6PbB-lf7nOgfrvygGsFUOlVZ6i>), owned by
marketing@viact.ai.

| File | Content |
|---|---|
| **viAct Opportunity Tracker** (Google Sheet, stable link) | Tab `Opportunities` with **exactly** four columns: Name · URL · Relevance to viAct · Deadline for submission. Tier 1 and Tier 2 only. Newly found items are appended each production run, and earlier rows are kept. Rows added by the current run carry a `[NEW] ` prefix in the Name column; the next run drops it from them and marks only its own additions, so each run's new entries are easy to find. Tier 2 relevance starts with "⚠ Confirm on site: …". The same table is also built as `viAct_Opportunity_Tracker.xlsx` and attached to the digest email. |
| `viAct_Opportunity_Scout_Records.xlsx` | **Scoring** (the 13 reference columns plus score components) · **Eligibility** (F1–F7) · **Rejections** (reason codes) · **Evidence** (source URL and finding) · **Upcoming** (expected openings) · **Learning** (reviewer rules, suggested owners, signals, repeatedly unreadable sources) · **Runs** (status and email ID) · **Coverage** (every source and query of the latest run, with its status and note) |
| `state/scout-state-<date>-<time>-<status>.json.gz` | The persistent history. A new version is written each run and old versions are never edited, so it is an append-only audit trail. |
| `locks/` | Short-lived lock files that stop two production runs overlapping. |

The tracker Google Sheet keeps one permanent link: each production run rewrites its `Opportunities`
tab in full from the persistent state (Sheets `update_values`, the only Sheets write the agent may
make). The Records workbook cannot be overwritten by the Drive connector, so each run uploads a new
copy and moves the previous one to Drive's trash. The email links the sheet and the current Records
file and attaches the tracker as `.xlsx`.

**Email digest** (one per scheduled run, to marketing@viact.ai). Subject:
`[viAct Program Scout] Thu, 17 Dec 2026 — N Opportunities Found (T1: x, T2: y)`. It contains:
- ⚡ ACT NOW (under 14 days);
- the new opportunities in the four-column table (also tab-separated in the plain-text part);
- deadline updates for tracked items, rows removed from the tracker (tenders D14, already applied D15)
  and candidates skipped because the team already applied (D15);
- verification caveats;
- opening-soon programmes;
- Tier 3 one-liners;
- new signals, always-open portals and suggested programme owners;
- the research coverage report, with every source that could not be read and why;
- the tracker as an attachment, plus links.

## 4. Production Scout Mode (scheduled)

Production is the only mode that writes to Drive or sends email. It requires **all** of:

1. The prompt in [`config/scheduled-prompt.md`](config/scheduled-prompt.md), which says
   "Production Scout Mode".
2. `SCOUT_PRODUCTION_ENABLED=true` in the cloud environment. Only the administrator's environment
   *viAct Opportunity Intelligence* has it. Teammates' environments must not.
3. Edit rights on the Drive folder, which only marketing@viact.ai has. If anyone else ran it,
   Google would refuse the writes.

**Safety built in:**
- **A lock** in `locks/` stops two runs overlapping. If a second run starts, it stops without
  writing. A lock older than 3 hours is treated as stale.
- **State is saved before the email is sent.** Every step is recorded in the state's run log.
- **No duplicate emails.** The run ID is the IST date. Before sending, the agent checks the run log
  and Gmail Sent for that day's subject. A run that crashed mid-send is reconciled against Gmail Sent
  at the start of the next run.
- **Delivery failures.** The run makes 3 attempts. If all fail, it saves a Gmail draft and records
  `email_failed`, and the next digest automatically includes the undelivered opportunities.
- **Guardrails.** `.claude/settings.json` denies every Google Sheets write tool except `update_values`,
  and the PreToolUse hook `.claude/hooks/guard_sheets_write.py` blocks even that for any spreadsheet
  other than the tracker sheet in `config/drive.json`, so the master sheet can never be written. It also denies Drive
  share/update/copy and Gmail forward/reply/trash/label. The Python engine is offline and refuses
  to publish when production is disabled, when the run date isn't today, when the master is
  missing, or when a whole channel was not worked.

## 5. Administrator setup

Status of each item:

| Item | Status |
|---|---|
| Drive folder *viAct Opportunity Scout* (+ `state/`, `locks/`) | Done (created 2026-12-16 by marketing@viact.ai) |
| Cloud environment *viAct Opportunity Intelligence* (personal to marketing@viact.ai) | Exists. Set the items below. |
| Setup script and `SCOUT_PRODUCTION_ENABLED` | **To do**, after the PR is merged |
| Scheduled task (Mon & Thu 09:00 IST) | **To do**, after the PR is merged |
| Repository visibility | **Recommended: make private** (see below) |
| Share the Drive folder with teammates as **Viewer** | **To do** (Drive → Share) |

1. **Environment** (Claude Code → environment settings, or ask Claude in a session to propose it):
   - Setup script: `cd programme-and-event-scout && bash setup/cloud_setup.sh`.
   - Environment variable: `SCOUT_PRODUCTION_ENABLED=true`. Not a secret, and this repository has
     no secrets.
   - Network: *unrestricted* (set 2026-12-16, decision D6). Under limited network no official
     programme page could be opened, so nothing could be verified to Tier 1. The agent reads pages
     with WebFetch and, when that fails, with the pre-installed headless browser
     (`node scripts/fetch_page.js`). It never submits forms or logs in.
2. **Connectors.** On marketing@viact.ai: **Gmail**, **Google Drive** and **Google Sheets**
   (Sheets is read-only via the deny list). The scheduled task stores only these three.
3. **Scheduled task.** One cloud task with cron `CRON_TZ=Asia/Kolkata 0 9 * * 1,4`. It creates a
   fresh session on `main` in the environment above, with the prompt from
   `config/scheduled-prompt.md`. Claude can create it for you in a session: "Create the scheduled
   task described in README section 5."
4. **Team access.**
   - Add teammates to the GitHub repository with **Read** access; maintainers get Write.
   - Protect `main` so changes arrive by reviewed pull request.
   - Share the Drive folder as **Viewer**.
   - For a shared Research environment for everyone, an org admin must create an
     organisation-scoped environment **without** `SCOUT_PRODUCTION_ENABLED`.
5. **Repository visibility.** This repository is public today. The knowledge base (programme
   owners, filters, learned rules and strategy) is then readable by anyone. GitHub → Settings →
   *Change repository visibility* → Private. No credentials or research data are ever committed,
   either way.

**Integrations that need administrator approval or authentication:**
- The Gmail, Drive and Sheets connectors (OAuth as marketing@viact.ai).
- The cloud environment variable.
- The scheduled task.
- Optionally, unrestricted network.
- Optionally, an organisation-scoped environment.

No API keys or service accounts are used.

## 6. Recovery and troubleshooting

| Situation | What to do |
|---|---|
| Digest didn't arrive | Check the task's session log for the stage that failed. If it says `email_failed`, a Gmail draft exists, and the next run re-sends those items automatically. |
| "Another production run holds lock-…" | Wait. Locks expire after 3 hours. Never delete a live lock. |
| `STOPPED: … already has status 'sent'` | That day already published. Nothing to do. |
| `STOPPED: Runs [...] are 'sending'` | The agent reconciles automatically at the start of the next run (P2). Manually: ask Claude to "reconcile the pending scout run against Gmail Sent". |
| A source is repeatedly unreadable | See the **Learning** tab in the records workbook. Consider unrestricted network (D6) or an alternative source. |
| Wrong entry in the tracker | Don't edit the xlsx: it is regenerated each run. Open a PR adding a reviewer rule or fix, or ask the administrator. |
| Run stopped by a usage limit | A full run (six scouts, nine verifier batches) is expensive. Agents resume when the limit resets; the lock expires after 3 hours, so re-take it before continuing. To cut cost, verify in waves of three batches or trim the C6 slices. |
| Email too large for the connector | `python3 scripts/scout.py render-email <run.json> --out <publish dir>` regenerates the email templates with shortened cells, then run `finalize` again. State and workbooks are untouched. |

## 7. Repository layout

```
CLAUDE.md                          permanent project rules (loaded in every session)
Opportunity_Scout_Reference.md     authoritative research specification (v3)
.claude/skills/viact-opportunity-scout/SKILL.md    master workflow: both modes, steps P1–P11
.claude/agents/c1-inbox.md … c6-calendar.md       six discovery scouts (C1–C6)
.claude/agents/verification-agent.md               verification and classification
.claude/settings.json              tool permissions and the Sheets write guard hook (denies sharing, mail forwarding…)
knowledge-base/                    reference split verbatim + team decisions + contracts + tools
config/drive.json                  Drive folder IDs (not secret; access is by Drive sharing)
config/run.schema.json             machine contract for a run
config/scheduled-prompt.md         production prompt for the scheduled task
config/research-prompt.md          prompt for teammates
scripts/scout.py                   offline CLI (extract, assemble, validate, preview, prepare, …)
scripts/scout_engine/              classification, dedup/state, locks, workbooks, email, master extract
setup/cloud_setup.sh               reproducible environment setup (pip install + tests)
tests/                             offline unit tests (synthetic fixtures only)
```

Developer commands:

```bash
bash setup/cloud_setup.sh
```

```bash
python3 -m unittest discover -s tests -v
```

```bash
python3 scripts/scout.py --help
```

## 8. Changing the agent

- **New programme owners, sources or queries:** edit `Opportunity_Scout_Reference.md` **and** the
  matching verbatim file in `knowledge-base/`. The tests check they match.
- **New reviewer rule:** mark the programme Rejected/Skip with a remark in the master sheet, which
  the agent reads each run. Or add a decision to `knowledge-base/team-decisions.md`.
- Open a pull request. The scheduled task runs `main`, so changes take effect after the merge.
