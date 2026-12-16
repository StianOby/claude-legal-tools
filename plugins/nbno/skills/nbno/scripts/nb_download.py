#!/usr/bin/env python3
"""
nb_download.py — download an nb.no item as a PDF: books, newspapers,
journals, photos, posters, maps, manuscripts, sheet music.

The plain download of zotero_book.py: the same downloader, access checks
and file name (AUTHOR_TITLE_(YEAR).pdf), without OCR, shrink or Zotero RDF.

    python nb_download.py --id <URN or id> --out <dir>
        [--start N --stop M]          canvas range (1-based manifest
                                      positions, covers included)
        [--pages A-B]                 printed pages, by nb.no's own page
                                      numbers ([--page-offset K]: canvas
                                      number = page + K; SKILL.md Step 3)
        [--title-page]                the title page and the page after it
        [--loan-confirmed]            legal-deposit (NB) items: the
                                      user's own loan (auth.md)
        [--size half|full]            half (default) or the scan's own size
        [--keep-images]               also keep the page JPEGs in
                                      <out>/<basename>_images/
        [--shrink]                    shrink the page images (shrink_pdf.py)

Any other zotero_book.py flag is passed through (--tiles, --workers,
--force-auth). A run that stops early, or leaves placeholder pages, keeps
its pages in <out>/_pages/: re-run the same command with the same --out to
fetch only the rest.

Exit codes as zotero_book.py: 0 done, 3 some pages are placeholders,
1 any other error (the message says
which; a legal-deposit item without a confirmed loan is refused this way).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import zotero_book  # noqa: E402

# zotero_book.py's hidden mode for this script: no OCR or RDF, no shrink
# unless the caller passes --shrink, and log lines to match.
FIXED = ["--download-only"]


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    return zotero_book.main(FIXED + argv)


if __name__ == "__main__":
    sys.exit(main())
