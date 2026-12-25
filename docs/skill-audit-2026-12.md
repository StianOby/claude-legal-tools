# Audit of all skills, December 2026

All 25 skills were tested twice in the night to 25 December 2026: once from the
repository (code, live sources, planted errors) and once in Desktop. The faults
were fixed in one PR (`skill-audit-fixes`), a commit per skill or area. This note
holds what is not visible in the code: the patterns, the decisions, and what is
left. The rules that came out of it are in CLAUDE.md ("What a script may not
leave the user to find out").

## The patterns

1. **A limit nobody mentioned.** Lists of 300 acts, 20 pages, 50 results or 10 hits
   looked complete.
2. **A failure read as "does not exist".** 503 from Lovdata became "Lovdata has no
   text"; the UNTS record of the ECHR was "not registered" because the search
   result had two pages.
3. **A name that led to another item.** "Mali" gave Somalia's ICJ declaration,
   "European Convention on Extradition" its fourth protocol.
4. **The wrong place with the right number.** Paragraphs of an annexed decision, a
   dissent or a quoted list; scan numbers given as printed pages (journals at nb.no).
5. **Lost text.** Sub-lists in the new Lovdata Pro, notes that go on over a page.
6. **Fixtures made to fit.** Several of these passed their tests, whose input was
   made by hand or by another pdftotext.

## Decisions

Approved by the maintainer on 2026-12-25: nbno takes the page size from the
manifest, and searches the record before the full text; the Zotero wording for a
treaty without a date in the Council's database is "no entry-into-force date in the
Council's database", never "not in force".

Taken by default, and accepted by the maintainer on 2026-12-25:

- a name that fits several treaties or cases gives a list (hudoc, ets, untc);
- nem-vedtak reads the decision's PDF as well as the page from 2022 on;
- bill numbers keep their letter and "Tillegg" in Zotero ("120 b");
- ilc takes reports from 2022 on from documents.un.org;
- the bare "Grunnloven" is the Bokmål text;
- lovdata-pro no longer says that every hit has the search word: the new Pro matches
  parts of compounds;
- U+0002 between letters becomes a hyphen.

## Left open

- Markers for figures and for merged table cells (a new form in the text rules).
  regjeringen says in SKILL.md that they are missing.
- kildesjekk: the source's own words beside a verified quotation, compared by the
  script.
- efta-court: nine wrong dates on the Court's site, and one missing. To be
  reported by the maintainer.
- lovdata-pro was checked on 903 public laws and regulations, not in a logged-in
  tab.

Settled since: a NOU number beyond the end of its year's series is "Wrong source",
high, in kildesjekk (2026-12-25; regjeringen finds the last number). The faults in
the eurlex MCP server were reported the same day (`docs/eurlex.md`).
