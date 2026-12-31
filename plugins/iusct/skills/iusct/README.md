# iusct

Lets Claude find, read and check the case law of the
[Iran-United States Claims Tribunal](https://iusct.com), live from the Tribunal's own site:
awards, interlocutory and interim awards, awards on agreed terms, decisions, separate
opinions and corrections, some 1,400 documents from 1982 on.

It finds a document by award number, case number, party or arbitrator, searches the full text, and
gives numbered paragraphs. It also goes from a citation of the *Iran-U.S. Claims Tribunal
Reports* ("16 Iran-U.S. C.T.R. 112") to the award.

Quick test:

```bash
python3 scripts/iusct.py ctr "16 Iran-U.S. C.T.R. 112"
python3 scripts/iusct.py para 429-370-1 134
```

## Good to know

- The Tribunal's site does not have the Reports' volume and page. The skill infers the award from the
  table of cases that Cambridge University Press shows in the front matter of some volumes, and from the
  volume's period. Of 171 citations tested, 135 led straight to the right award, 2 to a wrong one,
  and nearly all the rest to a short list. Claude tells you when a match is not certain.
- For volumes 38 and 40 no table is open, so you get a list of that period's decisions.
- Nearly everything before 2009 is a machine-read scan, with some misread letters and numbers.
- The site's search does not look for exact phrases. Claude can check the first hits for the phrase.
- Some awards are missing from the site.
- Procedural orders and pleadings are not covered. Nor is Zotero export.
- After 100 documents in an hour the skill stops, and goes on only if you say so.

## Requirements

Python 3.10 or newer and `pdftotext` (poppler). Documents are kept in `~/.cache/iusct/`.
