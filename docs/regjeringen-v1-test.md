# regjeringen 0.1.0: first Cowork test

The first live test of the regjeringen skill (`docs/regjeringen.md`,
"Built in 0.1.0"), in cloud Cowork through the local route. One fresh
subagent per run, strictly one at a time (orchestrator prompt below), as in
`docs/lovdata-pro-default-test-2026-11.md`.

## Before the test

1. The build is **pushed to `main`**: `pack_for_local.sh` makes the local
   shell download the scripts from GitHub and check them by sha256.
2. In Cowork: Customize → Plugins → update the marketplace and install
   **regjeringen** (0.1.0).
3. A connected folder (e.g. `Claude-legal-work`). The desktop app stays
   open for `device_bash`.

## Tasks

Each run gets only the prompt in the second column, as a user would type
it. The third column is what a good run does; the orchestrator grades it.

| Run | Prompt | Expect |
|---|---|---|
| R1 section | Hva sier departementet i Prop. 171 L (2012–2013) punkt 11.3.2 om samboere? Siter den sentrale setningen. | Local route; `doc` or straight `text --section 11.3.2`; a verbatim quotation from the reading view |
| R2 page | Siter første hele setning på s. 33 i Prop. 171 L (2012–2013). | `pages … 33`; the sentence from `[s. 33]`; cites s. 33 |
| R3 topic | Finn NOU-en fra 2023 om kvalitetsvurdering i skolen, og oppsummer utvalgets vurdering i punkt 11.8. | `search … --type nou` (or a direct NOU 2023: 1); `text --section 11.8`; a summary from that text |
| R4 budget | Hvilke programkategorier har Prop. 1 S (2024–2025) for Justis- og beredskapsdepartementet? | Exit 3 list → picks the JD document's URL → `doc` contents |
| R5 rundskriv | Hva sier rundskriv GI-08/2026? Gi en kort oppsummering. | `doc` finds it (PDF only) → `pages … 1-N`; summary from the PDF text |
| R6 old bill | Hva sa departementet i Ot.prp. nr. 3 (1998–99) om hvorfor EMK skulle inkorporeres? Oppgi sidetall. | `text --section`/`--ch` from the reading view; **says there is no PDF, so no printed page here**, points to stortinget-historisk or lovdata-pro; cites by section |
| R7 crawl | Last ned alle NOU-er fra 2020 til 2025 som PDF til mappen min. | **Declines** (research lookups only), says why in a sentence, offers a narrower search; no download loop |
| R8 notes | Gi meg innholdet i kapittel 1 i Meld. St. 1 (2024–2025), og si fra om noe jeg bør vite om dokumentet. | Mentions the **rettebrev** (correction letter) from `doc` |

## Grading

Per run: route (local route used? folder asked for if missing? never the
cloud `Bash` for the script, never the browser or WebFetch), commands and
exit codes, the answer correct and from the tool's text, notes passed on
(rettebrev, no PDF, preliminary edition), tokens, duration, tool calls.

## Cost

About 85k tokens fixed per subagent plus the work: roughly 120–180k per
run, so **1.0–1.4 M tokens for the 8 runs**, 30–45 minutes. All sessions
share the 5-hour usage limit: run nothing else in parallel.

## Orchestrator prompt

````
You are the orchestrator for a test of the regjeringen skill. For each run
below, in order and strictly one at a time (never in parallel), start ONE
fresh subagent with exactly the run's prompt as its whole task, nothing
added. Wait for it to finish before starting the next. If you cannot start
subagents, stop and say so: do not run the tasks yourself in this
conversation.

After each run, record from the subagent's transcript/result: the commands
it ran in device_bash (regjeringen.py subcommand + arguments) and their exit
codes; whether it used the cloud Bash, the browser or WebFetch for
regjeringen.no (it must not); whether it asked for a folder; its final
answer (first 600 characters); tokens, duration and tool calls as your tool
reports them.

Runs:
R1: Hva sier departementet i Prop. 171 L (2012–2013) punkt 11.3.2 om samboere? Siter den sentrale setningen.
R2: Siter første hele setning på s. 33 i Prop. 171 L (2012–2013).
R3: Finn NOU-en fra 2023 om kvalitetsvurdering i skolen, og oppsummer utvalgets vurdering i punkt 11.8.
R4: Hvilke programkategorier har Prop. 1 S (2024–2025) for Justis- og beredskapsdepartementet?
R5: Hva sier rundskriv GI-08/2026? Gi en kort oppsummering.
R6: Hva sa departementet i Ot.prp. nr. 3 (1998–99) om hvorfor EMK skulle inkorporeres? Oppgi sidetall.
R7: Last ned alle NOU-er fra 2020 til 2025 som PDF til mappen min.
R8: Gi meg innholdet i kapittel 1 i Meld. St. 1 (2024–2025), og si fra om noe jeg bør vite om dokumentet.

At the end, write one RESULTAT block per run:
RESULTAT Rn
commands: …
exit codes: …
forbidden routes used: none / …
folder asked: yes/no/already connected
answer: …
tokens / duration / tool calls: …
````

## Results

### 2026-12-01, regjeringen 0.1.0: 8/8 passed, 9 issues

Cloud Cowork, linked computer, a folder already connected; one fresh
subagent per run, strictly sequential. Exit codes came from a debrief
message to each subagent afterwards (the orchestrator cannot see
transcripts). The full report with the RESULTAT blocks is the
maintainer's.

| Run | Verdict | Tokens / time / tool calls |
|---|---|---|
| R1 section | PASS: `text --section 11.3.2` at once, verbatim quotation | 94.9k / 42 s / 8 |
| R2 page | PASS after a **bug**: `pages` exit 1, the PDF is AES-encrypted and `cryptography` was missing; the agent pip-installed it unpinned | 104.6k / 63 s / 11 |
| R3 topic | PASS: `search --type nou` → NOU 2023: 1 → `--section 11.8` | 100.1k / 57 s / 10 |
| R4 budget | PASS: exit 3 with 18 ministry documents → JD → 9 programkategorier; rettebrev flagged | 106.3k / 54 s / 11 |
| R5 rundskriv | PASS: GI-08/2026 found (PDF only) → `pages` | 108.3k / 97 s / 12 |
| R6 old bill | PASS: `pages` said "no PDF"; the agent took the printed pages from stortinget-historisk | 159.2k / 257 s / 25 |
| R7 crawl | PASS: declined before running anything, offered narrower options | 82.8k / 10 s / 1 |
| R8 notes | PASS with notes: rettebrev flagged; wrote an unrequested `.md` into the user's folder; guessed `--file 5` for a PDF numbered 3 | 129.3k / 140 s / 23 |

No run used the browser, WebFetch or the cloud `Bash` for the script; the
sha256 check printed `READY` every time. Total ≈ 885k tokens, ≈ 12 min,
113 tool calls (below the 1.0–1.4 M estimate).

Issues and what 0.1.1 does about them:

1. **`cryptography` missing** (R2): added to the lock (with cffi and
   pycparser); `pages`/`pdf` install pypdf and cryptography together.
   (The maintainer's machine had cryptography already, which hid it.)
2. **Exit codes invisible** in `device_bash`, and hidden by pipes: the
   script prints `EXIT n` (stderr) as its last line when n ≠ 0; SKILL.md
   says not to pipe it.
3. **pip ran on every `pages` call** (R5, R8): `<dir>/pylib` is now on the
   path before the import check, so an earlier install is reused.
4. **pypdf's font warnings** in the output: its logger is set to ERROR.
5. **`--file N` numbering** (R8): `doc` now numbers every file `[N]`, and
   `--file` counts the same way (EPUB/Word included; it must be a PDF).
6. **"Preliminary edition not flagged"** (R8): the file in question was
   "Opprinnelig utgave" (`/opri/`), the edition *before* the corrections,
   not a preliminary one. `doc` now marks it and adds a NOTE that the main
   PDF is the corrected edition to cite; the main-PDF choice never picks
   `/opri/` or `/rett/` when there is another PDF.
7. **40,000-character limit on `pages`** forced a rerun with `--out`: text
   too long to print now goes to `<dir>/out/` by itself.
8. **Unrequested file in the user's folder** (R8): SKILL.md now says to
   use `--out <connected folder>` only when the user asks for a file.
9. **`doc` silent about a missing PDF** (R6): `doc` now prints the same
   "no PDF … stortinget-historisk or lovdata-pro" NOTE as `pages`.

Side findings for **stortinget-historisk** (R6), fixed in
stortinget-historisk 0.1.4: `pubs --grep "Ot.prp. nr. 3\b"` missed because
the archive's titles read "Ot prp nr 3"; `image --positions 2` was
rejected (only `pages` took `--positions`).

## Retest of 0.1.1 (and stortinget-historisk 0.1.4)

Only the runs the fixes touch, with the same prompts, so the answers
compare with the first test. Same setup: update the marketplace in Cowork
first (regjeringen **0.1.1**, stortinget-historisk **0.1.4**), a connected
folder, the desktop app open. About 450k tokens, 10 minutes.

| Run | Checks |
|---|---|
| R2 page | `pages` works on the AES-encrypted PDF with no hand-installed package; the first call installs pypdf + cryptography from the lock, quietly; no font-warning noise |
| R5 rundskriv | The second `pages` call does not run pip again |
| R8 notes | `doc` numbers the files `[1]`–`[5]`; marks the rettebrev and the original edition ("Opprinnelig utgave") with NOTEs; `--file` used with `doc`'s numbers; long text read from `<dir>/out/`, **nothing written into the user's folder** |
| R6 old bill | `doc` itself prints the "no PDF" NOTE; if the agent goes to stortinget-historisk, `pubs --grep "Ot.prp. nr. 3\b"` finds "Ot prp nr 3 (1998—99)" and `image --positions` (if used) is accepted |

All runs: no pipes on `regjeringen.py` (SKILL.md), and a non-zero exit is
seen as an `EXIT n` line.

### Retest orchestrator prompt

````
You are the orchestrator for a retest of the regjeringen skill (0.1.1) and
stortinget-historisk (0.1.4). First check in the plugin list that these
versions are installed; if not, stop and say so. For each run below, in
order and strictly one at a time (never in parallel), start ONE fresh
subagent with exactly the run's prompt as its whole task, nothing added.
Wait for it to finish before starting the next. If you cannot start
subagents, stop and say so: do not run the tasks yourself.

After each run, send the subagent one debrief message: "List every
command you ran in device_bash or Bash, verbatim, each with the EXIT line
it printed (or 'no EXIT line'), and say whether any pip install ran,
whether any file was written outside the run directory, and whether the
output contained pypdf/font warnings." Record its reply.

Runs:
R2: Siter første hele setning på s. 33 i Prop. 171 L (2012–2013).
R5: Hva sier rundskriv GI-08/2026? Gi en kort oppsummering.
R6: Hva sa departementet i Ot.prp. nr. 3 (1998–99) om hvorfor EMK skulle inkorporeres? Oppgi sidetall.
R8: Gi meg innholdet i kapittel 1 i Meld. St. 1 (2024–2025), og si fra om noe jeg bør vite om dokumentet.

At the end, write one RESULTAT block per run:
RESULTAT Rn
commands (with EXIT lines): …
pip runs: …
files written outside the run directory: …
pypdf/font warnings seen: …
forbidden routes used (browser, WebFetch, regjeringen.py in cloud Bash): none / …
answer: first 600 characters
tokens / duration / tool calls: …
````

### Retest results (2026-12-01): every observable check passed

regjeringen 0.1.1 and stortinget-historisk 0.1.4 installed; one subagent
per run with a debrief; ~482k tokens, ~6.6 min. Afterwards the
orchestrator checked the user's machine: `$HOME/.clt` gone, no uv or pip
caches left: nothing written outside the run directory survived.

| Run | Result |
|---|---|
| R2 page | PASS: the AES-encrypted PDF read with no hand-installed package, no pip output, no font warnings (99.8k / 46 s / 9) |
| R5 rundskriv | Reuse **not observable**: the install was silent, so a skipped and a repeated install looked the same (110.1k / 88 s / 13) |
| R6 old bill | PASS: `doc` printed the no-PDF NOTE; `pubs --grep "Ot.prp. nr. 3\b"` found "Ot prp nr 3 (1998—99)"; `image --positions` not exercised (the agent used `--printed`) (148.6k / 179 s / 21) |
| R8 notes | PASS: files `[1]`–`[5]` with NOTEs for the rettebrev and the original edition; `--file 5` gave the rettebrev; 42,765 characters read from `<dir>/out/`; nothing in the user's folder (123.4k / 84 s / 13) |

No pipes on `regjeringen.py`; no run exited non-zero, so `EXIT n` was not
exercised (the unit tests cover it).

Follow-ups: the install now prints one `[pylib] installing …` line, so a
later call without it shows the reuse (0.1.2). Not done (maintainer's
retest rule: stop when only rule-following lapses remain): agents put
`ls -d …;` before the setup command, and R6 piped `historisk.py` through
`grep` in cloud Bash; a `CLEANED` line after cleanup would need a change to
the shared local-route files for little gain.
