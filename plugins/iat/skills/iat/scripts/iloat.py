"""The ILO Administrative Tribunal's judgments, from Triblex. That site gives scripts a
Cloudflare challenge, so scripts/browser/triblex.js fetches the PDF in the
browser, and `iat.py add` takes it from the tool result that was saved as a file.
How it is built: docs/iat.md in the repo.
"""
from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

import pdf_text as pt
import reader

TRIBLEX = "https://wwwex.ilo.org/dyn/triblex/triblexmain."
_RECORD = re.compile(r"TRIBLEX-PDF;(LON\.\d\d|\d{1,4});(EN|FR);(\d+);([0-9a-f]{64});([^;]*);END;")


def number(text: str) -> str | None:
    """"ILOAT Judgment No. 4000" -> "4000"; "LON.3" -> "LON.03" (the League of Nations tribunal). Only when the tribunal is named."""
    if m := re.search(r"(?i)\bLON\b\W*(\d{1,2})(?!\d)|\bLeague of Nations\b\D*(\d{1,2})(?!\d)", text):
        return f"LON.{int(m.group(1) or m.group(2)):02}"
    if m := re.search(r"(?i)\b(?:ILO(?:AT)?|TAOIT|triblex)\b\D*(\d{1,4})(?!\d)", text) or re.search(r"(?i)(?<!\d)(\d{1,4}),?\s*\(?(?:ILOAT|TAOIT)\b", text):
        return str(int(m.group(1)))
    return None


def files(n: str, lang: str) -> Path:
    return reader.cache_dir() / "docs" / f"ILOAT_{n}-{lang}.pdf"


def link(n: str, lang: str) -> str:
    param = "." + n[4:].removesuffix("0") if n.startswith("LON.") else n  # a decimal to Triblex: LON.30 is .3
    return f"{TRIBLEX}fullText?p_lang=en&p_judgment_no={param}&p_language_code={lang.upper()}"


def add(path: str) -> None:
    """Take the PDFs out of a saved result of __tx.pdf()."""
    f = Path(path)
    if not f.is_file():
        raise SystemExit(f"No such file: {f}")
    raw = f.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"\\u00(2b|2f|3d)", lambda m: chr(int(m.group(1), 16)), raw, flags=re.I).replace("\\/", "/")  # as JSON can write base64
    found = list(_RECORD.finditer(raw))
    if not found:
        raise SystemExit("No whole PDF in this file. It should hold the result of `await __tx.pdf(\"4000\")`, from \"TRIBLEX-PDF;\" to \";END;\"."
                         + (" The result was cut off: tell the user, and use their own download instead (--file)." if "TRIBLEX-PDF;" in raw else ""))
    for m in found:
        n, lang, size, digest, text = m.groups()
        try:
            data = base64.b64decode(re.sub(r"\s+|\\[nr]", "", text), validate=True)
        except ValueError:
            data = b""
        if len(data) != int(size) or hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"The PDF of ILOAT {n} was damaged on the way (its size or checksum is wrong): nothing was kept. Fetch it once more.")
        out = files(n, lang.lower())
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        for old in out.parent.glob(out.stem + ".*txt"):
            old.unlink()
        print(f"Kept: ILOAT Judgment {n}, {'French' if lang == 'FR' else 'English'} ({len(data)} bytes). Read it: get \"ILOAT {n}\"" + (" --lang fr" if lang == "FR" else ""))


def other(text: str, n: str) -> str:
    """What to say when the first pages do not show the judgment's number."""
    top = "".join(text.split("\f")[:2])
    numbers = re.findall(r"(?i)\b(?:judgment|jugement)\s+n\W{0,2}(?:o|os)?\W{0,3}(\d+)\b", top)
    own = n[4:].lstrip("0") if n.startswith("LON.") else n
    if not top.strip() or own in numbers:
        return ""
    return (f"WRONG DOCUMENT? Its first pages do not show the number {own}" + (f", but \"Judgment No. {numbers[0]}\"" if numbers else "") + f". Do not cite it as {own}: try the other language version, and tell the user.")


def unnumbered(text: str) -> None:
    """Old judgments print no numbers: then the advice to look for hidden ones, meant for scans, is wrong."""
    if text.strip() and not pt.parts(text):
        pt.NO_NUMBERS = ("The judgment has no numbered paragraphs: read it with `page`, and cite by page. The pages are those of Triblex's PDF, a later copy, not of the first print: say so.")


def open_doc(n: str, lang: str) -> tuple[Path, str]:
    """(PDF, text) of a judgment that has been added; exits with how to fetch it."""
    pdf = files(n, lang)
    if not pdf.is_file():
        raise SystemExit(f"NOT FETCHED YET: ILOAT Judgment {n} ({lang.upper()}). Whether it exists is not known here. Triblex answers only the browser (SKILL.md, \"The ILO Administrative Tribunal\"):\n"
                         f"  1. in the Triblex tab: await __tx.pdf(\"{n}\", \"{lang.upper()}\")\n  2. here: iat.py add <the file that the result was saved in>\n"
                         f"Without the browser: give the user {link(n, lang)} and read their PDF with --file.")
    text = reader.text_of(pdf, reader.text_file(pdf))
    own = n[4:].lstrip("0") if n.startswith("LON.") else n
    print("ILO Administrative Tribunal, " + (f"League of Nations period, Judgment No. {own} ({n} on Triblex)" if own != n else f"Judgment No. {n}") + f"\nURL: {link(n, lang)}")
    reader.warn_scan(pdf, text, False)
    if wrong := other(text, n):
        print(wrong)
    else:
        language(text)
    return pdf, text


def is_iloat(text: str) -> bool:
    """Whether a PDF that the user has is one of the Tribunal's."""
    return bool(re.search(r"(?i)LEAGUE OF NATIONS ADMINISTRATIVE TRIBUNAL|International Labour Organization\s+Tribunal administratif|\bJugement n\W?o? \d+\b.{0,900}TRIBUNAL ADMINISTRATIF|"
                          r"\bIn re\b.{0,300}\b(?:Judgment|Jugement) n\W?o\W{0,3}\d+\b.{0,200}\b(?:ADMINISTRATIVE TRIBUNAL|TRIBUNAL ADMINISTRATIF)",
                          text[:2500], re.S))


def language(text: str) -> None:
    m = re.search(r"(?i)Registry.s translation,\s+the\s+(\w+)\s+text\s+alone\s+being\s+authoritative|Traduction du greffe,\s+seul le texte (\w+)\s+fait foi", text[:3000])
    if m:
        name = {"anglais": "English", "français": "French", "francais": "French"}.get((m.group(1) or m.group(2)).lower(), m.group(1) or m.group(2))
        print(f"A TRANSLATION BY THE REGISTRY: only the {name} text is authoritative. Say so when you quote this one, or fetch the {name} one.")
    elif text.strip():
        print("Not marked as a translation by the Registry, so this should be the authoritative text (\"Original\" in __tx.detail settles it).")


_BEGINS = re.compile(r"(?m)^[ ]*(CONSIDERATIONS?|CONSID[ÉE]RATIONS?|CONSID[ÈE]RE)[ ]*:?[ ]*$")
_DECIDES = re.compile(r"(?m)^[ ]*(DECISION|D[ÉE]CISION|D[ÉE]CIDE|Par ces motifs|ON (?:THE|THESE) GROUNDS[^\n]*)[ ]*[:,]?[ ]*$")


_OLD = re.compile(r"(?m)^[ ]*((?:ON|AS TO|IN)(?: [A-Z][A-Z'\u2019-]*){1,8}|COMPETENCE|RECEIVABILITY|MERITS|SUBSTANCE|COSTS)[ ]*:?[ ]*$")


def places(text: str) -> list[tuple[int, str]]:
    """[(position, name)] for `grep`: what comes before the considerations (facts and pleas), each consideration, the decision. Prints what it found."""
    begins = _BEGINS.search(text)
    if not begins:
        print("No heading \"Considerations\" was recognised, as in many older judgments: the facts, the parties' pleas and the reasoning are not told apart. "
              "Read the place in the text, and cite by page where the judgment prints no numbers.")
        return [(m.start(), f"under {m.group(1)!r}") for m in _OLD.finditer(text)]
    decides = next((m for m in reversed(list(_DECIDES.finditer(text))) if m.start() > begins.end()), None)
    end = decides.start() if decides else len(text)
    out = [(0, "BEFORE THE CONSIDERATIONS (facts and the parties' pleas)")]
    out += [(p, f"consideration {n}") for run in pt.parts(text)[:1] for n, p in run if begins.start() < p < end]
    page = lambda at: text.count("\f", 0, at) + 1  # noqa: E731
    print(f"Before the considerations (PDF pages 1-{page(begins.start())}): the facts and what the parties pleaded, not the Tribunal's view. "
          "In the considerations too it quotes rules and earlier judgments and restates pleas: say whose words they are. "
          + (f"Considerations {out[1][1].split()[1]}-{out[-1][1].split()[1]} from page {page(begins.start())}." if len(out) > 1 else "The considerations have no numbers that were recognised.")
          + (f" The decision: page {page(decides.start())}." if decides else ""))
    if len(out) == 1:
        out.append((begins.start(), "the considerations"))
    return out + ([(decides.start(), "the decision")] if decides else [])
