---
name: unriaa
description: |
  Use whenever the user needs an award in the UN's Reports of International
  Arbitral Awards (UNRIAA, RIAA, R.I.A.A., Recueil des sentences arbitrales,
  legal.un.org/riaa): inter-state arbitrations and claims commissions,
  1798-2018. Triggers: a citation ("2 RIAA 829", "RIAA vol. III, p. 1905"),
  or a classic award by name: Island of Palmas, Trail Smelter, Rainbow
  Warrior, Lac Lanoux, Neer, Naulilaa, Clipperton, Tacna-Arica, Lusitania,
  Norwegian shipowners' claims, Grisbadarna, Beagle Channel, Rann of Kutch,
  Eritrea-Ethiopia Claims Commission; "what did Huber say on p. 838", "which
  arbitrations has Norway been party to", "find the RIAA page for the South
  China Sea award", "check this RIAA reference". Volume and page, paragraphs,
  text by printed page. Prefer it over recall. Do NOT use for: pleadings,
  pending cases and PCA case files (pca); investor-state cases (icsid, pca); ICJ or PCIJ (icj);
  ITLOS (itlos); treaties (untc).
---

# UNRIAA: Reports of International Arbitral Awards

**First step, before any command:** resolve `{SKILL_DIR}` as described under "Skill directory" below and use the printed path literally. Never guess it (e.g. `/mnt/skills/...`).

One CLI, `scripts/unriaa.py` (stdlib only), reads the volumes' contents pages
and the awards live from legal.un.org. The first command takes some seconds,
since it reads the contents of every volume.

**Skill directory (`{SKILL_DIR}`).** Always run this once before the first command, even when "Base directory for this skill:" is given: that path works for reading files, but the shell often cannot see it.
Use the printed path literally in later commands:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/unriaa}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/unriaa/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
If it prints "SKILL.md not found", use the base directory given with this skill, provided that `ls <it>/scripts/unriaa.py` works in `Bash`.

Run everything as `python3 {SKILL_DIR}/scripts/unriaa.py <command>` in `Bash`
(the cloud sandbox). If it prints `BLOCKED`, tell the user that the UN's site
refused the script, and give the link.

## Recipes

| User asks | Run |
|---|---|
| "The Island of Palmas award" | `find palmas`, then `get II 829` |
| "What does Huber say on p. 838?" | `page II 838` |
| "2 RIAA 829, 838: is that right?" | `cite "2 RIAA 829, 838"`, then `page II 838` for what the page says |
| "Para. 75 of Rainbow Warrior" | `find rainbow warrior`, then `para XX 215 75` |
| "The RIAA reference for the South China Sea award" | `find south china sea`; for the page of a paragraph, `para XXXIII 153 278` |
| "Where does Trail Smelter speak of injury by fumes?" | `find trail smelter`, `grep III 1905 fumes`, then `page` |
| "Which arbitrations has Norway been party to?" | `party Norway`, and `find norway` for the newest volumes |
| "The dissent in Ecuador v. United States" | `get XXXIV 1` lists the parts; `para XXXIV 81 5` is para. 5 of the dissent |

## Commands

An award is given by **volume and page**: its first page, or any page in it.
Volumes are Roman or Arabic numerals.

- **`find <words>`** `[--volume V] [--limit N]`: awards by words of the title.
  Ordinary arbitrations come first, then claims and conciliation commissions.
- **`cite "<citation>"`**: what begins at that volume and page, and whether a
  pinpoint falls inside it. Takes most citation styles.
- **`party <State>`** `[--limit N]`: the site's own list for one State.
- **`volume <V>`** `[--all]`: a volume's contents.
- **`get <V> <page>`** `[--pick N]`: downloads the PDF and its text, and prints the
  title and date from the cover, the parts, and the numbered paragraphs.
- **`page <V> <838-839>`**: the text of printed pages, at most 20.
- **`para <V> <page> <55 | 55-58 | 55,60>`**: numbered paragraphs of the award or
  opinion that begins on that page. A file can hold an award and a dissent that
  both start from para. 1, so give the first page of the one you mean. If the CLI
  still lists several numbered parts, see that it used the right one; `--part N`
  takes another.
- **`grep <V> <page> <phrase>`** `[--limit N]`: passages with a phrase in one award, or in the
  opinion that begins on that page. It shows 10, one per paragraph or page.
- **`status`**: the cache. Contents pages are kept a day; `--refresh` fetches again.

When several awards share a page, the CLI lists them; choose with `--pick N`.

## No full-text search across awards

The UN's own search is out of service, so **`find` looks in titles only**. It
cannot answer "which awards discuss necessity". Say so, and offer what is
possible: awards the user or the literature names, `grep` within them, and the
`pca` skill's full-text search for cases at the PCA. Never present awards you remember
as the result of a search; you may suggest them as candidates to check, and say
that they come from memory. If the CLI notes that the site's search is back,
tell the user.

`find` tips: one distinctive word is best. Old volumes give titles in the
language of the award ("Affaire du lac Lanoux", "Affaire de l'île de
Clipperton"), recent ones in English and French. Well-known names may be missing
from the title: *Naulilaa* is "Responsabilité de l'Allemagne à raison des dommages
causés dans les colonies portugaises". Then try the parties, or `party`.

## What is in the Reports, and what is not

- Decisions between States, and between States and international organisations,
  plus mixed claims and conciliation commissions (vols. IV-X, XIII, XIV and
  parts of others).
- **"Not found" does not mean no such award.** The Reports leave out awards
  between a State and a private party, and run years behind (vol. XXXIV, of 2022,
  ends with 2018). For cases at the PCA use `pca`.
- The site's lists by State are updated by hand and can lack the newest volumes.

## Quoting and citing

1. Quote only from `page`, `para` or the `.txt`, never from memory or a `grep`
   passage. Give the printed page, and the paragraph if there is one.
2. **Volumes I-XXIII are scans with recognition errors** ("arbitratiov." for
   "arbitration"). Check every quotation against the image of the page: `pdftoppm -r
   110 -png -f N -l N <pdf> out`, with N the *PDF* page that the CLI prints. Correct
   plain recognition errors. If the user only wants to know what the award says,
   the text is enough.
3. **Printed pages, not PDF pages.** Every file starts with a cover that the UN has
   added. "Worked out from the page range" means that no number could be read on
   the page: check the image before citing it.
4. The text keeps the PDF's lines. Join lines when you quote, and drop a hyphen
   that only divides a word. Running heads, `[PDF page N]` marks and footnotes at
   the foot of a page are not part of the sentence, and a bare number after a word is
   a footnote mark. PDF text has no italics.
5. **Headnotes, syllabi and bibliographies are the editors'**, not the
   tribunal's, and are often in another language than the award. Never quote them as
   the award.
6. Say whose words they are: the tribunal, a sole arbitrator or umpire, a
   commissioner's or dissenting opinion. In claims commissions the national
   commissioners' opinions stand beside the umpire's decision.
7. **Citing:** *Island of Palmas case (Netherlands, USA)*, 4 April 1928, UNRIAA,
   vol. II, p. 829, at p. 838. Follow the user's style. Take title and date from the
   cover page: the site's contents page sometimes differs in spelling.
8. For a PCA case, the PCA's own PDF has other page numbers. Paragraph numbers are
   normally the same, but check the paragraph in the version you cite.

## Many documents

After 60 PDFs in an hour the CLI stops with `STOPPED`. Ask the user before
going on, saying how many and why; then rerun with `--bulk`. The UN allows
downloads for personal, non-commercial use, not for redistribution, so decline
to mirror the collection.

`MISSING on the UN's site` means a dead file on their side: give the user the
link to the whole volume that the CLI prints.

## Not covered

Pleadings and case files; investor-state and commercial awards; ICJ and PCIJ
(`icj`), ITLOS (`itlos`). There is no Zotero export yet.
