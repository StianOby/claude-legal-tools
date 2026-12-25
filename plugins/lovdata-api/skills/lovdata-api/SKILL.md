---
name: lovdata-api
description: >
  Use any time the user needs to look up, cite, or verify Norwegian law, even for
  conversational questions. Covers: what a Norwegian lov or forskrift says on any topic
  (employment, criminal, family, tax, etc.); exact text of a provision; recent
  amendments; rights or duties under Norwegian law. Trigger even for natural-language
  questions like "kan arbeidsgiver nekte meg å jobbe deltid?", "what does norwegian law
  say about X?", "hva sier loven om Y?" — if answering requires current statute text,
  use this skill. Prefer this over training-data recall: only Lovdata guarantees the
  current wording. Do NOT use for: finding a lawyer, non-legislative documents, legal
  theory with no need for statute text, or a law's text as it read on a past date or as
  enacted (original text, also of a law still in force), earlier versions or a repealed
  act's text (lovdata-pro, needs Lovdata Pro). Inneholder data under Norsk lisens for
  offentlige data (NLOD) 2.0 tilgjengeliggjort av Lovdata.
---

# Lovdata — Norsk lovdatabase (API)

**Første steg, før alle kommandoer:** finn `{SKILL_DIR}` som beskrevet under «Skill-katalogen» nedenfor, og bruk den utskrevne stien bokstavelig. Gjett den aldri (f.eks. `/mnt/skills/...`).

> **UFRAVIKELIG: ingen tilkoblet mappe → STOPP og be om en mappe.**
> Skillen kan bare kjøre i det lokale shellet, og det starter ikke uten en
> tilkoblet mappe. Mangler mappen, er det **eneste** tillatte neste steget å
> be brukeren koble til en (`local-route.md` §1 punkt 4) og **vente på
> svaret** før du gjør noe annet med lovteksten. Du skal **ikke**, i stedet:
> - bytte til en annen skill eller kilde (stortinget, lovdata-pro,
>   Lovvedtak, Innst., forarbeider, lovdata.no i browser eller WebFetch),
> - websøke,
> - svare fra hukommelsen,
> - selv avgjøre at spørsmålet ikke er verdt en mappe, eller at en annen
>   kilde «holder».
>
> Dette gjelder også når en annen kilde ser ut til å kunne svare, og også
> midt i en større oppgave (f.eks. en kildesjekk): stopp, spør, vent.
> Avslår brukeren, stopp med melding B (bare første setning, se
> `local-route.md`); neste steg er brukerens. Bare hvis brukeren **selv**
> ber om en annen kilde, går du dit, og da sier du tydelig i svaret at
> teksten ikke er hentet fra Lovdata.

Dette ferdighetsdokumentet er på norsk, men **svaret til brukeren skal alltid
tilpasses brukerens eget språk** (se Språkregler nedenfor).

Du har tilgang til Lovdatas offisielle datapakker via et hjelpescript i
`{SKILL_DIR}/scripts/lovdata.py`. Det kjøres i det lokale shellet, som får en
kopi av skriptene (se «Ruting»).

---

## Hvor hvert steg kjøres

Alle stegene (`update`, `search`, `find`, `get`) kjører i **det lokale shellet**
(`device_bash`, lokal rute) på brukerens datamaskin; skillen bruker ingen
browser. Dataene ligger i `$HOME/.cache/lovdata` i den lokale VM-en.

Cowork kjører i skyen, og `api.lovdata.no` avviser Anthropics sky (HTTP 405). Derfor kjøres `lovdata.py` aldri i `Bash`: ikke prøv, ikke bytt kilde, ikke foreslå VPN. (Gir `lovdata.py` likevel kode 6, `BLOKKERT: … HTTP 405`, er det denne blokkeringen.)

### Ruting

1. **Lokal rute** — følg [`local-route.md`](local-route.md) (den avgjør om
   `device_bash` og en tilkoblet mappe finnes, og har de faste meldingene hvis
   ikke; `device_bash` nekter å kjøre uten tilkoblet mappe). For denne
   skillen, når `READY <dir>` er skrevet ut:
   - Hent Python-stien én gang (`local-route.md` §3):
     `test -f <dir>/.ready || exit 4; bash <dir>/scripts/local_python.sh <dir>` skriver ut `<py>`,
     en Python 3.13 (exit 1 → bruk `python3`).
   - Kall alltid scriptet med absolutt sti og `PYTHONUTF8=1`, og start hvert
     kall med `test -f <dir>/.ready || exit 4;`, f.eks.
     `test -f <dir>/.ready || exit 4; PYTHONUTF8=1 <py> <dir>/scripts/lovdata.py get LOV-1967-02-10 §17`.
   - Én `<dir>` og ett `update` per samtale: kopier inn skriptene og kjør
     `… lovdata.py update` ved første oppslag, og bruk samme `<dir>` til alle
     senere oppslag i samtalen uten nytt `update` (`.ready`-sjekken sier fra
     hvis `<dir>` er borte; da kopierer du inn på nytt og kjører `update`
     igjen). `update` ved første oppslag: Dataene (275 MB, ca. 5 900
     filer) havner i `$HOME/.cache/lovdata` **i den lokale VM-en — ikke i den
     tilkoblede mappen**, så de ikke synkroniseres (f.eks. til Dropbox).
     Hjemmekatalogen i VM-en er ny for hver økt (`rcw-<økt-id>`), så regn med
     en full nedlasting (ca. 15 s) ved første oppslag i hver samtale.
   - Deretter `search`/`find`/`get` som vanlig, ett `device_bash`-kall per
     oppslag. Svar og sitater gis i chatten; bare hvis brukeren vil ha en fil
     (`--out`), skrives den til `<tilkoblet mappe>/lovdata-api/`.
   - Når du er ferdig med Lovdata i samtalen: `rm -rf <dir>` (skriptene).
     `$HOME/.cache/lovdata` kan stå; den forsvinner med økten.

---

## Innhold — hva dekkes

Frie datapakker (ingen API-nøkkel nødvendig):
- **NL** — Gjeldende norske lover (ca. 760 XML-filer, daglig oppdatert)
- **SF** — Gjeldende sentrale forskrifter (over 5000 XML-filer, daglig oppdatert)

Lokale forskrifter (LF) er ikke inkludert i de frie pakkene.

---

## Grunnprinsipp: stol aldri på hukommelsen

Norsk lovtekst endres jevnlig. **Aldri siter eller parafraserer lovtekst uten å
hente den via scriptet.** Enhver gjengivelse av lovtekst må komme fra de
nedlastede XML-filene — ikke fra treningsdata.

---

## Språkregler

1. **Svar alltid på brukerens eget språk.** Spørsmål på engelsk → svar på engelsk.
   Spørsmål på norsk → svar på norsk. Spørsmål blandet → bruk norsk.
2. **Siter alltid lovteksten på original norsk**, uansett svarspråk. Direkte sitat
   av bestemmelser skal stå på norsk med anførselstegn («...» eller "...").
3. Legg gjerne til en oversettelse eller forklaring på brukerens språk etter sitatet.

---

## Kjøring ved oppstart: oppdateringssjekk

Alle kommandoene i resten av dokumentet kjøres i `device_bash`, med
`<dir>` fra `READY <dir>` og prefikset `test -f <dir>/.ready || exit 4; PYTHONUTF8=1`
foran (se «Ruting»).

**Alltid første steg:** kjør oppdateringssjekket for å sikre at du arbeider med
gjeldende lovtekst:

```bash
<py> <dir>/scripts/lovdata.py update
```

Scriptet sammenligner `lastModified`-tidsstemplene fra Lovdata-APIet
(`https://api.lovdata.no/v1/publicData/list`, ingen autentisering) med lokalt
lagrede pakker i `state.json`. Hvis oppdateringer finnes, lastes de ned og
ekstraheres automatisk (~6 MB lover + ~21 MB forskrifter, daglig oppdatert).
Første gang tar det lenger tid; påfølgende kjøringer er raske hvis intet er endret.

**Skill-katalogen (`{SKILL_DIR}`).** Kjør alltid dette én gang før første kommando, også når «Base directory for this skill:» er oppgitt: den stien virker for å lese filer, men shellet ser den ofte ikke.
Bruk den utskrevne stien bokstavelig i senere kommandoer:
```bash
for d in "${CLAUDE_SKILL_DIR:-}" "${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/skills/lovdata-api}"; do [ -n "$d" ] && [ -f "$d/SKILL.md" ] && { echo "$d"; exit; }; done; f=$(find /root/.claude/plugins /sessions ~/.claude -path '*/lovdata-api/SKILL.md' -not -path '*/.trash/*' -printf '%T@ %p\n' 2>/dev/null | while read -r t p; do v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "${p%/skills/*}/.claude-plugin/plugin.json" 2>/dev/null); echo "$t ${v:-0} $p"; done | sort -k1,1n -k2,2V | tail -1 | cut -d' ' -f3-); [ -n "$f" ] && dirname "$f" || echo "SKILL.md not found" >&2
```
Erstatt `{SKILL_DIR}` med den stien.

---

## Slik bruker du scriptet

### Søk etter lover/forskrifter

```bash
<py> <dir>/scripts/lovdata.py search "søkeord"
```

Søker i titler, Lovdatas korttitler/forkortelser (`aml`, `fvl`, `Grl.`,
`Grunnloven`) og DokID. Returnerer liste med tittel, korttittel, DokID og
sist-endret-dato. Eksakt treff på forkortelse eller korttittel rangeres
først, og lover før forskrifter og delegeringsvedtak. Flere ord treffer når
hvert ord står i tittelen («arbeidsmiljø lov»).

**Eksempler:**
```
python .../lovdata.py search "arbeidsmiljø"
python .../lovdata.py search "aml"
python .../lovdata.py search "internkontroll"
```

### Fulltekstsøk i bestemmelsene

Når du ikke vet hvilken lov som regulerer et tema:

```bash
<py> <dir>/scripts/lovdata.py find "deltid"
<py> <dir>/scripts/lovdata.py find "rimelig tid" --phrase
<py> <dir>/scripts/lovdata.py find "oppfølgingsplan" aml        # bare i én lov
<py> <dir>/scripts/lovdata.py find "personopplysninger" --sf    # også forskriftene
```

Det andre argumentet er dokumentet det søkes i (DokID eller korttittel),
**ikke** et søkeord til: flere ord står i samme anførselstegn
(`find "renter tvangsgrunnlag"`, ikke `find "renter" "tvangsgrunnlag"`).

`|` betyr ELLER, nyttig for synonymer: `find "forsinkelsesrente|morarente tvangsgrunnlag"`
treffer bestemmelser med (forsinkelsesrente eller morarente) og tvangsgrunnlag.
Med `--phrase` skiller `|` hele uttrykk: `find "rimelig tid|uten ugrunnet opphold" --phrase`.

Gir én linje per paragraf (lov, §, DokID) med et utdrag. En bestemmelse
treffer når *alle* ordene står i den, som delstrenger («deltid» treffer
også «deltidsstilling»); `--phrase` krever hele uttrykket ordrett.
Bestemmelser med hele uttrykket ordrett kommer først, deretter lover før
forskrifter og flest forekomster først. Standard er bare lovene (`--sf`
tar med forskriftene), og 20 treff (`--max N`). Si fra til brukeren når
det er flere treff enn du viste. Utdraget er bare en pekepinn: hent alltid
paragrafen med `get` før du siterer.

### Hent en spesifikk paragraf

```bash
<py> <dir>/scripts/lovdata.py get "NL/lov/2005-06-17-62" "§4-6"
# eller uten §-tegn:
<py> <dir>/scripts/lovdata.py get "NL/lov/2005-06-17-62" "4-6"
```

Returnerer ren tekst av paragrafen med alle ledd, inkl. endringshistorikk.
Listepunkter beholder markøren (`a.`, `b.`, `1.`), slik at «annet ledd
bokstav b» kan siteres presist.

Dokumentet kan oppgis på flere måter — `get` godtar alle disse:

| Form | Eksempel |
|------|----------|
| DokID | `NL/lov/2005-06-17-62`, `SF/forskrift/1996-12-06-1127` |
| Lovdatas referanse | `LOV-2005-06-17-62`, `FOR-1996-12-06-1127` |
| lovdata.no-URL | `https://lovdata.no/dokument/NL/lov/2005-06-17-62/§4-6` (paragrafen i URL-en brukes når du ikke oppgir en) |
| Entydig korttittel/forkortelse | `aml`, `Grl.`, `Grunnloven` |

Er en korttittel tvetydig (f.eks. `forvaltningsloven`, se DokID-listen
nedenfor), sier scriptet hvilke DokID-er den kan være.

**Grunnloven** finnes på bokmål og nynorsk med samme DokID. `get` gir
bokmål; legg til `--nn` for nynorsk. Siter den språkformen forfatteren eller
brukeren bruker.

**Ikrafttredelse.** Hodet viser `Ikrafttredelse:` når Lovdata oppgir den.
Pakken inneholder også vedtatte lover som ikke er satt i kraft ennå — står
det «Kongen bestemmer» eller en dato fram i tid, er teksten *ikke* gjeldende
rett, og du må si det.

### Hent et kapittel eller et vedlegg

```bash
<py> <dir>/scripts/lovdata.py get "NL/lov/2005-06-17-62" "kap4"
```

Foretrekk kapittel fremfor hele loven når spørsmålet gjelder et tema
(f.eks. arbeidstid = aml. kapittel 10).

Navngitte seksjoner virker på samme måte. Det er nyttig for
**menneskerettsloven** (`NL/lov/1999-05-21-30`), som har seks konvensjoner
som vedlegg i fulltekst — de samme konvensjonene traktatregisteret
(`norges-traktater`) ikke har tekst for:

| Konvensjon | Norsk | Engelsk |
|------------|-------|---------|
| EMK | `emkn` | `emke` |
| SP | `spn` | `spe` |
| ØSK | `oskn` | `oske` |
| Barnekonvensjonen | `bkn` | `bke` |
| Kvinnekonvensjonen | `kdkn` | `kdke` |
| CRPD | `crpdn` | `crpde` |

Seksjonen inneholder bare selve konvensjonen. **Protokollene er egne
seksjoner**: `emkn/p1`, `emkn/p4`, `emkn/p6`, `emkn/p7`, `emkn/p13` (og
`bkn/p1`, `bkn/p2`, `kdkn/p1` …). **Én artikkel** hentes med `/a<nr>`:
`emkn/a8` er EMK art. 8, `emkn/p1/a1` er protokoll 1 art. 1. Skrivemåtene
`"emkn art 8"` og `"emkn protokoll 1 art. 1"` virker også. Hent én artikkel
fremfor hele konvensjonen når spørsmålet gjelder én bestemmelse.

```bash
<py> <dir>/scripts/lovdata.py get "NL/lov/1999-05-21-30" "emkn/a8"
<py> <dir>/scripts/lovdata.py get "NL/lov/1999-05-21-30" "emkn/p1/a1"
```

Oppgir du et ukjent seksjonsnavn, lister scriptet de gyldige.

### Hent full lovtekst

```bash
<py> <dir>/scripts/lovdata.py get "NL/lov/2005-06-17-62" --out aml.txt
```

Hele lover er ofte svært lange (arbeidsmiljøloven er over 200 000 tegn).
Bruk `--out FIL` og les filen i deler i stedet for å skrive alt til
terminalen; uten `--out` skrives teksten til stdout.

### Sjekk status

```bash
<py> <dir>/scripts/lovdata.py status
```

Viser nedlastningsdatoer og filantall per pakke, samt hvilken datakatalog som
er i bruk.

---

## DokID-format

| Kilde | Format | Eksempel |
|-------|--------|---------|
| Norsk lov | `NL/lov/YYYY-MM-DD-NNN` | `NL/lov/2005-06-17-62` |
| Sentral forskrift | `SF/forskrift/YYYY-MM-DD-NNN` | `SF/forskrift/1996-12-06-1127` |

Vanlige lover og forkortelser:
- `NL/lov/2005-06-17-62` — arbeidsmiljøloven (aml.)
- `NL/lov/1967-02-10` — forvaltningsloven (fvl.). Den nye forvaltningsloven
  (`NL/lov/2025-06-20-81`) ligger også i pakken; sjekk `Ikrafttredelse:` før
  du bruker den.
- `NL/lov/2006-05-19-16` — offentleglova (offl.)
- `NL/lov/2005-05-20-28` — straffeloven (strl.)
- `NL/lov/1981-05-22-25` — straffeprosessloven (strpl.)
- `NL/lov/2005-06-17-90` — tvisteloven (tvl.)
- `NL/lov/1999-07-02-63` — pasientrettighetsloven
- `NL/lov/1999-07-02-64` — helsepersonelloven
- `NL/lov/2012-01-27-9` — arbeidstvistloven
- `NL/lov/2017-06-16-51` — likestillings- og diskrimineringsloven
- `NL/lov/2023-12-20-108` — digitalsikkerhetsloven
- `NL/lov/2024-12-13-76` — ekomloven
- `SF/forskrift/1996-12-06-1127` — internkontrollforskriften (HMS)

Kjenner du ikke DokID, bruk `search` og finn den riktige. Pakkene inneholder
bare *gjeldende* regelverk: opphevede lover (f.eks. straffeloven 1902) finnes
ikke her — bruk `lovdata-pro` for historiske versjoner.

---

## Arbeidsflyt for vanlige oppgaver

### Bruker spør om en spesifikk paragraf

1. Kjør `update` for å sikre gjeldende data.
2. Finn DokID med `search` hvis den ikke er kjent.
3. Kjør `get <dokid> <paragraf>`.
4. Presenter teksten på norsk i anførselstegn, med forklaring på brukerens språk.
5. Oppgi kilde: lovens/forskriftens navn og paragrafnummer.

### Bruker spør hva loven sier om et tema

1. Kjør `update`.
2. Kjør `search` med relevante norske søkeord for å finne loven. Vet du ikke
   hvilken lov temaet står i, bruk `find` med et faguttrykk.
3. Hent relevante kapitler (`get <dokid> kapN`) eller paragrafer med `get`;
   hent hele loven med `--out` bare når det virkelig trengs.
4. Presenter relevante bestemmelser med sitat på norsk.

### Bruker spør om nylige endringer

1. Kjør `update` — scriptet rapporterer automatisk om pakker er oppdatert.
2. Hvis du henter et dokument, viser header-informasjonen `Sist endret i kraft`.
3. Endringshistorikk er inkludert i slutten av hver paragrafstekst ("Endret ved lover...").

---

## Sitatformat

Bruk standard norsk juridisk siteringsform:
- **Lov**: *[kortform] § [paragraf]* — f.eks. *aml. § 4-6 første ledd*
- **Forskrift**: *[kortform] § [paragraf]* — f.eks. *internkontrollforskriften § 5*
- **Direkte sitat**: «Arbeidsgiver skal, så langt det er mulig, ...»

Sitat skal alltid komme fra scriptet — ikke fra hukommelse.

**Fotnoter kan være avgjørende:** «Trer i kraft når Kongen bestemmer» eller
«Dette punktum er ikke satt i kraft» står ofte bare i fotnoten. Les dem, og si
fra til brukeren når bestemmelsen eller en del av den ikke gjelder ennå.
`MERK:` på stderr skal med i vurderingen: samme paragrafnavn kan stå flere
steder (vedlegg), og ledd/bokstav i henvisningen må du finne i teksten selv.
I `find` betyr «vedlegg/annet etter § N» tekst utenfor paragrafene (vedlegg,
fortale), og «§ N: ny/endret § X i en annen lov» tekst en endringslov setter
inn i en annen lov; siter aldri slike treff som § N. Finnes bestemmelsen ikke,
avslutter `get` med kode 2.

**Vedtatte endringer:** står det «Endres», «Oppheves» eller «Vert endra» ved lov …
i noten, eller i `MERK:`, så si fra til brukeren med datoen; ny ordlyd står i
endringsloven, som ligger i pakken. `search` skriver «IKKE I KRAFT» ved lover som
venter på ikrafttredelse: barnelova og forvaltningsloven finnes i to utgaver.
Oppgi pakkedatoen i svaret når teksten siteres.

Fotnoter står som `[fn N]` i teksten og `[fn N] …` i fotnoteteksten under
bestemmelsen («protokoll 3[fn 5]» = protokoll 3, fotnote 5). Ta ikke med
markøren i sitater; `[fn N]` er fra scriptet, ikke fra lovteksten.

Kursiv og fet står som i Lovdata: `*in blanco*`, `**…**` (mest i tabeller og
latinske uttrykk). Uthevingen er en del av teksten: behold den i sitater
(som kursiv/fet i svaret). Hevet skrift står som Unicode der det finnes
(«20 m²», «10⁻¹»), ellers `^TM^`. `find` ser bort fra uthevingen; et `grep`
direkte i teksten gjør det ikke, så søk på enkeltord eller bruk `find`.

---

## Hvor lagres data og state?

Selve ferdighetskatalogen er ofte skrivebeskyttet (skill installert via
plugin), så scriptet legger `state.json` og nedlastede XML-filer i en
skrivbar brukerkatalog. Stien velges i denne rekkefølgen:

1. `$LOVDATA_DATA_DIR` — hvis miljøvariabelen er satt
2. `$XDG_CACHE_HOME/lovdata` — hvis satt
3. `%LOCALAPPDATA%\lovdata` — på Windows
4. `~/.cache/lovdata` — ellers

Kjør `<py> <dir>/scripts/lovdata.py status` for å se faktisk sti.
Hvis en eldre installasjon hadde lagt `state.json` og `data/` direkte i
ferdighetskatalogen, blir disse migrert over første gang scriptet kjører.

---

## Feilhåndtering

- **Nettverksfeil under update**: Scriptet fortsetter med de lokale dataene
  fra forrige vellykkede nedlasting og skriver en `ADVARSEL` med datoene.
  Si da fra til brukeren at teksten ikke er sjekket mot dagens versjon.
  Finnes ingen lokale data, avslutter det med feil.
- **Dokument ikke funnet**: Prøv `search` med andre søkeord; husk at lokale
  forskrifter (LF) ikke er inkludert i de frie pakkene.
- **Tom paragraf**: Paragrafen kan være opphevet — sjekk lovteksten rundt.
- **Filen finnes ikke lenger**: Indeksen er utdatert — kjør `index` (eller
  `update`) på nytt.