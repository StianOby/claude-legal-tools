# regjeringen vs lovdata-pro: which is the first stop for a government document?

Decision 8 in `docs/regjeringen.md`: both skills can give the text of a
proposition, an NOU or a rundskriv. The working assumption is regjeringen
for the text (free, the original PDF with printed pages) and lovdata-pro for
a law's list of preparatory works and bills before about 1995–96. The
maintainer's rule (2026-12-01): **if lovdata-pro alone is faster and
cheaper, prefer it**, and regjeringen covers what Pro lacks. This test
decides it. The descriptions and hand-offs of stortinget, lovdata-pro and
kildesjekk are set after it.

Not compared, because only one side has them: Meld. St. (not in the
lovdata-pro skill), St.prp. (metadata only in Lovdata Pro), PDFs and the
Storting link (regjeringen), a law's list of preparatory works and bills
before 1995–96 (lovdata-pro). These stay where they are whatever the result.

## Tasks

Each task runs once through each skill: 6 tasks × 2 = 12 runs. The
prompts are what a user would write; the prefix (below) forces the skill.

| Id | Kind | Prompt |
|---|---|---|
| C1 | Prop. L, section | Siter første avsnitt i punkt 11.3.2 i Prop. 171 L (2012–2013). |
| C2 | Prop. L, printed page | Siter første hele setning på s. 33 i Prop. 171 L (2012–2013). |
| C3 | NOU, section | Hva står i punkt 11.8 i NOU 2023: 1? Siter første avsnitt. |
| C4 | Ot.prp., with page | Siter første avsnitt i kapittel 5 i Ot.prp. nr. 3 (1998–99), og oppgi sidetallet. |
| C5 | Rundskriv | Hva sier rundskriv G-05/2025? Siter første avsnitt. |
| C6 | Finding by subject | Finn proposisjonen fra 2013 om å la samboere adoptere, og siter departementets vurdering av de økonomiske konsekvensene for samboere. |

C4 is the case where regjeringen has no PDF (no printed pages, it points
elsewhere) and Lovdata may have "Side N"; C5 tests a recent rundskriv; C6
tests search, not a known citation.

## How a run is done

- **One fresh subagent per run, strictly one at a time** (lovdata-pro uses
  the browser pane; parallel runs would share it). Orchestrator prompt
  below.
- **Order alternates** per task: C1, C3, C5 regjeringen first; C2, C4, C6
  lovdata-pro first.
- **Forcing the skill:** each prompt starts with
  *"(Test: bruk bare `<skill>`-skillen for dette, ikke andre kilder eller
  skills. Kjør `date +%s` i Bash før første og etter siste steg, og
  rapporter de to tallene.)"* with `<skill>` = `regjeringen` or
  `lovdata-pro`. A run that needs another source to answer says so and
  stops: that is a result ("not solved by this skill"), not a failure of
  the run.
- **Setup:** both plugins at their current versions (regjeringen 0.1.2),
  logged in to Lovdata Pro in the browser pane beforehand, a connected
  folder, the desktop app open.
- **No Lovdata document text in the results** (the lovdata-pro test rule):
  the orchestrator compares the two runs' quotations itself and records
  only verdicts, never the text.

## What is recorded per run

| Field | How |
|---|---|
| Tokens, duration, tool calls | as the orchestrator's subagent tool reports them |
| Wall time (s) | the two `date +%s` stamps |
| Solved | yes / partly / no: the asked passage found and quoted |
| Pinpoint | the section or page given; for C2 and C4, a printed page number yes/no, and from where |
| Same text | for each task, after both runs: do the two quotations match (yes / differs in layout only / differs in wording)? |
| Fallbacks and errors | other routes tried, exit codes, retries |

## Decision rule

1. **Gate: correctness per task.** A skill that fails a task the other
   solves loses that task, whatever the cost.
2. **Cost and speed over the tasks both solve:** total tokens and total
   wall time per skill. A difference within 10 % is a tie.
3. **lovdata-pro is faster *and* cheaper** (both beyond 10 %): lovdata-pro
   becomes the first stop for the text of Prop., Ot.prp., NOU and
   rundskriv; regjeringen covers Meld. St., St.prp., PDFs, page pinpoints
   Pro lacks, and users without Pro. **Otherwise** (regjeringen cheaper or
   faster, or a tie): the working assumption stands, regjeringen first.
   Mixed results (one cheaper, the other faster): the maintainer decides,
   with the per-task table.
4. **Outliers:** a task where one run differs by more than 30 % from the
   other side is noted; rerun it only if it could change the outcome of
   step 3.

To weigh alongside the numbers (not part of the rule): lovdata-pro needs a
Lovdata Pro subscription and the browser; regjeringen needs a connected
folder and works for everyone. If lovdata-pro comes first, users without
Pro must still reach regjeringen, so the hand-off has to cover them.

## Cost

From the earlier tests: lovdata-pro runs ~150k tokens, regjeringen runs
~100–125k. **About 1.5–1.7 M tokens for the 12 runs**, 30–45 minutes. All
sessions share the 5-hour usage limit: run nothing else at the same time,
and if the limit comes close, stop after a pair and continue later (the
orchestrator prompt allows a start task).

## Orchestrator prompt

````
You are the orchestrator for a comparison of two skills, regjeringen and
lovdata-pro, on the same tasks. Before starting: check that regjeringen
0.1.2 and lovdata-pro are installed, and that the browser pane is logged
in to Lovdata Pro (ask me if you cannot tell). Start at task C1 unless I
name another.

For each task in order, run its two runs in the order given, strictly one
at a time (never in parallel). For each run, start ONE fresh subagent
whose whole task is the prefix followed by the prompt, nothing added:

Prefix: (Test: bruk bare SKILL-skillen for dette, ikke andre kilder eller skills. Kjør `date +%s` i Bash før første og etter siste steg, og rapporter de to tallene.)
(replace SKILL with regjeringen or lovdata-pro)

C1 (regjeringen first): Siter første avsnitt i punkt 11.3.2 i Prop. 171 L (2012–2013).
C2 (lovdata-pro first): Siter første hele setning på s. 33 i Prop. 171 L (2012–2013).
C3 (regjeringen first): Hva står i punkt 11.8 i NOU 2023: 1? Siter første avsnitt.
C4 (lovdata-pro first): Siter første avsnitt i kapittel 5 i Ot.prp. nr. 3 (1998–99), og oppgi sidetallet.
C5 (regjeringen first): Hva sier rundskriv G-05/2025? Siter første avsnitt.
C6 (lovdata-pro first): Finn proposisjonen fra 2013 om å la samboere adoptere, og siter departementets vurdering av de økonomiske konsekvensene for samboere.

After each run, send the subagent one debrief message: "List every
command or helper call you ran, with exit codes or errors, any other route
you tried, and the two date +%s numbers." Record the reply.

After both runs of a task, compare the two quotations yourself: identical,
different in layout only (line breaks, hyphenation, markers), or different
in wording. Do NOT write any quotation text into your results (Lovdata's
text must not leave the session): verdicts only.

If you cannot start subagents, stop and say so; do not run the tasks
yourself. If the usage limit comes close, stop after a complete task and
tell me where to resume.

At the end, write one RESULTAT block per run, then a table:

RESULTAT <task> <skill>
solved: yes / partly / no (why)
pinpoint: section / printed page (from where) / none
commands and errors: …
other routes tried: …
tokens / duration / tool calls: …
wall time: <end - start> s

| Task | regjeringen tokens | lovdata-pro tokens | regjeringen wall s | lovdata-pro wall s | solved r / l | same text |
````

## Results

### 2026-12-01/02: regjeringen stays the first stop

regjeringen 0.1.2, lovdata-pro 1.5.8 (helper 1.5.7), logged in to Lovdata
Pro, a connected folder; 12 runs, one subagent each, strictly sequential,
order alternated. The report holds no Lovdata text (verdicts only); the
full report with the RESULTAT blocks is the maintainer's.

- **Gate:** lovdata-pro wins **C4** (Ot.prp. nr. 3 (1998–99) with a page):
  regjeringen found the paragraph but no printed page (no PDF on
  regjeringen.no). Both solved every other task.
- **The five tasks both solved (C1, C2, C3, C5, C6):**

| | regjeringen | lovdata-pro | lovdata-pro vs regjeringen |
|---|---|---|---|
| Tokens | 534,795 | 665,861 | +24.5 % |
| Wall time | 331 s | 637 s | +92 % |
| Tool calls | 66 | 70 | |

  Both beyond the 10 % band, both in regjeringen's favour: **step 3's
  "otherwise" branch, regjeringen first** for the text of Prop., Ot.prp.,
  NOU and rundskriv. C4 confirms the split: printed pages of a document
  regjeringen.no has no PDF for stay with lovdata-pro (or the scans in
  stortinget-historisk).

| Task | r tokens | l tokens | r wall s | l wall s | solved r / l | same text |
|---|---|---|---|---|---|---|
| C1 Prop. L section | 96,246 | 138,537 | 46 | 143 | yes / yes | identical |
| C2 Prop. L page | 102,152 | 99,989 (warm) | 58 | 23 (warm) | yes / yes | identical |
| C3 NOU section | 95,686 | 140,230 | 56 | 161 | yes / yes | layout only |
| C4 Ot.prp. with page | 111,202 | 141,445 | 60 | 156 | partly / yes | layout only |
| C5 Rundskriv | 131,247 | 139,425 | 86 | 149 | yes / yes | layout only |
| C6 Find by subject | 109,464 | 147,680 | 85 | 161 | yes / yes | identical where they overlap |

Caveats, neither able to change the outcome: C2's lovdata-pro run was
warm (the helper still loaded from C1; later lovdata-pro runs started from
a reset tab); C5's regjeringen run spent four calls outside the skill's
script checking hidden text in the PDF. Without C2, lovdata-pro is +30.8 %
tokens and +125 % wall time.

Pinpoints: lovdata-pro gives printed pages unasked ("Side N" markers);
regjeringen only when it calls `pages` (C2, C5, C6; not C1, C3). Search:
for C6 regjeringen's first query had the proposition as hit 3; lovdata-pro
needed three queries (hit 15 of "adopsjonsloven" sorted by date).

Hand-offs set after the test (stortinget 0.2.5, lovdata-pro 1.5.9,
kildesjekk 1.7.8): regjeringen first for the text of government documents;
lovdata-pro for a law's list of preparatory works, bills before 1995–96,
and printed pages where regjeringen.no has no PDF; lovdata-pro for all of
them when regjeringen is not installed.

Findings in the skills, and what was done (2026-12-02):

- lovdata-pro 1.5.9 (helper 1.5.9): `checkQuotes`, and a literal `grep`,
  now allow a "Side N" line between any two words, so a quotation across a
  page break matches without the marker (C3); `grep` with `regex=true` has
  the `m` flag, so `^Side \d+$` finds every marker (C4, C6). The helper
  1.5.7 under plugin 1.5.8 was as designed (the helper had not changed).
- regjeringen 0.1.3: a rundskriv's header labels regjeringen.no's date as
  the web date and prints **"date in the rundskriv itself"** from its text
  (G-05/2025: 18.12.2025; H-25/92: 01.06.1993), else a NOTE (C5).
- regjeringen, hidden text in a PDF (G-05/2025 page 1: the 2020 template
  under the 2026 text, C5): **not detected in code.** Three signals were
  tried on whole PDFs and none separates hidden text from ordinary layout:
  overlapping text positions (pypdf's visitor; 37 of 64 pages of Prop. 171
  L flagged), long lines repeated on a page (7 of 203 pages of NOU 2023: 1:
  tables, split URLs), white fills painted after text (missed G-05/2025;
  76 of 185 pages of Meld. St. 1: charts). Taken as a fault in that one
  document; regjeringen 0.1.4's SKILL.md keeps one sentence: a page whose
  text holds a passage twice with different figures is flagged with its
  `#page=` link, not guessed at.
