# regjeringen

Lets Claude read the Norwegian government's own documents on
[regjeringen.no](https://www.regjeringen.no/no/dokument/):

- **Propositions** to the Storting: Prop. L, S and LS, and the older
  Ot.prp. and St.prp., from about 1995–96
- **White papers**: Meld. St. and the older St.meld.
- **NOU** reports (some from 1991)
- **Rundskriv** (circulars), by number or subject
- **Høringer** (consultations): the hearing, its consultation paper, the
  list of responses, and any one response, read by the respondent's name

For each document: the metadata (ministry as named at the time, date,
correction letters, preliminary editions), the table of contents, the text
of a chapter or a numbered section as the site's reading view shows it
(italics, footnotes, lists and tables written out), printed-page pinpoints
("Prop. 171 L (2012–2013) s. 33") from the official PDF, the PDF itself,
and the link to the Storting case. Search uses the site's own search.

**Runs on your computer.** regjeringen.no blocks Anthropic's cloud, so the
skill's script runs in Cowork's local shell, through your own connection.
It asks you to connect a folder the first time; long texts and PDFs are
saved there. No login, no browser.

**For research, not bulk download.** The skill looks up what a question
needs, one document or search at a time, and declines requests to harvest
the site.

**Not covered:** the Storting's handling of a document (use the
`stortinget` skill), a law's list of preparatory works and bills before
about 1995–96 (`lovdata-pro`), Zotero items for hearings, and OCR of
scanned PDFs (a few older NOUs).
