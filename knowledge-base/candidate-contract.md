# Candidate contract (what every channel returns)

The machine contract is `config/run.schema.json`. `scripts/scout.py validate` enforces it, and a run
that does not validate cannot be previewed or published. This page explains how to fill it.

## Channel files (`scratch/channels/C<n>.json`)

Each channel scout writes:

```json
{
  "channel": "C4",
  "candidates": [ <candidate>, ... ],
  "coverage":   [ {"channel": "C4", "source": "Saint-Gobain WIIN calls page", "status": "checked",
                   "items": 2, "note": ""} ],
  "opening_soon": [ {"name": "...", "owner": "...", "expected_opening": "2027-02", "url": "...",
                     "basis": "Opened Nov–Feb in 2024 and 2025"} ],
  "signals":   [ {"company": "...", "signal": "Launched innovation lab with X", "url": "..."} ],
  "portals":   [ {"name": "...", "url": "...", "note": "Always-open pilot portal"} ],
  "suggested_owners": [ {"owner": "...", "programme": "...", "url": "...", "why": "..."} ]
}
```

`suggested_owners` is used only by C4 (at most 10). Every channel must return **every** candidate
it saw, including closed, news, fee-charging and doubtful ones. Nothing is dropped.

## Candidate fields

| Field | Rule |
|---|---|
| `name` | The programme name as the organiser writes it, including edition or cohort. |
| `owner` | The organiser or programme owner. |
| `programme_key` | A stable family key across editions: lower-case owner + programme, e.g. `saint-gobain wiin`. Use the same key every run. |
| `edition` | `2027`, `Cohort 5`, `Spring 2027`, or `unspecified`. |
| `new_cycle_evidence` | Fill this only when a programme seen before (in `history.json` `tracked`, or in its `applied` list from the team task sheet, D15) has a **new, currently open** edition. Quote what proves it (e.g. "2027 call page live, closes 2027-02-28"). |
| `team_sheet_row` | Optional (D15). The `row` of the `history.json` `applied` entry that is the same programme and opening. Set it whenever you recognise the programme on the team sheet, whatever its status; leave it out otherwise. |
| `kind` | `opportunity`, `news` (article or announcement without a live call → Tier 3 NEWS), `event` (see D12), or `tender` (tender, procurement or contract notice, RFP/RFQ/RFI, supplier registration or government "I&T wish" → Tier 3 TENDER, D14). Report tenders you see, but never as `opportunity`. |
| `url` | The official application or programme page. Use an aggregator only when no official page exists, and say so in `caveats`. **Never guess or construct a URL or domain.** Use only a URL you actually saw in a search result, an email or a fetched page. If none exists, use the URL of the page where you found the item, set F1 to `unknown` and explain in `caveats`. |
| `place`, `type`, `engagement_type`, `business_impact` | Short factual text: what is offered (pilot, funding, market access, award) and the commercial route. |
| `relevance` | Two or three **specific** sentences tying the organiser's problem or offer to a named viAct module (PPE, red zone, proximity, permit-to-work, fire/smoke, 5S, smart-site, viGent) and to the business route (pilot customer, reference, market entry). This becomes the tracker's "Relevance to viAct" column. |
| `deadline` | `YYYY-MM-DD` as shown on the official page or form, `Rolling applications` when explicitly rolling, otherwise `Deadline not confirmed`. Never infer it from a previous edition. |
| `deadline_note` | Time zone, time of day and where the date was read. |
| `expected_opening` | For closed programmes, the expected next opening with its basis. Leave it empty if unknown. |
| `lookalike` | The closest reference programme (Step 2), weighting RECENT WINS highest. |
| `channels` | Every channel that saw it. |
| `filters` | F1–F7, each `pass`, `fail` or `unknown`, judged on evidence only. F7 is `pass` unless the item is already in the tracker state; the engine checks that too. |
| `reason` | Required when any filter fails: the specific rule and evidence. |
| `caveats` | Required when anything is unverified: say exactly what to confirm on site. |
| `evidence` | At least one `{url, finding}`, paraphrased. Never paste private email text, form tokens or personal data. |
| `score_components` | Use only the allowed values: engagement 30/25/18/12, theme 25/15/5 (D16: 15 for an award, accelerator or competition with a category or track for AI, vision, safety, construction, industry, infrastructure or smart city), geography 20/12/6, verification 15/7, effort 10/5 (0 only when nothing applies). |

## Coverage

Write one coverage row per source, programme owner, platform or query actually attempted, not one
row per channel. Status is `checked`, `partial` (read, but not fully: paging, JavaScript or login
walls), `inaccessible` (blocked, 403, JavaScript-only, removed), or `not-worked` (not attempted,
with the reason). A run in which any channel has no `checked` or `partial` row cannot be published.

## Tiers (computed by the engine; do not set them yourself)

- **Tier 1:** passes F1–F7, fully verified, score ≥ 70.
- **Tier 2:** passes all filters and either scores 50–69 or has one unverified detail (deadline, eligibility or fee).
- **Tier 3:** fails a filter, or NEWS, LOW-SCORE or UNVERIFIED.
- **Priority:** Critical (Tier 1, ≥ 85), High (other Tier 1) or Medium (Tier 2).
- **Timeline:** ⚡ < 14 days, ⏳ 14–30 days, 🗓 > 30 days.
