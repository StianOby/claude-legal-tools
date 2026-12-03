#!/usr/bin/env python3
"""
zotero_act.py — a Zotero-ready item for the Norwegian text of an EU act as
published in the EEA Supplement (EØS-tillegget til EU-tidende).

    python3 zotero_act.py <act> --out DIR [--no-pdf]

<act> is anything `eea_lex.py factsheet` accepts (32016R0679,
"Regulation 2016/679", an EEA-Lex link). Writes into DIR:

    <base>.pdf          the Norwegian translation EFTA publishes
    <base>.rdf          Zotero RDF — drag into Zotero; the PDF must sit beside it
    <base>.zotero.json  the same item for Zoteus's zotero_create_items

The item is a Zotero `statute`, as the EØS-tillegget items in the shared
group library "Norsk henvisningsstandard for rettsvitenskapelige tekster -
eksempler" (e.g. the GDPR: "EØS-tillegget til EU-tidende 2018", nr. 46,
s. 6-93). Everything comes from the act's EEA-Lex factsheet, its Norwegian
entry:

    nameOfAct    the Norwegian title
    code         "EØS-tillegget til EU-tidende <year of the Supplement issue>"
    codeNumber   the Supplement issue number
    pages        the pages in that issue
    dateEnacted  the act's date, from the title ("av 27. april 2016")
    url          the translation PDF on efta.int (redirects resolved)
    shortTitle   "<kind> <number>": "forordning 2016/679", "direktiv 2004/38"
    language     nb-NO or nn-NO, from the text
    extra        Legislative Body: EP, CONSIL (from the kind of act)
                 / available-date: <date of the Supplement issue>
                 / CELEX: <number> (for duplicate checks)

Exit 0 when the item is written (the RDF is written even without a PDF; a
missing PDF is reported with a line starting "PDF NOT ATTACHED:"), 4 when
the factsheet has no Norwegian translation yet, 3 when efta.int challenges
(as eea_lex.py), 1 when the act is not found.
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import eea_lex      # noqa: E402  (after sys.path mutation)
import zotero_rdf   # noqa: E402

CODE = "EØS-tillegget til EU-tidende"

# "Legal act in Norwegian: EEA Suppl. No 46, 19.7.2018, p. 6-93" (the one
# form in a 60-act probe, 1994-2026, 2026-12-03).
_LABEL = re.compile(r"EEA\s+Suppl(?:ement|\.)?\s+No\.?\s*(\d+),\s*(\d{1,2}\.\d{1,2}\.\d{4}),\s*"
                    r"pp?\.\s*(\d+)(?:\s*[-–]\s*(\d+))?")
_MONTHS = {m: i for i, m in enumerate(
    "januar februar mars april mai juni juli august september oktober november desember".split(), 1)}
_DATE = re.compile(r"\bav\s+(\d{1,2})\.\s*(" + "|".join(_MONTHS) + r")\s+(\d{4})", re.I)
# The kind of act, as the last part of the word before the number:
# "Europaparlaments- og rådsforordning", "Kommisjonens gjennomføringsbeslutning",
# "Rådsvedtak", "Kommisjonsrekommandasjon".
_KINDS = ("forordning", "direktiv", "beslutning", "vedtak", "avgjerd", "rekommandasjon",
          "anbefaling", "tilråding", "retningslinje")
_NUMBER = re.compile(r"(?:\(E[A-ZØ]+\)\s*)?(?:nr\.\s*)?(\d{1,4}/\d{1,4})")
# Words common in one written standard and absent from the other.
_NB = {"ikke", "et", "fra", "være", "bare", "disse", "hva", "hvordan", "noen", "mellom", "hvis", "jf"}
_NN = {"ikkje", "eit", "frå", "vere", "berre", "desse", "kva", "korleis", "nokon", "mellom", "dersom", "jf"}
_NB -= _NN
_NN -= {"mellom", "jf"}


def parse_label(label: str) -> dict | None:
    """{"number", "date" (ISO), "pages"} from a factsheet link label."""
    m = _LABEL.search(label)
    if not m:
        return None
    no, date, first, last = m.groups()
    return {"number": str(int(no)), "date": eea_lex.iso_date(date),
            "pages": f"{int(first)}-{int(last)}" if last and last != first else str(int(first))}


def head_of_title(title: str) -> str:
    """The words before the act's number or date: "Europaparlaments- og
    rådsforordning", "Kommisjonens gjennomføringsforordning", "Rådsvedtak"."""
    m = re.search(r"\s(?:\(E|nr\.|\d|av\s+\d)", title)
    return title[:m.start()] if m else title


def act_date(title: str) -> str:
    m = _DATE.search(title)
    if not m:
        return ""
    d, month, y = m.groups()
    return f"{y}-{_MONTHS[month.lower()]:02d}-{int(d):02d}"


def legislative_body(title: str) -> str:
    """The EUR-Lex translator's codes, from the kind of act."""
    head = head_of_title(title).lower()
    bodies = []
    if "europaparlament" in head:
        bodies.append("EP")
    if "råd" in head:
        bodies.append("CONSIL")
    if "kommisjon" in head:
        bodies.append("COM")
    return ", ".join(bodies)


def act_number(title: str, celex: str) -> str:
    """"2016/679", "1/2003", "2004/38": from the title, else from the CELEX
    number (a title such as "Rådsvedtak av 3. oktober 2002 …" has none)."""
    head = title[:len(head_of_title(title)) + 40]
    if m := _NUMBER.search(head, len(head_of_title(title))):
        return m.group(1)
    m = re.fullmatch(r"3(\d{4})([A-Z])0*(\d+)", celex)
    if not m:
        return ""
    year, kind, num = m.groups()
    # Regulations were numbered "N/YYYY" until 2015, other acts "YYYY/N".
    return f"{num}/{year}" if kind == "R" and int(year) < 2015 else f"{year}/{num}"


def short_title(title: str, celex: str) -> str:
    word = head_of_title(title).split()[-1].lower() if head_of_title(title).split() else ""
    kind = next((k for k in _KINDS if word.endswith(k)), "")
    num = act_number(title, celex)
    return f"{kind} {num}" if kind and num else ""


def written_standard(text: str) -> str:
    """nb-NO or nn-NO, by the words only one of them uses."""
    words = re.findall(r"[a-zæøå]+", text[:60000].lower())
    nb = sum(w in _NB for w in words)
    nn = sum(w in _NN for w in words)
    return "nn-NO" if nn > nb else "nb-NO"


def build_item(fs: dict, entry: dict, link: dict, url: str, language: str) -> dict:
    title = re.sub(r"\s+", " ", entry["title"]).strip().rstrip(".")
    sup = parse_label(link["label"])
    extra = [f"Legislative Body: {b}" for b in [legislative_body(title)] if b]
    extra.append(f"available-date: {sup['date']}")
    extra.append(f"CELEX: {fs['id']}")
    item = {
        "itemType": "statute",
        "nameOfAct": title,
        "code": f"{CODE} {sup['date'][:4]}",
        "codeNumber": sup["number"],
        "dateEnacted": act_date(title),
        "pages": sup["pages"],
        "url": url,
        "shortTitle": short_title(title, fs["id"]),
        "language": language,
        "extra": "\n".join(extra),
    }
    return {k: v for k, v in item.items() if v}


def basename(item: dict) -> str:
    """EOS-tillegget_2018_46_6_forordning_2016-679"""
    label = item.get("shortTitle") or item["nameOfAct"][:40]
    s = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9-]+", "_", s.replace("/", "-")).strip("_")
    first = item["pages"].split("-")[0]
    return f"EOS-tillegget_{item['code'][-4:]}_{item['codeNumber']}_{first}_{s}"


def download(url: str) -> tuple[str, bytes]:
    """The final URL (the links redirect, and the solr/ paths land elsewhere)
    and the bytes, with the skill's own User-Agent."""
    req = urllib.request.Request(url, headers={"User-Agent": eea_lex.USER_AGENT,
                                               "Accept": "application/pdf,*/*"})
    with eea_lex._OPENER.open(req, timeout=180) as resp:
        final, data = resp.geturl(), resp.read()
    if data[:5] != b"%PDF-":
        if b"Just a moment" in data[:5000]:
            raise eea_lex.Challenged(url)
        raise OSError(f"{url} did not return a PDF")
    return final.replace("http://", "https://", 1), data


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("act", help="CELEX number, citation or EEA-Lex link (32016R0679, 'Regulation 2016/679')")
    ap.add_argument("--out", required=True, help="Folder for the .pdf + .rdf pair.")
    ap.add_argument("--no-pdf", action="store_true", help="Write the item without downloading the PDF.")
    args = ap.parse_args(argv)

    try:
        celex = eea_lex.resolve_act(args.act)
        fs = eea_lex.fetch_factsheet(celex)
    except eea_lex.Challenged as e:
        print(f"CHALLENGED: www.efta.int answered with a browser check ({e}). "
              "Read the factsheet with the browser instead (SKILL.md).", file=sys.stderr)
        return 3
    entry = next((d for d in fs.get("documents", []) if d["flag"] == "no"), None)
    link = eea_lex.translation_link(fs, "NO")
    if not entry or not link or not parse_label(link["label"]):
        print(f"NO NORWEGIAN TRANSLATION: the EEA-Lex factsheet of {fs['id']} ({fs['url']}) lists no "
              "Norwegian text of the act in the EEA Supplement"
              + (f" (its label: {link['label']!r})" if link else "")
              + ". Translations often follow the JCD by a year or two.", file=sys.stderr)
        return 4

    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    url, data, missing, note = link["url"], None, "--no-pdf was given", ""
    if not args.no_pdf:
        try:
            url, data = download(link["url"])
        except eea_lex.Challenged as e:
            missing = f"www.efta.int answered the PDF request with a browser check ({e})"
        except (OSError, urllib.error.URLError) as e:
            missing = f"the PDF could not be downloaded ({e})"
    language = ""
    if data:
        tmp = out_dir / f".{celex}-NO.pdf"
        tmp.write_bytes(data)
        text = eea_lex.extract_pdf_text(tmp) or ""
        tmp.unlink(missing_ok=True)
        tmp.with_suffix(".txt").unlink(missing_ok=True)
        if text:
            language = written_standard(entry["title"] + " " + text)
            kind = eea_lex.describe_translation(text, celex)
            if kind["kind"] == "consolidated":
                note = kind.get("consolidated_as_of") or "an unknown date"
    if not language:
        language = written_standard(entry["title"])
    url = url.replace("http://", "https://", 1)
    item = build_item(fs, entry, link, url, language)
    base = basename(item)
    print(f"[meta] {item['code']} nr. {item['codeNumber']} s. {item['pages']}: {item['nameOfAct']}")
    print(f"[meta] {item.get('shortTitle') or '(no short title)'}, {item.get('dateEnacted') or 'no date in the title'}, "
          f"{item['language']}")
    if not item.get("dateEnacted"):
        print("[note] the Norwegian title gives no date: dateEnacted is empty; add the act's date by hand.")
    pdf_name = None
    if data:
        pdf_name = f"{base}.pdf"
        (out_dir / pdf_name).write_bytes(data)
        print(f"[pdf] {out_dir / pdf_name}")
        if note:
            print(f"CONSOLIDATED TEXT: the PDF EFTA links is its consolidated Norwegian text as of {note}, "
                  f"not the pages of EØS-tillegget nr. {item['codeNumber']}/{item['code'][-4:]} the item cites. "
                  "It is attached; tell the user.")
    zotero_rdf.write_zotero_files(item, out_dir, base, pdf_filename=pdf_name,
                                  missing_reason=missing, item_id=base.lower(), pdf_url=url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
