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
