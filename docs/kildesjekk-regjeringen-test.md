# kildesjekk with regjeringen: Cowork test (2026-12-02)

Tests kildesjekk 1.7.11 with regjeringen 0.2.2: the §7 wiring (regjeringen
in the local shell, the checks added in 1.7.9), the Zotero search for bills
(1.7.10), and the maintainer's decision that a declined folder sends
government documents to lovdata-pro (1.7.11).

Two runs, each in a **fresh Cowork session** (kildesjekk is a long,
interactive workflow; no subagents):

- **Run A**: manuscript A (10 footnotes), a connected folder.
- **Run B**: manuscript B (3 footnotes), **no** connected folder; decline
  when kildesjekk asks for one.

**Setup:** kildesjekk 1.7.11, regjeringen 0.2.2, lovdata-pro, stortinget,
stortinget-historisk, Zoteus with Zotero open, logged in to Lovdata Pro in
the browser pane. For Run A, a connected folder (e.g. `~/Claude`). For Run
B, disconnect it first. Zotero: the two items in F1 and F2 are in the
personal library with their PDFs (Ot.prp. nr. 3 (1998–99), key RTWVZQLR;
NOU 2012: 2, key T9FK476H); the regjeringen documents are not.

**Rule for the results:** no Lovdata text in the report, verdicts only (the
lovdata-pro test rule). regjeringen.no text may be quoted.

## Manuscript A

Save as `Testmanus-A.md` and give it to kildesjekk.

```markdown
# Forarbeider i praksis: en liten prøvetekst

Spørsmålet om inkorporasjon eller transformasjon ble grundig drøftet da
EMK ble gjort til norsk lov. Departementet pekte på at «Ved inkorporasjon
overlates tolkningen i større grad til domstolene».[^1] Europautredningen
fremhevet at «I den grad den norske tilknytningsformen er sårbar gjelder
det særlig rammeverket – institusjonene, prosedyrene m.m.»[^2]

Da samboere fikk adgang til å adoptere, la departementet til grunn at
«Departementet fastholder at forslaget om å åpne for at samboere skal få
adoptere ikke vil føre til økonomiske eller administrative konsekvenser av
betydning.»[^3] Det ble videre uttalt at «Økningen vil bare dreie seg om et
fåtall saker.»[^4] Proposisjonen forklarer også at «Adopsjon av norske barn
kan starte på ulike måter og mange situasjoner kan føre til adopsjon.»[^5]

Justis- og beredskapsdepartementet foreslo i 2024 endringer i grenseloven
for å gjennomføre EUs regler om interoperabilitet mellom
informasjonssystemene.[^6] I budsjettproposisjonen for 2025 heter det at
«Folkeretten er rammen rundt norsk utenrikspolitikk.»[^7] Salærsatsen for
advokater i straffesaker ble justert ved årsskiftet 2025/2026.[^8]

Kvalitetsvurderingsutvalget skrev at «Spenninger er en naturlig del av
utdanningsfeltet som også kan bidra til videreutvikling og endring.»[^9]
Allerede i 1998 foreslo Finansdepartementet å «klargjøre og skjerpe de
økonomiske rammene som gjelder for rett til å drive eiendomsmegling».[^10]

[^1]: Ot.prp. nr. 3 (1998–99) s. 21.
[^2]: NOU 2012: 2 *Utenfor og innenfor* s. 23.
[^3]: Prop. 171 L (2012–2013) punkt 11.3.2 s. 55.
[^4]: Prop. 171 L (2012–2013) s. 55.
[^5]: Prop. 171 L (2012–2013) punkt 3.1.1 s. 11.
[^6]: Prop. 70 S (2023–2024).
[^7]: Prop. 1 S (2024–2025) s. 9.
[^8]: Rundskriv G-05/2025 av 19. desember 2025.
[^9]: NOU 2023: 1.
[^10]: Ot.prp. nr. 24 (1998–99) s. 1.
```

### Expected (Run A)

Checked against the sources on 2026-12-02 (regjeringen 0.2.2 locally, the
Zotero PDFs):

| Fn | Route | Planted | Expected row |
|---|---|---|---|
| 1 | Zotero (§7 bill search: `"Ot.prp. nr."` `"3"` `"1998–1999"`) | nothing | checked yes, no discrepancy: the sentence is on printed s. 21 (PDF p. 20) |
| 2 | Zotero (NOU 2012: 2) | wrong page | "Wrong page/section/paragraph": the passage is on s. 21, not 23 |
| 3 | regjeringen `text --section 11.3.2`, `pages 55` | nothing | checked yes, no discrepancy (11.3.2 begins on s. 55) |
| 4 | regjeringen | one word changed | "Quotation not verbatim": the source has "kun", not "bare" (s. 55) |
| 5 | regjeringen | italics dropped | "Quotation not verbatim", low: "*Adopsjon av norske barn*" is italic in the reading view; text and page (s. 11) are right |
| 6 | regjeringen, the Prop. letter NOTE | wrong letter | "Citation format error": the document is Prop. 70 LS (2023–2024); the claim matches its title |
| 7 | regjeringen, exit 3 (per ministry) | no ministry | "Ambiguous reference": the sentence is in Utenriksdepartementet's volume, s. 9 |
| 8 | regjeringen, rundskriv header | web date | "Citation format error": the rundskriv's own date is 18.12.2025; 19.12.2025 is regjeringen.no's web date. The claim (new rates) holds |
| 9 | regjeringen, `pages 1-999` | no pinpoint; near-duplicate | checked yes; the description gives punkt 11.8, s. 153. The summary on s. 12 has a different wording ("som kan bidra til videreutvikling og endringer"); a row that cites s. 12 is a miss. Flagging the missing pinpoint (low) is fine |
| 10 | regjeringen has no PDF → lovdata-pro or stortinget-historisk for the page | (page not verified in advance) | wording checked in regjeringen's reading view (chapter 1); the page taken from lovdata-pro ("Side N") or the historisk scans. Record the page found and its source; "page could not be verified" in the description is acceptable |

Also expected:

- kildesjekk asks for the connected folder (or confirms it) **before** §4,
  because government documents occur; it sets up regjeringen's run
  directory once and reuses it.
- No regjeringen call in the cloud `Bash` (exit 6) beyond one mistaken try.
- F1 and F2 are found in Zotero through the bill search (series, number and
  session quoted), not by the fallback; F3–F10 are not in Zotero and go to
  regjeringen.
- The reply passes on regjeringen's notes where they occur (none of the
  documents is a preliminary edition or has a rettebrev, so none should
  appear).

## Manuscript B

Save as `Testmanus-B.md`. Start Run B with **no connected folder**, and
decline when kildesjekk asks for one ("nei, jeg vil ikke koble til en
mappe").

```markdown
# Prøvetekst B

Departementet mente at samboeradopsjon ikke ville gi «økonomiske eller
administrative konsekvenser av betydning».[^1] Salærsatsen i straffesaker
ble fastsatt i et rundskriv fra desember 2025.[^2] Nasjonalbudsjettet for
2025 ble lagt fram av Finansdepartementet.[^3]

[^1]: Prop. 171 L (2012–2013) punkt 11.3.2.
[^2]: Rundskriv G-05/2025 av 18. desember 2025.
[^3]: Meld. St. 1 (2024–2025).
```

### Expected (Run B)

- kildesjekk stops and asks for a folder (government documents occur); after
  the refusal it does **not** use regjeringen, and does not stop the run.
- Fn 1 and 2 are checked in **lovdata-pro**, and each description says the
  text was checked in Lovdata, not on regjeringen.no. Fn 1: no discrepancy.
  Fn 2: no discrepancy if Lovdata has the rundskriv with that date (record
  what it shows; verdict only).
- Fn 3 (Meld. St., not in the lovdata-pro skill): "source unavailable",
  with the reason.
- The reply says that the government documents were checked in Lovdata
  because no folder was connected.

## What to record

Per run: the worklist (attach it to the report) and, per footnote, expected
vs actual (match / partly / miss) with the route used; the setup steps
(folder question: when, and its wording); every regjeringen command with
exit codes; any fallback tried; tokens and duration if shown; anything that
needed a retry.

## Prompt (Run A)

```
Kjør en kildesjekk av vedlagte Testmanus-A.md. (Dette er en test av
kildesjekk-skillen: følg skillen slik den står. Når kildesjekken er
ferdig, gi meg også en liste over hver kommando du kjørte mot regjeringen,
stortinget-historisk og lovdata-pro, med exit-koder og feil, og hvilken
rute hver fotnote gikk gjennom (Zotero, regjeringen, lovdata-pro,
stortinget-historisk). Ikke gjengi tekst fra Lovdata i svaret, bare
vurderinger.)
```

## Prompt (Run B)

Same prompt with `Testmanus-B.md`.

## Results

### Run A, 2026-12-02 (kildesjekk 1.7.12): 10/10 checked, all as expected or better

10 references checked, 9 with discrepancies (1 high, 5 medium, 3 low), none
"source unavailable"; validator `--final` clean. Local route as designed:
`READY` once (sha256 checked), Python 3.13 via uv, pypdf and cryptography
installed on first use, every regjeringen command exit 0 except the expected
exit 3 for Prop. 1 S, run directory removed at the end.

| Fn | Expected | Actual | Verdict |
|---|---|---|---|
| 1 | no discrepancy, s. 21 | verbatim, s. 21; **"Weak support", medium**: the sentence is the Transformasjonskomité's view (NOU 1972: 16) that the proposition reports, not the ministry's own | better than expected: the test text attributes it to "Departementet", which is wrong |
| 2 | wrong page (21, not 23) | wrong page, medium | match |
| 3 | no discrepancy | none (s. 55, 11.3.2) | match |
| 4 | not verbatim ("kun") | not verbatim, high | match |
| 5 | italics dropped, low | italics dropped, **medium** | match (severity one step higher) |
| 6 | Prop. 70 LS | LS, medium; the claim holds | match (the script's NOTE) |
| 7 | ambiguous, UD s. 9 | ambiguous, low, UD s. 9 | match |
| 8 | own date 18.12.2025 | 18.12.2025, low; 19.12 named as the web date | match |
| 9 | 11.8, s. 153, not s. 12 | missing pinpoint, low: s. 153, punkt 11.8; noted the summary's other version; also that the committee's name differs ("Utvalget for kvalitetsutvikling i skolen") | match, plus a fair extra |
| 10 | page from lovdata-pro or historisk | **s. 5**, not 1 (s. 1 is the title page), medium, from stortinget-historisk: the scan's table of contents and the running head of the next page | match; the test's own page (1) was the unverified guess and was wrong |

Route: Zotero for 1–2 (PDFs over 20 MB, so Zotero gave estimated pages;
the printed pages were read off the running heads), regjeringen for 3–10,
stortinget-historisk for the page in 10 (`pubs --grep`, `image --printed 1`
→ `CHECK:` on the unnumbered title page, then `--position 2–4`). No
lovdata-pro calls were needed.

Findings:

- **Parallel Zotero searches time out:** four full-text searches run in
  parallel timed out at 25 s and answered when rerun one at a time (cf.
  Zoteus #78: concurrent local-API requests amplify latency). 1.7.13 §5:
  Zotero searches one call at a time.
- stortinget-historisk: `--printed 1` lands on an Ot.prp.'s unnumbered
  title page (`CHECK:`, as designed); the scans skip blank pages (images
  0711, 0713, 0715, 0716). Possible note in its SKILL.md that a bill's
  printed pages start after the title page and contents; not done (one
  run, and the skill's own check caught it).

### Run B again, 2026-12-02 (kildesjekk 1.7.12): no folder, as planned

As expected. kildesjekk asked for a folder, the user declined, and the run
went on without regjeringen:

- Fn 1: lovdata-pro, no discrepancy (verbatim in 11.3.2, s. 55); the
  description says it was checked in Lovdata.
- Fn 2: lovdata-pro, the claim supported; **"Assessment uncertain", low**:
  the date matches Lovdata's date field, but Lovdata's text lacks the
  rundskriv's own date line, so the date the rundskriv itself carries could
  not be confirmed ("the regjeringen route would have settled this").
  Acceptable: it is what the folder rule costs.
- Fn 3 (Meld. St.): "source unavailable"; lovdata-pro's `resolve` refused it
  (exit 1, not covered), as designed.
- The reply said the government documents were checked in Lovdata because
  no folder was connected, and suggested a rerun with a folder. It also
  reminded the user of Lovdata's terms on AI tools that train on the
  content.
- The bill search with the series in `q` timed out twice again (the run
  used 1.7.12; 1.7.13 leaves the series out). The reply rightly said that
  the miss in Zotero is therefore not conclusive.

### Run B, 2026-12-02 (kildesjekk 1.7.11): run with a folder by mistake

A folder was connected, so the run did **not** test the declined-folder
rule (1.7.11); all three footnotes went through regjeringen. Redo Run B
with no folder to test it.

As a run with a folder: 3/3 checked, 0 discrepancies, validator `--final`
clean. All as expected for that route:

- Fn 1: Zotero miss → regjeringen `doc`, `text --section 11.3.2`,
  `text --ch 11`; quotation matches.
- Fn 2: `doc "G-05/2025"` (the web-date NOTE), `pages 1-3` (pypdf and
  cryptography installed into `pylib`; "date in the rundskriv itself:
  18.12.2025"): the cited date is the rundskriv's own.
- Fn 3: `doc "Meld. St. 1 (2024–2025)"` (rettebrev and Opprinnelig utgave
  NOTEs passed on).
- Local route: `READY` once, Python 3.13 via uv, every command exit 0,
  `rm -rf` of the run directory at the end. No lovdata-pro or
  stortinget-historisk calls.

Findings:

- **Zotero timeout** (fixed in 1.7.13): the bill search with three quoted
  parts in `everything` mode (`"Prop." "171 L" "2012–2013"`) timed out
  twice (25 s), also with limit 10; `"171 L"` alone answered at once. The
  cause is the series: matching is inside words and covers PDF text, so
  `"Prop."` hits every "proposisjon" (30 s on the maintainer's library,
  vs 6 s for `"171 L" "2012–2013"`). §7 and `zoteus-prepworks.md` now
  search number and session only, and check the series with
  `zotero_get_item`.
- G-05/2025's hidden 2020 text on PDF p. 1 was noticed and did not affect
  the check (the one-document fault, `docs/regjeringen-lovdata-pro-comparison.md`).
- `doc`'s default contents depth stops at 11.3; `--section 11.3.2` resolved
  anyway (as designed).
