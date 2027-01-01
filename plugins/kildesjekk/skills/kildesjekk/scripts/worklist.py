#!/usr/bin/env python3
"""worklist.py - fill in a kildesjekk worklist and check that it is well formed.

    python worklist.py init       WORKLIST.xlsx --from rows.json --document NAME
    python worklist.py add        WORKLIST.xlsx --from rows.json [--after KEY]
    python worklist.py validate   WORKLIST.xlsx [--final] [--json]
    python worklist.py update     WORKLIST.xlsx KEY [KEY ...] --checked yes ...
    python worklist.py update     WORKLIST.xlsx --from results.json
    python worklist.py move-quote WORKLIST.xlsx FROM TO [--text "..."]
    python worklist.py finish     WORKLIST.xlsx

`init` makes the worklist from the extracted references, a JSON list of
{"key": "12a", "reference": "...", "quoted": "..."}, with the Metadata sheet.
`add` inserts references found later, and corrects the Metadata counts.
`finish` runs `validate --final` and, when it is clean, writes the closing
statistics to the Metadata sheet.

`update` writes the result of a check on the rows with the given location
keys: it finds the columns by their headers, replaces the whole result
(checked, discrepancy, type, severity, description, source), sets the row
colour, and never touches the reference or the quoted text. `move-quote`
moves a quotation to the row of the reference it turned out to come from.
Both refuse an unknown or repeated key and a result that breaks a row
invariant. In a batch, `update` saves the good results and lists the refused
ones; the rows of a refused result are left as they were.

A row with a quotation is "no discrepancy" only when quote_check.py has found
the quotation in the source: in a text file (--text-file), in a passage copied
from a tool's answer (--found) or by lovdata-pro's checkQuotes (--receipt).
--by-eye says why a script could not compare, and --explained why a difference
is none. The row keeps the source's words and how they were compared.

`validate` reads the worklist and reports every row that breaks one of the
invariants in SKILL.md ("Row invariants"), plus the status counts that its
"Final verification" step asks for. It never writes to the file.

What it can and cannot tell you: it checks the *shape* of the worklist -
that the permitted values are used, that a "source unavailable" row carries
no severity, that no two rows share a key, that the colours match the state,
that the Metadata counts add up. It cannot tell you whether a source was
really consulted, or a copied passage copied faithfully. A clean report means
the worklist is well formed, not that the source check is correct.

Exit status: 0 when no violations were found (or everything asked for was
saved), 1 when there were (or something was refused), 2 when the file could not be read as a
worklist at all.
"""

import argparse
import copy
import datetime
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
except ImportError:  # pragma: no cover - environment-dependent
    sys.exit("worklist.py needs openpyxl: pip install -c "
             f"{Path(__file__).resolve().parent / 'requirements.txt'} openpyxl")

import quote_check

# The report quotes the worklist back - references, quotations, Norwegian
# and other non-ASCII text. A console that cannot encode a character must
# not take the whole report down with it.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")

CHECKED_VALUES = ("yes", "no", "source unavailable")
SEVERITIES = ("high", "medium", "low")

# The columns a check fills in. Location, reference and quoted text come from
# the manuscript and are never written by `update`.
RESULT_FIELDS = ("checked", "discrepancy", "type", "severity", "description", "source")

# What an update may say about a quotation. The script fills in the columns.
EVIDENCE_FIELDS = ("text_file", "found", "receipt", "by_eye", "explained")

# Values that belong in the result columns. Found alone in the reference or
# quoted text column, they mean a result was written into the wrong column.
RESULT_WORDS = set(CHECKED_VALUES) | set(SEVERITIES) | {
    "quotation not verbatim", "wrong page/section/paragraph", "claim not supported",
    "weak support", "assessment uncertain", "outdated/superseded source",
    "ambiguous reference", "wrong source", "citation format error",
    "uncited entry", "missing from bibliography"}

# Each column is found by its header: the exact one first, then by keyword,
# so that a reworded header still matches. "discrepancy" and "type of
# discrepancy" both contain the word, and "reference" appears in two
# headers, so exact matches are claimed before any keyword is tried.
COLUMNS = {
    "location": ("footnote no./location in text", ("footnote", "location")),
    "checked": ("checked", ("checked",)),
    "reference": ("reference", ("reference",)),
    "quoted": ("quoted text", ("quoted",)),
    "discrepancy": ("discrepancy", ("discrepancy",)),
    "type": ("type of discrepancy", ("type",)),
    "severity": ("severity", ("severity",)),
    "description": ("description", ("description",)),
    "source": ("link/reference to the source you have consulted",
               ("link", "consulted")),
}

# Since 1.20.0, beside the quoted text. `update` adds them to an older worklist
# (at the end) when it writes the first row with a quotation.
QUOTE_COLUMNS = {"words": "source's words", "comparison": "quotation check"}
EARLIER = "not recorded (earlier version)"
NOT_COMPARED = "not compared"
METHODS = (("source file", "in a source file"), ("Lovdata Pro tab", "in the Lovdata Pro tab"),
           ("copied passage", "with a copied passage"), ("image", "with words read from an image"),
           ("by eye", "by eye only"), (NOT_COMPARED, "not compared"), (EARLIER, "not recorded"))

FILLS = {
    "none": "C6EFCE",          # discrepancy = no
    "low": "FFEB9C",
    "medium": "FCD5B4",
    "high": "FFC7CE",
    "unavailable": "E5E5E5",
}

METADATA_KEYS = ("document name", "date of source check",
                 "total references identified", "footnote references",
                 "main-text references")


def _cell(value):
    """A cell's text, with None and whitespace-only treated as empty."""
    if value is None:
        return ""
    return str(value).strip()


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _key(s):
    """A row key as it is compared: "Å" and "Ø" are different sections."""
    return " ".join(str(s or "").casefold().split())


def _fill_of(cell):
    """The row-colour hex of a cell, or "" when it has no solid fill."""
    fill = cell.fill
    if fill is None or fill.fill_type != "solid":
        return ""
    rgb = getattr(fill.start_color, "rgb", None)
    if not isinstance(rgb, str):
        return ""
    return rgb[-6:].upper()


class Report:
    def __init__(self):
        self.violations = []   # things that are wrong
        self.notes = []        # things worth saying, not wrong
        self.stats = {}
        self.by_eye = []       # (location, how) of quotations no script vouches for

    def bad(self, rule, row, message):
        self.violations.append({"rule": rule, "row": row, "message": message})

    def note(self, message):
        self.notes.append(message)


def find_columns(sheet, report):
    """Map the logical column names onto column indexes from the header row."""
    headers = {}
    for idx, cell in enumerate(sheet[1], start=1):
        text = _norm(cell.value)
        if text:
            headers[idx] = text
    found = {}
    taken = set()
    for name, (exact, _) in COLUMNS.items():
        for idx, text in headers.items():
            if idx not in taken and text == _norm(exact):
                found[name] = idx
                taken.add(idx)
                break
    for name, header in QUOTE_COLUMNS.items():
        for idx, text in headers.items():
            if idx not in taken and text == _norm(header):
                found[name] = idx
                taken.add(idx)
                break
    for name, (_, keywords) in COLUMNS.items():
        if name in found:
            continue
        for idx, text in headers.items():
            if idx not in taken and all(k in text for k in keywords):
                found[name] = idx
                taken.add(idx)
                break
    missing = [n for n in COLUMNS if n not in found]
    if missing:
        report.bad("columns", 1,
                   "the header row has no column for: %s (found: %s)"
                   % (", ".join(missing), "; ".join(headers.values()) or "nothing"))
    return found


def read_rows(sheet, cols):
    """Every data row as a dict of logical name -> text, plus its fills."""
    rows = []
    for r in range(2, sheet.max_row + 1):
        values = {name: _cell(sheet.cell(row=r, column=idx).value)
                  for name, idx in cols.items()}
        if not any(values.values()):
            continue  # trailing blank row
        fills = {_fill_of(sheet.cell(row=r, column=idx)) for idx in cols.values()}
        rows.append({"row": r, "values": values, "fills": fills})
    return rows


def expected_fill(values):
    """The colour a row in this state must have, or None if unconstrained."""
    checked = values["checked"].lower()
    if checked == "source unavailable":
        return FILLS["unavailable"]
    if checked == "no":
        return None  # not checked yet: the skill does not prescribe a colour
    discrepancy = values["discrepancy"].lower()
    if discrepancy == "no":
        return FILLS["none"]
    if discrepancy == "yes":
        return FILLS.get(values["severity"].lower())
    return None


def is_open(part):
    """Does this quotation check leave a difference, or no comparison?"""
    if part.startswith(NOT_COMPARED):
        return True
    m = re.match(r"(?:source file|Lovdata Pro tab|copied passage|image)(?: \([^)]*\))?: (.*)", part, re.S)
    return bool(m) and not m.group(1).startswith("exact") and "(explained: " not in part


def check_rows(rows, report):
    seen = defaultdict(list)
    for entry in rows:
        r, v = entry["row"], entry["values"]
        checked = v["checked"].lower()
        discrepancy = v["discrepancy"].lower()
        severity = v["severity"].lower()

        # 1. the location column is the row's key
        if not v["location"]:
            report.bad("key", r, "no value in the location column")
        else:
            seen[v["location"]].append(r)

        # 1b. the manuscript's columns hold the manuscript's text
        if not v["reference"]:
            report.bad("reference", r, "the reference column is empty")
        for col, name in (("reference", "reference"), ("quoted", "quoted text")):
            if v[col].lower() in RESULT_WORDS:
                report.bad("reference", r,
                           "the %s column holds %r, which is a result: it was probably "
                           "written into the wrong column. Restore the %s from the "
                           "manuscript" % (name, v[col], name))

        # 2. checked is one of the three permitted values
        if checked not in CHECKED_VALUES:
            report.bad("checked", r, "checked = %r; must be one of %s"
                       % (v["checked"] or "", "/".join(CHECKED_VALUES)))
            continue

        # 3. a source nobody could read has no finding attached to it
        if checked == "source unavailable":
            for col in ("discrepancy", "type", "severity"):
                if v[col]:
                    report.bad("unavailable", r,
                               "checked = source unavailable, but %s = %r "
                               "(it must be empty)" % (col, v[col]))
            if not v["description"]:
                report.bad("unavailable", r,
                           "checked = source unavailable with no description; "
                           "say which tools were tried")
            if v["source"]:
                report.bad("unavailable", r,
                           "checked = source unavailable, but the link column has %r: it is for a source "
                           "that was read. Mention it in the description instead" % v["source"][:80])
        elif checked == "yes":
            # 4. a checked row has a verdict
            if discrepancy not in ("yes", "no"):
                report.bad("discrepancy", r,
                           "checked = yes, but discrepancy = %r; must be yes or no"
                           % (v["discrepancy"] or ""))
            elif discrepancy == "yes":
                # 5. a finding is described, labelled and graded
                if not v["type"]:
                    report.bad("finding", r, "discrepancy = yes with no type of discrepancy")
                if severity not in SEVERITIES:
                    report.bad("finding", r,
                               "discrepancy = yes, but severity = %r; must be %s"
                               % (v["severity"] or "", "/".join(SEVERITIES)))
                if not v["description"]:
                    report.bad("finding", r, "discrepancy = yes with no description")
                if not v["source"]:
                    report.bad("finding", r,
                               "discrepancy = yes with no link/reference to the "
                               "source consulted")
            else:
                for col in ("type", "severity"):
                    if v[col]:
                        report.bad("no-finding", r,
                                   "discrepancy = no, but %s = %r (it must be empty)"
                                   % (col, v[col]))
                if not v["source"]:
                    report.bad("no-finding", r,
                               "checked = yes with no link/reference to the "
                               "source consulted")

        # 6. a quotation discrepancy quotes the text it is about
        if _norm(v["type"]) == _norm("Quotation not verbatim") and not v["quoted"]:
            report.bad("quotation", r,
                       'type of discrepancy = "Quotation not verbatim" with an '
                       "empty quoted text column")

        # 6b. a green quotation was found in the source, or it says why not
        if "comparison" in v and v["quoted"] and checked == "yes":
            if not v["comparison"]:
                report.bad("comparison", r, "a quotation with nothing in the quotation check column; write the "
                                            "result with `update`")
            elif discrepancy == "no" and any(is_open(part) for part in v["comparison"].split(" | ")):
                report.bad("comparison", r, "discrepancy = no, but the quotation check says: %.200s" % v["comparison"])

        # 7. the colour says the same thing as the columns
        want = expected_fill(v)
        fills = {f for f in entry["fills"] if f}
        if want is not None:
            if len(fills) > 1:
                report.bad("colour", r, "the cells of the row have different "
                                        "fills (%s); expected %s throughout"
                           % (", ".join(sorted(fills)), want))
            elif not fills:
                report.bad("colour", r, "no row colour; expected %s" % want)
            elif fills != {want}:
                report.bad("colour", r, "row colour is %s; expected %s"
                           % (fills.pop(), want))

    for key, at in sorted(seen.items()):
        if len(at) > 1:
            report.bad("key", at[0],
                       "the location %r is used by %d rows (%s); each row needs "
                       "its own key - suffix them a, b, c ..."
                       % (key, len(at), ", ".join(str(a) for a in at)))


def check_metadata(book, rows, path, report, final):
    if "Metadata" not in book.sheetnames:
        report.bad("metadata", 0, "the workbook has no Metadata sheet")
        return
    sheet = book["Metadata"]
    meta = {}
    for r in range(1, sheet.max_row + 1):
        key = _norm(sheet.cell(row=r, column=1).value)
        if key:
            meta[key] = _cell(sheet.cell(row=r, column=2).value)
    for key in METADATA_KEYS:
        if _norm(key) not in meta:
            report.bad("metadata", 0, "the Metadata sheet has no %r row" % key)

    def as_int(key):
        raw = meta.get(_norm(key), "")
        m = re.search(r"-?\d+", raw)
        return int(m.group()) if m else None

    total = as_int("total references identified")
    notes_n = as_int("footnote references")
    text_n = as_int("main-text references")
    if total is not None and total != len(rows):
        report.bad("metadata", 0,
                   "Metadata says %d references, the sheet has %d rows"
                   % (total, len(rows)))
    if None not in (total, notes_n, text_n) and notes_n + text_n != total:
        report.bad("metadata", 0,
                   "%d footnote + %d main-text references is %d, not the %d "
                   "given as the total" % (notes_n, text_n, notes_n + text_n, total))

    name = meta.get(_norm("document name"), "")
    stem = Path(path).stem
    if name and stem.lower().startswith("kildesjekk_"):
        if _norm(Path(name).stem) != _norm(stem[len("kildesjekk_"):]):
            report.note("the file is %s but Metadata calls the document %r; "
                        'SKILL.md ("Worklist and output initialization") asks '
                        "for the two to match" % (Path(path).name, name))

    date = meta.get(_norm("date of source check"), "")
    if date and not re.match(r"^\d{4}-\d{2}-\d{2}", date):
        report.bad("metadata", 0,
                   "date of source check is %r; use ISO format (YYYY-MM-DD)" % date)
    if final and total is None:
        report.bad("metadata", 0, "no usable total in the Metadata sheet")


def summarise(rows, report, final):
    checked = Counter(r["values"]["checked"].lower() for r in rows)
    severity = Counter(r["values"]["severity"].lower() for r in rows
                       if r["values"]["discrepancy"].lower() == "yes")
    report.stats = {
        "rows": len(rows),
        "checked": {k: checked.get(k, 0) for k in CHECKED_VALUES},
        "discrepancies": sum(severity.values()),
        "by_severity": {k: severity.get(k, 0) for k in SEVERITIES},
        "by_type": dict(Counter(r["values"]["type"] for r in rows
                                if r["values"]["discrepancy"].lower() == "yes").most_common()),
    }
    how, explained = Counter(), 0
    for r in rows:
        v = r["values"]
        if not v["quoted"]:
            continue
        n = max(1, len(quote_check.quotations(v["quoted"])))
        if v["checked"].lower() == "yes":
            parts = v.get("comparison", "").split(" | ") if v.get("comparison") else [EARLIER] * n
            for part in parts:
                how[next((label for start, label in METHODS if part.startswith(start)), "not recorded")] += 1
                explained += "(explained: " in part
        else:
            how["source unavailable" if v["checked"].lower() == "source unavailable" else "not checked yet"] += n
    report.stats["quotations"] = {k: how[k] for k in [x for _, x in METHODS] + ["source unavailable", "not checked yet"] if how[k]}
    report.stats["quotations_explained"] = explained
    report.by_eye = [(r["values"]["location"], part) for r in rows if r["values"]["checked"].lower() == "yes"
                     for part in r["values"].get("comparison", "").split(" | ")
                     if part.startswith(("by eye", NOT_COMPARED)) or "(explained: " in part]
    # One description on rows that say different things is a sign that they
    # were judged as a group and not one by one.
    same = defaultdict(list)
    for r in rows:
        v = r["values"]
        if v["checked"].lower() == "yes" and len(v["description"]) > 40:
            same[v["description"]].append(v)
    for text, group in same.items():
        if len({(_norm(v["reference"]), v["quoted"]) for v in group}) > 2:
            report.note("the same description stands on %d rows with different references (%s): %.60s... "
                        "Check that each was judged on its own claim"
                        % (len(group), ", ".join(v["location"] for v in group), text))
    if checked.get("no"):
        message = ("%d row(s) still have checked = no" % checked["no"])
        if final:
            report.bad("unchecked", 0, message + "; the final verification requires this to be 0")
        else:
            report.note(message + " (still to do)")


def validate(path, *, final=False):
    report = Report()
    try:
        book = load_workbook(path)
    except Exception as e:  # noqa: BLE001 - any openpyxl failure is fatal here
        print("cannot read %s: %s" % (path, e), file=sys.stderr)
        raise SystemExit(2)
    sheet = book[book.sheetnames[0]]
    cols = find_columns(sheet, report)
    if not all(name in cols for name in COLUMNS):
        return report, []
    rows = read_rows(sheet, cols)
    check_rows(rows, report)
    check_metadata(book, rows, path, report, final)
    summarise(rows, report, final)
    return report, rows


class UpdateRefused(Exception):
    pass


def open_rows(path):
    """The workbook, its main sheet, the columns, and location -> row."""
    try:
        book = load_workbook(path)
    except Exception as e:  # noqa: BLE001 - any openpyxl failure is fatal here
        print("cannot read %s: %s" % (path, e), file=sys.stderr)
        raise SystemExit(2)
    sheet = book[book.sheetnames[0]]
    report = Report()
    cols = find_columns(sheet, report)
    if not all(name in cols for name in COLUMNS):
        raise UpdateRefused(report.violations[0]["message"])
    at = defaultdict(list)
    for entry in read_rows(sheet, cols):
        at[entry["values"]["location"]].append(entry["row"])
    return book, sheet, cols, at


def find_row(at, key):
    rows = at.get(key, [])
    if not rows:
        raise UpdateRefused("no row has the location %r" % key)
    if len(rows) > 1:
        raise UpdateRefused("%d rows have the location %r (rows %s); give each its own key first"
                            % (len(rows), key, ", ".join(map(str, rows))))
    return rows[0]


def save(book, path):
    """Write to a temporary file and rename it over the worklist."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        book.save(tmp)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def finish_row(sheet, cols, row):
    """Colour a row by its state, and refuse it if it breaks an invariant."""
    values = {name: _cell(sheet.cell(row=row, column=idx).value) for name, idx in cols.items()}
    want = expected_fill(values)
    fill = PatternFill(fill_type="solid", start_color=want) if want else PatternFill()
    for idx in cols.values():
        sheet.cell(row=row, column=idx).fill = fill
    report = Report()
    check_rows([{"row": row, "values": values, "fills": {want} if want else set()}], report)
    if report.violations:
        raise UpdateRefused("%s: %s" % (values["location"],
                                        "; ".join(v["message"] for v in report.violations)))


def set_text(cell, text):
    """Write text as text: a description starting with "=" is not a formula,
    and a form feed (pdftotext's page break) is not allowed in a cell."""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text) if text else text
    cell.value = text or None
    if text:
        cell.data_type = "s"


def as_list(value):
    return [str(x) for x in (value if isinstance(value, (list, tuple)) else [value]) if str(x or "").strip()]


def clean(text):
    """Text for the quotation check column, whose own signs are " | " and ()."""
    return " ".join(str(text).split()).replace(" | ", " / ").replace("(", "[").replace(")", "]")


def compare_quotations(quoted, evidence, green, label, say):
    """(source's words, quotation check) for a checked row. Raises UpdateRefused
    when a green row has a difference, or nothing to show for its quotation."""
    files, found, receipts = (as_list(evidence.get(f)) for f in ("text_file", "found", "receipt"))
    by_eye, explained = (clean(evidence.get(f) or "") for f in ("by_eye", "explained"))
    if not (files or found or receipts or by_eye):
        if green:
            raise UpdateRefused(
                "%s: the row has a quotation, so \"no discrepancy\" needs the source's words: --text-file FILE (the text "
                "the skill saved), --receipt (lovdata-pro's checkQuotes) or --found \"...\" (the passage copied from the "
                "tool's answer, with some words before and after the quotation). For an image: --by-eye \"why\" and "
                "--found with the words you read" % label)
        return "", " | ".join([NOT_COMPARED] * max(1, len(quote_check.quotations(quoted))))
    try:
        results = quote_check.compare_cell(quoted, files, found, receipts)
    except quote_check.EvidenceError as e:
        raise UpdateRefused("%s: %s" % (label, e))
    if not results:
        raise UpdateRefused("%s: no words to compare in the quoted text" % label)
    words, checks, problems, used = [], [], [], False
    for n, r in enumerate(results, start=1):
        which = "" if len(results) == 1 else "quotation %d (%.60s): " % (n, r["quotation"])
        if r["method"] is None:
            if by_eye:
                words.append("")
                checks.append("by eye: %s" % by_eye)
            else:
                problems.append(which + ("no receipt fits this quotation. Send it to checkQuotes exactly as it stands in the "
                                         "row, and copy the receipt whole; if checkQuotes gives no receipt, find the passage "
                                         "with grep and give it with --found" if receipts else "nothing to compare it with"))
                checks.append(NOT_COMPARED)
                words.append("")
            continue
        verdict, text = r["verdict"], quote_check.describe(r)
        image = by_eye and r["method"] == "copied passage"
        where = ", ".join(clean(x) for x in ([by_eye] if image else [r["name"]]) + [" / ".join(r["pages"])] if x)
        head = ("image" if image else r["method"]) + (" (%s)" % where if where else "")
        notes = list(r["notes"])
        short = r["method"] == "copied passage" and verdict != "not found" and r["outside"] < 3
        if short and explained:
            used = True
            notes.append("explained: " + explained)
        elif short:
            problems.append(which + "the passage in --found is only the quotation itself. Copy it from the tool's answer, "
                                    "not from the manuscript, with at least three of the source's words around it")
        if verdict == "not found" or verdict != "exact" and not explained:
            advice = {
                "not found": "Is it the right document and passage? If the text is unreadable there, look at the page image "
                             "(--by-eye \"why\" with --found)",
                "marks": "That is a low-severity discrepancy",
            }.get(verdict, "Record the discrepancy; or, only if it is settled that it is none (an OCR error seen on the "
                           "page image, emphasis the author says is added), give --explained \"why\"")
            problems.append("%s%s. %s" % (which, text, advice))
        elif verdict != "exact":
            used = True
            text += " (explained: %s)" % explained
        words.append(r["source_text"])
        checks.append(clean_check("%s: %s%s" % (head, text, "; " + "; ".join(notes) if notes else "")))
        at = [", ".join(r["pages"])] + (["last paragraph number (or numbered heading) before it: %s" % r["paragraph"]] if r["paragraph"] else [])
        say("%s: %s%s - %s%s" % (label, which, text, head, "".join("; " + x for x in notes + [a for a in at if a])))
    if green and problems:
        raise UpdateRefused("%s: %s" % (label, " || ".join(problems)))
    if explained and not used:
        say("%s: --explained was not needed, and is not saved" % label)
    return " | ".join(words) if any(words) else "", " | ".join(checks)


def clean_check(text):
    return " ".join(text.split()).replace(" | ", " / ")


def add_quote_columns(sheet, cols):
    """Give an older worklist the two columns, at the end."""
    if all(name in cols for name in QUOTE_COLUMNS):
        return
    rows, last = read_rows(sheet, cols), max(cols.values())
    last = max([last] + [c.column for c in sheet[1] if _cell(c.value)])
    for name, header in QUOTE_COLUMNS.items():
        if name in cols:
            continue
        last += 1
        cols[name] = last
        cell = sheet.cell(row=1, column=last, value=header)
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = WIDTHS[name]
        for entry in rows:
            new = sheet.cell(row=entry["row"], column=last)
            new.fill = copy.copy(sheet.cell(row=entry["row"], column=cols["location"]).fill)
            new.alignment = Alignment(wrap_text=True, vertical="top")
            v = entry["values"]
            if name == "comparison" and v["quoted"] and v["checked"].lower() == "yes":
                new.value = EARLIER


def apply_result(sheet, cols, at, done, result, say=lambda line: None):
    """Write one result on its rows, or raise UpdateRefused."""
    if not isinstance(result, dict):
        raise UpdateRefused("each result must be an object with a key and its fields")
    result = dict(result)
    keys = result.pop("keys", None) or result.pop("key", None)
    keys = [str(k) for k in (keys if isinstance(keys, (list, tuple)) else [keys] if keys is not None else [])]
    if not keys:
        raise UpdateRefused("a result has no key")
    evidence = {f: result.pop(f) for f in EVIDENCE_FIELDS if f in result}
    unknown = set(result) - set(RESULT_FIELDS)
    if unknown:
        raise UpdateRefused("%s: cannot set %s; an update sets only %s"
                            % (", ".join(keys), ", ".join(sorted(unknown)), ", ".join(RESULT_FIELDS + EVIDENCE_FIELDS)))
    rows = [find_row(at, key) for key in keys]
    twice = [k for k in keys if k in done or keys.count(k) > 1]
    if twice:
        raise UpdateRefused("%s: given more than one result" % ", ".join(sorted(set(twice))))
    quoted = {_cell(sheet.cell(row=r, column=cols["quoted"]).value) for r in rows}
    if len(quoted) > 1:
        raise UpdateRefused("%s have different quoted texts, so one check does not cover them all"
                            % ", ".join(keys))
    compared = {"words": "", "comparison": ""}
    if any(quoted) and _cell(result.get("checked")).lower() == "yes":
        green = _cell(result.get("discrepancy")).lower() == "no"
        compared["words"], compared["comparison"] = compare_quotations(
            next(iter(quoted)), evidence, green, ", ".join(keys), say)
        if not green and "not verbatim" in _cell(result.get("type")).lower() and compared["comparison"] \
                and not any(is_open(part) for part in compared["comparison"].split(" | ")):
            say("%s: NOTE: recorded as not verbatim, but the script finds no difference" % ", ".join(keys))
        add_quote_columns(sheet, cols)
    elif any(_cell(x) for x in evidence.values()):
        say("%s: the evidence was not used: %s" % (", ".join(keys), "the row has no quoted text" if not any(quoted)
                                                    else "the row is not checked = yes"))
    cells = [sheet.cell(row=r, column=idx) for r in rows for idx in cols.values()]
    before = [(cell, cell.value, cell.data_type, copy.copy(cell.fill)) for cell in cells]
    try:
        for row in rows:
            for name in RESULT_FIELDS:
                value = _cell(result.get(name))
                if name in ("checked", "discrepancy", "severity"):
                    value = value.lower()
                set_text(sheet.cell(row=row, column=cols[name]), value)
            for name in QUOTE_COLUMNS:
                if name in cols:
                    set_text(sheet.cell(row=row, column=cols[name]), compared[name])
            finish_row(sheet, cols, row)
    except UpdateRefused:
        for cell, value, data_type, fill in before:
            cell.value, cell.fill = value, fill
            cell.data_type = data_type
        raise
    done.extend(keys)


def update(path, results, say=lambda line: None):
    """Apply results, each {"keys": [...], "checked": ..., ...}. Returns the
    keys updated and the reasons for the results refused; `say` gets a line
    about each quotation compared."""
    book, sheet, cols, at = open_rows(path)
    done, refused = [], []
    for result in results:
        try:
            apply_result(sheet, cols, at, done, result, say)
        except UpdateRefused as e:
            refused.append(str(e))
    if done:
        drop_stats(book)
        save(book, path)
    return done, refused


ROW_FIELDS = {"key", "reference", "quoted"}
WIDTHS = {"location": 22, "checked": 12, "reference": 60, "quoted": 50, "discrepancy": 12, "type": 24,
          "severity": 10, "description": 60, "source": 40, "words": 50, "comparison": 40}


def check_new_rows(rows, taken=()):
    """The extracted references as (key, reference, quoted), or UpdateRefused
    with everything that is wrong with them."""
    problems, out, seen = [], [], {_key(k) for k in taken}
    for n, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or set(row) - ROW_FIELDS:
            problems.append("entry %d: must be an object with key, reference and quoted only" % n)
            continue
        key, reference, quoted = (_cell(row.get(f)) for f in ("key", "reference", "quoted"))
        if not key or not reference:
            problems.append("entry %d (%s): needs both a key and a reference" % (n, key or reference or "empty"))
        elif _key(key) in seen:
            problems.append("entry %d: the key %r is already used" % (n, key))
        elif reference.lower() in RESULT_WORDS or quoted.lower() in RESULT_WORDS:
            problems.append("entry %d (%s): the reference or quotation is a result word" % (n, key))
        seen.add(_key(key))
        out.append((key, reference, quoted))
    if not rows:
        problems.append("there are no rows")
    if problems:
        raise UpdateRefused("; ".join(problems))
    return out


def write_row(sheet, cols, row, values):
    for name, idx in cols.items():
        set_text(sheet.cell(row=row, column=idx), values.get(name, ""))
        sheet.cell(row=row, column=idx).alignment = Alignment(wrap_text=True, vertical="top")


def set_meta(sheet, key, value):
    """Set a Metadata row, adding it at the end if it is not there."""
    for r in range(1, sheet.max_row + 1):
        if _norm(sheet.cell(row=r, column=1).value) == _norm(key):
            sheet.cell(row=r, column=2).value = value
            return
    sheet.append([key, value])


CLOSING = re.compile(r"(?i)^(checked|source unavailable|discrepancies(, .*)?|quotations(, .*)?)$")


def drop_stats(book):
    """Remove the closing statistics: they are out of date as soon as a row
    changes, and `finish` writes them again."""
    if "Metadata" in book.sheetnames:
        meta = book["Metadata"]
        for r in range(meta.max_row, 0, -1):
            if CLOSING.match(_cell(meta.cell(row=r, column=1).value)):
                meta.delete_rows(r)


def set_counts(book, sheet, cols):
    keys = [e["values"]["location"] for e in read_rows(sheet, cols)]
    text = sum(k.lower().startswith("text") for k in keys)
    meta = book["Metadata"]
    set_meta(meta, "Total references identified", len(keys))
    set_meta(meta, "Footnote references", len(keys) - text)
    set_meta(meta, "Main-text references", text)
    return len(keys), len(keys) - text, text


def init(path, rows, document):
    if Path(path).exists():
        raise UpdateRefused("%s already exists; resume from it, or rename it first" % path)
    rows = check_new_rows(rows)
    book = Workbook()
    sheet = book.active
    sheet.title = "Kildesjekk"
    headers = {}
    for name, (header, _) in COLUMNS.items():
        headers[name] = header
        if name == "quoted":
            headers.update(QUOTE_COLUMNS)
    cols = {name: i for i, name in enumerate(headers, start=1)}
    for name, idx in cols.items():
        cell = sheet.cell(row=1, column=idx, value=headers[name])
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = WIDTHS[name]
    sheet.freeze_panes = "B2"
    for r, (key, reference, quoted) in enumerate(rows, start=2):
        write_row(sheet, cols, r, {"location": key, "checked": "no", "reference": reference, "quoted": quoted})
    meta = book.create_sheet("Metadata")
    meta.append(["Document name", document])
    meta.append(["Date of source check", datetime.date.today().isoformat()])
    meta.column_dimensions["A"].width, meta.column_dimensions["B"].width = 36, 40
    counts = set_counts(book, sheet, cols)
    save(book, path)
    return counts


def add(path, rows, after=None):
    """Insert references found later: after the row `after`, else at the end."""
    book, sheet, cols, at = open_rows(path)
    if "Metadata" not in book.sheetnames:
        raise UpdateRefused("the workbook has no Metadata sheet")
    rows = check_new_rows(rows, taken=at)
    start = find_row(at, after) + 1 if after else max((r for rs in at.values() for r in rs), default=1) + 1
    if after:
        sheet.insert_rows(start, len(rows))
    for r, (key, reference, quoted) in enumerate(rows, start=start):
        write_row(sheet, cols, r, {"location": key, "checked": "no", "reference": reference, "quoted": quoted})
    counts = set_counts(book, sheet, cols)
    drop_stats(book)
    save(book, path)
    return counts


def write_stats(path, report):
    """The closing statistics, as rows in the Metadata sheet."""
    book, sheet, cols, _ = open_rows(path)
    drop_stats(book)
    meta, stats = book["Metadata"], report.stats
    set_meta(meta, "Checked", stats["checked"]["yes"])
    set_meta(meta, "Source unavailable", stats["checked"]["source unavailable"])
    set_meta(meta, "Discrepancies", stats["discrepancies"])
    for name in SEVERITIES:
        set_meta(meta, "Discrepancies, %s severity" % name, stats["by_severity"][name])
    for label, n in stats["by_type"].items():
        set_meta(meta, "Discrepancies, type: %s" % label, n)
    if stats["quotations"]:
        set_meta(meta, "Quotations", sum(stats["quotations"].values()))
        for label, n in stats["quotations"].items():
            set_meta(meta, "Quotations, %s" % label, n)
        if stats["quotations_explained"]:
            set_meta(meta, "Quotations, with a difference explained", stats["quotations_explained"])
    save(book, path)


def move_quote(path, source, target, text=None):
    """Move a quotation (all of the cell, or `text`) to another row. Both rows
    go back to checked = no: neither has been compared as it now stands."""
    book, sheet, cols, at = open_rows(path)
    if source == target:
        raise UpdateRefused("the two keys are the same")
    rows = [find_row(at, source), find_row(at, target)]
    cells = [sheet.cell(row=r, column=cols["quoted"]) for r in rows]
    old, there = _cell(cells[0].value), _cell(cells[1].value)
    if not old:
        raise UpdateRefused("%s has no quoted text" % source)
    parts = old.split(" | ")
    if text is None:
        moved, left = parts, []
    elif text.strip() in parts:
        moved, left = [text.strip()], list(parts)
        left.remove(text.strip())
    else:
        raise UpdateRefused("%s does not have that quotation; it has: %s" % (source, old))
    set_text(cells[0], " | ".join(left))
    set_text(cells[1], " | ".join(([there] if there else []) + moved))
    for row in rows:
        for name in RESULT_FIELDS + tuple(n for n in QUOTE_COLUMNS if n in cols):
            set_text(sheet.cell(row=row, column=cols[name]), "no" if name == "checked" else "")
        finish_row(sheet, cols, row)
    drop_stats(book)
    save(book, path)


def _bare(text):
    """A passage as it is compared for coverage: letters and digits only."""
    text = re.sub(r"\[(?:fn|en) [^\]]+\]", "", text)
    return "".join(c for c in text.casefold() if c.isalnum())


class _Markdown:
    """A Markdown manuscript as `coverage` needs it: `notes`, numbered in the
    order of their marks as the compiled document does, and `quotes()`."""

    _QUOTE = re.compile("«[^«»]{2,1500}»|“[^“”]{2,1500}”|\"[^\"\n]{2,1500}\"")

    class _Note:
        def __init__(self, text):
            self.text = text

    def __init__(self, path):
        try:
            text = Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        except (OSError, ValueError) as e:
            raise UpdateRefused("cannot read %s: %s" % (path, e))
        texts = {}

        def note(m):
            texts[m.group(1)] = " ".join(m.group(2).split())
            return ""

        body = re.sub(r"(?m)^\[\^([^\]\s]+)\]:[ \t]*(.*(?:\n(?:[ \t]+\S.*|[ \t]*(?=\n[ \t]+\S)))*)", note, text)
        body = re.sub(r"(?s)^---\n.*?\n---\n|<!--.*?-->|(?m:^```.*?^```)", "", body)
        self.notes, self.body, numbers = {}, "", {}

        def mark(m):
            inline = m.group(2)
            key = m.group(1) if inline is None else "^%d" % m.start()
            if key not in numbers:
                numbers[key] = "fn %d" % (len(numbers) + 1)
                self.notes[numbers[key]] = self._Note(texts.pop(key, "(the note's text is missing)") if inline is None else inline)
            return "[%s]" % numbers[key]

        self.body = re.sub(r"\[\^([^\]\s]+)\]|\^\[((?:[^\[\]]|\[[^\[\]]*\])*)\]", mark, body)
        for key, t in texts.items():  # a note that no mark points to
            self.notes["fn ^" + key] = self._Note(t)

    def quotes(self):
        section, out = "", []
        for block in re.split(r"\n\s*\n", self.body):
            if m := re.match(r"\s*#{1,6} (.+)", block):
                section = m.group(1).strip()
            for m in self._QUOTE.finditer(block):
                after = re.search(r"\[(fn [^\]]+)\]", block[m.end():])
                out.append((section, "text", "marks", m.group(), after.group(1) if after else "", ""))
        for label, n in self.notes.items():
            out += [(section, label, "marks", m.group(), label, "") for m in self._QUOTE.finditer(n.text)]
        return out


def coverage(path, manuscript):
    """(notes without a row, quoted passages in no row's quoted text). It
    reports, and does not judge: a note can be without a source, and words in
    quotation marks can be a title or a term."""
    import word_manuscript
    try:
        ms = _Markdown(manuscript) if str(manuscript).lower().endswith((".md", ".markdown")) else word_manuscript.Manuscript(manuscript)
    except word_manuscript.ManuscriptError as e:
        raise UpdateRefused(str(e))
    _, sheet, cols, _ = open_rows(path)
    rows = read_rows(sheet, cols)
    keys = [e["values"]["location"].casefold() for e in rows]
    quoted = [_bare(part) for e in rows for part in e["values"]["quoted"].split(" | ")]
    alone = []
    for label in ms.notes:
        n = label.split(" ", 1)[1].casefold()
        want = re.compile(r"(?:(?:fn|en|note|sluttnote|endnote)\W*)?" + re.escape(n) + r"(?![\d.])")
        if not any(want.match(k) for k in keys):
            alone.append((label, " ".join(ms.notes[label].text.split())))
    loose = []
    for section, where, _, text, label, _ in ms.quotes():
        q = _bare(text)
        if q and not any(q in x or (len(x) > 15 and x in q) for x in quoted if x):
            loose.append(("sec. %s" % section if where == "text" else where, label or "no note after it", " ".join(text.split())))
    return alone, loose


def print_coverage(alone, loose):
    print("%d note(s) without a row in the worklist%s" % (len(alone), ":" if alone else "."))
    for label, text in alone:
        print("  [%s] %.160s" % (label, text or "(empty)"))
    print("%d quoted passage(s) that no row has in its quoted text column%s" % (len(loose), ":" if loose else "."))
    for where, label, text in loose:
        print("  %s | %s | %.200s" % (where, label, text))
    if alone or loose:
        print("Go through each: a source or a quotation that was missed gets a row (`add`); a note without a source, a title and "
              "a term do not.")


def load_results(name):
    try:
        raw = sys.stdin.buffer.read() if name == "-" else Path(name).read_bytes()
        data = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError) as e:
        raise UpdateRefused("cannot read the results in %s: %s" % (name, e))
    return data if isinstance(data, list) else [data]


def print_report(path, report, closing=False):
    stats = report.stats
    print("%s - %d rows" % (Path(path).name, stats.get("rows", 0)))
    if stats:
        c = stats["checked"]
        print("  checked:       yes %d | source unavailable %d | no %d"
              % (c["yes"], c["source unavailable"], c["no"]))
        s = stats["by_severity"]
        print("  discrepancies: %d (high %d | medium %d | low %d)"
              % (stats["discrepancies"], s["high"], s["medium"], s["low"]))
        if stats["by_type"]:
            print("  by type:       " + " | ".join("%s %d" % x for x in stats["by_type"].items()))
        if stats["quotations"]:
            print("  quotations:    %d (%s)" % (sum(stats["quotations"].values()),
                                                " | ".join("%s %d" % x for x in stats["quotations"].items())))
        if closing and report.by_eye:
            print("  quotations to tell the user about:")
            for location, part in report.by_eye:
                print("    %s: %.300s" % (location, part))
    for n in report.notes:
        print("  note: %s" % n)
    if not report.violations:
        print("  no violations: the worklist is well formed.")
        print("  (This says nothing about whether the sources were really "
              "consulted, or passages copied faithfully.)")
        return
    print("  %d violation(s):" % len(report.violations))
    for v in report.violations:
        where = "row %d" % v["row"] if v["row"] else "workbook"
        print("    [%s] %s: %s" % (v["rule"], where, v["message"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check a worklist against the row invariants")
    v.add_argument("path")
    v.add_argument("--final", action="store_true",
                   help="also apply the end-of-job rules of the final verification step (no row may be "
                        "left unchecked)")
    v.add_argument("--json", action="store_true", help="machine-readable output")
    u = sub.add_parser("update", help="write the result of a check on one or more rows")
    u.add_argument("path")
    u.add_argument("keys", nargs="*", metavar="KEY",
                   help="the row's location; several only for rows with the same source, "
                        "pinpoint, claim and quotation")
    u.add_argument("--from", dest="results", metavar="FILE",
                   help='many results at once, as JSON: [{"key": "12a", "checked": "yes", '
                        '"discrepancy": "no", "source": "..."}, {"keys": ["19b", "20"], ...}]; - for stdin')
    u.add_argument("--checked", choices=CHECKED_VALUES)
    u.add_argument("--discrepancy", choices=("yes", "no"))
    u.add_argument("--type")
    u.add_argument("--severity", choices=SEVERITIES)
    u.add_argument("--description")
    u.add_argument("--source", help="link/reference to the source consulted")
    u.add_argument("--text-file", action="append", metavar="FILE",
                   help="the source's text as a skill saved it; the quotation is looked up in it")
    u.add_argument("--found", action="append", metavar="TEXT",
                   help="the source's passage, copied from the tool's answer, with some words around the quotation")
    u.add_argument("--receipt", action="append", help="from lovdata-pro's checkQuotes, one per quotation")
    u.add_argument("--by-eye", metavar="WHY", help="why no script can compare (e.g. read from a page image)")
    u.add_argument("--explained", metavar="WHY", help="why a difference the script finds is no discrepancy")
    n = sub.add_parser("init", help="make the worklist from the extracted references")
    a = sub.add_parser("add", help="add references found later")
    for x in (n, a):
        x.add_argument("path")
        x.add_argument("--from", dest="results", metavar="FILE", required=True,
                       help='JSON: [{"key": "12a", "reference": "...", "quoted": "..."}, ...]; - for stdin')
    n.add_argument("--document", required=True, help="the manuscript's file name")
    a.add_argument("--after", metavar="KEY", help="insert after this row (default: at the end)")
    f = sub.add_parser("finish", help="validate --final, then write the statistics to the Metadata sheet")
    f.add_argument("path")
    q = sub.add_parser("move-quote", help="move a quotation to the row it belongs to")
    q.add_argument("path")
    q.add_argument("source", metavar="FROM")
    q.add_argument("target", metavar="TO")
    q.add_argument("--text", help="which quotation, when the row has several (separated by ' | ')")
    c = sub.add_parser("coverage", help="notes and quoted passages of the manuscript that no row covers")
    c.add_argument("path")
    c.add_argument("manuscript", help="the manuscript (.docx)")
    args = parser.parse_args(argv)

    if args.command == "coverage":
        try:
            print_coverage(*coverage(args.path, args.manuscript))
        except UpdateRefused as e:
            print("cannot compare: %s" % e, file=sys.stderr)
            return 2
        return 0
    refused = []
    if args.command in ("init", "add", "update", "move-quote"):
        try:
            if args.command in ("init", "add"):
                rows = load_results(args.results)
                counts = init(args.path, rows, args.document) if args.command == "init" \
                    else add(args.path, rows, args.after)
                print("%d references: %d in notes, %d in the main text" % counts)
            elif args.command == "move-quote":
                move_quote(args.path, args.source, args.target, args.text)
                print("moved the quotation from %s to %s; both rows are now checked = no"
                      % (args.source, args.target))
            else:
                given = {f: getattr(args, f) for f in RESULT_FIELDS + EVIDENCE_FIELDS if getattr(args, f) is not None}
                if bool(args.results) == bool(args.keys) or (args.results and given):
                    u.error("give either keys with --checked ..., or --from FILE")
                if args.keys and not args.checked:
                    u.error("--checked is required")
                results = load_results(args.results) if args.results else [dict(given, keys=args.keys)]
                lines = []
                done, refused = update(args.path, results, lines.append)
                for line in lines:
                    print("  " + line)
                print("updated %d row(s): %s" % (len(done), ", ".join(done) or "none"))
                for reason in refused:
                    print("REFUSED, not saved: %s" % reason)
                if not done:
                    return 1
        except UpdateRefused as e:
            print("REFUSED, nothing was changed: %s" % e, file=sys.stderr)
            return 1
        # fall through: every save is followed by a validation of the whole file

    report, _ = validate(args.path, final=getattr(args, "final", args.command == "finish"))
    if getattr(args, "json", False):
        print(json.dumps({"file": args.path, "stats": report.stats,
                          "violations": report.violations,
                          "notes": report.notes}, indent=2, ensure_ascii=False))
    else:
        print_report(args.path, report, closing=args.command == "finish")
    if args.command == "finish":
        if report.violations:
            print("  statistics not written: fix the violations first")
            return 1
        write_stats(args.path, report)
        print("  statistics written to the Metadata sheet")
    if args.command == "validate":
        return 1 if report.violations else 0
    # What was asked for is saved, whatever the report says about other rows.
    return 1 if refused else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:              # "| head": everything was saved before it was printed
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)
