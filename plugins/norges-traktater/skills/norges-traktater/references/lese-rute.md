# Lese-ruten (uten hjelper)

Traktatsidene er vanlige, offentlige HTML-sider, så alt unntatt `countries` og `status` kan leses uten
JavaScript: `navigate` til URL-en og les siden med `get_page_text` (eller `read_page` hvis `get_page_text`
mangler). Bruk lovdata-fanen du har; den trenger ikke hjelperen.

| Operasjon | URL |
|---|---|
| `meta`, `text`, `article` | `https://lovdata.no/dokument/TRAKTAT/traktat/<ID>` — metadatatabellen øverst, deretter teksten; finn artikkelen selv |
| `search` | `https://lovdata.no/register/traktater?search=<ord>&searchContext=I+tittel` (`I+teksten` for fulltekst), pluss eventuelt `&year=ÅÅÅÅ`, `&country=<norsk landnavn>` og `&offset=20`, `40` … for flere sider |

Forskjeller fra hjelperen: ingen biter (lange traktater kan bli avkortet av `get_page_text` — si fra hvis
teksten slutter brått), og `country` valideres ikke. Et land Lovdata ikke kjenner gir hele registeret, så
sjekk at treffantallet er rimelig. Et treff betyr ikke at Norge er part (registeret har også EMK-protokoll 12,
som Norge har undertegnet, men ikke ratifisert): se `Ikrafttredelsesdato Norge` og `Merknad` i metadatatabellen. Sitér bare det siden faktisk viser.
