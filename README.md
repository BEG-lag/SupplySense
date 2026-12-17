<p align="center">
  <a href="https://pivotek.mx"><img src="assets/pivotek-logo.svg" alt="PIVOTEK" width="200"></a>
</p>

# SupplySense

<p><b>English</b> · <a href="README.es.md">Español</a></p>

**Mexican government tenders, next to what was already paid for the same thing.** Three
times a day SupplySense reads the calls for tender of 51 official sources (ComprasMX, CFE, PEMEX,
all 32 states, eight municipalities, autonomous bodies and the DOF) and matches them against
600,000+ awards: who won, at what price and for which buyer. Energy
and oil & gas is its featured vertical. Every record links to its official source.

**Site:** [beg-lag.github.io/SupplySense](https://beg-lag.github.io/SupplySense/) (in Spanish) ·
**Feed:** [`feed.xml`](https://beg-lag.github.io/SupplySense/data/feed.xml) ·
**Sources:** [`docs/fuentes.md`](docs/fuentes.md)

## Contents

| # | Section | Status |
|---|---|---|
| 1 | [What it does](#1-what-it-does) | GREEN |
| 2 | [What it can and cannot do](#2-what-it-can-and-cannot-do) | AMBER |
| 3 | [Sources](#3-sources) | GREEN (state-funded purchases: AMBER) |
| 4 | [How it works](#4-how-it-works) | GREEN |
| 5 | [Data and privacy decisions](#5-data-and-privacy-decisions) | GREEN |
| 6 | [Run it locally](#6-run-it-locally) | GREEN |
| 7 | [Limits](#7-limits) | AMBER |
| 8 | [License and notice](#8-license-and-notice) | GREEN |

## 1. What it does

- **Search open tenders** by what you sell, filtering by sector, source, buyer, state,
  category and status. Filters live in the URL, so a search can be shared.
- **Tender detail**: clarification meeting, bid opening and award dates, buyer, link to the
  source and, unique to SupplySense, **what has been paid in its category** and **which similar
  procedures were already awarded, to whom and for how much**.
- **Prices by category** (36, in three groups: energy and oil & gas, health and general):
  percentiles (P5 to P95) of 600,000+ awards, yearly series, market
  concentration (HHI) and a comparator to place an amount. It does not claim a "probability of
  winning".
- **Winners, companies and buyers**: recent awards, each company's history and who each agency
  buys from.
- **Search by trade and by meaning**: "patrullas" (patrol cars) also finds vehicle tenders (the
  build's classification rules plus a synonym list), and semantically similar ones come from word
  vectors trained on ~530,000 procurement titles. The model is a file on the site itself and
  everything runs in the browser.
- **Legal frame and calendar** on every procedure: the law the source reports (and CFE's and
  PEMEX's own regimes, linked to [leyes-mx](https://github.com/BEG-lag/leyes-mx)), what the
  procedure type means and the clarification, opening and award dates. Not legal advice.
- **Pages per state and per trade**, each with its own title for sharing.
- **Saved searches and following** companies, buyers and tenders, only in the browser: no
  account, no email, no notifications; when you come back you see what changed.

## 2. What it can and cannot do

As of 2026-12-16. **Yes**: works today across the site. **Partly**: works, with the gaps
described. **No**: it does not, almost always by design.

| Capability | Can it? | Detail |
|---|---|---|
| See today's open tenders in one place | Yes | About 2,200 from 51 official sources: federal, all 32 states, eight municipalities, autonomous bodies and the DOF. Updated three times a day |
| Search by what you sell, not only the exact word | Yes | By trade and by meaning, accent-insensitive, in the browser |
| Know what was paid before for the same thing | Yes | Percentiles for 36 categories from 629,000 awards with an amount, and a comparator to place your price |
| See what that buyer bought before and who won | Yes | On every open tender, when there is a precedent and the source publishes the winner |
| Company and buyer profiles | Yes | About 90,000 companies with history and 2,800 buyers |
| Follow searches, companies, buyers and tenders | Yes | In the browser, no account: "new since yesterday" filter, Atom feeds and .ics calendar |
| Go to the official source | Yes | Every record links to its source, and the "Sources and method" page states each one's limits |
| Legal frame and calendar note | Yes | Applicable law, procedure type and key dates; informative, not legal advice |
| Use it for free and inspect how it works | Yes | No account or payment, with open source code in this repository |
| Status of each procedure | Partly | Official in ComprasMX, CFE and the portals that publish it; elsewhere estimated from dates and flagged with an asterisk |
| Clarification, opening and award dates | Partly | Missing when the source only has them in scanned PDFs (Michoacán, Morelos) |
| Winner and amount | Partly | From ComprasMX, CFE, Chihuahua, Tabasco and Nuevo León's auctions; almost no state or municipal portal publishes them as data |
| State purchases with state funds | Partly | All 32 states have a source, with gaps: Jalisco without Guadalajara, Tlaxcala only its judiciary, Quintana Roo up to 2024, Coahuila and Tamaulipas only through their official gazette |
| Municipalities | Partly | Eight with their own portal (Zapopan, Tlajomulco, SEAPAL Vallarta, San Pedro Garza García, Puebla, Tijuana, León and Saltillo); the rest only when they spend federal funds or publish in the DOF or a state gazette |
| Sources that block GitHub | Partly | Sonora, Guanajuato, Michoacán, State of Mexico, Oaxaca and the federal judiciary reject or ignore GitHub's servers: the last good data is kept and their open tenders expire with age |
| Invitations and direct awards | Partly | Yes in ComprasMX and in portals that publish them; many states only publish tenders |
| DOF tender notices | Partly | Read for bodies outside ComprasMX; some formats (Chamber of Deputies, Senate) are not parsed yet |
| Email, WhatsApp or push alerts | No | By design: no accounts and no personal data. Saved searches, feeds and calendar instead |
| Estimated value of an open tender | No | No source publishes it before the award |
| Directory or contacts of officials | No | By design: no personal data of public officials is stored |
| Submit bids or publish a tender | No | It is a search tool: you bid on each buyer's official portal |
| Read portals behind CAPTCHA, mandatory sign-up or blocks | No | Never bypassed by design (TEPJF, Senate, Mérida, among others); what they publish in the DOF may appear that way |
| Compute a "probability of winning" | No | No data supports it; prices and precedents are shown instead |
| Legal advice | No | Legal notes are informative; check the call and the competent authority |

## 3. Sources

| Source | Status | What it adds |
|---|---|---|
| CFE, Micrositio de Concursos | GREEN | ~115,000 procedures since 2015 with status, winner and amount; opening and award dates for open ones |
| PEMEX, open tenders | GREEN | ~12,000 notices by segment; PEMEX publishes no deadline, amount or winner |
| ComprasMX open data | GREEN | Every procedure (~180,000) and contract (~220,000) since 2025 of the federal government, and of states and municipalities spending federal funds, plus the CompraNet 2023 and 2024 archive (~200,000 procedures with 312,000 contracts) |
| FIX exchange rate | GREEN | From [indicadores-mx](https://github.com/BEG-lag/indicadores-mx), for USD contracts |
| Jalisco, state purchases | GREEN | Calls from the state purchasing portal, with clarification, opening and award dates |
| Mexico City, Concurso Digital | GREEN | Calls from local agencies, with dates; status estimated from dates |
| Campeche, SAFIN | AMBER | State tenders read from each call's PDF; health, public works and municipalities still missing |
| Guanajuato, transparency portal | GREEN | State tenders since 2021; dates read from the call PDF (even inside a ZIP, fetching only that file with HTTP ranges) |
| Nuevo León, reverse auctions | GREEN | Base price, winner, best offer and bidders for each auction since 2016 |
| Banco de México | GREEN | Tenders and invitations since 2021 with the date of every stage |
| Federal Judiciary (OAJ) | GREEN | Calls from its materials and facilities areas; it also buys for the Supreme Court |
| DOF, tender notices | AMBER | Public tender summaries from bodies outside ComprasMX (universities, INE, Congress, states, cities) |
| Tabasco, Compranet 3.0 | AMBER | Official status, call PDF (OCR) and contracts with supplier and amount |
| State of Mexico, COMPRAMEX | AMBER | Central government with official status; agencies and municipalities only when the row carries the purchase object. About 24 requests a day: the site blocks by volume |
| Chihuahua, Puebla, Oaxaca, Durango, Zacatecas, Colima, Baja California Sur, Baja California, Yucatán | GREEN | State procurement portals; Chihuahua adds contracts with supplier and amount |
| Sonora, CompraNet Sonora | GREEN | State and municipal tenders and direct awards since April 2024, with official status; winner and amount only in scanned minutes |
| Michoacán | AMBER | List with buyer and object; no dates (scanned PDFs) |
| Sinaloa, CompraNet Sinaloa | AMBER | About 78 state agencies, city halls and water boards since 2012; stage from the published minutes |
| Hidalgo, public works (SIPDUS) | GREEN | State public works since 2018 with object, bid-document sale and minutes |
| Hidalgo, central purchasing office (SIOM) | GREEN | About a thousand tenders a year with minutes; object, requesting area and dates from the call PDF |
| Morelos, Finance and Administration | AMBER | State tenders, invitations and direct awards of the year; dates only in scanned PDFs |
| Chiapas, central purchasing and SEINFRA | AMBER | Public and restricted tenders since 2021 (budget line only) and public works with object and dates |
| San Luis Potosí, official gazette | AMBER | State and municipal calls since 2024; the object comes from the PDF when it has text |
| Zapopan, supplier portal | GREEN | Municipal tenders, active and since 2017 (~8,000), with dates and terms; the description is the budget line |
| SEAPAL Vallarta | GREEN | Tenders of Puerto Vallarta's water utility, active and expired since 2020, with the call |
| San Pedro Garza García, Tlajomulco, Puebla, Tijuana, León and Saltillo | GREEN / AMBER | Tender portals of six large municipalities, since 2025 or 2026; dates come from the terms or calls when they have text |
| CESPT Tijuana | AMBER | Tijuana water utility's own tenders and invitations since 2025, with minutes |
| CDMX judiciary, CNDH and INE | AMBER | Tenders on their own sites; for current ones, clarification and opening dates come from the call when it has text |
| Aguascalientes, Nayarit, Tlaxcala, Querétaro, Coahuila, Tamaulipas, Veracruz, Guerrero and Quintana Roo | AMBER | Procurement portals or, where the portal is blocked, the state official gazette; Quintana Roo only up to 2024 and Tlaxcala only the judiciary |
| TEPJF | RED | Anti-bot CAPTCHA (not bypassed); what it publishes in the DOF does appear |

Endpoints, formats and quirks are documented in [`docs/fuentes.md`](docs/fuentes.md) (Spanish).

## 4. How it works

```
GitHub Actions (06:30, 12:30 and 18:30 Mexico City; at most once every 5 hours)
  → supplysense update   reads the 51 sources and FIX, each source isolated
  → data/*.jsonl         CFE, PEMEX, portals and DOF, monthly, git-versioned
  → data/vistos/*.tsv    ComprasMX: only when each record was first seen (files live in cache)
  → supplysense build    rules, unified state names, DuckDB percentiles
  → web/public/data      JSON for the site and Atom feeds
  → Vite + React         static site on GitHub Pages
```

- **No server or online database.** The site is static: no login, API or keys to protect.
- **Isolated sources with a brake.** A failing source keeps its last good data; a response with
  less than 70% of the stored records is rejected. A source that is
  down shows on the Sources page; it does not mark the run as failed.
- **Readable rules.** Sector buyers, context words, categories, statuses and manual corrections
  live in [`reglas/`](reglas/) as CSV and are applied at build time, so changing a rule never
  requires re-downloading.
- **Tests.** `pytest` for sources (fixtures), normalization, rules, storage, build and the real
  dataset; `vitest` for dates, search and percentiles on the site; `ruff` in CI.

## 5. Data and privacy decisions

- **Winners** are public by law and shown as the source publishes them.
- **RFC (tax ID)** is shown only for companies. An individual's RFC encodes their birth date and
  is never stored; generic RFCs for foreign suppliers are never used as keys.
- **Public officials**: the name and email of the official operating each notice (ComprasMX) and
  PEMEX's contact are not stored.
- **Estimated statuses** are flagged with an asterisk: a PEMEX notice is treated as open for 30
  days, and a "current" CFE tender whose bid opening already passed is shown as under evaluation.
- **Outlier amounts** (above the category's P99 or below MXN 10,000) are excluded from prices. USD
  contracts are converted with the FIX rate of the signing date.

## 6. Run it locally

```bash
uv sync
uv run supplysense update          # reads the sources (about 2 minutes)
uv run supplysense build           # writes web/public/data
cd web && npm install && npm run dev
```

Tests: `uv run pytest`, `uv run ruff check .`, `cd web && npm test`.

## 7. Limits

- Category classification is keyword-based: a guide, not ground truth.
- A CFE amount is per procedure and may cover several line items or winners.
- ComprasMX covers 2025 onward and CompraNet 2023 and 2024 (only contracts survive for those two years, so deserted or cancelled tenders are missing); the longest price history is CFE's (since 2015).
- The build reads ~560,000 procedures: about 7 minutes and 3.5 GB of memory.
- The 30-day "open" window for PEMEX is an assumption; confirm dates in SISCeP.

## 8. License and notice

Code under the [MIT](LICENSE) license. Data is public information from CFE, PEMEX and Mexico's
Ministry for Anti-Corruption and Good Government (ComprasMX), cited with its source.

This project is not legal or tax advice. Before bidding, check the terms, dates and
requirements at the official source.

Made by [Benjamín Esponda García](https://pivotek.mx).
