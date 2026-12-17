#!/usr/bin/env python3
"""Offline tests for scripts/alto_text.py: every ALTO character reaches the
text as it is (Sámi, Greek, characters outside the BMP).
Run: python tests/nbno/test_alto_text.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "nbno" / "skills" / "nbno" / "scripts"))
import alto_text  # noqa: E402

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


ALTO = """<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v3#">
<Description><MeasurementUnit>mm10</MeasurementUnit></Description>
<Layout><Page WIDTH="2100" HEIGHT="2970"><PrintSpace>
<TextLine VPOS="200" HEIGHT="60">
 <String HPOS="100" VPOS="200" WIDTH="300" HEIGHT="60" CONTENT="Blåbærsyltetøy"/>
 <String HPOS="450" VPOS="200" WIDTH="300" HEIGHT="60" CONTENT="Čáhcegáddi"/>
 <String HPOS="800" VPOS="200" WIDTH="200" HEIGHT="60" CONTENT="đŋŧ"/>
</TextLine>
<TextLine VPOS="300" HEIGHT="60">
 <String HPOS="100" VPOS="300" WIDTH="300" HEIGHT="60" CONTENT="Ἀθῆναι"/>
 <String HPOS="450" VPOS="300" WIDTH="300" HEIGHT="60" CONTENT="ſtatens"/>
 <String HPOS="800" VPOS="300" WIDTH="200" HEIGHT="60" CONTENT="\U0001d509raktur"/>
 <String HPOS="1100" VPOS="300" WIDTH="300" HEIGHT="60" CONTENT="under"/>
 <HYP HPOS="1400" WIDTH="20" CONTENT="-"/>
</TextLine>
</PrintSpace></Page></Layout></alto>"""
WORDS = ["Blåbærsyltetøy", "Čáhcegáddi", "đŋŧ", "Ἀθῆναι", "ſtatens", "\U0001d509raktur", "under-"]

print("plain text")
page = alto_text.parse_alto(ALTO.encode("utf-8"))
check("ALTO words", [w[4] for _lv, _lh, ws in page.lines for w in ws], WORDS)
check("plain text, line by line", alto_text.plain_text(page),
      "Blåbærsyltetøy Čáhcegáddi đŋŧ\nἈθῆναι ſtatens \U0001d509raktur under-")

print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
