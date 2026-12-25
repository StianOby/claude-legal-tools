#!/usr/bin/env python3
"""Checks what a reader or Claude follows from one file to another:

- every relative link in a tracked .md file leads to a file;
- every skill named in brackets in a description's "Do NOT use for" part
  exists under plugins/.

Run from anywhere: python .github/scripts/check-docs.py
"""

import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SKILLS = {p.name for p in (ROOT / "plugins").iterdir() if p.is_dir()}
problems = []

for name in subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout.split("\n"):
    if not name:
        continue
    text = re.sub(r"(?s)```.*?```|`[^`\n]*`", "", (ROOT / name).read_text(encoding="utf-8"))
    for link in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z][a-z0-9+.-]*:|#|<", link, re.I):
            continue
        if not ((ROOT / name).parent / link.split("#")[0]).exists():
            problems.append(f"{name}: the link {link} leads nowhere")

for skill in sorted(SKILLS):
    text = (ROOT / "plugins" / skill / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    description = yaml.safe_load(text.split("---", 2)[1])["description"]
    parts = re.split(r"(?i)do not (?:use|trigger)\s+for", description)
    for group in re.findall(r"\(([a-z0-9,/ -]+)\)", parts[1]) if len(parts) > 1 else []:
        for word in re.split(r"[,/]\s*", group):
            if re.fullmatch(r"[a-z]+(?:-[a-z]+)*", word.strip()) and word.strip() not in SKILLS:
                problems.append(f"{skill}: the description points to {word.strip()!r}, which is no skill here")

print("\n".join(problems) or "links and skill names: ok")
sys.exit(1 if problems else 0)
