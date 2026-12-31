# What the team applies for (D16 calibration)

Not verbatim: this file is derived from the team task sheet (D15, `applied_sheet_id` in
`config/drive.json`) as it stood on 2026-12-31. The live sheet is read every run into
`history.json` → `applied` (name, URL, status, deadline, assignee). Use the live list when it is
newer; this file explains the pattern and how to search for more of it.

## The pattern (114 rows, 47 marked Done on 2026-12-21; more since)

| Kind | Share | Examples the team applied for (Status `Done`) |
|---|---|---|
| **Awards** (free entry) | about 40% | NCE Awards, Ground Engineering Awards, ICPMA Awards, Construction Technology Awards (CTF, UAE), Arabian Construction Awards, STA Construction Technology Awards, IIRSM Risk Excellence Awards, SAFETY4SEA Europort Awards, Oil & Gas Middle East Awards, Manufacturing Excellence & Leadership Awards (BMA), Malaysia Technology Excellence Awards (Asian Business Review), The National AI Awards (UK), International AI Awards, AI Innovation Awards (AI Leaders Council), IESE Awards, Innovation Zero Awards, Government Innovation Awards (GovInsider), Digital Prosperity Awards (DCO), WSIS Prizes, WRI Ross Center Prize for Cities, Sharjah Entrepreneurship Awards |
| **Accelerators and cohorts** | about 30% | Saudi ConTech Accelerator, The Ignition AI Accelerator, SPARK Sharjah Industrial AI Accelerator (SRTIP), Omantel Accelerator, AppWorks Accelerator, Wistron Accelerator, ORLEN Skylight, Rio Tinto × Founders Factory, QSTP scale-ups, KAUST ScaleX, Osaka Springboard, HTX Dimension X (Hatch), Intelak Hub, PortXL, Energy Tech Challengers, ITU ARI Teknokent × Plug and Play, GEAR CoLab, Hub71 Sandbox, OPENTOP |
| **Open-innovation and corporate challenges** | about 20% | CapitaLand Sustainability X Challenge, Tokyo TIB Open Innovation, Shutoko, OSK BIG (Cradle), InnoCentive challenges, TAQA and KLM portals (Leading Edge Only), Edison venture client, Eramet OpenMine, Tüpraş Startup Challenge, IndX, Innovation World Cup, Airports for Innovation, The Innovation Terminal, Combient Foundry |
| **Startup and AI competitions** | about 10% | Entrepreneurship World Cup, Hello Tomorrow Challenge, Saudi Makes Future AI Startup Competition, Hong Kong AI Agent Challenge, Call Startup AI 4 Future (WeMakeFuture), SEF Startup Showcase, JUMPSTARTER, Smart Cities Two-Step Challenge |

Winner packages (D17): the team applied for the Malaysia Technology Excellence Awards, which are
free to enter but sell winners a package from US$9,900. Such awards pass with a caveat naming the
package; entry or participation fees still fail.

Status `Paid` (International Safety Awards, AI Excellence by Business Intelligence Group) means the
team found a fee and did not apply: the reference's F4 is correct and stays strict.
Status `End` means the team looked at it and the window ended or they decided against it.

## What this means for filters (D16)

- A general **AI, technology or industry award** is in scope when viAct can enter as a
  technology company in a category (AI, computer vision, innovation, safety, construction,
  engineering, manufacturing, oil & gas, maritime, smart city, government innovation). It is not
  "generic" in the F3 sense. Theme score 15 when a category fits, otherwise 5.
- A **growth-stage accelerator or cohort** in AI, deep tech, industry, B2B or smart cities is in
  scope without a named corporate challenge.
- An **AI or startup pitch competition** is in scope unless it is fee-based (exhibitor pod, paid
  pass), investor-only (D11) or early-stage-only (F2).
- **In-person phases** in HK, UAE, KSA, Qatar, Oman, Bahrain, Kuwait, Singapore, Malaysia or Japan
  are a caveat, not a TRAVEL fail.

## C6-d: sibling search (one slice every run)

For every row in `history.json` → `applied` (any status except `Paid`):

1. **Same organiser, other programmes.** Open the organiser's site and list every other award
   category, challenge, cohort or call open now or opening within 60 days. Examples: the other
   EMAP awards next to NCE and GE (Construction News, Building, New Civil Engineer specials), the
   other Asian Business Review country awards (Singapore, Hong Kong, Indonesia, Thailand, Vietnam,
   Philippines Technology Excellence Awards), other ITP Media / Arabian awards (Construction Week,
   Oil & Gas ME, Facilities Management ME, Logistics ME), BMA Conventions awards, GovInsider awards,
   other SAFETY4SEA awards, other Plug and Play verticals, other Leading Edge Only or Wazoku /
   InnoCentive corporate portals, other eiicon AUBA programmes, other Sharjah (Sheraa, SRTIP, SEF)
   and Saudi (MCIT, Monsha'at, KAUST) calls.
2. **Next edition.** If the row's opening has closed, find the next edition and report it as
   NOT-OPEN with `expected_opening`, or as a candidate with `new_cycle_evidence` if it is open now
   and the applied row's dated deadline has passed (D15).
3. **Same family elsewhere.** Search for programmes of the same kind in viAct's markets: the same
   award type in another country, the same accelerator type in another GCC or ASEAN country.

Report every candidate, including ones already on the sheet (the engine skips those as APPLIED).

## Extra C5 queries (English; add the current and next year per D8)

- `"AI awards" 2027 ("entries open" OR "nominations open" OR "submit your entry")`
- `"technology excellence awards" 2027 (Singapore OR Malaysia OR "Hong Kong" OR UAE OR Saudi)`
- `("construction awards" OR "engineering awards" OR "infrastructure awards") 2027 "entries open" "free"`
- `("safety awards" OR "risk awards" OR "health and safety awards") 2027 "free to enter"`
- `("manufacturing awards" OR "industry 4.0 awards" OR "smart factory awards") 2027 entries open`
- `("oil and gas awards" OR "energy awards" OR "maritime awards" OR "port awards") 2027 nominations`
- `("smart city awards" OR "government innovation awards" OR "digital awards") 2027 nominations open`
- `("AI startup competition" OR "AI challenge" OR "startup competition") 2027 apply (GCC OR Asia OR global)`
- `("scale-up programme" OR "scaleup program" OR "growth accelerator") AI 2027 "applications open"`
- `("deep tech" OR "deeptech") (accelerator OR challenge OR competition) 2027 "applications open"`
- `("market access programme" OR "landing pad" OR "soft landing") AI startups 2027 apply`
