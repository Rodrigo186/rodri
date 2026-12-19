"""Holdnote's shared ledger: measured figures that stay true for a year.

    python3 scripts/ledger.py lookup IE00B4L5Y983 IE00BFY0GT14 [--year 2025]
    python3 scripts/ledger.py check
    python3 scripts/ledger.py table

`lookup` prints, for each ISIN, the fund finder's cells from the ledger:
the dividend withholding rate and drag (references/etf-brief.md -> Dividend
withholding) and the calendar-year tracking difference, each with the
arithmetic and the document it came from, as JSON. An ISIN the ledger does
not hold prints `null` cells: fetch those, nothing else.

`check` validates every row (ledger/README.md) and prints `ok` or one problem
per line. The tests run it on the shipped files.

Every figure is the document's, as printed; this script does the only
arithmetic, so a cell can always be re-derived from its row.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
DATA = SKILL / "ledger"
WITHHOLDING = DATA / "withholding.csv"
TRACKING = DATA / "tracking.csv"

W_COLUMNS = ["sub_fund", "umbrella", "isins", "fy_end", "currency", "units",
             "dividend_income", "withholding_tax", "net_assets_open", "net_assets_close",
             "source_url", "pages", "lines", "published", "retrieved"]
T_COLUMNS = ["isin", "year", "fund_return", "index_return", "index_name", "source_url",
             "source_title", "published", "retrieved"]
STALE_MONTHS = 18  # a withholding row older than this after its year end is flagged
MAX_RATE = Decimal(60)  # % of dividends: above this a figure was misread


def isin_valid(code: str) -> bool:
    """ISO 6166: letters to numbers, then Luhn."""
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", code or ""):
        return False
    digits = "".join(str(int(c, 36)) for c in code)
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _q(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _signed(value: Decimal) -> str:
    text = f"{value:f}"
    if value > 0:
        return "+" + text
    if value < 0:
        return "−" + text[1:]
    return text


def _fy(fy_end: str) -> str:
    return fy_end[:7]


def withholding_cells(row: dict[str, str]) -> dict[str, str]:
    div = Decimal(row["dividend_income"])
    wht = Decimal(row["withholding_tax"])
    if div == 0:
        return {"rate": "Not applicable — no dividend income", "drag": "Not applicable — no dividend income"}
    rate = _q(wht / div * 100, 1)
    fy = f"(FY to {_fy(row['fy_end'])})"
    opening, closing = Decimal(row["net_assets_open"]), Decimal(row["net_assets_close"])
    if opening == 0:
        drag = "Not available — first part year"
    else:
        average = (opening + closing) / 2
        drag = f"{_q(wht / average * 100, 2):f}pp {fy}"
    return {"rate": f"{rate:f}% {fy}", "drag": drag}


def tracking_cell(row: dict[str, str]) -> str:
    fund, index = row["fund_return"], row["index_return"]
    places = min(len(x.split(".")[1]) if "." in x else 0 for x in (fund, index))
    return f"{_signed(_q(Decimal(fund) - Decimal(index), places))}pp"


def _stale(row: dict[str, str], today: dt.date) -> bool:
    end = dt.date.fromisoformat(row["fy_end"])
    months = (today.year - end.year) * 12 + today.month - end.month
    return months > STALE_MONTHS


def lookup(isins: list[str], year: int | None = None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    w_rows, t_rows = _rows(WITHHOLDING), _rows(TRACKING)
    out = {}
    for isin in isins:
        entry: dict[str, object] = {"withholding": None, "tracking": None}
        held = [r for r in w_rows if isin in r["isins"].split()]
        if held:
            r = max(held, key=lambda r: r["fy_end"])
            cells = withholding_cells(r)
            entry["withholding"] = {
                "cell": cells["rate"], "drag": cells["drag"],
                "working": f"{r['currency']} {int(r['withholding_tax']):,} ÷ "
                           f"{r['currency']} {int(r['dividend_income']):,}"
                           + (" (thousands)" if r["units"] == "1000" else ""),
                "sub_fund": r["sub_fund"], "source": r["source_url"], "pages": r["pages"],
                "lines": r["lines"],
                "published": r["published"], "retrieved": r["retrieved"],
                "stale": _stale(r, today),
            }
        tracked = [r for r in t_rows if r["isin"] == isin and (year is None or int(r["year"]) == year)]
        if tracked:
            r = max(tracked, key=lambda r: r["year"])
            entry["tracking"] = {
                "year": int(r["year"]), "cell": tracking_cell(r),
                "working": f"{r['fund_return']} − {r['index_return']}",
                "index": r["index_name"], "source": r["source_url"],
                "title": r["source_title"], "published": r["published"],
                "retrieved": r["retrieved"],
            }
        out[isin] = entry
    return out


def table() -> str:
    """Every withholding row's cells, as a markdown table, by fund name A-Z."""
    rows = sorted(_rows(WITHHOLDING), key=lambda r: (r["sub_fund"].casefold(), r["fy_end"]))
    out = ["| Fund | ISINs | Dividend withholding | Drag | Pages |", "|---|---|---|---|---|"]
    for r in rows:
        cells = withholding_cells(r)
        out.append(f"| {r['sub_fund']} | {r['isins']} | {cells['rate']} | {cells['drag']} | {r['pages']} |")
    return "\n".join(out)


_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PUBLISHED = re.compile(r"^(?:\d{4}-\d{2}(?:-\d{2})?|not stated)$")
_RETURN = re.compile(r"^-?\d+(?:\.\d+)?$")


def check() -> list[str]:
    problems: list[str] = []
    w_rows, t_rows = _rows(WITHHOLDING), _rows(TRACKING)
    for path, rows, cols in ((WITHHOLDING, w_rows, W_COLUMNS), (TRACKING, t_rows, T_COLUMNS)):
        if not path.is_file():
            problems.append(f"{path.name}: missing")
            continue
        with path.open(encoding="utf-8") as f:
            header = f.readline().strip().split(",")
        if header != cols:
            problems.append(f"{path.name}: header is {header}, not {cols}")
    seen: dict[tuple[str, str], str] = {}
    for n, r in enumerate(w_rows, start=2):
        where = f"withholding.csv line {n} ({r.get('sub_fund')})"
        for isin in r["isins"].split():
            if not isin_valid(isin):
                problems.append(f"{where}: {isin} is not a valid ISIN")
            key = (isin, r["fy_end"])
            if key in seen:
                problems.append(f"{where}: {isin} for FY {r['fy_end']} is also on {seen[key]}")
            seen[key] = where
        if not r["isins"].split():
            problems.append(f"{where}: no ISIN")
        for col in ("fy_end", "retrieved"):
            if not _DATE.match(r[col]):
                problems.append(f"{where}: {col} {r[col]!r} is not YYYY-MM-DD")
        if not _PUBLISHED.match(r["published"]):
            problems.append(f"{where}: published {r['published']!r} is not YYYY-MM-DD, "
                            "YYYY-MM or `not stated`")
        if r["units"] not in ("1", "1000", "1000000"):
            problems.append(f"{where}: units {r['units']!r} is not 1, 1000 or 1000000")
        if not re.fullmatch(r"[A-Z]{3}", r["currency"]):
            problems.append(f"{where}: currency {r['currency']!r} is not a code")
        numbers = {}
        for col in ("dividend_income", "withholding_tax", "net_assets_open", "net_assets_close"):
            if not re.fullmatch(r"\d+", r[col]):
                problems.append(f"{where}: {col} {r[col]!r} is not a whole number as printed "
                                "(no commas, no sign)")
            else:
                numbers[col] = Decimal(r[col])
        if len(numbers) == 4 and numbers["dividend_income"] > 0:
            rate = numbers["withholding_tax"] / numbers["dividend_income"] * 100
            if rate > MAX_RATE:
                problems.append(f"{where}: withholding is {rate:.1f}% of dividends; over "
                                f"{MAX_RATE}% is a misread, not a finding")
        if not r["source_url"].startswith("https://"):
            problems.append(f"{where}: source_url is not an https address")
        if not r.get("lines", "").strip():
            problems.append(f"{where}: lines must name the statement and line each figure was read from")
        if not re.fullmatch(r"\d+(?: \d+)*", r["pages"]):
            problems.append(f"{where}: pages {r['pages']!r} are not printed page numbers")
        if _DATE.match(r["fy_end"]) and _DATE.match(r["retrieved"]) and r["retrieved"] < r["fy_end"]:
            problems.append(f"{where}: retrieved before its year ended")
    t_seen = set()
    for n, r in enumerate(t_rows, start=2):
        where = f"tracking.csv line {n} ({r.get('isin')})"
        if not isin_valid(r["isin"]):
            problems.append(f"{where}: not a valid ISIN")
        if (r["isin"], r["year"]) in t_seen:
            problems.append(f"{where}: {r['year']} is on two rows")
        t_seen.add((r["isin"], r["year"]))
        if not re.fullmatch(r"\d{4}", r["year"]):
            problems.append(f"{where}: year {r['year']!r}")
        for col in ("fund_return", "index_return"):
            if not _RETURN.match(r[col]):
                problems.append(f"{where}: {col} {r[col]!r} is not a percentage as printed")
        if not r["source_url"].startswith("https://"):
            problems.append(f"{where}: source_url is not an https address")
        if not _PUBLISHED.match(r["published"]) or not _DATE.match(r["retrieved"]):
            problems.append(f"{where}: published/retrieved dates")
        elif re.fullmatch(r"\d{4}", r["year"]) and r["retrieved"][:4] <= r["year"]:
            problems.append(f"{where}: retrieved before calendar year {r['year']} ended")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "check":
        problems = check()
        print("\n".join(problems) if problems else "ok")
        return 1 if problems else 0
    if len(argv) >= 2 and argv[1] == "table":
        print(table())
        return 0
    if len(argv) >= 3 and argv[1] == "lookup":
        args = argv[2:]
        year = None
        if "--year" in args:
            i = args.index("--year")
            year = int(args[i + 1])
            args = args[:i] + args[i + 2:]
        bad = [a for a in args if not isin_valid(a)]
        if bad:
            print(f"not an ISIN: {', '.join(bad)}")
            return 2
        print(json.dumps(lookup(args, year), ensure_ascii=False, indent=2))
        return 0
    print(__doc__.strip().splitlines()[2])
    print("usage: python3 scripts/ledger.py lookup <ISIN>... [--year YYYY] | check | table")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
