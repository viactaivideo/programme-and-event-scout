# Knowledge base

Files marked *verbatim* are exact sections of `Opportunity_Scout_Reference.md`. Edit them only by
editing the reference first, then copying the section across. `tests/test_scout.py` checks that
they still match.

| File | Content | Used by |
|---|---|---|
| `mission.md` | *Verbatim.* GOAL: maximum recall, no minimum or maximum count, nothing silently dropped | all |
| `company-profile.md` | *Verbatim.* WHO viAct is | all |
| `master-sheet.md` | *Verbatim.* Step 1: master sheet, learned rules, calendar, signals (dedup replaced by D1) | orchestrator, C3, C6, verifier |
| `reference-programmes.md` | *Verbatim.* Step 2: reference profile and lookalikes | all |
| `c1-inbox.md` … `c6-calendar.md` | *Verbatim.* Step 3 channels, with every source, owner and multilingual query | matching scout |
| `eligibility-and-scoring.md` | *Verbatim.* Step 4: F1–F7, tiers, scoring | all, verifier |
| `team-decisions.md` | Approved project decisions D1–D21 (output, storage, network, schedule, scope, fees) | all |
| `team-owners.md` | D18: organisers the team has applied to, checked every run by slice C4-d | C4 |
| `team-applications.md` | D16: what the team applies for, filter calibration, C6-d sibling search, extra C5 queries | all |
| `candidate-contract.md` | How to fill candidates and coverage (machine schema: `config/run.schema.json`) | all |
| `tools-and-cloud.md` | Cloud tools, connectors and security rules for untrusted content | all |

## Adding programme owners (C4) or sources (C2)

Each digest proposes up to 10 new programme owners. After the team approves one, add it to
**both** the C4 list in `Opportunity_Scout_Reference.md` and `c4-programme-owners.md` in a pull
request. The next scheduled run uses `main`.
