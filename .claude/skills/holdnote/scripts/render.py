"""Render a checked Holdnote draft as the report the user reads.

    python3 scripts/render.py draft.md

The draft is the strict RULES.md Part IV output: six sections, checked by
scripts/check_output.py, kept in the run journal, quoted by "show proof".
This script turns it into the chat view, the same way every time, in the
"clean" look (chosen 2026-12-10): one header line with the
mode's icon, the route and the date, the TL;DR in a box with an icon per
label, an icon per section head, figures in bold with ▲/▼ on changes,
every RESULT table under its own heading with
icons for results, real warnings on one line, and a footer with the build,
the sources and the disclaimer. It adds no figure the draft lacks and drops
no table or warning the draft has. RULES.md v17.

A portfolio answer opens as a story instead (``report``): a few short
sentences built only from the draft's own cells, every one of them a
restatement, the tables named at the end and printed on "show the tables":

    python3 scripts/render.py draft.md            # story where it applies
    python3 scripts/render.py --tables draft.md   # every table
"""

from __future__ import annotations

import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (HERE, HERE.parent / "tests"):
    if (folder / "contract.py").exists():
        sys.path.insert(0, str(folder))
        break

import contract  # noqa: E402

DISCLAIMER = "Not financial advice · built from public documents; check the originals."

# What the line under the title calls each route (RULES.md Part IV, Mode line)
MODE_LABELS = {
    "Price move": "Why it moved", "Stock brief": "Stock brief", "Stock brief (quick)": "Quick brief",
    "Fund brief (Mode A)": "Fund brief", "Fund brief (Mode A, quick)": "Quick brief",
    "Buffett checklist": "Buffett checklist", "Market-wide": "Market",
    "Index construction (Mode B)": "Index construction", "Portfolio (Mode C)": "Portfolio",
    "Demo + Portfolio (Mode C)": "Synthetic portfolio",
    "Any broker + Portfolio (Mode C)": "Portfolio, from your export",
    "Portfolio sync + Portfolio (Mode C)": "Portfolio, from your Trading 212 export",
    "Earnings recap": "Earnings recap", "Head-to-head": "Head-to-head",
    "Fund finder": "Fund finder",
}
# The look (2026-12-10, "clean"). One header line with the mode's icon, the
# answer box, then sections headed by an icon each. Decoration only: no icon
# or bar ever marks one row over another (RULES.md rule 6).
MODE_ICONS = {
    "Why it moved": "🧭", "Stock brief": "📈", "Quick brief": "⚡", "Fund brief": "📘",
    "Buffett checklist": "🎩", "Market": "🌐", "Index construction": "🧱",
    "Portfolio": "💼", "Synthetic portfolio": "🧪", "Earnings recap": "📊",
    "Head-to-head": "🆚", "Fund finder": "🔎", "Thesis journal": "📝",
    "Decision Mirror": "🪞", "Thesis Watchdog": "🐕",
}
TLDR_ICONS = {
    "Scorecard": "🎩", "Changed": "🔁", "Red flags": "🚩", "Filters": "🧰", "Position": "📍",
    "Thesis": "📝", "Results": "📊", "Estimates": "🗒️", "Outlook": "🔭", "Overlap": "🔗",
    "Found": "🔎", "TER range": "💸",
}
SECTION_ICONS = {
    "Buffett scorecard": "🎩", "Graham lens": "🔍", "Key numbers": "🔢", "What changed": "🔁",
    "Red flags": "🚩", "Segments": "🧩", "Buffett notes": "📝", "Side by side": "🆚",
    "Overlap": "🔗", "Shared holdings": "🧷", "Countries and sectors": "🌍", "Funds": "📋",
    "Not included": "➖", "Move": "🧭", "Reported reasons": "🗞️", "Dated events": "📅",
    "Management said": "🎙️", "Results": "📊", "Estimates": "🗒️", "Allocation": "⚖️",
    "Holdings": "📦", "Look-through": "🔬", "Hidden bets": "🕵️", "Countries": "🌍",
    "Sectors": "🏭", "Currencies": "💱", "Stocks": "📈", "Thesis": "📝", "Tripwires": "🪤",
    "Trades": "🧾", "Twin": "🪞", "Against estimates": "📐", "Company outlook": "🔭",
    "Share price around the release": "💹", "Four filters": "🧰", "Your position": "📍",
    "Contribution": "🧮", "Bogle lens": "⚓", "Lynch lens": "🔦", "Pre-cutoff ISINs": "🔖",
}
# The summary (2026-12-10): the report shows the answer box and only the
# tables that answer the question; the rest wait behind "show the tables",
# which prints every table from the same draft. Routes not listed show
# their first table. None = every table (already short).
SUMMARY_TABLES = {
    "Stock brief": ["Buffett scorecard"],
    "Quick brief": None,
    "Buffett checklist": ["Four filters", "Your position"],
    "Head-to-head": ["Side by side"],
    "Earnings recap": ["Results"],
    "Why it moved": ["Reported reasons"],
    "Fund finder": ["Funds", "Not included"],
}
# Routes that answer "which one?": the report says out loud that Holdnote does not pick
NO_PICK_MODES = {"Fund finder", "Head-to-head"}


def _icon(mode: str) -> str:
    label = MODE_LABELS.get(mode, mode.split(" + ")[0].split(" (")[0]) or "Holdnote"
    return next((v for k, v in MODE_ICONS.items() if label.startswith(k)), "📒")


def _section(name: str) -> str:
    icon = SECTION_ICONS.get(name, "")
    return f"### {icon} {name}" if icon else f"### {name}"


# Tables whose rows are sentences read as a list on a phone: (lead column,
# main column, columns after it). Every cell is kept; only the shape changes.
LIST_TABLES = {
    "Dated events": ("Date", "Event", ["Source"]),
    "Reported reasons": ("Source", "Reason as reported", ["Premise"]),
    "Management said": ("Topic", "Said", ["Speaker", "Source"]),
}
# Cells that are a result against a stated threshold or a status the spec fixes
RESULT_CELLS = {
    "Met": "✅", "Not met": "❌", "Not available": "⚪",
    "New": "🆕 New", "Removed": "➖ Removed", "Reworded": "✏️ Reworded", "None": "—",
    "Reached": "🔴 Reached", "Not reached": "🟢 Not reached", "Not checkable": "⚪ Not checkable",
    "None on file": "— none on file",
}
RESULT_COLUMNS = {"Result", "Status"}
# A Price move's Premise column: whether the fact a source cites is in a
# primary document (references/price-move.md). Never whether it caused the move.
PREMISE_CELLS = {
    "Matches primary source": "✅ Matches primary source",
    "Not in primary sources": "❔ Not in primary sources",
    "Not checkable": "⚪ Not checkable",
}
TYPE_CELLS = {"Filing risk": "📄 Filing", "Thesis": "📝 Thesis"}
# METHOD lines a reader must see even with METHOD hidden (RULES.md Part IV v9)
WARNING_LABELS = ("Conflict", "Source conflict", "Stale", "Stale source", "Fallback", "Fallbacks")
TLDR_LABELS = ("Scorecard:", "Changed:", "Red flags:", "Filters:", "Position:", "Thesis:",
               "Results:", "Estimates:", "Outlook:", "Overlap:",
               "Found:", "TER range:")
# A head-to-head scorecard cell: the result, then the value in brackets
# (references/head-to-head.md). Only the result gets its icon; no side is marked.
_SIDE_RESULT = re.compile(r"^(?P<result>Met|Not met|Not available)(?: \((?P<value>.+)\)|(?P<rest> — .+))?$")


def _field(block: str, name: str) -> str:
    """A CONTEXT field's value, continuation lines joined."""
    lines = block.splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith(f"{name}:"):
            value = [line.split(":", 1)[1].strip()]
            for nxt in lines[i + 1:]:
                if nxt.startswith((" ", "\t")) and ":" not in nxt.split()[0]:
                    value.append(nxt.strip())
                else:
                    break
            return " ".join(v for v in value if v)
    return ""


def _title(text: str, mode: str) -> str:
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    m = re.match(r"^=== (?P<ticker>[^—]+?)\s+—\s+(?P<name>[^·]+?)(?:\s+·.*)?\s*===$", first)
    if m:
        return f"## {m['ticker']} · {m['name']}"
    names = {"Portfolio (Mode C)": "Your portfolio", "Market-wide": "The market",
             "Demo": "Demo portfolio", "Any broker": "Your portfolio",
             "Portfolio sync": "Portfolio update", "Thesis journal": "Thesis journal",
             "Decision Mirror": "Me vs my lazy twin", "Thesis Watchdog": "Thesis Watchdog"}
    if mode == "Demo + Decision Mirror":
        return "## Me vs my lazy twin · demo"
    return f"## {names.get(mode.split(' + ')[0], mode or 'Holdnote')}"


def _date_note(sections: dict[str, str]) -> list[str]:
    """A note the draft puts on its date (a demo's frozen snapshot), under the title."""
    note = _field(sections.get("CONTEXT", ""), "Data as of").partition(" · ")[2]
    return [f"*{note}*"] if note else []


def _header(sections: dict[str, str], mode: str, units: bool = True) -> str:
    """The first line: 🔎 **HOLDNOTE** · route · as of · units. A complete run
    needs no badge; only a stop is announced, on the line under it."""
    status = sections.get("STATUS", "").strip()
    context = sections.get("CONTEXT", "")
    asof = _field(context, "Data as of")
    # The units' first clause only. The full field stays in the draft, which
    # "show proof" prints.
    units = (_field(context, "Currency / units") or _field(context, "Currency/units")) if units else ""
    units = units.split(";")[0].split(" · ")[0].strip()
    label = MODE_LABELS.get(mode, mode.split(" + ")[0].split(" (")[0])
    date, _, note = asof.partition(" · ")  # a note on the date gets its own line
    bits = [b for b in (f"{_icon(mode)} **HOLDNOTE**", label, date, units) if b]
    line = " · ".join(bits)
    if not status.lower().startswith("complete"):
        stop = f"⛔ **Stopped** · {status.removeprefix('Halted - ').removeprefix('halted - ')}"
        return line + "  \n" + stop
    return line


def _heading(line: str) -> tuple[str, str]:
    """'Sectors (market weights, as of 2026-10-09)' -> ('Sectors', 'market weights, ...')."""
    m = re.match(r"^(?P<name>[^(—]+?)\s*(?:\((?P<sub>.+)\)|—\s*(?P<sub2>.+))?$", line.strip())
    if not m:
        return line.strip(), ""
    return m["name"].strip(), (m["sub"] or m["sub2"] or "").strip()


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


SCORECARD_HEADER = ["Check", "Metric", "Value", "Threshold", "Result"]


def _table(lines: list[str]) -> list[str]:
    """A pipe table with result cells as icons; a scorecard folds Check and
    Metric into one column, the way the report design shows it."""
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines]
    header, body = rows[0], [r for r in rows[1:] if not set("".join(r)) <= set("-: ")]
    if header == SCORECARD_HEADER:
        header = ["Check", "Value", "Bar", "Result"]
        body = [[f"**{r[0]}** · {r[1]}", *r[2:]] if len(r) == 5 else r for r in body]
    head_to_head = len(header) == 4 and header[:2] == ["Check", "Threshold"]
    out_header = ["" if h in RESULT_COLUMNS and h == "Result" else h for h in header]
    out = [_row(out_header), _row(["---"] * len(header))]
    for r in body:
        cells = []
        for i, c in enumerate(r):
            col = header[i] if i < len(header) else ""
            if head_to_head and i >= 2 and _SIDE_RESULT.match(c):
                m = _SIDE_RESULT.match(c)
                # "Not available — reason" keeps its words; an icon alone
                # would leave the reason reading as a sentence fragment.
                rest = f"{m['result']}{m['rest']}" if m["rest"] else ""
                c = " ".join(b for b in (RESULT_CELLS[m["result"]], m["value"] or rest) if b)
            elif col in RESULT_COLUMNS and c in RESULT_CELLS:
                c = RESULT_CELLS[c]
            elif col == "Type" and c in TYPE_CELLS:
                c = TYPE_CELLS[c]
            elif col == "Premise" and c in PREMISE_CELLS:
                c = PREMISE_CELLS[c]
            cells.append(c)
        out.append(_row(cells))
    return out


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _as_list(name: str, lines: list[str]) -> list[str]:
    """A sentence table as a list: **lead** · main — *the rest*. Every cell
    is kept except an About column that says the same thing on every row."""
    lead, main, rest = LIST_TABLES[name]
    header, body = _cells(lines[0]), [_cells(ln) for ln in lines[1:]]
    body = [r for r in body if not set("".join(r)) <= set("-: ")]
    col = {h: i for i, h in enumerate(header)}
    abouts = {r[col["About"]] for r in body} if "About" in col else set()
    out = []
    for r in body:
        get = lambda h: r[col[h]] if h in col and col[h] < len(r) else ""  # noqa: E731
        bits = [f"**{get(lead)}**"] if get(lead) not in ("", "—") else []
        if len(abouts) > 1:
            bits.append(get("About"))
        if name == "Reported reasons" and get("Published") not in ("", "—"):
            bits.append(get("Published"))
        head = " · ".join(bits)
        tail = [PREMISE_CELLS.get(get(h), get(h)) for h in rest if get(h) not in ("", "—")]
        text = get(main)
        line = f"- {head} — {text}" if head else f"- {text}"
        if tail:
            line += " · *" + " · ".join(tail) + "*"
        out.append(line)
    return out


# The fund finder's Funds table has eleven columns: on a phone each row is a
# card instead (references/fund-finder.md -> How it reads). Every cell is
# kept, in the table's order; "show the tables" prints the table itself.
FINDER_COLUMNS = ["Issuer", "Fund", "ISIN"]


_SHORT = {"Not comparable — swap-based": "not comparable (swap)",
          "Not applicable — no dividend income": "n/a (no dividends)"}


def _short(cell: str) -> str:
    """A card's cell: the value, or `n/a` — the reason is in the table view."""
    if cell in _SHORT:
        return _SHORT[cell]
    return "n/a" if cell.startswith("Not available") or cell in ("", "—") else cell


BAR = 15  # cells in a fee bar: the highest TER in the table fills it


def _bar(value: str, top: Decimal, size: int = BAR) -> str:
    """▰▰▰▱▱ for a TER, scaled to the table's highest. Length only: no colour,
    no mark, and the rows keep the table's order (RULES.md rule 6)."""
    try:
        v = Decimal(value.rstrip("%"))
    except InvalidOperation:
        return ""
    if top <= 0:
        return ""
    full = max(1, int((v / top * size).to_integral_value())) if v > 0 else 0
    return "▰" * full + "▱" * (size - full)


def _why(cell: str) -> str:
    """A gap with its reason, short: `n/a (launched 2026-05-07)`."""
    if cell in _SHORT:
        return _SHORT[cell]
    if cell.startswith("Not available — "):
        return f"n/a ({cell.removeprefix('Not available — ')})"
    return _short(cell)


def _per_class(rows: list[list[str]], get, h: str, show=_short) -> str:
    """One value when every share class prints the same, else each with its class."""
    vals = [(show(get(r, h)), get(r, "Class")) for r in rows]
    if len({v for v, _ in vals}) == 1:
        return vals[0][0]
    return " · ".join(f"{c}: {v}" for v, c in vals)


def _fund_table(lines: list[str]) -> list[str]:
    """The fund finder's Funds table, compact: one row per fund with its fee
    (and a bar scaled to the highest fee), tracking and dividend withholding;
    a legend; any gap's reason; then each fund's ISINs by share class.
    Domicile, size and the rest stay in "show the tables". Funds keep the
    table's order: issuer, fund, ISIN (RULES.md rule 6)."""
    header, body = _cells(lines[0]), [_cells(ln) for ln in lines[1:]]
    body = [r for r in body if not set("".join(r)) <= set("-: ")]
    col = {h: i for i, h in enumerate(header)}
    get = lambda r, h: r[col[h]] if h in col and col[h] < len(r) else ""  # noqa: E731
    if body and get(body[0], "Issuer") == "None":
        return ["- None found"]
    tracking = next((h for h in header if h.startswith("Tracking difference")), "")
    year = tracking.removeprefix("Tracking difference").strip()
    ters = []
    for r in body:
        try:
            ters.append(Decimal(get(r, "TER").rstrip("%")))
        except InvalidOperation:
            pass
    top = max(ters) if ters else Decimal(0)
    groups: list[list[list[str]]] = []
    for r in body:
        if groups and (get(groups[-1][0], "Issuer"), get(groups[-1][0], "Fund")) == (get(r, "Issuer"), get(r, "Fund")):
            groups[-1].append(r)
        else:
            groups.append([r])
    # Every fund tracks the same index, so when each name is "issuer + one
    # shared rest" the issuer alone names it.
    rests = {get(g[0], "Fund")[len(get(g[0], "Issuer")):].strip()
             for g in groups if get(g[0], "Fund").lower().startswith(get(g[0], "Issuer").lower())}
    by_issuer = len(rests) == 1 and all(
        get(g[0], "Fund").lower().startswith(get(g[0], "Issuer").lower()) for g in groups)
    issuers = [get(g[0], "Issuer") for g in groups]
    by_issuer = by_issuer and len(set(issuers)) == len(issuers)

    def name(g):
        f, i = get(g[0], "Fund"), get(g[0], "Issuer")
        if by_issuer:
            return i
        return f if f.lower().startswith(i.lower()) else f"{i} · {f}"

    def cell(raw: str, kind: str) -> tuple[str, str]:
        """(what the table shows, the reason behind a — if any)."""
        if raw == "Not comparable — swap-based":
            return "swap", ""
        if raw == "Not applicable — no dividend income":
            return "no dividends", ""
        if raw.startswith("Not available"):
            why = raw.removeprefix("Not available").lstrip(" —")
            return ("new", "") if why.startswith("launched") else ("—", why or "not available")
        if kind == "td" and raw.endswith("pp"):
            return raw[:-2] + " pts", ""
        if kind == "wht":
            return raw.split(" (FY")[0], ""
        return raw, ""

    rows, gaps, used_new = [], [], False
    for g in groups:
        out_cells = [f"**{name(g)}**"]
        ter = _per_class(g, get, "TER")
        bar = _bar(ter, top, 5) if " (" not in ter and ": " not in ter else ""
        out_cells.append(f"{bar} {ter}".strip())
        for h, kind, label in ((tracking, "td", f"tracking {year}"),
                               ("Dividend withholding", "wht", "div. tax")):
            vals = [(cell(get(r, h), kind), get(r, "Class")) for r in g]
            if len({v for (v, _), _ in vals}) == 1:
                (shown, why), _ = vals[0]
            else:
                shown = " · ".join(f"{c} {v}" for (v, _), c in vals)
                why = "; ".join(f"{c}: {w}" for (_, w), c in vals if w)
            used_new = used_new or "new" in shown.split()
            if why:
                gaps.append(f"{name(g)} {label}: {why}")
            out_cells.append(shown)
        rows.append(out_cells)
    out = [_row(["Fund", "💸 Fee", f"🎯 vs index {year}", "🧾 Div. tax"]), _row(["---"] * 4)]
    out += [_row(r) for r in rows]
    legend = ["💸 yearly fee", f"🎯 {year} gap to the index, after costs",
              "🧾 dividends lost to foreign tax"]
    if used_new:
        legend.append("new = too new to measure")
    out += ["", "*" + " · ".join(legend) + "*" + ("  " if gaps else "")]
    if gaps:
        out.append("*— " + " · ".join(gaps) + "*")
    out += ["", "**🔖 ISINs**", ""]
    for g in groups:
        out.append(f"- {name(g)} · " + " · ".join(f"{get(r, 'Class')} `{get(r, 'ISIN')}`" for r in g))
    return out


# How a reason left a candidate out, in a word or two (the compact view).
_LEFT_OUT = (("Different index", "on another index"), ("Hedged", "hedged"),
             ("Not UCITS", "not UCITS"), ("Not exchange-traded", "not exchange-traded"),
             ("Closing or merging", "closing or merging"), ("Not confirmed", "not confirmed"),
             ("Not briefed this run", 'not checked yet, say "continue"'))


def _left_out(lines: list[str]) -> list[str]:
    """The finder's Not included table as one line of counts by reason."""
    header, body = _cells(lines[0]), [_cells(ln) for ln in lines[1:]]
    body = [r for r in body if not set("".join(r)) <= set("-: ")]
    ri = header.index("Reason") if "Reason" in header else len(header) - 1
    counts: dict[str, int] = {}
    for r in body:
        reason = r[ri] if ri < len(r) else ""
        if reason in ("", "—", "None") or r[0] == "None":
            continue
        word = next((w for k, w in _LEFT_OUT if reason.startswith(k)), reason)
        counts[word] = counts.get(word, 0) + 1
    if not counts:
        return ["*none*"]
    later = 'not checked yet, say "continue"'  # the one with an action goes last
    counts = dict(sorted(counts.items(), key=lambda kv: kv[0] == later))
    return [" · ".join(f"{n} {w}" for w, n in counts.items())
            + ' · names in **"show the tables"**']


def _result(result: str, cards: bool = True, finder: bool = False,
            keep: list[str] | None = None, hidden: list[str] | None = None) -> list[str]:
    """Every RESULT table under its heading; with `keep`, only those named
    (the first one when `keep` is empty), the rest counted in `hidden`."""
    shown = 0
    lines = result.splitlines()
    out: list[str] = []
    tldr: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if not line or line.startswith("Mode:"):
            i += 1
            continue
        if line.startswith(TLDR_LABELS) and not nxt.startswith("|"):
            label, rest = line.split(":", 1)
            icon = TLDR_ICONS.get(label.strip(), "▸")
            tldr.append(f"> {icon} **{label}** {rest.strip()}")
            i += 1
            continue
        if nxt.startswith("|"):
            name, sub = _heading(line)
            if keep is not None and not (name in keep or (not keep and shown == 0)):
                j = i + 1
                while j < len(lines) and lines[j].strip().startswith("|"):
                    j += 1
                if hidden is not None:
                    hidden.append(name)
                i = j
                continue
            shown += 1
            out += ["", _section(name)]
            compact = cards and _cells(nxt)[:3] == FINDER_COLUMNS or (cards and name == "Not included")
            if sub and not compact:  # the compact view says it already
                out.append(f"*{sub[0].upper() + sub[1:]}*")
            out.append("")
            j = i + 1
            block = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                block.append(lines[j])
                j += 1
            if cards and name == "Funds" and _cells(block[0])[:3] == FINDER_COLUMNS:
                out += _fund_table(block)
            elif cards and name == "Not included" and finder:
                out += _left_out(block)
            elif name in LIST_TABLES:
                out += _as_list(name, block)
            else:
                out += _table(block)
            i = j
            continue
        if nxt == "none":  # a heading with nothing under it, as the spec prints it
            name, sub = _heading(line)
            if keep is not None and name not in keep:
                i += 2
                continue
            out += ["", _section(name), "", "*none*"]
            i += 2
            continue
        out += ["", line]
        i += 1
    if tldr:
        # two trailing spaces keep the box's lines apart
        out = ["", *[t + "  " for t in tldr[:-1]], tldr[-1], *out]
    return out


def _warnings(method: str) -> list[str]:
    found = []
    for raw in method.splitlines():
        line = raw.strip()
        label = line.split(":", 1)[0]
        lower = line.lower()
        value = line.split(":", 1)[1].strip().lower() if ":" in line else ""
        if value in ("none", "none.", "-", "—"):
            continue  # "Conflict: none" is the absence of a warning, not one
        single = label == "Confirmation" and ("one source" in lower or "single source" in lower)
        if label in WARNING_LABELS or single or (label == "Self-check" and "not run" in lower) \
                or ("stale" in lower and label not in ("Build", "Tables")):
            label, _, value = line.partition(":")
            found.append(f"**{label.strip()}:** {' '.join(value.split())}")
    return found[:3]


def _next(method: str) -> str:
    m = re.search(r"^\s*Next:\s*(.+)$", method, re.MULTILINE)
    return m.group(1).strip() if m else ""


def _footer(sections: dict[str, str]) -> str:
    build = re.search(r"^\s*Build:\s*(.+)$", sections.get("METHOD", ""), re.MULTILINE)
    body = [ln.strip() for ln in sections.get("SOURCES", "").splitlines() if ln.strip()]
    summary = next((ln for ln in body if re.match(r"^\d+ documents? · ", ln)), "")
    if summary:
        sources = summary.split(' · full list on')[0]
    elif any(ln.startswith("SOURCES: export only") for ln in body):
        sources = "your export only"
    else:
        rows = [ln for ln in body if ln.startswith("|")][2:] or [ln for ln in body if ln.startswith("- ")]
        sources = _count(len(rows), "source") if rows else "no sources"
    parts = [f"Build {build.group(1).strip()}" if build else "", sources,
             '**"show proof"** for the working']
    return "*" + " · ".join(p for p in parts if p) + "*"


def _lede(sections: dict[str, str], mode: str) -> str:
    """A Price move's answer in one line, restated from its Move table and
    Latest period: **NVDA -6.61%** · S&P 500 -1.95% · the two closes."""
    if mode.split(" + ")[0] != "Price move":
        return ""
    result = sections.get("RESULT", "")
    rows = contract.result_tables(result).get("Move")
    if not rows:
        return ""
    header = contract._table_header(result, "Move")
    if "Period %" not in header:
        return ""
    col = header.index("Period %")
    bits = []
    for i, r in enumerate(rows):
        name = r[0].removeprefix("Benchmark: ")
        short = re.search(r"\((?P<t>[A-Z0-9.]+),", name) if i == 0 else None
        label = short["t"] if short else re.sub(r"\s*\(.*\)$", "", name)
        cell = r[col] if col < len(r) else ""
        move = f"{cell}%" if contract._SIGNED.match(cell) else cell
        bits.append(f"**{label} {move}**" if i == 0 else f"{label} {move}")
    period = _field(sections.get("CONTEXT", ""), "Latest period")
    if period:
        bits.append(re.sub(r"\s*\(.*\)$", "", period))
    return " · ".join(bits)


def _missing(context: str) -> str:
    """Partial coverage, stated before the results (rule 9)."""
    missing = _field(context, "Not available")
    if not missing or missing.lower() in ("none", "-", "—"):
        return ""
    return f"*Not available: {missing}*"


# Numbers, bold with arrows (chosen 2026-12-10): every figure in bold; a
# change carries ▲ or ▼ in place of its sign. A figure is a percentage, a pp
# or pts gap, a decimal, a thousands figure, an amount in m/bn/x/million, a
# range of them, or a table cell that is a whole number. Years, dates,
# counts in prose, names (S&P 500, Item 2.02), ISINs and code stay plain.
# The arrows show direction only, never good or bad (RULES.md rule 6), and
# `plain()` reads every value back exactly as a sign and digits.
FIGURE = re.compile(
    r"(?<![\w`.,/−+\-])(?<!Item )(?<!item )"  # 8-K Item 2.02 is a name, not a figure
    r"(?:[−+]|-(?=\d))?[€$£]?"
    r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+"
    r"|\d+(?:–\d+)?(?=\s?(?:%|pp|pts|bn\b|m\b|x\b|million\b|billion\b)))"
    r"(?:–\d+(?:\.\d+)?)?"  # a range, 15.2–24.0%, stays one figure
    r"(?:%|pp|bn\b|m\b|x\b)?"
    r"(?![\w`%*]|[.,/]\d|-\d)")  # a full stop or comma after a figure is fine
PLAIN_LINES = ("#", "➡️", "🔖", "---", "| ---")
# A table cell that is only a whole number (300, -40), but not a lone year
WHOLE = re.compile(r"(?!(?:19|20)\d\d$)[−+\-]?\d+")
# Table columns whose signed numbers are changes, so they get an arrow
CHANGE_COLUMN = re.compile(r"Change|Difference|QoQ|YoY|Period %|vs ", re.IGNORECASE)
MINUS = "−"


def _figure(s: str, after: str = "", change: bool = False, bold: bool = True) -> str:
    """One figure styled: ▲ **20.0%**, ▼ **0.09** pts, **−40**, **1,200**."""
    sign = s[0] if s[:1] in "+−-" else ""
    body = s[len(sign):]
    wrap = (lambda x: f"**{x}**") if bold else (lambda x: x)
    zero = not re.search(r"[1-9]", body)
    if sign and not zero and (change or sign == "+" or body.endswith(("%", "pp"))
                              or after.startswith(" pts")):
        return f"{'▲' if sign == '+' else '▼'} {wrap(body)}"
    return wrap((MINUS if sign and sign in "−-" else sign) + body)


def _style_text(text: str, bold: bool, change: bool = False) -> str:
    return FIGURE.sub(lambda m: _figure(m.group(0), m.string[m.end():], change, bold), text)


def _style(line: str, change_cols: set[int] | None = None) -> str:
    """One line with every figure bold and every change arrowed, outside
    code and without nesting bold inside bold."""
    if line.lstrip().startswith(PLAIN_LINES):
        return line
    if line.startswith("|"):  # a table row: style cell by cell, knowing its column
        cells = line.split("|")
        out = []
        for i, c in enumerate(cells):
            change = bool(change_cols) and i in change_cols
            v = c.strip()
            if WHOLE.fullmatch(v):
                out.append(f" {_figure(v, change=change)} ")
            else:
                out.append(_style_line(c, change))
        return "|".join(out)
    return _style_line(line)


def _style_line(line: str, change: bool = False) -> str:
    code = line.split("`")
    for i in range(0, len(code), 2):  # even parts are outside backticks
        strong = code[i].split("**")
        for j in range(len(strong)):  # odd parts are already bold: arrows only
            strong[j] = _style_text(strong[j], bold=j % 2 == 0, change=change)
        code[i] = "**".join(strong)
    return "`".join(code)


def plain(text: str) -> str:
    """The report with its figures as plain signs and digits again (for
    tests and anything that compares the report with the draft's cells).
    A minus prints as −, whichever dash the draft used."""
    def back(m: re.Match) -> str:
        arrow, inner = m.group(1), m.group(2)
        if not re.fullmatch(r"[−+\-]?[€$£]?\d[\d,.–]*(?:%|pp|bn|m|x)?", inner):
            return m.group(0)
        return ({"▲ ": "+", "▼ ": MINUS}.get(arrow or "", "")) + inner
    text = re.sub(r"(▲ |▼ )?\*\*([^*\n]+?)\*\*", back, text)
    text = re.sub(r"(▲ |▼ )([\d€$£][^\s|*]*)",
                  lambda m: ({"▲ ": "+", "▼ ": MINUS}[m.group(1)] + m.group(2)), text)
    return re.sub(r"(?<![\w\d.,/-])-(?=\d)", MINUS, text)


unmono = plain  # the earlier name, kept for the tests


def _monos(lines: list[str]) -> list[str]:
    out, change_cols = [lines[0]], None
    for k, ln in enumerate(lines[1:], start=1):
        nxt = lines[k + 1] if k + 1 < len(lines) else ""
        if ln.startswith("|") and nxt.startswith("| ---"):  # a header row
            change_cols = {i for i, c in enumerate(ln.split("|")) if CHANGE_COLUMN.search(c)}
            out.append(ln)
            continue
        if not ln.startswith("|"):
            change_cols = None
        out.append(_style(ln, change_cols))
    return out


def render(text: str, cards: bool = True, summary: bool = False) -> str:
    sections = contract.split_sections(text)
    result = sections.get("RESULT", "")
    mode = re.search(r"^\s*Mode:\s*(.+)$", result, re.MULTILINE)
    mode = mode.group(1).strip() if mode else ""
    # A finder's compact table puts each unit on its figure and each gap's
    # reason under the table, so the units and "Not available" would repeat.
    finder_cards = cards and mode.split(" + ")[0] == "Fund finder"
    out = [_header(sections, mode, units=not finder_cards), _title(text, mode), *_date_note(sections)]
    lede = _lede(sections, mode)
    if lede:
        out += ["", lede]
    missing = "" if finder_cards else _missing(sections.get("CONTEXT", ""))
    if missing:
        out += ["", missing]
    if result.strip():
        label = MODE_LABELS.get(mode, mode.split(" + ")[0].split(" (")[0])
        keep = SUMMARY_TABLES.get(label, []) if summary else None
        hidden: list[str] = []
        out += _result(result, cards, finder=mode.split(" + ")[0] == "Fund finder",
                       keep=keep, hidden=hidden)
        if hidden:
            out += ["", f"*{_count(len(hidden), 'more table').capitalize()}"
                        f" · say **\"show the tables\"***"]
    else:
        out += ["", "Nothing was printed because a check stopped the run; "
                    'say **"show proof"** to see which check and why.']
    warnings = _warnings(sections.get("METHOD", ""))
    if warnings:
        out += ["", "### ⚠️ Check first", ""] + [f"- {w}" for w in warnings]
    if mode.split(" + ")[0] in NO_PICK_MODES:
        out += ["", "🤝 **No pick** — your call"]
    nxt = _next(sections.get("METHOD", ""))
    if nxt:
        out += ["", f"➡️ **Next** · {nxt}"]
    out = _monos(out)
    out += ["", "---", _footer(sections) + "  ", f"*{DISCLAIMER}*"]
    return "\n".join(out).rstrip() + "\n"


# --- the story view: a portfolio answer in sentences -------------------------
#
# Chosen 2026-12-03: the tables read like a spreadsheet on a phone. A
# portfolio answer now opens with a few sentences, each built from cells the
# draft prints, exactly as printed: no rounding, no sum of the renderer's own,
# no adjective. The tables stay one phrase away ("show the tables"), rendered
# from the same draft, and the story names every one it does not tell.

HOLDINGS_SHOWN = 6  # holdings named on the By holding line; the rest are in Allocation
STORY_PARTS = {"Portfolio (Mode C)", "Demo", "Any broker", "Portfolio sync"}
NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight",
                "nine", "ten"]


def _count(n: int, word: str) -> str:
    said = NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else f"{n:,}"
    return f"{said} {word}{'' if n == 1 else 's'}"


def _list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _money(cell: str, ccy: str) -> str:
    symbol = {"EUR": "€", "USD": "$", "GBP": "£"}.get(ccy, "")
    try:
        whole, _, cents = cell.partition(".")
        shown = f"{int(whole):,}" + (f".{cents}" if cents else "")
    except ValueError:
        return f"{cell} {ccy}".strip()
    return f"{symbol}{shown}" if symbol else f"{shown} {ccy}".strip()


def _top_named(rows: list[list[str]], keep: int) -> list[tuple[str, str]]:
    """The largest named buckets of a Countries or Sectors table, cells as printed."""
    header = rows[0]
    if "Total" not in header:
        return []
    ti = header.index("Total")
    named = []
    for r in rows[1:]:
        if r[0] == "Total" or r[0].startswith(("Other", "Cash and other", "Not looked")) \
                or "not stated" in r[0] or ti >= len(r):
            continue
        try:
            named.append((Decimal(r[ti]), r[0], r[ti]))
        except InvalidOperation:
            continue
    named.sort(key=lambda x: (-x[0], x[1]))
    return [(name, cell) for _, name, cell in named[:keep]]


def _route(label: str, cell: str) -> str:
    return f"{cell}% directly" if label == "Direct" else f"{cell}% through {label.removeprefix('via ')}"


def _plain(warning: str) -> str:
    """A METHOD warning as the story prints it: a one-source Confirmation
    keeps only its one-source clause, without the bracketed detail, which
    the table view and "show proof" keep. Every other warning is unchanged."""
    m = re.match(r"^\*\*Confirmation:\*\* (.+)$", warning)
    if not m:
        return warning
    clauses = [c.strip() for c in m.group(1).split(";")]
    single = [re.sub(r"\s*\([^)]*\)", "", c).strip() for c in clauses
              if "one source" in c.lower() or "single source" in c.lower()]
    return f"**One source only:** {'; '.join(single)}." if single else warning


def story(text: str) -> str | None:
    """The portfolio answer in sentences, or None where a story does not apply:
    another route, a halt, or a draft without the Look-through to tell."""
    import card  # the card's reader: the same checked draft, the same cells

    sections = contract.split_sections(text)
    result = sections.get("RESULT", "")
    mode = re.search(r"^\s*Mode:\s*(.+)$", result, re.MULTILINE)
    mode = mode.group(1).strip() if mode else ""
    if not set(mode.split(" + ")) <= STORY_PARTS or "Portfolio (Mode C)" not in mode:
        return None
    if not sections.get("STATUS", "").strip().lower().startswith("complete"):
        return None
    try:
        c = card.read(text)
    except card.Missing:
        return None
    t = card.tables(result)
    name = lambda raw: card.short_name(raw)  # noqa: E731
    lines: list[str] = []

    # 1. How much, across how many companies
    alloc = t.get("Allocation") or []
    total = ""
    if alloc:
        h = alloc[0]
        vi = next((i for i, x in enumerate(h) if x.startswith("Value (")), None)
        wi = h.index("Weight (market)") if "Weight (market)" in h else None
        ti = h.index("Ticker") if "Ticker" in h else None
        if vi is not None and wi is not None and ti is not None:
            ccy = h[vi][len("Value ("):-1]
            for r in alloc[1:]:
                if r[ti].lower() == "total" and r[wi] == "100.00":
                    total = _money(r[vi], ccy)
    # Stocks are the Look-through rows with a Direct cell; every other
    # Allocation row is a fund, looked through or not (a fund whose file
    # could not be read is still a fund).
    stocks = c.direct
    funds = len(c.holdings) - stocks if c.holdings else len(c.funds)
    what = _list([x for x in (_count(funds, "fund") if funds else "",
                              _count(stocks, "stock") if stocks > 0 else "") if x])
    if total:
        money = f"This portfolio's {total}" if c.demo else f"Your {total}"
    else:
        money = "This portfolio" if c.demo else "Your portfolio"
    if c.companies:
        lines.append(f"🧺 {money} is spread across **{c.companies:,} companies**, through {what}.")
    else:
        lines.append(f"🧺 {money} is held in {what}.")

    # 2. The biggest company, and every route to it
    if c.rows:
        top, cells, total_pct = c.rows[0]
        routes = [(col, cell) for col, cell in zip(c.columns, cells) if cell not in ("-", "—", "")]
        lead = f"🏢 The biggest company is **{name(top)} at {total_pct:.2f}%**."
        owner = "It is owned" if c.demo else "You own it"
        if len(routes) > 1:
            lead += (f" {owner} {NUMBER_WORDS[len(routes)] if len(routes) < 11 else len(routes)}"
                     f" ways: {_list([_route(col, cell) for col, cell in routes])}.")
        elif routes:
            col, _ = routes[0]
            lead += " All of it directly." if col == "Direct" else \
                f" All of it through {col.removeprefix('via ')}."
        lines.append(lead)
        rest = [f"{name(n)} {v:.2f}%" for n, _, v in c.rows[1:5]]
        if rest:
            first, *more = rest
            n0, v0 = first.rsplit(" ", 1)
            nxt = f"🏙️ Next is **{n0} at {v0}**"
            lines.append(nxt + (f", then {_list(more)}." if more else "."))
        if c.partial:
            lines.append("*" + ("Some funds could not be looked through" if "NOT LOOKED" in
                                c.partial_label else "Read from each fund's top 10 only")
                         + ", so each company's real share is at least this.*")

    # 3. Where and what
    for table, label in (("Countries", "🌍 By country"), ("Sectors", "🏭 By sector")):
        if card._available(t, table):
            top3 = _top_named(t[table], 3)
            if top3:
                (n0, v0), *more = top3
                more_s = f", then {_list([f'{n} {v}%' for n, v in more])}" if more else ""
                lines.append(f"{label}: **{n0} {v0}%**{more_s}.")

    # 4. Overlap between funds, in the spec's own meaning of shared weight
    if c.overlap:
        pair, n, shared = c.overlap
        lines.append(f"🔗 {pair} share {int(n):,} companies, **{shared:.2f}%** of each fund.")

    # 5. Each holding against its target, as the Allocation prints them
    if alloc and c.holdings:
        h = alloc[0]
        gi = h.index("Target") if "Target" in h else None
        ti, wi = h.index("Ticker"), h.index("Weight (market)")
        bits = []
        for r in alloc[1:]:
            if r[ti].lower() == "total" or r[wi] in ("", "-"):
                continue
            target = r[gi] if gi is not None and r[gi] not in ("", "-", "—") else ""
            bits.append(f"{r[ti]} {r[wi]}%" + (f" (target {target}%)" if target else ""))
        if len(bits) > HOLDINGS_SHOWN:
            more = len(bits) - HOLDINGS_SHOWN
            bits = bits[:HOLDINGS_SHOWN] + [f"{more} more in Allocation"]
        if bits:
            lines.append("⚖️ By holding: " + " · ".join(bits) + ".")

    sections_out = [_header(sections, mode), _title(text, mode), *_date_note(sections)]
    missing = _missing(sections.get("CONTEXT", ""))
    if missing:
        sections_out += ["", missing]
    for line in lines:
        sections_out += ["", line]
    warnings = [_plain(w) for w in _warnings(sections.get("METHOD", ""))]
    if warnings:
        sections_out += [""] + [f"> ⚠️ {w}" + ("  " if i < len(warnings) - 1 else "")
                                for i, w in enumerate(warnings)]
    sections_out += ["", f"*{_count(len(t), 'table').capitalize()} behind this · say **\"show the tables\"***"]
    nxt = _next(sections.get("METHOD", ""))
    if nxt:
        sections_out += ["", f"➡️ **Next** · {nxt}"]
    sections_out = _monos(sections_out)
    sections_out += ["", "---", _footer(sections) + "  ", f"*{DISCLAIMER}*"]
    return "\n".join(sections_out).rstrip() + "\n"


def report(text: str, tables: bool = False) -> str:
    """What the user reads: the story where one applies, else the summary;
    with `tables`, every table in full."""
    if not tables:
        told = story(text)
        if told:
            return told
    return render(text, cards=not tables, summary=not tables)


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--tables"]
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print("usage: python3 scripts/render.py [--tables] <draft file>")
        return 2
    path = Path(args[0])
    if not path.is_file():
        print(f"no such file: {path} (write the draft first, then render it)")
        return 2
    print(report(path.read_text(encoding="utf-8"), tables="--tables" in argv), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
