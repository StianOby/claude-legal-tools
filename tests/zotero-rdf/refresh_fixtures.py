"""Refresh tests/zotero-rdf/fixtures from the live group library 4308632.

Takes every top-level book, case, statute, bill and thesis outside the
international case-law collection (no style support yet), with every
non-empty field except bookkeeping and tags, and Zotero's own rdf_zotero
export of the same items. Then run test_zotero_rdf.py and
test_norwegian_bill.py, and check new items for personal data (CLAUDE.md).
Run: python tests/zotero-rdf/refresh_fixtures.py
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

FIX = Path(__file__).resolve().parent / "fixtures"
UA = "claude-legal-tools-tests (+https://github.com/StianOby/claude-legal-tools)"
API = "https://api.zotero.org/groups/4308632"
SUPPORTED = ("book", "case", "statute", "bill", "thesis")
INTL = "NJ2DP6KA"  # Under utvikling / International rettspraksis
DROP = ("key", "version", "collections", "relations", "dateAdded", "dateModified", "tags")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Zotero-API-Version": "3"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


items, start = [], 0
while True:
    page = json.loads(get(f"{API}/items/top?format=json&limit=100&start={start}"))
    items += page
    if len(page) < 100:
        break
    start += 100
keep = [i["data"] for i in items
        if i["data"]["itemType"] in SUPPORTED and INTL not in i["data"].get("collections", [])]
keep.sort(key=lambda d: (d["itemType"], d.get("title") or d.get("nameOfAct") or d.get("caseName") or ""))
fixture = [{k: v for k, v in d.items() if k not in DROP and v not in ("", [], {})} for d in keep]

# Zotero's own RDF export of the same items (at most 50 keys a request),
# merged under one rdf:RDF root.
keys = [d["key"] for d in keep]
head, bodies = None, []
for n in range(0, len(keys), 50):
    rdf = get(f"{API}/items?format=rdf_zotero&itemKey={','.join(keys[n:n + 50])}")
    m = re.match(r"(?s)(.*?<rdf:RDF[^>]*>)(.*)</rdf:RDF>\s*$", rdf)
    head = head or m.group(1)
    # item numbers restart in each export: prefix them per chunk
    bodies.append(re.sub(r'"#item_(\d+)"', lambda x: f'"#item_{n}_{x.group(1)}"', m.group(2)))
# Personal data (CLAUDE.md): a private party's name is anonymised in both files.
ANON = {"Dennis mot Stiftelsen Flyktningehjelpen": "Person A mot Stiftelsen Flyktningehjelpen"}
fixture = json.loads(json.dumps(fixture, ensure_ascii=False).replace(*next(iter(ANON.items()))))
bodies = [b.replace(*next(iter(ANON.items()))) for b in bodies]
(FIX / "library_items.json").write_text(json.dumps(fixture, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
(FIX / "library_export.rdf").write_text(head + "".join(bodies) + "</rdf:RDF>\n", encoding="utf-8")
from collections import Counter
print(len(fixture), Counter(d["itemType"] for d in fixture))
