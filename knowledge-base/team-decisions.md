# Team decisions that adapt the reference

`Opportunity_Scout_Reference.md` stays authoritative for WHO viAct is, the channels C1–C6, the
programme owners, reference programmes, search queries, filters F1–F7, tiers and scoring. The
decisions below change only output, storage, scheduling and cloud execution. If a decision and the
reference conflict, the decision wins **only** on the point it names.

| # | Decision (approved 2026-12-16) | Replaces in the reference |
|---|---|---|
| D1 | **Fresh tracker.** The existing master sheet "viAct BD Intelligence" is **not** used for de-duplication. Dedup (F7) is against this agent's own persistent state only, so the tracker starts empty with the first production run. | Step 1 DEDUP list; F7 "see Step 1" |
| D2 | The master sheet **is still read (read-only)** for LEARNED RULES (Master Report P/Q/R), CALENDAR items (C6) and SIGNALS (C3). It is never written to by anyone or anything in this repository. | — (Step 1 otherwise unchanged) |
| D3 | **Output.** The production record is `viAct_Opportunity_Tracker.xlsx` in the Drive folder *viAct Opportunity Scout*: one worksheet with exactly `Name \| URL \| Relevance to viAct \| Deadline for submission`, Tier 1 and Tier 2 only, appended each production run. The 13 reference columns are kept in the *Scoring* tab of `viAct_Opportunity_Scout_Records.xlsx`. | Step 5A paste-ready table and "Do not write to the sheet; the team pastes the table in" |
| D4 | **Email.** One consolidated digest to marketing@viact.ai per scheduled run, subject in the reference format. It contains ACT NOW, the new four-column table, deadline updates, verification caveats, opening soon, Tier 3 one-liners, signals, portals, suggested owners and the coverage report, with the tracker attached and linked. Research Mode never emails. | Step 5B (content kept, delivery automated) |
| D5 | **Push notification** (Step 5C) is kept: count plus top 3, sent at the end of production runs when the tool is available. | — |
| D6 | **Network.** The cloud environment has *unrestricted* network access (approved 2026-12-16 after the dry run showed that no official page could be opened under limited access, so nothing could reach Tier 1). Web research uses WebSearch and WebFetch; when WebFetch fails or a page needs JavaScript or a bot check, agents read it with the pre-installed headless Chromium through `node scripts/fetch_page.js <url>` (read-only: it never clicks, types, submits or logs in). Pages neither can read are recorded as `partial` or `inaccessible` in coverage, never silently skipped. | C2 "Use Playwright/Chromium (pre-installed)" |
| D7 | **Supplementary Tier 3 codes** where the reference has a gap: `LOW-SCORE` (passes every filter but scores < 50) and `UNVERIFIED` (more than one of deadline / eligibility / fee unverified, or F1/F3/F5/F7 cannot be established). They are reported like any Tier 3 item. | Step 4 (gap only) |
| D8 | **Search years roll forward.** Where a query says `2026 OR 2027`, use the current and next calendar year at run time (keep the older year too while it is still current). | C5 query years |
| D9 | **Schedule.** Production runs Monday and Thursday 09:00 Asia/Kolkata. Run ID = the IST date. | "Scheduled Scout Mode" timing |
| D10 | **C1 Inbox** reads marketing@viact.ai through the Gmail connector. It works in sessions of that account (the scheduled task). In a teammate's Research session it is reported as `inaccessible` unless they have access to that mailbox. | C1 |
| D11 | **Investors and funds** are not opportunities (reference Step 2 note): classify as Tier 3 THEME with reason "Investor/fund — not an opportunity". | — |
| D12 | **Events** (conferences, expos) are in scope only when they host an application-based opportunity (startup zone, pitch competition, award, innovation challenge). Then `kind` = `event` and Source = "Events". Plain attendance or exhibiting is Tier 3 THEME. | — |
