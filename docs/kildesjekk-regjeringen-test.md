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

(not run yet)
