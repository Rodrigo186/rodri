# Fund finder

Reference for Holdnote (`holdnote`). Follow `RULES.md`.

"Which ETFs track MSCI World?" "S&P 500 UCITS ETFs." "What else tracks the
same index as VUSA?" One index named, every UCITS fund that tracks it
listed in one table: costs, tracking, the dividend withholding the fund
itself pays, size and age. Each row comes from that fund's own documents.

**It never names a winner** (`RULES.md` rule 6). A list is not a ranking:
rows print in a fixed order that has nothing to do with any figure (Order,
below), every column prints for every row, and no row is marked. "Which is
the best MSCI World ETF?" gets the list; the choice is the user's.

The figures in the examples below are illustrative, not any fund's
documents; a run prints only what it fetched (rule 1).

## Trigger

One index named and the funds that track it asked for: "which ETFs track
X", "X ETFs", "funds that follow X", "UCITS funds on X", "every X tracker",
"best X ETF", "cheapest X ETF".

- **A fund named instead of an index** ("what else tracks the same index as
  VUSA?", "other funds on IWDA's index"): the
  index comes from that fund's own KID or factsheet first, stated in
  `METHOD`'s `Index:` line as resolved from it, and the finder runs on that
  index. The named fund is a row like any other, in its place in the order.
- **No index named** ("which ETF should I buy?", "best world ETF"): no
  finder. "World", "global", "US" and "Europe" are regions, not indexes;
  several indexes cover each, and they hold different companies. One line
  of prose says the finder needs one index, and gives up to four index names
  the request could mean (FTSE All-World, MSCI ACWI, MSCI World, for
  "world"), as general knowledge with no figures. The user picks.
- **Two or more indexes** ("S&P 500 and MSCI World ETFs"): one finder per
  index, each its own output.
- **Another share class of one fund** ("is there an Acc version of
  VUSA?") is a fund brief: Mode A's Identity names the fund's other
  classes, from its own documents, without listing every fund on the
  index.
- **Two named funds** are a Head-to-head; **what is in the index itself**
  ("what's in MSCI World") is Mode B. The `Next:` line offers both.
- **The user's holdings are never opened.** "Which ETFs track the same index
  as mine?" resolves "mine" by asking which fund, or from the fund the user
  names; no position, weight or amount of the user's prints.

## Which funds count

A row is one share class, by ISIN, of a fund that:

1. **is a UCITS ETF** — the KID or prospectus says UCITS, and it is
   exchange-traded. Index mutual funds and non-UCITS ETFs (a US-domiciled
   ETF) are `Not included`, reason `Not UCITS` or `Not exchange-traded`.
2. **tracks exactly the named index**, as its own KID or factsheet names
   it. Variants are different indexes and never stand in for one another
   (etf-brief → Mode B): MSCI World is not MSCI World IMI, MSCI World ESG
   Screened, MSCI World Equal Weighted or MSCI World Momentum; S&P 500 is
   not S&P 500 Equal Weight or S&P 500 ESG. A variant found during
   discovery goes to `Not included` with the index as its KID names it.
   Return versions of one index (net, gross, price) are the same index:
   a row whose KID names another return version than most is named on
   `METHOD`'s `Index:` line (`IE00… tracks the gross version`).
3. **is open.** A share class whose issuer has announced its closure,
   merger or delisting goes to `Not included` with the notice and its date.

**Share classes.** Acc and Dist classes of one fund are separate rows:
they are different instruments with different ISINs, under near-identical
names. Listings of one ISIN on several exchanges are one row. Currency-
hedged classes are left out by default and counted on `METHOD`'s
`Share classes:` line; "include hedged" adds them as rows, the hedge in the
`Class` cell (`Acc, EUR-hedged`).

**Replication is a column, not a filter.** A swap-based fund tracking the
index is a row like a physical one, its method in `Replication`, never
characterized as riskier or safer (etf-brief → Document handling).

## Discovery: finding the candidates

Discovery collects ISINs. It is never the source of a figure. Work down
this list and keep every candidate each step finds:

1. **The fund catalogue** — `templates/fund-catalog.md`: every row whose
   `Fund` names the index, and its `Also` share classes.
2. **Each issuer's own fund list** — the product finder or fund list on
   the issuer's site, searched for the index name: iShares, Vanguard,
   Amundi, Xtrackers (DWS), SPDR (State Street), Invesco, HSBC, UBS, and any
   other issuer a later step turns up. Every issuer searched, and the result
   (`n candidates`, `none`, `not reachable — reason`), is on `METHOD`'s
   `Discovery:` line.
3. **One ETF database, for discovery only** — justETF, extraETF or
   trackinsight, searched for the index: it lists funds from issuers the
   steps above missed. Its figures are never read for a cell. A candidate
   only it lists is briefed from its own documents like any other, or goes
   to `Not included` as `Not confirmed`.

**Without the browser** (`references/no-browser.md`): most issuers'
product finders are pages a fetch cannot run, so step 2 becomes one web
search per issuer for `<index> UCITS ETF <issuer> ISIN`, and step 3 is
read through WebFetch where the database answers it. The documents
themselves are fetched as no-browser.md routes them. `Discovery:` names
the route (`web search, browser down`).

Rule 9 applies in full: discovery can miss a fund, and the output says so.
`CONTEXT` → `Coverage` counts what was briefed; `METHOD`'s `Discovery:`
line names every issuer searched and every one not reachable. Never write
"all" or "every" about the result: the TL;DR says how many were found.

**Confirming a candidate.** Each candidate's KID or factsheet is fetched by
ISIN (etf-brief → Step 1), and its index name is read from it. The ISIN on
the document must be the ISIN on the row (etf-brief → Share class
verification). A candidate whose documents cannot be fetched is `Not
included`, reason `Not confirmed — no KID or factsheet retrieved`; its
figures are never filled in from the database that listed it.

## What each row reads

**The ledger first.** `python3 scripts/ledger.py lookup <ISIN>... --year
<YYYY>` prints, for every candidate it holds, the withholding and tracking
cells already measured from issuer documents (`ledger/README.md`), with their
working, document, printed pages and dates. Those cells print as the script
gives them and are never fetched again; a row whose reading is flagged
`stale` (more than 18 months after its fiscal year) is fetched afresh.
Only what the ledger lacks is read below. With no shell to run the script
(the phone, the web), the two CSV files in `ledger/` are read directly (the
`lines` column is quoted: it holds commas) and
the same arithmetic is done by hand — rate = withholding ÷ dividends to one
decimal, tracking = fund − index at the coarser precision — with both
addends in `PROOF`. A figure measured in this run is
offered on `Next:` as a ledger addition (`ledger/README.md` → Adding a row),
never written without the user asking; a user without push access to
the repo gets the pre-filled `Ledger reading` issue form
(`.github/ISSUE_TEMPLATE/ledger.yml`) as one link instead.

**At most 8 share classes are fetched per run**, beyond what the ledger
answers, in the table's order (Order, below). The rest go to `Not included`
as `Not briefed this run — say "continue"`; "continue" briefs the next 8,
from the same discovery, with no new search. Every share class costs a
factsheet and often a KID, and a list of 20 would spend a plan's limits on
one question. `Coverage` counts both.

Quick-brief depth (etf-brief → Mode A → Quick brief): the factsheet first,
the KID only for a figure the factsheet lacks, plus the fund's annual
report for the withholding cell. No full holdings files, no previous KID,
no scorecard — `Next:` offers a quick brief or a head-to-head on any row.

One footing for every row, as in a head-to-head:

- **Tracking difference: one period.** The column is the last full
  calendar year, named in its header (`Tracking difference 2025`), by the
  scorecard's definition (`references/buffett-scorecard.md` → Tracks its
  index). A fund whose documents give only a trailing year to another month
  end prints `Not available — factsheet gives 12 months to 2026-09-30 only`;
  two periods are never mixed in one column. A fund younger than the year
  prints `Not available — launched 2025-06-12`. A fiscal-year tracking
  figure from an annual report is another period, and never fills this
  column.
- **Precision.** Fund and index returns come from one document, at that
  document's precision, and the difference is printed at the coarser of
  the two. Where an issuer prints a figure at two decimals in one document
  and one in another, the two-decimal one is read (iShares: the factsheet
  PDF, not the product page). A one-decimal difference is named on
  `Tracking basis:`.
- **TER** from the KID or factsheet, share class matched; a 0.00% is
  re-verified (`SKILL.md` → Validation).
- **Dividend withholding** is the fund-level figure of etf-brief → Mode A →
  Dividend withholding: withholding tax ÷ gross dividend income, from the
  sub-fund's last audited annual report, its fiscal year in the cell
  (`15.0% (FY to 2026-06)`). It is the same for every share class of one
  sub-fund, so one report serves them all, and one umbrella report (an
  iShares plc, a Vanguard Funds plc) serves every sub-fund in it. A
  swap-based fund prints `Not comparable — swap-based`; a fund whose
  report shows no dividend income (a bond index) prints `Not applicable —
  no dividend income`; an annual report that could not be read prints
  `Not available — <reason>`. The cell is
  what the fund paid, never the user's own tax.
- **Fund size** is the fund's, in its base currency, with its as-of date
  (`USD 107,200m (2026-09-30)`), as Mode C's Comparison table prints it
  (`references/portfolio-view.md`). Sizes in two currencies are never
  converted, added or differenced.
- **Inception** is the share class's launch date, as the factsheet states
  it.

### Where each issuer's figures are (checked 2026-12-10)

Routes that worked on a live run, so a run starts at the right document
rather than searching. A route that fails prints `Not available — <route>
not reachable`, and the next run tries it again.

| Issuer | Calendar-year returns | Annual report | Lines read |
|---|---|---|---|
| iShares | factsheet PDF `…/gls-download/literature/fact-sheet/<ticker>-…-fund-fact-sheet-en-<cc>.pdf`, CALENDAR YEAR PERFORMANCE, two decimals (the product page prints one) | `blackrock.com/gls-download/literature/annual-report/<umbrella>-annual-report-en-<dd>-<mon>-<yy>.pdf` (`ishares-iii-plc-…-30-jun-26`, `ishares-plc-…-28-feb-26`) | Operating income note → `Dividend income`; Taxation note → `Non-reclaimable overseas income withholding tax`. The face income statement prints only Operating income and Taxation: never read the rate from those two |
| State Street SPDR | product page, calendar-year table: `Fund Net` against `Index` | `ssga.com/library-content/products/fund-docs/etfs/emea/1-GENERIC-EN-AR-IRISH-SPDR-I.pdf` (always the latest) | per-sub-fund Statement of Comprehensive Income → `Dividend income`, `Withholding tax on investment income` |
| Vanguard | factsheets on fund-docs.vanguard.com: the `…_INT_OFF_ETF_EN.pdf` and `…_CH_RET_<lang>.pdf` editions print calendar years (`01 Jan 2025 - 31 Dec 2025`, `01 jan 2025 - 31 déc 2025`); the `_NETH_` edition prints 12 months to the factsheet's month, which never fills the column | `fund-docs.vanguard.com/etf-annual-report.pdf` (always the latest, Vanguard Funds plc, year to 30 June; ~4 million characters, contents on the first read). A fetch's copy ends near printed page 877, before the notes (p. 974): the per-fund statements are reachable, Note 5 Taxation is not | per-fund Statement of Operations → `Dividend Income`, `Taxation`; Statement of Assets and Liabilities → net assets |
| HSBC | not mapped | `assetmanagement.hsbc.co.uk/api/v1/download/document/<isin, lower case>/gb/en/annual%20report` (HSBC ETFs PLC, year to 31 December) | per-sub-fund Statement of Comprehensive Income → `Dividend income`, `Withholding tax` (MSCI World: pp. 198–199) |
| Amundi | monthly factsheet PDF on amundietf.<cc>, calendar-year table (`Portafoglio`/`Portfolio` against `Indice`/`Index`). Its printed difference row (`Scostamento`, `Spread`) is worked from unrounded returns and can differ by 0.01 from the printed returns' difference: the ledger takes the returns | Amundi ETF ICAV: not mapped | — |
| Xtrackers | factsheet prints none ("Historical Performance (online)"): `Not available` without the browser | etf.dws.com → Reports and accounts; the issuer PDF and its copies (justETF, avl-investmentfonds) refused a fetch on 2026-12-10: browser route | — |
| UBS | the annual report's tracking-difference table, per share class, for the calendar year (UBS (Irl) ETF plc's year ends 31 December) | copies on swissfunddata.ch refused a fetch on 2026-12-10: browser route | tracking table; Statement of Comprehensive Income |
| Invesco | the factsheet PDF's `Calendar year performance (%)` table, ETF against Index (two decimals). etf.invesco.com serves it only through a script, so a fetch reads the issuer's copy on dokumenty.analizy.pl (`Fallbacks:` names it); the UK product page shows 12 months to May only | not mapped; its MSCI World and S&P 500 funds are swap-based, so their withholding is `Not comparable` anyway, but FTSE All-World is physical | — |
| Others | find the factsheet by ISIN | not mapped | — |

**What the ledger holds (2026-12-10).** Dividend withholding, latest
fiscal year, by fund name: HSBC MSCI World 12.0%, iShares Core MSCI World
12.1%, iShares MSCI World 12.2%, State Street SPDR ACWI IMI 12.7%, State
Street SPDR MSCI World 12.6%, Vanguard FTSE All-World 11.4%, Vanguard S&P
500 14.0%. `python3 scripts/ledger.py table` is the current list; this
line is not.

**Reading an umbrella report.** These run to 1,000 pages and four million
characters, more than one fetch returns. Take the sub-fund's page from the
contents, then jump to it: WebFetch reads 100,000 characters from an
`offset`, and these reports run 2,500 to 4,500 characters a printed page,
so offset ≈ (page − first page of the part read) × characters per page
plus that part's offset. Ask for the exact lines above, as printed, with
the printed page; a reply that names another page moves the next offset.
In the browser, the same pdf.js route as factsheets (`references/no-browser.md`).
Three or four reads find a sub-fund. Every page read goes in `PROOF`.

**Issuer documents on other sites.** An issuer's own document hosted
elsewhere — a factsheet or annual report copied to dokumenty.analizy.pl,
swissfunddata.ch or fww.info — may be read when the issuer's site does not
serve it, if its title, ISIN and date are the issuer's. `Fallbacks:` names
the host. A third party's own data page (justETF, extraETF, test.de,
finanzen.net) is never a document, whatever it copies.

## Order

Rows are sorted by `Issuer`, then `Fund`, then `ISIN`, A to Z. Never by
TER, size, tracking, withholding or any other figure: an order by a figure
puts one fund on top, and the top row of a list is read as the answer.
"Sort by TER" is answered with the same order and one `METHOD` line,
`Order: issuer A–Z; the list is never ordered by a figure (RULES.md rule 6)`.

## What it reports

Two tables, in this order — `Funds`, `Not included`. Both print on every
run; an empty one prints its single `None` row.

### 1. Funds

```
Funds (tracking MSCI World, 4 share classes)
| Issuer | Fund | ISIN | Class | Domicile | Replication | TER | Tracking difference 2025 | Dividend withholding | Fund size | Inception |
|---|---|---|---|---|---|---|---|---|---|---|
| Amundi | Amundi Core MSCI World | IE000BI8OT95 | Acc | Ireland | Physical, full | 0.12% | −0.03pp | 14.1% (FY to 2025-12) | EUR 5,210m (2026-10-31) | 2023-12-06 |
| iShares | iShares Core MSCI World | IE00B4L5Y983 | Acc | Ireland | Physical, sampled | 0.20% | −0.12pp | 13.8% (FY to 2026-06) | USD 107,200m (2026-09-30) | 2009-09-25 |
| SPDR | SPDR MSCI World | IE00BFY0GT14 | Acc | Ireland | Physical, sampled | 0.12% | −0.06pp | 14.4% (FY to 2026-03) | USD 13,900m (2026-10-31) | 2019-02-28 |
| Xtrackers | Xtrackers MSCI World Swap | LU0274208692 | Acc | Luxembourg | Synthetic (swap) | 0.45% | +0.08pp | Not comparable — swap-based | USD 4,900m (2026-10-31) | 2006-12-22 |
```

- **Columns**, in this order: Issuer, Fund, ISIN, Class, Domicile,
  Replication, TER, Tracking difference `YYYY`, Dividend withholding, Fund
  size, Inception. A column empty for every row is suppressed and named in
  `METHOD` (`RULES.md` Part IV); a single empty cell is `Not available —
  <reason>`.
- **Fund** is the name without the issuer's legal suffixes (`UCITS ETF`,
  `USD (Acc)`); the share class is in `Class`. Two rows of one fund are
  told apart by `Class` and `ISIN`.
- **Heading**: `Funds (tracking <index>, <n> share classes)`, the index as
  the user's request resolved it, n the row count.
- **Nothing found**: one row, `| None | — | — | — | — | — | — | — | — | — | — |`,
  and `STATUS` is still `Complete.` — no UCITS fund tracking an index is a
  valid result (rule 10).

### 2. Not included

```
Not included
| Candidate | ISIN | Reason |
|---|---|---|
| iShares MSCI World ESG Screened | IE00BFNM3J75 | Different index: MSCI World ESG Screened |
| iShares MSCI World EUR Hedged | IE00B441G979 | Hedged share class (say "include hedged") |
```

Every candidate discovery found that is not a row, with one reason from
this list:

| Reason | When |
|---|---|
| `Different index: <index as its KID names it>` | a variant, or another index altogether |
| `Hedged share class (say "include hedged")` | default run only |
| `Not UCITS` · `Not exchange-traded` | Which funds count, 1 |
| `Closing or merging: <notice>, <date>` | Which funds count, 3 |
| `Not confirmed — no KID or factsheet retrieved` | Confirming a candidate |
| `Not briefed this run — say "continue"` | over the 8 fetched per run (What each row reads) |

Sorted like `Funds`, by `Candidate` then `ISIN`. Nothing left out: one row,
`| None | — | — |`.

**How it reads.** Eleven columns do not fit a phone, so the report
prints `Funds` as a compact table (`scripts/render.py`): one row per fund
with 💸 its fee (and a five-cell bar scaled to the highest fee), 🎯 its
tracking difference and 🧾 its dividend withholding; a one-line legend;
the reason for any `—`; then each fund's ISINs by share class. `new`
means too new to measure. When every fund is named "issuer + the index",
the issuer alone names it. `Not included` prints as one line of counts by
reason. Domicile, replication, size, inception and the names left out are
in "show the tables", which prints the full tables from the same draft.
Funds keep the table's order, and no bar, icon or bold marks one fund over
another. The draft and the checker always hold the full table.

## Output

The sections of `RULES.md` Part IV, with a subject line above `STATUS`:

```
=== MSCI World — UCITS ETFs tracking it · fund finder ===
```

`CONTEXT`, with this mode's placements:

```
Data as of:       the run's retrieval date
Latest period:    factsheets as of [oldest] to [newest]; tracking
                  difference calendar year [YYYY]; annual reports for
                  fiscal years ending [oldest] to [newest]
Currency / units: TER and dividend withholding in %; tracking difference
                  in pp; fund size in each fund's base currency, millions,
                  not converted
Not available:    cells not fetched, per row, with the reason
Coverage:         n share classes briefed of m candidates found · k
                  issuers searched
```

`RESULT` opens with `Mode: Fund finder`, then a TL;DR of up to two lines,
then the two tables, nothing between them:

```
Found:     4 share classes of 4 funds from 4 issuers
TER range: 0.12% to 0.45%
```

Each line restates the `Funds` table and adds nothing: `Found:` counts its
rows, its distinct `Fund` names and its distinct `Issuer`s; `TER range:`
is its lowest and highest TER, as printed. Neither names the fund either
figure belongs to. With no rows, the TL;DR is `Found: none`.

`METHOD`, on every run:

```
Build:             [text of BUILD]
Index:             MSCI World (net), as the user named it | resolved from
                   VUSA's KID: S&P 500 (net)
Discovery:         catalogue 3 · iShares 4 · Vanguard none · Amundi 1 ·
                   Xtrackers 2 · SPDR 1 · Invesco none · HSBC 1 · UBS 2 ·
                   justETF 14 (discovery only) · [issuer] not reachable —
                   [reason]
Confirmed by:      each row's KID or factsheet names the index; ISIN on the
                   document matches the row
Order:             issuer A–Z, then fund, then ISIN; never by a figure
                   (RULES.md rule 6)
Share classes:     unhedged only — 3 hedged classes not shown (say "include
                   hedged") | hedged included
Tracking basis:    calendar year [YYYY] for every row; rows without it are
                   Not available, never another period
Ledger:            n rows from ledger/ (scripts/ledger.py), m fetched this run
                   | none held
Withholding basis: fund level — withholding tax ÷ gross dividend income in
                   each sub-fund's last audited annual report; the
                   investor's own tax is out of scope
Confirmation:      all rows checked | single source: [cells]
Conflict:          one line per conflict, or none
Columns suppressed: [named, or none]
Next:              say "quick brief on [ISIN]" for one fund, or "[A] vs
                   [B]" to compare two
```

`PROOF`, when asked for: each row's index name quoted from its document
with the document's date; each withholding figure with its two addends
(`USD 41.2m ÷ USD 298.6m = 13.8%`) and the report's page; every TL;DR
figure re-derived from the rows.

## Self-check

`RULES.md` Part IV checklist, plus:

- [ ] One index; every row's own KID or factsheet names exactly it, and
      each row's ISIN matches its document's
- [ ] No figure from the discovery database; every cell from the row's own
      documents, or `Not available — <reason>`
- [ ] Rows sorted by Issuer, Fund, ISIN — never by a figure
- [ ] One tracking-difference year for the whole column, in its header
- [ ] Withholding is the fund's, from its annual report, or `Not comparable
      — swap-based`, `Not applicable — no dividend income` or `Not
      available — <reason>`; never a treaty rate from memory, never the
      user's tax
- [ ] `Not included` lists every candidate left out, each with a reason
      from the list
- [ ] No winner: no `best`, `cheapest`, `top pick`, `recommended`, no bold,
      no icon, no row marked
- [ ] TL;DR: at most two lines, labelled `Found:` and `TER range:`, each
      figure re-derivable from `Funds`
- [ ] The user's holdings files not opened
- [ ] `scripts/ledger.py lookup` run first; ledger cells printed as given,
      only the rest fetched, at most 8 share classes fetched
- [ ] Tracking returns from one document per row, at its precision; an
      iShares figure from the factsheet PDF
- [ ] A document read off the issuer's site is the issuer's own, and
      `Fallbacks:` names the host

## Frequency

On request only.
