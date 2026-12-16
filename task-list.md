# Kosh: task list, 15 December 2026

## Design prototype (Desktop\kosh 2), done today

### Setup
- [x] Read the Kosh project overview PDF (user and admin panels, specialist agents, roles, PII masking, audited access)
- [x] Created the `kosh 2` folder on the Desktop
- [x] Built an interactive HTML prototype in one file: `index.html` (no build step, opens in any browser)
- [x] Wrote a README, including how to bring the screens into Figma with the html.to.design plugin

### Screens
- [x] User panel: Overview, Ask Kosh, Portfolio, Tax, Cash flow, Goals and SIPs, Loans, Documents, Reports, Privacy and consent
- [x] Admin panel: Activity, Knowledge library, Agent runs, Ingestion, Access and roles, Rules and assumptions, Integrations and PII
- [x] Design system page: colours, type, components

### Working features
- [x] Ask Kosh chat: routes each question to only the specialists it needs, shows the run steps, cites sources
- [x] Every figure opens its source (document, calculation or reference) in a side drawer
- [x] Real calculations: EMI and amortisation, step-up SIP projections, the SIP needed to close a goal gap, old vs new tax regime
- [x] Interactive pieces: tax sliders, goal what-if sliders, add a goal, loan prepayment, document upload pipeline, admin approvals, retries, role changes, audited access grant, settings toggles

### Look and motion
- [x] Redesign 1: dark theme with animation, modelled on Groww and Investopedia
- [x] Redesign 2: black and red (kept as `kosh-black-red.html`)
- [x] Redesign 3: light mint, ink-black and lavender, from the Semrush reference
- [x] Black accents: sidebar, market ticker, net-worth card
- [x] Animations: page entrances, count-up numbers, charts that draw themselves, goal rings, scrolling market ticker
- [x] Works on phones (checked at 390 px wide), and respects the reduced-motion setting

### First-time user tutorial and more interactivity
- [x] Sign-in and create-account screen with form checks and a password Show button
- [x] "Explore with a demo account" for a quick look
- [x] 4-step first-time setup: name, goals, documents, data consent
- [x] 10-step spotlight tour of the overview, ending with the user's first question
- [x] Alerts menu (bell) with unread dot, mark all as read, and links to the right page
- [x] Help menu: replay the tour, redo setup, keyboard shortcuts, sign out
- [x] Keyboard shortcuts: `/` to ask, `?` for the list, `G` then a letter to jump between pages
- [x] Progress saved in the browser, so the tutorial shows only once ("Reset the demo" brings it back)
- [x] Tested: create account → setup → tour → first answer on desktop and phone; all 18 pages load without errors

## Backend (C:\Kosh\backend), changed 13–14 Dec, not committed yet

These changes were already in the repository. This session only read and tested them.

### Document service: spreadsheets are now searchable
- [x] CSV and XLSX files are turned into searchable text, in blocks of up to 40 rows. Each block repeats the header row and keeps the sheet name and row numbers, so answers can say where a figure came from
- [x] Limits keep large files within what the retrieval service accepts (12,000 characters a block, up to 1,900 blocks, 1,000 characters a cell)
- [x] Clear reasons when a file can't be searched: a scanned PDF, an old .xls ("save it as .xlsx or .csv"), or a sheet that is too large
- [x] Tests added for the spreadsheet indexing, and existing tests updated

### Market-data service: fund houses
- [x] The AMFI NAV file parser reads columns by header name, so AMFI's new Plan and Option columns no longer shift the values
- [x] Fund house (AMC) names are read from the file and stored in a new `fund_houses` table
- [x] New endpoint `GET /api/v1/fund-houses?q=` to search fund houses
- [x] Scheme search ignores the words "Mutual" and "Fund", so "HDFC Mutual Fund" still finds HDFC schemes
- [x] Tests added for the new file format, fund houses and search

### AI service: fund house questions
- [x] Questions about who runs, owns or invests in a fund house go to the documents agent, not the NAV lookup
- [x] A NAV request for a fund house now says "this is a fund house, not a scheme" rather than "not found"
- [x] "Fund house", "AMC", "fund manager" and "investor" count as in-scope money topics
- [x] When the documents don't cover a question, the answer suggests checking the Documents page for files that couldn't be searched
- [x] New eval questions and tests

### Test results (run today)
- [x] market-data: 6 passed
- [x] document: 36 passed
- [x] ai: 162 passed

## Open items
- [ ] Commit the backend changes (20 files, about 370 lines added)
- [ ] Check "What is the NAV of HDFC Mutual Fund?" end to end. Scheme search now ignores "Mutual Fund" and returns HDFC schemes, so the "this is a fund house" reply may never appear. The AI test uses a mock that returns no schemes, so it doesn't catch this.
- [ ] Show the new "can't be searched" reasons on the Documents page in the real React frontend
- [ ] Bring the prototype's screens into Figma (steps in README.md)
