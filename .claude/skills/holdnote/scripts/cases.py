#!/usr/bin/env python3
"""Case files: one numbered file per investigation Agent mode makes.

Follow RULES.md. The module is references/case-files.md.

Every investigation, whatever started it (the daily watch, an event, the user
about to buy, a claim to check), is one case: ``me/cases/014.md``, plus one row
in ``me/cases/index.md``. This script writes every header field and every
index row, so the numbering never repeats and a closed case cannot be quietly
rewritten; the agent writes only the body sections (Plan, Findings, Sources,
Proposed action) in between.

    python3 scripts/cases.py open --cases me/cases --trigger "event: new KID for VUSA" \
        --holding VUSA:IE00B3XXRP09 --question "Does the new charge hit a tripwire?"
    python3 scripts/cases.py close --cases me/cases --id 14 --verdict Alert
    python3 scripts/cases.py decide --cases me/cases --id 14 --decision Approved
    python3 scripts/cases.py list --cases me/cases --since 12
    python3 scripts/cases.py check --cases me/cases

``close`` refuses a case that does not meet its verdict's needs: findings for
every verdict, a dated source for all but Blind, and for an Alert a proposed
action and a source quoted with its locator (check before you shout). It then
stores a short hash of the closed case in the index; ``check`` reports a closed
case whose text no longer matches it.

Exit codes: 0 done, 1 refused (the reason on stdout), 2 usage.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import time
import unicodedata
from contextlib import contextmanager
from functools import partial
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ledger import isin_valid  # noqa: E402  (the ISO 6166 check digit)
from watchdog import _escape, _split  # noqa: E402  (the same Markdown table cells)


class Refused(Exception):
    """The case or the request cannot be written correctly; the message says why."""


# --------------------------------------------------------------------------
# The format
# --------------------------------------------------------------------------

FIELDS = ["ID", "Opened", "Trigger", "Holdings", "Question", "Verdict", "Closed",
          "Your decision"]
SECTIONS = ["Plan", "Findings", "Sources", "Proposed action", "Your decision"]
SOURCE_COLUMNS = ["#", "Document", "Dated", "Retrieved", "Locator", "Quote"]
INDEX_COLUMNS = ["ID", "Opened", "Trigger", "Holdings", "Verdict", "Your decision",
                 "Headline", "Seal"]

TRIGGERS = ["clock", "event", "pre-trade", "check"]
VERDICTS = ["Silent", "Heads-up", "Alert", "Blind"]
ACTION_DECISIONS = ["Approved", "Edited", "Dismissed"]
TRADE_DECISIONS = ["Bought", "Waiting", "Skipped"]
NO_DECISION = "—"
PENDING = "pending"

HINTS = {
    "Plan": "The documents this case will read, and the earlier cases it compares with.",
    "Findings": "A short, story-first answer. Every number bold, and every number from a "
                "source below.",
    "Sources": "| # | Document | Dated | Retrieved | Locator | Quote |\n|---|---|---|---|---|---|",
    "Proposed action": "A draft thesis change, a new tripwire or a pre-trade check card - "
                       "facts and flags, never a buy or sell call. Leave empty if none.",
    "Your decision": "",
}

INDEX_HEADER = """# Cases

One line per case Holdnote opened (references/case-files.md). Written by
scripts/cases.py: ask Holdnote rather than editing it, so the numbering and
the seals stay right.

"""

TICKER = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CASE_FILE = re.compile(r"^(\d{3,})\.md$")
COMMENT = re.compile(r"<!--.*?-->", re.S)
HEADLINE_LEN = 100
MIN_QUOTE = 12  # characters: a quote shorter than this proves nothing
LAST_NUMBER = re.compile(r"<!-- cases\.py: last number (\d+) -->")
LOCK_WAIT = 10.0  # seconds to wait for another run to finish writing


def case_id(n: int) -> str:
    return f"#{n:03d}"


def parse_id(text: str) -> int:
    m = re.fullmatch(r"#?0*(\d+)", text.strip())
    if not m or int(m.group(1)) < 1:
        raise Refused(f"{text!r} is not a case number")
    return int(m.group(1))


def content(text: str) -> str:
    """A section's text without the hint comments the skeleton carries."""
    return COMMENT.sub("", text).strip()


def trigger_kind(trigger: str) -> str:
    return trigger.split(":", 1)[0].strip()


def is_day(text: str) -> bool:
    if not DAY.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def is_stamp(text: str) -> bool:
    if not STAMP.match(text):
        return False
    try:
        datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError:
        return False
    return True


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# --------------------------------------------------------------------------
# One case file
# --------------------------------------------------------------------------


@dataclass
class Case:
    fields: dict
    sections: dict

    @property
    def number(self) -> int:
        return parse_id(self.fields["ID"])

    @property
    def closed(self) -> bool:
        return self.fields["Verdict"] != "open"

    def holdings(self) -> list[str]:
        """Every ticker and ISIN the case names, upper case."""
        out: list[str] = []
        for part in self.fields["Holdings"].split(";"):
            out += [t.strip().upper() for t in part.split("·") if t.strip()]
        return out

    def sources(self) -> list[dict]:
        return parse_sources(self.sections["Sources"])

    def headline(self) -> str:
        for line in content(self.sections["Findings"]).splitlines():
            line = line.strip()
            if line:
                return line if len(line) <= HEADLINE_LEN else line[:HEADLINE_LEN - 1] + "…"
        return ""


def render(case: Case) -> str:
    lines = [f"# Case {case.fields['ID']}", "", "| Field | Value |", "|---|---|"]
    lines += [f"| {f} | {_escape(case.fields[f])} |" for f in FIELDS]
    for name in SECTIONS:
        lines += ["", f"## {name}"]
        body = case.sections[name].strip()
        if body:
            lines += ["", body]
    return "\n".join(lines) + "\n"


def parse(text: str, where: str) -> Case:
    lines = text.splitlines()
    if not lines or not re.fullmatch(r"# Case #\d{3,}", lines[0].strip()):
        raise Refused(f"{where}: the first line is not '# Case #NNN'")
    fields: dict = {}
    sections: dict = {}
    current = None
    for n, line in enumerate(lines[1:], 2):
        heading = re.match(r"^##\s+(.+?)\s*$", line)
        if heading:
            current = heading.group(1)
            if current not in SECTIONS:
                raise Refused(f"{where}:{n}: section {current!r} is not one of "
                              + ", ".join(SECTIONS))
            if current in sections:
                raise Refused(f"{where}:{n}: section {current!r} twice")
            sections[current] = []
            continue
        if current is None:
            if not line.strip().startswith("|"):
                continue
            cells = _split(line)
            if cells == ["Field", "Value"] or set("".join(cells)) <= set("-: "):
                continue
            if len(cells) != 2:
                raise Refused(f"{where}:{n}: a header row needs two cells, Field and Value")
            if cells[0] not in FIELDS:
                raise Refused(f"{where}:{n}: field {cells[0]!r} is not one of " + ", ".join(FIELDS))
            fields[cells[0]] = cells[1]
        else:
            sections[current].append(line)
    if list(fields) != FIELDS:
        raise Refused(f"{where}: the header fields are not {', '.join(FIELDS)}, in that order")
    if list(sections) != SECTIONS:
        raise Refused(f"{where}: the sections are not {', '.join(SECTIONS)}, in that order")
    case = Case(fields, {k: "\n".join(v).strip() for k, v in sections.items()})
    validate_header(case, where)
    return case


def validate_header(case: Case, where: str) -> None:
    f = case.fields
    parse_id(f["ID"])
    if not is_stamp(f["Opened"]):
        raise Refused(f"{where}: Opened {f['Opened']!r} is not YYYY-MM-DD HH:MM")
    if trigger_kind(f["Trigger"]) not in TRIGGERS or ":" not in f["Trigger"] \
            or not f["Trigger"].split(":", 1)[1].strip():
        raise Refused(f"{where}: Trigger {f['Trigger']!r} is not '<kind>: <what>', kind one of "
                      + ", ".join(TRIGGERS))
    if not case.holdings():
        raise Refused(f"{where}: no holdings - a case is always about something held or "
                      "being looked at")
    if not f["Question"]:
        raise Refused(f"{where}: no question")
    if f["Verdict"] != "open" and f["Verdict"] not in VERDICTS:
        raise Refused(f"{where}: Verdict {f['Verdict']!r} is not open, " + ", ".join(VERDICTS))
    if case.closed:
        if not is_stamp(f["Closed"]):
            raise Refused(f"{where}: Closed {f['Closed']!r} is not YYYY-MM-DD HH:MM")
    elif f["Closed"]:
        raise Refused(f"{where}: an open case has no Closed time")


def parse_sources(text: str) -> list[dict]:
    rows: list[dict] = []
    header_seen = False
    for line in content(text).splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = _split(line)
        if cells and cells[0] == "#":
            if cells != SOURCE_COLUMNS:
                raise Refused("Sources: the header is not " + " | ".join(SOURCE_COLUMNS))
            header_seen = True
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        if not header_seen:
            raise Refused("Sources: a row before the header")
        if len(cells) != len(SOURCE_COLUMNS):
            raise Refused(f"Sources: {len(cells)} cells, not {len(SOURCE_COLUMNS)}")
        row = dict(zip(SOURCE_COLUMNS, cells))
        if not row["Document"]:
            raise Refused(f"Sources row {row['#']}: no document named")
        for col in ("Dated", "Retrieved"):
            if not is_day(row[col]):
                raise Refused(f"Sources row {row['#']}: {col} {row[col]!r} is not YYYY-MM-DD "
                              "- every source carries its own date and the day it was read")
        rows.append(row)
    return rows


def normalise(text: str) -> str:
    """Text as compared for a quote: no surrounding quote marks, case or spacing."""
    text = unicodedata.normalize("NFKC", text)
    for a, b in (("\u201c", '"'), ("\u201d", '"'), ("\u2018", "'"), ("\u2019", "'"),
                 ("\u2013", "-"), ("\u2014", "-"), ("\u00a0", " ")):
        text = text.replace(a, b)
    text = text.strip().strip('"\'').strip()
    return re.sub(r"\s+", " ", text).lower()


def quoted(sources: list[dict]) -> list[dict]:
    """The rows that carry a usable quote: a locator and at least MIN_QUOTE characters."""
    return [r for r in sources if r["Locator"] and len(normalise(r["Quote"])) >= MIN_QUOTE]


def check_source_dates(sources: list[dict], closed: str) -> None:
    """A source cannot be dated after it was read, or read after the case closed."""
    day = closed[:10] if closed else ""
    for r in sources:
        if r["Dated"] > r["Retrieved"]:
            raise Refused(f"Sources row {r['#']}: dated {r['Dated']}, after it was read on "
                          f"{r['Retrieved']}")
        if day and r["Retrieved"] > day:
            raise Refused(f"Sources row {r['#']}: read on {r['Retrieved']}, after the case "
                          f"closed on {day}")


def verdict_needs(case: Case, verdict: str, closed: str = "") -> None:
    """Refuse a verdict the case's own text does not support (references/case-files.md)."""
    findings = content(case.sections["Findings"])
    action = content(case.sections["Proposed action"])
    sources = case.sources()
    check_source_dates(sources, closed or case.fields.get("Closed", ""))
    if not findings:
        raise Refused(f"{verdict} needs findings: what was checked and what it showed"
                      + (" (for Blind: what failed)" if verdict == "Blind" else ""))
    if verdict == "Blind":
        return
    if not sources:
        raise Refused(f"{verdict} needs at least one source with its date - no number without "
                      "a document")
    if verdict == "Silent" and action:
        raise Refused("Silent means nothing to act on, but the case proposes an action - "
                      "a Heads-up or an Alert, or clear the proposed action")
    if verdict == "Alert":
        if not action:
            raise Refused("an Alert needs a proposed action for the user to approve")
        if not quoted(sources):
            raise Refused("an Alert needs a source re-read and quoted: its locator (page, "
                          f"section or line) and the exact line, at least {MIN_QUOTE} "
                          "characters. If it cannot be read with certainty, close as "
                          "Heads-up and say \"couldn't verify\"")


def check_evidence(case: Case, evidence: list[str]) -> list[str]:
    """For an Alert: every quote must be found in the re-read document's text.

    The format alone cannot tell a real quote from an invented one, so close takes
    the text the agent re-read (--evidence) and looks for each quote in it."""
    if not evidence:
        raise Refused("an Alert needs --evidence: the text of the document you re-read, so "
                      "the quote can be checked against it. If you cannot provide it, close "
                      "as Heads-up and say \"couldn't verify\"")
    texts = []
    for e in evidence:
        path = Path(e)
        if not path.is_file():
            raise Refused(f"--evidence {e}: no such file")
        texts.append(normalise(path.read_text(encoding="utf-8", errors="replace")))
    missing = [r["#"] for r in case.sources() if normalise(r["Quote"])
               and not any(normalise(r["Quote"]) in t for t in texts)]
    if missing:
        raise Refused("Sources row " + ", ".join(missing) + ": the quote is not in the "
                      "evidence text. Re-read the document; if the line cannot be found, "
                      "close as Heads-up and say \"couldn't verify\"")
    return [Path(e).name for e in evidence]


def seal(case: Case) -> str:
    """A short hash of the closed case, everything but the user's decision."""
    sealed = Case(dict(case.fields), dict(case.sections))
    sealed.fields["Your decision"] = ""
    sealed.sections["Your decision"] = ""
    return hashlib.sha256(render(sealed).encode("utf-8")).hexdigest()[:12]


def pushes(case: Case) -> bool:
    """Alert and Blind push, but only from a case the user did not start themselves."""
    return case.fields["Verdict"] in ("Alert", "Blind") \
        and trigger_kind(case.fields["Trigger"]) in ("clock", "event")


# --------------------------------------------------------------------------
# The folder and its index
# --------------------------------------------------------------------------


def case_path(folder: Path, n: int) -> Path:
    return folder / f"{n:03d}.md"


def read_case(folder: Path, n: int) -> Case:
    path = case_path(folder, n)
    if not path.is_file():
        raise Refused(f"no case {case_id(n)} in {folder}")
    return parse(path.read_text(encoding="utf-8"), path.name)


def write(path: Path, text: str) -> None:
    # Path.write_text takes newline= only from Python 3.10; the skill runs on 3.9.
    # Write beside it, then swap it in: a crash mid-write never leaves half a file.
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


@contextmanager
def case_lock(folder: Path):
    """One writer at a time: the daily watch and a chat can both open cases.

    Without it two runs pick the same number and one case is lost or its index
    row describes the other case. The operating system holds the lock on
    ``.lock`` and drops it when the process ends, so a run that crashes never
    leaves the folder locked. The file itself stays; it is not committed."""
    f = open(folder / ".lock", "a+")
    deadline = time.monotonic() + LOCK_WAIT
    try:
        while True:
            try:
                _lock(f)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise Refused(f"{folder / '.lock'} is held by another run; try again "
                                  "in a moment")
                time.sleep(0.05)
        try:
            yield
        finally:
            _unlock(f)
    finally:
        f.close()


if os.name == "nt":
    import msvcrt

    def _lock(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock(f) -> None:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(f) -> None:
        fcntl.flock(f, fcntl.LOCK_UN)


def load_index(folder: Path) -> list[dict]:
    path = folder / "index.md"
    if not path.is_file():
        return []
    rows: list[dict] = []
    header_seen = False
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip().startswith("|"):
            continue
        cells = _split(line)
        if cells and cells[0] == "ID":
            if cells != INDEX_COLUMNS:
                raise Refused(f"index.md:{n}: the header is not {' | '.join(INDEX_COLUMNS)}")
            header_seen = True
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        if not header_seen:
            raise Refused(f"index.md:{n}: a row before the header")
        if len(cells) != len(INDEX_COLUMNS):
            raise Refused(f"index.md:{n}: {len(cells)} cells, not {len(INDEX_COLUMNS)}")
        rows.append(dict(zip(INDEX_COLUMNS, cells)))
    ids = [r["ID"] for r in rows]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise Refused(f"index.md: case number used twice: {', '.join(dupes)}")
    return rows


def last_number(folder: Path) -> int:
    """The highest number ever handed out, kept even if that case is deleted."""
    path = folder / "index.md"
    if not path.is_file():
        return 0
    m = LAST_NUMBER.search(path.read_text(encoding="utf-8"))
    return int(m.group(1)) if m else 0


def index_text(rows: list[dict], last: int = 0) -> str:
    lines = [INDEX_HEADER.rstrip("\n"), ""]
    if last:
        lines += [f"<!-- cases.py: last number {last} -->", ""]
    lines += ["| " + " | ".join(INDEX_COLUMNS) + " |",
              "|" + "|".join("---" for _ in INDEX_COLUMNS) + "|"]
    lines += ["| " + " | ".join(_escape(r[c]) for c in INDEX_COLUMNS) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def index_row(case: Case, seal_value: str = "") -> dict:
    f = case.fields
    return {"ID": f["ID"], "Opened": f["Opened"], "Trigger": f["Trigger"],
            "Holdings": f["Holdings"], "Verdict": f["Verdict"],
            "Your decision": f["Your decision"],
            "Headline": case.headline() if case.closed else "", "Seal": seal_value}


def put_row(folder: Path, row: dict) -> None:
    rows = [r for r in load_index(folder) if r["ID"] != row["ID"]]
    rows.append(row)
    rows.sort(key=lambda r: parse_id(r["ID"]))
    last = max([last_number(folder)] + [parse_id(r["ID"]) for r in rows])
    write(folder / "index.md", index_text(rows, last))


def next_number(folder: Path) -> int:
    used = [parse_id(r["ID"]) for r in load_index(folder)]
    if folder.is_dir():
        used += [int(m.group(1)) for p in folder.iterdir() if (m := CASE_FILE.match(p.name))]
    return max(used + [last_number(folder)], default=0) + 1


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------


def holding_cell(raw: list[str]) -> str:
    parts = []
    for item in raw:
        ticker, _, isin = item.partition(":")
        ticker, isin = ticker.strip().upper(), isin.strip().upper()
        if not TICKER.match(ticker):
            raise Refused(f"holding {item!r}: {ticker!r} is not a ticker")
        if isin and not ISIN.match(isin):
            raise Refused(f"holding {item!r}: {isin!r} is not an ISIN")
        if isin and not isin_valid(isin):
            raise Refused(f"holding {item!r}: {isin!r} fails the ISIN check digit - "
                          "likely a typo, and a case about the wrong fund")
        parts.append(f"{ticker} · {isin}" if isin else ticker)
    if not parts:
        raise Refused("a case needs at least one --holding")
    return "; ".join(parts)


def locked(command, create: bool = False):
    """Run a writing command while holding the cases folder's lock.

    Only ``open`` creates the folder: a mistyped --cases on close or decide is
    refused rather than leaving an empty folder behind."""
    def run(a):
        folder = Path(a.cases)
        if create:
            folder.mkdir(parents=True, exist_ok=True)
        elif not folder.is_dir():
            raise Refused(f"no cases folder at {folder}")
        with case_lock(folder):
            return command(a)
    run.__name__ = command.__name__
    run.__doc__ = command.__doc__
    return run


@partial(locked, create=True)
def cmd_open(a) -> str:
    folder = Path(a.cases)
    opened = a.opened or now_stamp()
    case = Case(
        {"ID": "", "Opened": opened, "Trigger": a.trigger.strip(),
         "Holdings": holding_cell(a.holding), "Question": a.question.strip(),
         "Verdict": "open", "Closed": "", "Your decision": NO_DECISION},
        {name: (f"<!-- {hint} -->" if name != "Sources" else hint) if hint else ""
         for name, hint in HINTS.items()})
    folder.mkdir(parents=True, exist_ok=True)
    n = next_number(folder)
    case.fields["ID"] = case_id(n)
    validate_header(case, "new case")
    path = case_path(folder, n)
    if path.exists():
        raise Refused(f"{path.name} already exists")
    write(path, render(case))
    put_row(folder, index_row(case))
    return (f"Case {case_id(n)} opened: {path}\n"
            "Write Plan, Findings, Sources and Proposed action in it, then close it with "
            f"cases.py close --id {n} --verdict <Silent|Heads-up|Alert|Blind>.")


@locked
def cmd_close(a) -> str:
    folder = Path(a.cases)
    n = parse_id(a.id)
    case = read_case(folder, n)
    if case.closed:
        raise Refused(f"case {case_id(n)} is already closed: {case.fields['Verdict']} on "
                      f"{case.fields['Closed']}. A correction is a new case that names it")
    closed = a.closed or now_stamp()
    if not is_stamp(closed):
        raise Refused(f"--closed {closed!r} is not YYYY-MM-DD HH:MM")
    if closed < case.fields["Opened"]:
        raise Refused(f"closed {closed} is before it was opened, {case.fields['Opened']}")
    case.sections = {k: content(v) for k, v in case.sections.items()}
    verdict_needs(case, a.verdict, closed)
    checked = check_evidence(case, a.evidence) if a.verdict == "Alert" else []
    case.fields.update({"Verdict": a.verdict, "Closed": closed,
                        "Your decision": PENDING if case.sections["Proposed action"]
                        else NO_DECISION})
    write(case_path(folder, n), render(case))
    put_row(folder, index_row(case, seal(case)))
    tickers = ", ".join(p.split("·")[0].strip() for p in case.fields["Holdings"].split(";"))
    out = [f"Case {case_id(n)} closed: {a.verdict}."]
    if checked:
        out.append("Quote found in: " + ", ".join(checked) + ".")
    if pushes(case):
        out.append(f"Push: yes, in the run's one bundled push - "
                   f"\"Case {case_id(n)} · {tickers}: {case.headline()}\"")
    elif trigger_kind(case.fields["Trigger"]) in ("pre-trade", "check"):
        out.append("Push: no - a case you started answers in the chat.")
    elif a.verdict == "Heads-up":
        out.append("Push: no - it goes in the weekly case summary.")
    else:
        out.append("Push: no - logged in the index only.")
    if case.fields["Your decision"] == PENDING:
        allowed = ACTION_DECISIONS + (TRADE_DECISIONS if trigger_kind(case.fields["Trigger"])
                                      == "pre-trade" else [])
        out.append("Waiting for your decision: " + ", ".join(allowed) + ".")
    return "\n".join(out)


@locked
def cmd_decide(a) -> str:
    folder = Path(a.cases)
    n = parse_id(a.id)
    case = read_case(folder, n)
    if not case.closed:
        raise Refused(f"case {case_id(n)} is still open: close it before recording a decision")
    kind = trigger_kind(case.fields["Trigger"])
    if a.decision in ACTION_DECISIONS:
        if not content(case.sections["Proposed action"]):
            raise Refused(f"case {case_id(n)} proposes no action, so there is nothing to "
                          f"{a.decision.lower()}")
    elif a.decision in TRADE_DECISIONS:
        if kind != "pre-trade":
            raise Refused(f"{a.decision} is a decision on a pre-trade case; {case_id(n)} is "
                          f"{kind}")
    else:
        raise Refused(f"decision {a.decision!r} is not one of "
                      + ", ".join(ACTION_DECISIONS + TRADE_DECISIONS))
    day = a.date or date.today().isoformat()
    if not is_day(day):
        raise Refused(f"--date {day!r} is not YYYY-MM-DD")
    if day < case.fields["Closed"][:10]:
        raise Refused(f"decided {day} is before the case was closed, {case.fields['Closed']}")
    note = f" - {a.note.strip()}" if a.note and a.note.strip() else ""
    log = content(case.sections["Your decision"])
    case.sections["Your decision"] = (log + "\n" if log else "") + f"- {day}: {a.decision}{note}"
    case.fields["Your decision"] = f"{a.decision} {day}"
    write(case_path(folder, n), render(case))
    rows = {r["ID"]: r for r in load_index(folder)}
    row = rows.get(case.fields["ID"]) or index_row(case, seal(case))
    row["Your decision"] = case.fields["Your decision"]
    put_row(folder, row)
    return f"Case {case_id(n)}: {a.decision} on {day}, recorded."


def problems(folder: Path) -> list[str]:
    found: list[str] = []
    try:
        rows = {parse_id(r["ID"]): r for r in load_index(folder)}
    except Refused as e:
        return [str(e)]
    if not (folder / "index.md").is_file():
        found.append(f"{folder}: no index.md")
    files = {int(m.group(1)): p for p in sorted(folder.iterdir())
             if (m := CASE_FILE.match(p.name))} if folder.is_dir() else {}
    for n in sorted(set(rows) | set(files)):
        cid = case_id(n)
        if n not in files:
            found.append(f"{cid}: in the index, but {n:03d}.md is missing")
            continue
        try:
            case = parse(files[n].read_text(encoding="utf-8"), files[n].name)
        except Refused as e:
            found.append(str(e))
            continue
        if case.number != n:
            found.append(f"{files[n].name}: says {case.fields['ID']}")
            continue
        if n not in rows:
            found.append(f"{cid}: {files[n].name} has no row in the index")
            continue
        row = rows[n]
        for col in ("Opened", "Trigger", "Holdings", "Verdict", "Your decision"):
            if row[col] != case.fields[col]:
                found.append(f"{cid}: index says {col} {row[col]!r}, the case says "
                             f"{case.fields[col]!r}")
        if case.closed:
            try:
                verdict_needs(case, case.fields["Verdict"])
            except Refused as e:
                found.append(f"{cid}: {e}")
            if not row["Seal"]:
                found.append(f"{cid}: closed, but the index has no seal")
            elif row["Seal"] != seal(case):
                found.append(f"{cid}: changed after it was closed - a correction is a new "
                             "case that names this one")
        else:
            try:
                case.sources()
            except Refused as e:
                found.append(f"{cid}: {e}")
    return found


def cmd_check(a) -> tuple[str, int]:
    found = problems(Path(a.cases))
    return ("\n".join(found), 1) if found else ("ok", 0)


def cmd_list(a) -> str:
    rows = load_index(Path(a.cases))
    if a.since is not None:
        since = parse_id(a.since)
        rows = [r for r in rows if parse_id(r["ID"]) > since]
    if a.holding:
        want = a.holding.strip().upper()
        rows = [r for r in rows
                if want in [t.strip().upper() for part in r["Holdings"].split(";")
                            for t in part.split("·")]]
    if a.open:
        rows = [r for r in rows if r["Verdict"] == "open"]
    if a.pending:
        rows = [r for r in rows if r["Your decision"] == PENDING]
    if not rows:
        return "No cases."
    cols = INDEX_COLUMNS[:-1]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    lines += ["| " + " | ".join(_escape(r[c]) for c in cols) + " |" for r in rows]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    o = sub.add_parser("open", help="open a new case and add it to the index")
    o.add_argument("--cases", required=True, help="the cases folder, e.g. me/cases")
    o.add_argument("--trigger", required=True, help='"<clock|event|pre-trade|check>: <what>"')
    o.add_argument("--holding", action="append", default=[],
                   help="TICKER or TICKER:ISIN; repeat for each holding")
    o.add_argument("--question", required=True)
    o.add_argument("--opened", help="YYYY-MM-DD HH:MM (default: now)")

    c = sub.add_parser("close", help="set the verdict of an open case and seal it")
    c.add_argument("--cases", required=True)
    c.add_argument("--id", required=True)
    c.add_argument("--verdict", required=True, choices=VERDICTS)
    c.add_argument("--closed", help="YYYY-MM-DD HH:MM (default: now)")
    c.add_argument("--evidence", action="append", default=[],
                   help="for an Alert: a text file of the document re-read; repeat for each")

    d = sub.add_parser("decide", help="record the user's decision on a closed case")
    d.add_argument("--cases", required=True)
    d.add_argument("--id", required=True)
    d.add_argument("--decision", required=True)
    d.add_argument("--date", help="YYYY-MM-DD (default: today)")
    d.add_argument("--note")

    ls = sub.add_parser("list", help="print the index, filtered")
    ls.add_argument("--cases", required=True)
    ls.add_argument("--since", help="only cases after this number")
    ls.add_argument("--holding", help="only cases naming this ticker or ISIN")
    ls.add_argument("--open", action="store_true", help="only cases not yet closed")
    ls.add_argument("--pending", action="store_true", help="only cases waiting for a decision")

    k = sub.add_parser("check", help="check every case against the index and its seal")
    k.add_argument("--cases", required=True)

    a = p.parse_args(argv)
    try:
        if a.command == "check":
            out, code = cmd_check(a)
            print(out)
            return code
        print({"open": cmd_open, "close": cmd_close, "decide": cmd_decide,
               "list": cmd_list}[a.command](a))
        return 0
    except Refused as e:
        print(f"Refused: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
