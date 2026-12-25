#!/usr/bin/env python3
"""Offline tests for scripts/unriaa.py (no network). The markup has the shape
of legal.un.org/riaa in December 2026. Run: python tests/unriaa/test_unriaa.py
"""

import io
import json
import os
import sys
import tempfile
import time
from contextlib import redirect_stdout
from pathlib import Path

os.environ["UNRIAA_CACHE_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "plugins" / "unriaa" / "skills" / "unriaa"
sys.path.insert(0, str(SKILL / "scripts"))
import unriaa as u  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


def run(*argv):
    """(output, the message it stopped with)"""
    out, msg = io.StringIO(), ""
    with redirect_stdout(out):
        try:
            u.main(list(argv))
        except SystemExit as e:
            msg = str(e)
    return out.getvalue(), msg


def pdf(name, span=""):
    return f'<td{span}><a href="http://legal.un.org/docs/?path=../riaa/cases/{name}.pdf&amp;lang=O"><img src="images/pdf.gif" /></a></td>'


def table(*rows):
    return ('<!--<p><a href="http://legal.un.org/docs/?path=../riaa/volumes/riaa_XXX.pdf">Complete PDF</a></p> --><table class="tbl">'
            '<tr><th colspan="2">Table of Contents</th><th>PDF</th></tr>' + "".join(rows) + "</table><div>footer</div>")


R2 = ' rowspan="2"'
# II: numbered rows, "b. Idem" below; IV: a commission; XX/XXXIV: pairs of
# English and French rows, parts with a page but no file.
VOL = {
    2: table(f"<tr><td>Foreword</td>{pdf('vol_II/foreword')}</tr>",
             f"<tr><td>XX.</td><td>Island of Palmas case. <em>Netherlands</em>, U.S.A. The Hague, April 4, 1928.</td>{pdf('vol_II/829-832')}</tr>",
             f"<tr><td>XXI.</td><td>a. London Agreement. Germany.</td>{pdf('vol_II/873-899')}</tr>",
             f"<tr><td>&nbsp;</td><td>b. Idem. Award No. II.</td>{pdf('vol_II/885-890')}</tr>",
             f"<tr><td>Index</td>{pdf('vol_II/index')}</tr>"),
    4: table("<tr><td>Table of Abbreviations</td><td>xi</td></tr>",
             f'<tr class="part"><td><strong>PART I</strong>: General Claims Commission</td>{pdf("vol_IV/1-769")}</tr>',
             "<tr><td>&nbsp;</td><td>Decisions</td><td>15</td></tr>",
             f"<tr><td></td><td></td><td>The Globe Mills (U.S.A.) <em>v.</em> Mexico</td>{pdf('vol_IV/15')}</tr>",
             f"<tr><td></td><td></td><td>Flora Palmas (U.S.A.) <em>v.</em> Mexico</td>{pdf('vol_IV/15_lee')}</tr>",
             f"<tr><td></td><td></td><td>Pine King Co. <em>v.</em> Mexico</td>{pdf('vol_IV/15-17')}</tr>"),
    34: table(f"<tr><td>Foreword</td>{pdf('vol_XXXIV/foreword', R2)}</tr>", "<tr><td>Avant-propos</td></tr>",
              '<tr class="part"><td><strong>PART I &mdash; PARTIE I</strong></td></tr>',
              f"<tr><td>Arbitration between Aland and Beland</td>{pdf('vol_XXXIV/1-8', R2)}</tr>",
              "<tr><td>Arbitrage entre l&rsquo;&Icirc;le d&rsquo;Aland et le Beland</td></tr>",
              f"<tr><td{R2}>&nbsp;</td><td>Award of 29 September 2012</td><td{R2}>1</td></tr>", "<tr><td>Sentence du 29 septembre 2012</td></tr>",
              f"<tr><td{R2}>&nbsp;</td><td>Dissenting Opinion of Professor X</td><td{R2}>5</td></tr>", "<tr><td>Opinion dissidente</td></tr>",
              '<tr class="part"><td><strong>PART II &mdash; PARTIE II</strong></td></tr>',
              f"<tr><td>Award in the Railway Arbitration</td>{pdf('vol_XXXIV/9-20', R2)}</tr>", "<tr><td>Sentence ferroviaire</td></tr>"),
}
SEARCH = "https://legal.un.org/cod/search_unavailable.shtml"


def home():
    return ("".join(f'<li><a href="/riaa/vol_{n}.shtml">Volume</a></li>' for n in VOL)
            + f'<!--<li><a href="/riaa/dtSearch/x.html">Full-text Search </a></li>--><li><a href="{SEARCH}" target="_blank">Full-text Search </a></li>')


STATES = '<a href="aland.shtml">Aland</a> <a href="united_states.shtml">United States</a> <a href="united_kingdom.shtml">United Kingdom</a>'
US = ('<table class="tbl"><tr><th>Date</th></tr><tr><td>4 April 1928</td><td>Island of Palmas case (Netherlands <em>v.</em> USA)</td><td>II</td>'
      + pdf("vol_II/829-832") + "</tr></table>")
asked = []


def fake_request(url, timeout=60):
    asked.append(url)
    path = url.replace(u.SITE, "")
    if path.startswith("cases/"):
        return b"<head>moved" if "885" in path else b"%PDF-1.4 " + path.encode()
    if path.startswith("vol_"):
        return VOL[int(path[4:-6])].encode()
    return {"": home(), "states/": STATES, "states/united_states.shtml": US}[path].encode()


def cover_page(title, day, vol, pages):
    return f"REPORTS OF INTERNATIONAL\nARBITRAL AWARDS\n\nRECUEIL DES SENTENCES\nARBITRALES\n\n{title}\n\n{day}\nVOLUME {vol} pp. {pages}\n\nUNITED NATIONS\nCopyright (c) 2006\n\f"


def fake_extract(path):
    n = path.name
    if "829" in n:  # p. 831 has no readable number, and a footnote 829 stands on it
        return cover_page("Island of Palmas case\n(Netherlands, USA)", "4 April 1928", "II", "829-832") + (
            "829\nSpecial Agreement\n\f830 PALMAS\nSovereignty in the relations between States\n\fsignifies inde-\npendence.\n829\n\f832 PALMAS\nThe end.\n\f")
    if "XXXIV_1-8" in n:
        body = ["1\nAward\n1. The Parties.\n2. The dispute.\n", "2\n3. The claim.\n", "3\n4. The law.\n5. The Award's fifth.\n", "4\n6. The end.\n",
                "5\nDissent\n1. I disagree.\n2. And again.\n", "6\n3. Three.\n", "7\n4. Four.\n5. The dissent's fifth.\n", "8\n6. Done.\n"]
        return cover_page("Arbitration between Aland and Beland", "29 September 2012", "XXXIV", "1-8") + "\f".join(body) + "\f"
    return cover_page("Another award", "1 May 1926", "IV", n.split("_")[2].split(".")[0]) + "15\nText of the page\n\f"


u.request = fake_request
u.pt.extract = fake_extract
u.pt.textless_pages = lambda pdf, text: []
u.pt.is_scan = lambda text: False

print("volumes")
check("roman", [u.roman(n) for n in (4, 9, 14, 29, 34, 40)], ["IV", "IX", "XIV", "XXIX", "XXXIV", "XL"])
check("volume_number", [u.volume_number(x) for x in ("xxxiv", "2", "IIX", "abc")], [34, 2, 0, 0])
v2, v4, v34 = (u.volume(n) for n in (2, 4, 34))
check("numbered rows", [(n.title[:12], n.pages(), n.depth) for n in v2][:3], [("XX. Island o", "pp. 829-832", 0), ("XXI. a. Lond", "pp. 873-899", 0), ("b. Idem. Awa", "pp. 885-890", 1)])
check("index.pdf is not page I", v2[3].start, None)
check("commission path", [m.title for m in v4[3].path], ["PART I: General Claims Commission", "Decisions", "Flora Palmas (U.S.A.) v. Mexico"])
check("commissions known", (v4[3].commission, v2[0].commission), (True, False))
check("French title of the row above", v34[0].alt, ["Arbitrage entre l\u2019\u00cele d\u2019Aland et le Beland"])
check("parts with a page only", [(n.title[:9], n.start, n.end) for n in v34], [("Arbitrati", 1, 8), ("Award of ", 1, 4), ("Dissentin", 5, 8), ("Award in ", 9, 20)])

TWICE = u.parse_volume(table(f"<tr><td>Scope of the Dispute (Aland and Beland)</td>{pdf('vol_XXII/209-232')}</tr>",
                             "<tr><td>Award between Aland and Beland (Scope of the Dispute)</td><td>211</td></tr>",
                             "<tr><td>&nbsp;</td><td>Chapter I</td><td>215</td></tr>",
                             "<tr><td>Dissenting Opinion</td><td>230</td></tr>"), 22)
check("an award listed twice is one", [(n.pages(), n.parent and n.parent.start) for n in TWICE],
      [("pp. 209-232", None), ("pp. 211-229", 209), ("pp. 215-229", 211), ("pp. 230-232", None)])

print("find")
o = run("find", "palmas")[0]
check("arbitrations before commissions", 0 < o.index("Arbitrations:") < o.index("Island of Palmas") < o.index("Claims and conciliation") < o.index("Flora"), True)
check("French, accents", "Arbitration between Aland" in run("find", "arbitrage", "ile")[0], True)
check("parts shown", "- Dissenting Opinion" in run("find", "aland")[0], True)
check("nothing found: says what it means", "may still exist" in run("find", "zzz")[0], True)
check("titles only", "titles only" in o, True)
check("search down: silent", "seems to be back" in o, False)
SEARCH = "/riaa/search/"
check("search back: note", "seems to be back: /riaa/search/" in run("find", "palmas", "--refresh")[0], True)
SEARCH = "https://legal.un.org/cod/search_unavailable.shtml"
run("find", "palmas", "--refresh")
check("party", "4 April 1928 | Island of Palmas case (Netherlands v. USA) | vol. II, pp. 829-832" in run("party", "USA")[0], True)
check("party, unclear", run("party", "united")[1].startswith("Several match"), True)

print("citations")
for s, want in {"2 RIAA 829, 838": (2, 829, 838), "RIAA vol. II, p. 829": (2, 829, None), "UNRIAA, vol. III, pp. 1905\u20131982, at p. 1965": (3, 1905, 1965),
                "III R.I.A.A. 1905 (1941)": (3, 1905, None), "Recueil des sentences arbitrales, vol. XI, p. 167": (11, 167, None),
                "Reports of International Arbitral Awards, Vol. XX (1990), pp. 215-284": (20, 215, None), "(1928) 2 RIAA 829": (2, 829, None),
                "XXXIII RIAA 153, para. 278": (33, 153, None), "33 R.I.A.A. 153, 261 (2016)": (33, 153, 261), "II 829": (2, 829, None),
                "2 RIAA 829, at 838": (2, 829, 838), "2 RIAA 829, p. 838": (2, 829, 838), "XXVII RIAA 35 at 80": (27, 35, 80), "2 RIAA 829 (838)": (2, 829, 838),
                "2 R.I.A.A. 829 (Perm. Ct. Arb. 1928)": (2, 829, None), "2 RIAA 829 (4 April 1928)": (2, 829, None),
                "R.I.A.A., Vol. III, pp. 1905-1982 (1938 & 1941)": (3, 1905, None), "2 RIAA 829, 50 ILR 1": (2, 829, None), "II RIAA 829 note 3": (2, 829, None),
                "RIAA bind II s. 829": (2, 829, None), "R.S.A. t. XII p. 281": (12, 281, None), "2 Rep. Int'l Arb. Awards 829": (2, 829, None)}.items():
    check(s, u.parse_citation(s), want)
check("no citation", "No volume and page" in run("cite", "Palmas")[1], True)
o = run("cite", "2 RIAA 829, 831")[0]
check("cite", "Begins on p. 829" in o and "Island of Palmas" in o and "OUTSIDE" not in o, True)
check("pinpoint outside", "p. 900 IS OUTSIDE" in run("cite", "2 RIAA 829, 900")[0], True)
check("page inside an award", "NOTHING BEGINS on p. 830" in run("cite", "2 RIAA 830")[0], True)
check("a part without a file begins", "Dissenting" in run("cite", "34 RIAA 5")[0], True)
check("page not in the volume", "has no page 5000" in run("cite", "2 RIAA 5000")[1], True)
check("no such volume", "no volume 40" in run("cite", "40 RIAA 1")[1], True)

print("documents")
o = run("get", "II", "829")[0]
check("cover", "Cover page: Island of Palmas case (Netherlands, USA) | 4 April 1928" in o, True)
check("scan warning up to XXIII", ("A SCANNED VOLUME" in o, "A SCANNED VOLUME" in run("get", "34", "1")[0]), (True, False))
check("page, confirmed", "[p. 830, PDF page 3]\n830 PALMAS" in run("page", "II", "830")[0], True)
check("page, not confirmed", "[p. 831, PDF page 4; worked out" in run("page", "2", "831")[0], True)
check("range past the end", "p. 833 is outside this file" in run("page", "2", "832-833")[0], True)
check("award para. 5", "PDF page 4, printed page 3]\n5. The Award's fifth." in run("para", "34", "1", "5")[0], True)
check("dissent para. 5", "PDF page 8, printed page 7]\n5. The dissent's fifth." in run("para", "34", "5", "5")[0], True)
check("grep, over a divided word", "PDF page 4, printed page 831" in run("grep", "II", "829", "independence")[0], True)
check("grep in the dissent only", "1 occurrence of 'disagree' in Dissenting Opinion" in run("grep", "34", "5", "disagree")[0]
      and "0 occurrences" in run("grep", "34", "1", "disagree")[0], True)
check("options anywhere", run("grep", "34", "--pick", "1", "5", "disagree")[1], "")
o = run("get", "IV", "15")[0]
check("several on one page", "[2] Flora Palmas" in o, True)
check("--pick", "Contents page: PART I: General Claims Commission > Decisions > Flora" in run("get", "IV", "15", "--pick", "2")[0], True)
check("a range takes the file that has it all", "Pine King" in run("page", "IV", "15-17")[0].split("Contents page:")[1].split("\n")[0], True)
check("dead file", run("get", "II", "885")[1].startswith("MISSING") and "volumes/riaa_II.pdf" in run("get", "II", "885")[1], True)
log = Path(os.environ["UNRIAA_CACHE_DIR"]) / "downloads.log"
log.write_text("\n".join([str(int(time.time()))] * u.BULK_LIMIT))
check("download brake", run("get", "XXXIV", "9")[1].startswith("STOPPED"), True)

print("version")
version = json.loads((ROOT / "plugins" / "unriaa" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
check("User-Agent", u.USER_AGENT.startswith(f"unriaa-skill/{version} (+https://"), True)

print("an agreement quoted inside an award")
check("does not end it", [bool(u._QUOTED.match(x)) for x in ("Compromis of arbitration signed at Washington, 11 July 1978", "Complementary agreement signed at Bissau",
                                                          "Exchanges of letters between A and B", "Award of 22 July 2009", "Dissenting opinion", "Sentence arbitrale du 9 décembre 1978")],
      [True, True, True, False, False, False])

print("FAILED" if failures else "all ok")
sys.exit(1 if failures else 0)
