# lovdata-pro and Lovdata's terms of use

Lovdata Pro is governed by Lovdata's brukervilkår, section 2.2 *Lovdatas
innloggingstjenester*:
<https://lovdata.no/artikkel/brukervilkar_for_lovdatas_tjenester/1324>.
(The free API used by `lovdata-api` is under NLOD 2.0 and is not affected.)
The section is quoted in full in `plugins/lovdata-pro/skills/lovdata-pro/README.md`.

**Last compared: 2026-12-02** (terms "Sist endret: 31.10.2025", unchanged
since 2026-11-11, when the README quote was completed).

## Review routine

Compare section 2.2 with the README quote from time to time: whenever
lovdata-pro is worked on, and at least every few months. If the wording has
changed, update the README quote and its date, check the decisions below
against the new text, and update the date above.

## Maintainer's decisions (2026-10-28)

How the skill relates to each part of section 2.2:

- **AI use, document type.** The skill's scope (court decisions,
  preparatory works) is "enkeltdokumenter opprinnelig utarbeidet av
  offentlige organer". There is no collection whitelist in `load()` or
  `search()`. Literature and other non-public material are outside that
  scope, but the skill never looks for them; a user who pushes it to fetch
  them takes that responsibility.
- **Nemnder, uttalelser and rundskriv (decision 2026-11-26).** The skill
  now also covers the new Pro's special courts, publications, rundskriv,
  uttalelser and nemnder og utvalg. Some of those bodies are private or set
  up by industry agreement (Finansklagenemnda, Elklagenemnda,
  Pakkereiseklagenemnda, Parkeringsklagenemnda, Reklamasjonsnemnda for
  eiendomsmeglingstjenester, Næringslivets konkurranseutvalg, Oslo Børs,
  Byggebransjens Faglig Juridiske Råd). They are included like the public
  nemnder: their decisions are quasi-public dispute resolution, often under
  approval or a framework set by law (e.g. finansavtaleloven,
  forbrukerklageloven), and are published as decision practice next to
  that of the public bodies. Literature and commentary (`LIT`) stay out.
- **"ikke lagrer innholdet eller bruker det til trening".** Storage in the
  user's own local folder or the user's own areas of Anthropic's cloud
  (conversation, outputs) is not what the clause covers. Training is the
  user's setting ("Help improve our AI models"); Claude cannot read it, so the
  skill reminds the user once per conversation (SKILL.md, Step 0) and the
  README lists it as a requirement.
- **"Massenedlasting av innholdet er ikke tillatt."** The skill always
  fetches single documents. Reading a large document in parts (`section()`,
  `page()`, or dump mode looping over a multi-MB NOU) is still one document,
  not "massenedlasting".
- **kildesjekk** looks up one cited document per reference: not
  "massenedlasting".
- **Quotations** in answers and kildesjekk worklists rest on sitatretten in
  åndsverkloven. Since kildesjekk 1.20.0 (2026-12-25) the worklist also shows the
  source's words beside a quotation: only those that match it, or the nearest
  passage of the same length when they differ. What an ellipsis leaves out, and the
  words around the quotation, are not saved. A receipt from `checkQuotes` carries
  no text.

## New Lovdata Pro (2026-11-11)

From 2026-11-26 a Pro login lands on the new Lovdata Pro (pro2.lovdata.no;
the old one stays as "Lovdata Pro Klassisk"). Section 1 (*Omfang*) lists
"Lovdata Pro 2" among the services, so 2.2 and the decisions above apply
unchanged.

- **Lovdata's KI-tjenester are off limits.** The new Pro has KI-søk and
  KI-chat (`/api/ai-search`, `/api/ai-chat`, `/api/v2/ai-chat`). Using them
  means accepting Lovdata's *Regler for bruk av Lovdatas KI-tjenester*
  (<https://hjelp.lovdata.no/article/278-regler-for-bruk-av-lovdatas-ki-tjenester>),
  which forbid "automatiserte løsninger for å gjøre spørringer mot eller
  chatte med KI-tjenestene". The skill never calls those endpoints, and a
  pro2 helper must not either. Document fetches (`documentMeta`,
  `documentContent`) and ordinary search (`/api/search`) are not
  KI-tjenester and stay under 2.2.
