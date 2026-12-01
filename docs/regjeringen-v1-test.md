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

(none yet)
