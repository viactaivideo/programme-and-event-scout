Invoke the viact-opportunity-intelligence-agent skill in Scheduled Scout Mode (v3 — maximum recall) and run the full pipeline end-to-end.



GOAL: surface EVERY open external opportunity that viAct could act on — awards, competitions, cohorts, accelerators, corporate pilot / open-innovation challenges, venture-client programs, government initiatives, testbeds, sandboxes and landing pads. There is NO maximum and NO minimum count. Do not stop at a number; stop only when every channel below has been worked through. Nothing found is silently dropped: every candidate ends up in Tier 1, Tier 2 or Tier 3 of the output.



Use parallel subagents (one per channel group) and give each one this full prompt section for its channel plus the WHO / FILTERS / DEDUP sections. Each subagent must return every candidate it saw, not only the ones it thinks qualify.



\== WHO viAct IS == Series-A scale-up, founded \~2016, TRL-9. Deployed AI computer vision for workplace safety & operations: PPE, red zones, plant/vehicle proximity, permit-to-work, fire/smoke, 5S/compliance, smart-site monitoring, GenAI co-pilot viGent. Entities in Hong Kong (HQ), UAE, KSA, Singapore, Malaysia. Industries: construction, manufacturing, energy/utilities, oil & gas, logistics/warehousing, ports, airports, mining, real estate/facilities, public safety.



\== STEP 1: READ THE MASTER SHEET (read-only) == Sheet: https\://docs.google.com/spreadsheets/d/1ww7CeAhKTbvSlC0RiW7iSGeJdS4YDVLnvdGTOo5MPw8 — download as xlsx.



DEDUP list: every program name and link in Master Report, Programs & Awards, Events, Wishlist, Master Report Archive. A news article about a company is NOT a duplicate of a new challenge from that company. A NEW CYCLE/EDITION of a program whose previous edition is in the sheet is NOT a duplicate if its application is open now — include it, labelled "NEW CYCLE".

LEARNED RULES: Master Report columns P (Status), Q (Passed to), R (Remarks). Every Rejected/Skip remark is a rule.

CALENDAR: collect every item with Status = Monitor, every "Closed / next cycle" remark, and the Wishlist "Next Cycle Estimate" column. These are checked in Channel C6.

SIGNALS: collect every news-type row about a corporate/developer/utility partnering with an innovation hub, launching an innovation lab, CVC, venture-client or startup program. These are checked in Channel C3.

\== STEP 2: REFERENCE PROFILE (what "good" looks like) == Match every candidate to the closest example below and write it in the Remark as "Lookalike: ". Weight the RECENT WINS highest. RECENT WINS (2025–26, highest weight): Saudi ConTech Accelerator, Safetytech Accelerator, KAUST Taqadam, BEAMP (SG BCA), HTX Dimension X, Aichi Landing Pad (Agorize), Deep Tech Tokyo, Osaka Springboard, Thames Freeport Connectivity Lab, Cathay Accelerate (HKSTP), ORLEN Skylight, Enagás Science4industry, Turkish Airlines Terminal, Nestlé Vietnam AI Reinvention (BeyondPilot), Coca-Cola HBC (Leading Edge Only), Iveco Beyond Lab, Italgas, NTT Startup Challenge, Saint-Gobain (WIIN), Mota-Engil Audacious, Hitachi LANDCROS, PortXL, Energy Tech Challengers, Ignition AI, Big 5 Startup City, MBRIF, NeoCity, SpinLab, 1337 VentureX, Airports for Innovation, Dubai AI Sandbox, DHL Warehouse of Innovation, Azal Doha, Maersk Growth, Innovo Labs Innovation Challenge (Typeform via LinkedIn). CORPORATE PILOT CHALLENGES: FS Italiane Safety Innovation Challenge, Sandvik Startup Challenge, Budimex Acceleration Program, BIND 4.0, TechFounders × Wieland, Kajima The GEAR open innovation, Baker Hughes Energy Ideas, Aeroporti di Roma, EllisDon ConTech, CRH Ventures Roads of the Future, Suffolk Boost, Taronga Asset Impact, Swiss Prime Site, JLL Spark, MetaProp, Vedanta Spark, Savola Yumnak. GOVERNMENT / ECOSYSTEM: TASMU Accelerator, ASAC (form.gov.sg), The Garage / Garage Plus, KSA Labs, KAUST ScaleX, Oxagon/NEOM accelerators, Vibes AlUla, Sheraa, startAD, Dubai Founders HQ, Sandbox by Oraseya, Stars of Science, UAE National Incubator Network. BIG TECH: NVIDIA, Google AI First, AWS GenAI Accelerator, Huawei Cloud Startup, IBM Hyper Protect. AWARDS: WEF Frontier Minds, Construction Week Awards KSA, BuiltWorlds lists, PropertyNews, Real Estate Excellence. Note: investors/funds (angel groups, VCs) are NOT opportunities — skip them.



\== STEP 3: DISCOVERY CHANNELS (work ALL of them) ==



C1. INBOX. Search Gmail (marketing\@viact.ai), last 14 days: label:opportunity-leads; emails from innovation hubs, accelerators and platforms; Google Alerts; any email containing typeform.com, jotform, forms.gle, form.gov.sg, acceleratorapp, agorize, "innovation challenge", "call for startups", "call for solutions", "open call", "pilot", "PoC", "cohort", "applications open", "nominations open". Open every link. Typeform/Jotform/Google Forms are usually noindexed — fetch the form HTML directly and read title, description, eligibility questions and any deadline.



C2. SOURCE SWEEP — read every live listing in full (not just search results). Use Playwright/Chromium (pre-installed) for JavaScript pages. Record every source you could not read. Platforms/APIs: Leading Edge Only (/api/v1/networks/challenges and /api/v1/networks/portals), Agorize public challenge API + corporate subdomains, InnoCentive/Wazoku, Innoget, Ennomotive, NineSigma, WIIN (wiin.io), BeyondPilot, Plug and Play challenge offerings, EPRI Brightidea, matchbox.pt, Startup Portugal, F6S, b2match, Submittable, acceleratorapp.co, Vilcap, Venturelab, TechFounders, Startup Wise Guys, Unearthed, Hello Tomorrow, FundingBox, Innovate UK Business Connect iX, Sellafield Game Changers, Tata InnoVerse, Port Innovators Network, Opentop Valencia, HK EMSD E&M InnoPortal, Cradle (BIG / myopeninnovation), innovation-challenge.sg, Enterprise SG OIN, IMDA OIP, HKSTP, Cyberport, SGInnovate, in5, Hub71, Dubai PropTech Hub, Sandbox Dubai, Dubai Future Foundation, DEWA, SRTIP, KAUST, Monsha'at, SDAIA, MoMAH, NEOM, RDIA, QSTP/QRDI, MRANTI, MDEC, NAR REACH (all regions), Safetytech Accelerator, Free Electrons, MassChallenge, Plug and Play APAC/ME. Japanese local-government testbeds: Fukuoka, Kyoto, Kobe, Yokohama, Osaka, Tokyo (Tokyo Bay eSG, UPGRADE with TOKYO), Aichi, Sendai, Hiroshima, Hamamatsu, MLIT.



C3. SIGNALS. For every company in the SIGNALS list from Step 1 and every new partnership announcement found this run, check its newsroom, innovation page and public LinkedIn posts for a live call.



C4. PRIORITY PROGRAM OWNERS (curated, top quality). These organisations run recurring startup/scale-up programs that have matched viAct before. Every run, open each one's own program page (and its LinkedIn posts) and report any call that is open now or opening within 60 days. Do NOT search random peer companies; quality over breadth. At the end of each run, propose up to 10 NEW program owners of the same quality (a named, recurring program for scale-ups with pilots, awards or market access) under "Suggested program owners" in the output, so the team can approve them into this list. Built environment & construction: The GEAR by Kajima (Singapore open-innovation hub) · Cemex Ventures (Construction Startup Competition / Built Environment calls, with Saint-Gobain, Hilti, Leonard, Caterpillar) · Saint-Gobain (NOVA external venturing, WIIN calls) · Innovo Group (Innovo Labs Innovation Challenge, Dubai) · Leonard by VINCI (Scale/Pilot tracks, not Seed) · Mota-Engil AUDACIOUS · Acciona I'MNOVATION · Sacyr iChallenges · Budimex Acceleration Program · Bouygues Construction (VivaTech challenges) · Skanska / PropTech Sweden Championship · Holcim MAQER · CRH Ventures · EllisDon ConTech · Suffolk Boost · Samsung C&T Futurescape · Hyundai E&C H-Safe · Daewoo E&C Hyper Safety & AI · Takenaka / Obayashi / Shimizu open innovation · Gammon Digital-G · ROSHN (Hackathon / ROSHNEXT) · NEOM Oxagon · Dubai PropTech Hub (DIFC Global Landing Pad) · S P Setia AI & Proptech Innovation Challenge (Malaysia, with Antler Ibex) · HKHS × Cyberport PropTech PoC Programme (Hong Kong) · Korea MOLIT Smart Construction Challenge (safety-management track; confirm foreign entry). Awards & global recognition (free only): WEF (Technology Pioneers, Frontier Minds, UpLink challenges) · WSA — World Summit Awards (UN WSIS-based digital innovation awards; national nominations) · BuiltWorlds lists · TT Club / ICHCA Innovation in Safety Award · ITU AI for Good Impact Awards · Edge AI & Vision Product of the Year · Intersec Awards · HKICT Awards · Construction Week / MEED awards (fee check) · Singapore WSH Council — WSH Awards / WSH Tech Awards (free; 'Video analytics' category; entered by end-user SMEs, so co-nominate viAct clients) · KSA National Council for OSH — GOSHATHON at the GOSH conference (check stage rules each edition). Energy, industrial & manufacturing: Baker Hughes Energy Ideas · ORLEN Skylight · Enagás Science4Industry · Free Electrons · Aramco Industrial AI Grand Challenges / Wa'ed · bp Collaboration Hub · Tüpraş Inowhatif · EGA Ramp-Up · Sandvik Startup Challenge · Hitachi (LANDCROS, Startup Challenge) · NTT Startup Challenge · Italgas · Iveco Beyond Lab · Coca-Cola HBC · Nestlé (BeyondPilot) · Stellantis Factory Booster · Galp Upcoming Energies — Startup the Future (no equity; funded pilot; 'Connected Safety & Risk Prevention' challenge; usually opens Nov, closes Feb). Ports, airports & logistics: Airports for Innovation (Call4Startups) · Turkish Airlines Terminal · Cathay Accelerate · Sofia Airport Innovation Terminal · DHL Warehouse of Innovation · Maersk Growth · PortXL · PIER71 Smart Port Challenge · Port Innovators Network · GXO Accelerator · DB mindbox · MTR Lab · Dubai RTA ScaleUp Mobility Accelerator (annual Jan–Feb cycle; safety focus) · Aena Ventures (funded airport pilots) · Etihad Rail Global Rail Innovation Award / Innovation Centre · Narita International Airport co-creation calls (AUBA platform; Japanese). Treat a closed program here as a CALENDAR item: record its expected next opening.



C5. SEARCH (accelerators + problem-based + form hosts + LinkedIn), English AND local languages. Run all of these, then follow every promising result: Accelerators & cohorts (always include the word "accelerator"): "accelerator" (construction OR contech OR proptech OR "built environment") "applications open" 2026 OR 2027 "accelerator" ("industrial AI" OR "computer vision" OR "video analytics" OR safetytech OR "workplace safety") apply 2027 "corporate accelerator" OR "scale-up accelerator" OR "scaleup program" (construction OR energy OR manufacturing OR logistics OR port OR airport) 2027 "accelerator" (GCC OR UAE OR Saudi OR Qatar OR Singapore OR Malaysia OR "Hong Kong" OR Japan OR Korea) (AI OR contech OR industrial) "applications open" "accelerator program" ("Series A" OR "growth stage" OR scaleup) (AI OR industrial OR construction) 2027 Problem-based: "call for solutions" ("worker safety" OR "site safety" OR PPE OR "health and safety") "innovation challenge" (construction OR safety OR "computer vision" OR "video analytics") 2026 OR 2027 "proof of concept" OR "pilot" ("computer vision" OR "AI camera" OR "video analytics") "apply" "open innovation" (construction OR warehouse OR terminal OR port OR airport OR plant OR refinery OR mine) apply 2027 Awards: ("nominations open" OR "entries open") (safety OR construction OR "AI" OR "smart city" OR "innovation") 2026 OR 2027 "free to enter" OR "no entry fee" LinkedIn & form hosts: site:linkedin.com/posts ("accelerator" OR "innovation challenge" OR "call for startups" OR "open call" OR "applications are open") (construction OR safety OR industrial OR port OR energy OR AI) "typeform.com" OR "jotform" OR "forms.gle" ("innovation challenge" OR "pilot" OR "accelerator") (construction OR safety OR industrial) Local languages (include the local word for accelerator): Japanese: アクセラレーター 募集 建設 AI / 実証実験 募集 AI カメラ 安全 / オープンイノベーション 募集 建設 安全 Arabic: مسرعة أعمال التسجيل مفتوح الذكاء الاصطناعي / برنامج تسريع الشركات الناشئة البناء / تحدي الابتكار السلامة Korean: 액셀러레이팅 모집 AI 건설 / 오픈이노베이션 공모 AI 안전 / 실증 지원 모집 건설 스타트업 Malay/Indonesian: program akselerator pendaftaran dibuka AI / cabaran inovasi terbuka keselamatan / tantangan inovasi terbuka keselamatan kerja Chinese (HK/SG/TW): 加速器 計劃 招募 人工智能 建造 / 創新挑戰 人工智能 安全 / 開放創新 徵集 方案



C6. CALENDAR. Check every CALENDAR item from Step 1 and every program in the reference profile for an edition open now or opening within 60 days.



\== STEP 4: CLASSIFY EVERY CANDIDATE (nothing is discarded) == Hard filters (reviewer rules): F1 Open now — live form/button or future close date on the official page/form. F2 Series-A/TRL-9 fit — not early-stage/pre-seed/student-only; no founded-after or <$X-raised caps excluding a 2016 company. F3 Theme — AI vision for safety, operations, compliance, inspection or monitoring in viAct's industries (not fintech, health, HR, decarbonisation-only, generic tech week). F4 Free end to end — ANY fee at ANY stage fails (late/admin fees, winner packages, mandatory tables, paid passes, fees after an early cutoff). F5 No multi-month relocation or heavy founder commitment abroad (flag \~2-week modules rather than fail). F6 No entity rule viAct can't meet (OK: HK/UAE/KSA/SG/MY); no GDPR/EU-entity-only; no US-only. F7 Not a duplicate (see Step 1).



TIER 1: passes all filters, fully verified, score >= 70. TIER 2: passes all filters but score 50–69, OR one detail unverified (deadline, eligibility or fee) — Remark starts "⚠ Confirm on site." and says exactly what is unverified. TIER 3: fails a filter. List it with the reason code (NOT-OPEN, EARLY-STAGE, THEME, FEE, TRAVEL, ENTITY, DUPLICATE, NEWS) and, for NOT-OPEN, the expected opening date.



Scoring (Master Score /100): Engagement route (30): pilot/PoC with named corporate or government owner 30; venture-client/testbed/sandbox 25; accelerator with corporate challenges 18; award/list/competition 12. Theme fit (25): named problem matches a viAct module 25; adjacent (inspection/ops/monitoring) 15; generic 5. Geography (20): UAE/KSA/Qatar/SG/MY/HK 20; JP/KR/UK/EU 12; elsewhere 6. Verification (15): deadline + eligibility + form verified 15; partial 7. Effort (10): online & English 10; local language or short travel 5. Never fabricate deadlines, eligibility or links.



\== STEP 5: OUTPUT == A) ONE paste-ready, TAB-separated table containing ALL Tier 1 and Tier 2 items, ranked by Master Score, with exactly these 13 columns (no Rank column): Name | Source | Place | Type | Date / Deadline | Master Score (/100) | Priority | Business Impact | Engagement Type | Owner | Timeline | Official Link | Remark



Source = "Programs & Awards" (or "Events" for events).

Priority: Tier 1 → Critical (>=85) / High; Tier 2 → Medium.

Timeline = "⚡ Urgent (<14 days)", "⏳ Upcoming (14–30 days)" or "🗓 Future (>30 days)".

Remark starts with "✅ Link verified — registration open." or "⚠ Confirm on site.", covers organiser, what's offered, fit for viAct, caveats, "Lookalike: ", "Found via: C1–C6", and ends with "· 🎯 Action: Apply before ". B) Email to marketing\@viact.ai, subject "[viAct Program Scout] [Day, Date] — [N] Opportunities Found (T1: x, T2: y)", containing:

ACT NOW (closing in <14 days)

The full table (paste-ready, tab-separated, in the plain-text body)

Tier 3 — filtered out, one line each with reason code

Opening soon (next 60 days) with expected dates

New signals (companies to watch), new always-open portals, and Suggested program owners (up to 10, for approval into C4)

Coverage report: every channel and source, items found per channel, and every source that could not be read and why If Gmail can only draft, create the draft and say so. C) Send a push notification summarising the count and the top 3 items. Do not write to the sheet; the team pastes the table in


