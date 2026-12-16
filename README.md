# Kosh 2: interactive UI design

Open `index.html` in Chrome or Edge (double-click it). Everything is in that one file and runs offline, though the IBM Plex fonts need an internet connection.

This version uses a light palette: white page, pale mint cards, ink-black pill buttons, lavender, violet and sage for data, a sample market ticker, and animated charts, count-up figures and goal rings. Earlier versions are kept as `kosh-light-v1.html` and `kosh-black-red.html`.

## What's inside

- **User panel** (10 screens): Overview, Ask Kosh, Portfolio, Tax, Cash flow, Goals and SIPs, Loans, Documents, Reports, Privacy and consent
- **Admin panel** (7 screens): Platform activity, Reference library, Agent runs, Ingestion jobs, Users and access, Rules and assumptions, Integrations and PII
- **Design system**: colours, type scale, components and principles (link at the bottom of the sidebar)

Use the User / Admin switch at the top of the sidebar to change panels.

## Things to try

- Click any figure with a dotted gold underline to see where it came from: a document, a calculation or an approved reference.
- Ask Kosh a question. The run strip shows which specialists ran and which were skipped. Try "What is my EMI on a 40 lakh loan at 8.5% for 20 years?" with your own numbers.
- Drag the sliders in Goals, Tax and Loans. The calculations are real.
- Drop a file on Documents to watch it go through classify, extract, validate, mask and index.
- In Admin, approve the pending tax rules, expand an agent run, retry a failed job or grant audited access.

All data is sample data for a made-up user. The tax slabs are illustrative.

## Getting it into Figma

Figma has no file format that can be written directly, so the design lives here as HTML. To make editable Figma layers:

1. Serve the folder locally, for example `python -m http.server 5477` in this folder.
2. In Figma, run the **html.to.design** plugin and import `http://localhost:5477/index.html#/u/overview`, then each other screen's address (`#/u/tax`, `#/a/runs`, `#/ds` and so on).

The Design system screen is the spec sheet for rebuilding components as Figma components.

## Sign-in and the first-time tutorial

The prototype now opens on a sign-in screen. Nothing typed there leaves the page, and passwords are never stored.

- **Create account** starts a first-time user through a 4-step setup (name, goals, documents, data consent), then a 10-step spotlight tour of the overview. The tour ends by asking a first question in Ask Kosh.
- **Explore with a demo account** skips setup for a returning user.
- **Reset the demo** (on the sign-in screen) clears saved progress so you can see the tutorial again.
- Help (the ? button, or your name at the bottom of the sidebar) has Replay the tour, Redo first-time setup, Keyboard shortcuts and Sign out.
- The bell shows alerts. Clicking one opens the page it is about.
- Shortcuts: `/` to ask, `?` for the list, `G` then `O`/`A`/`P`/`T`/`G`/`D`/`C`/`L` to jump to a page, arrow keys and `Esc` in the tour.

Progress is kept in this browser's localStorage under the key `kosh2`.
