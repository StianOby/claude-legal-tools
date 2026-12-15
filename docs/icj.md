# icj: maintainer notes

## The Cloudflare check loops in Desktop's built-in browser (2026-12-15)

ICJ judgment PDFs sit behind a Cloudflare challenge. In Claude Desktop's
built-in browser the "Verify you are human" box can come back each time the
user ticks it. This is a Desktop bug, not a fault in the skill:

- [anthropics/claude-code#106538](https://github.com/anthropics/claude-code/issues/106538)
  (open, the main report) and
  [#111037](https://github.com/anthropics/claude-code/issues/111037) (open).
  No reply from Anthropic as of 2026-12-15.
- Likely cause: the `Claude/x.y` token in the pane's user agent. A site owner
  in #106538 reports that the token alone makes Turnstile fail (error 600010)
  in an otherwise identical browser. Not confirmed by Anthropic.
- No workaround inside the pane was found: page JavaScript cannot change the
  header Cloudflare sees, and we know of no setting for it. Disguising the
  browser is ruled out by the User-Agent rule in `CLAUDE.md`.

**Decision (maintainer, 2026-12-15):** the fallback is the user downloading
the PDF in their own browser. Claude in Chrome is not used,
and neither is the Court's summary in place of the judgment.

When the issues are closed, test the pane again and simplify "If the pane
shows a Cloudflare check" in `SKILL.md` if the loop is gone.

## Judgments from CD-ICJ and CD-PCIJ (2026-12-15)

Since 1.2.0 `corpus.py` gets ICJ decisions up to 16 October 2023, and all PCIJ
decisions, from Seán Fobbe's corpora on Zenodo (CC0). **Decision (maintainer):**
for later decisions the user's own download stays the route; no third-party
copies.

Probes of icj-cij.org, 2026-12-15, from a residential IP:

- A PDF GET is challenged (403, `Cf-Mitigated: challenge`) whatever the
  client says: the honest User-Agent, curl's own, a Chrome one with matching
  headers (tried at the maintainer's request), other paths, plain HTTP, Range.
  Claude's WebFetch gets 403 too. So the User-Agent makes no difference, and
  nothing is gained by faking one.
- HTML pages are served, and so is a HEAD request for a PDF, with its size.
- The Wayback Machine has many PDFs under the older `/public/files/…` path.
  Captures of `/sites/default/files/…` are mostly the challenge page. Not
  used: the corpora cover the same period.
- lagen.nu has texts of later decisions (incomplete: not the 2024 OPT
  opinion), and the UN Digital Library some advisory opinions as A/ documents.
  Not used, see the decision above.

How it works:

- Zenodo honours Range requests, so a lookup is two requests: the last 512 KB
  of the archive (its file list; cached for good, since a Zenodo version never
  changes) and the document. Measured 0.3–1 s for the list and up to 8 s in all per
  document; earlier the same day single requests took up to 30 s, and one got
  a 504, hence the retries. The limit was 133 requests a minute.
- The record ids are fixed in `CORPORA`. CD-ICJ's author says it cannot be
  updated while the Court blocks automated access. If a new version appears,
  change the record id, the file names and `ICJ_END` together.
- Text comes from `TXT_BEST_FULL` (new OCR up to 2004, the PDF's own text
  after) and `TXT_TESSERACT_FULL` (PCIJ). The text layer of the Court's scans
  is much worse: in *Nicaragua* para. 176 "cover'ed", "no rneans",
  "custornary law", all correct in the corpus.
- The PDFs are the Court's own files: *Nicaragua* (1986) has the size the
  Court's server reports and the same SHA-256 as the Wayback copy.
- Coverage, checked 2026-12-15 against the Court's site: all 267 judgments,
  orders, advisory opinions and appended opinions on the pages of 13 cases
  (1, 5, 26, 50, 64, 70, 91, 95, 116, 121, 131, 143, 166), all 83 PCIJ cases,
  and 21 of the 22 decisions from February to 16 October 2023 on `/decisions`.
  The one missing is the order of 16 October 2023 in case 178.
