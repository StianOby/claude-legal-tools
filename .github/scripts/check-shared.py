#!/usr/bin/env python3
"""Keep the copies of shared/ files inside plugins identical to the canonical
ones. Plugins are installed in isolation, so a skill cannot reference a file
outside its own folder; shared files are copied in instead.

  .github/scripts/check-shared.py          exit 1 if any copy differs or is missing
  .github/scripts/check-shared.py --fix    rewrite the copies from shared/

Run from the repo root. After --fix, bump the version of every plugin whose
copy changed (CLAUDE.md).
"""

import sys
from pathlib import Path

# canonical file -> (plugins that carry it, path inside plugins/<p>/skills/<p>/)
SHARED = {
    "shared/local-route/local-route.md": (["nbno", "lovdata-api", "nem-vedtak", "regjeringen"], "local-route.md"),
    "shared/local-route/pack_for_local.sh": (["nbno", "lovdata-api", "nem-vedtak", "regjeringen"], "scripts/pack_for_local.sh"),
    "shared/local-route/local_python.sh": (["nbno", "lovdata-api", "nem-vedtak", "regjeringen"], "scripts/local_python.sh"),
    "shared/zotero-rdf/zotero_rdf.py": (
        ["nbno", "ets", "untc", "eu-agreements-treaties", "regjeringen", "stortinget", "stortinget-historisk",
         "eea-lex"],
        "scripts/zotero_rdf.py",
    ),
    "shared/zotero-rdf/norwegian_bill.py": (
        ["regjeringen", "stortinget", "stortinget-historisk"],
        "scripts/norwegian_bill.py",
    ),
    "shared/source-text/source_text.py": (
        ["african-courts", "coe-docs", "coe-monitoring", "efta-court", "esa", "ets", "hudoc", "hudoc-exec", "iacthr", "iat", "icj", "icl", "icl-national", "icsid", "ilc", "itlos", "iusct", "kildesjekk", "lovdata-api", "nem-vedtak", "pca", "regjeringen", "stortinget", "un-doc", "unriaa", "wto"],
        "scripts/source_text.py",
    ),
    "shared/pdf-text/pdf_text.py": (["african-courts", "coe-docs", "coe-monitoring", "esa", "hudoc-exec", "iacthr", "iat", "icl", "icl-national", "icsid", "ilc", "itlos", "iusct", "pca", "un-doc", "unriaa", "wto"], "scripts/pdf_text.py"),
    "shared/coe-html/coe_html.py": (["coe-docs", "coe-monitoring", "hudoc-exec"], "scripts/coe_html.py"),
    "shared/coe-html/coe_reader.py": (["coe-docs", "coe-monitoring"], "scripts/coe_reader.py"),
    "shared/un-documents/reader.py": (["african-courts", "iacthr", "iat", "icl", "icl-national", "ilc", "iusct", "un-doc", "wto"], "scripts/reader.py"),
    "shared/un-documents/columns.py": (["african-courts", "coe-docs", "coe-monitoring", "iacthr", "iat", "icl", "icl-national", "ilc", "iusct", "un-doc", "wto"], "scripts/columns.py"),
    "shared/legal-tools/legal_tools.py": (["icl", "icl-national"], "scripts/legal_tools.py"),
    "shared/legal-tools/notes.py": (["icl", "icl-national"], "scripts/notes.py"),
    "shared/browser-paste/paste.py": (
        ["eu-agreements-treaties", "hudoc", "iat", "lovdata-pro", "norges-traktater"],
        "scripts/browser/paste.py",
    ),
}


def main() -> int:
    fix = "--fix" in sys.argv[1:]
    bad = 0
    for src, (plugins, rel) in SHARED.items():
        want = Path(src).read_bytes()
        for p in plugins:
            dst = Path("plugins") / p / "skills" / p / rel
            if dst.exists() and dst.read_bytes() == want:
                print(f"[ok   ] {dst}")
                continue
            if fix:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(want)
                print(f"[fixed] {dst}  <- {src} (bump plugins/{p} version)")
            else:
                print(f"[DIFF ] {dst} differs from {src}; run {sys.argv[0]} --fix")
                bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
