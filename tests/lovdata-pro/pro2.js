#!/usr/bin/env node
// Tests for the new-Lovdata-Pro (pro2) backend of scripts/browser/lovdata_pro.js:
// login check, finding a document (checkDocument, RedirectTo, references),
// JSON-ML -> text, metadata, search, and the calls the helper must never
// make (breadcrumbs, Lovdata's KI services). fetch is a stub; the fixtures
// copy pro2's structure (tags, classes, attributes as measured 2026-11-11,
// docs/lovdata-pro2.md) with made-up text — nothing from Lovdata.
//
// Needs linkedom, installed for the eu-agreements-treaties tests (CI runs
// this in that step); skipped without it.
//
// Run with `node tests/lovdata-pro/pro2.js` after `npm ci` in
// tests/eu-agreements-treaties.

const fs = require('fs');
const path = require('path');
const vm = require('vm');

let parseHTML; let DOMParser;
try {
  ({ parseHTML, DOMParser } = require(path.join(__dirname, '..', 'eu-agreements-treaties', 'node_modules', 'linkedom')));
} catch (e) {
  console.log('skip (linkedom not installed: npm ci in tests/eu-agreements-treaties)');
  process.exit(0);
}

const SRC = fs.readFileSync(path.join(__dirname, '..', '..', 'plugins', 'lovdata-pro', 'skills', 'lovdata-pro', 'scripts', 'browser', 'lovdata_pro.js'), 'utf8');

let failures = 0;
function check(name, got, want) {
  const g = JSON.stringify(got); const w = JSON.stringify(want);
  if (g === w) console.log('  ok   ' + name);
  else { console.log(`  FAIL ${name}: got ${g && g.slice(0, 400)}, want ${w && w.slice(0, 400)}`); failures += 1; }
}

// --- fixtures (pro2 structure, made-up text) ---------------------------------

const el = (tag, attrs = {}, kids = []) => [tag, attrs, kids];
const numbered = (n, text) => el('article', { class: 'verdictNumberedP', 'data-part-id': `a${n}`, 'data-offset': n }, [
  el('span', { class: 'verdictNumberedPId' }, [`(${n})`]), ' ',
  el('article', { class: 'defaultP' }, text),
]);

const JUDGMENT = {
  version: 2,
  header: el('header', { class: 'documentHeader', id: 'hode' }, [
    el('dl', { class: 'data-document-key-info' }, [
      el('dt', { class: 'court' }, ['Instans']), el('dd', { class: 'court' }, ['Høyesterett – dom.']),
      el('dt', { class: 'parties' }, []), el('dd', { class: 'parties' }, ['Part A (advokat X)', el('br'), 'mot', el('br'), 'Part B']),
      el('dt', { class: 'caseNumber' }, ['Saksnummer']), el('dd', { class: 'caseNumber' }, ['2016/1']),
    ]),
  ]),
  toc: el('ul', { class: 'tocTopUl' }, []),
  mainTags: [
    el('article', { class: 'defaultP' }, ['Innledende tekst.']),
    numbered(1, ['Første avsnitt med ', el('i', {}, ['kursiv']), ' og ', el('strong', {}, ['fet']), ' skrift.']),
    numbered(2, ['Andre avsnitt, jf. ', el('a', { href: 'lov/1999-05-21-30/§2' }, ['§ 2']), '.']),
    el('ol', { class: 'defaultList', type: 'a' }, [
      el('li', { value: '1', 'data-name': 'a.' }, [el('span', { class: 'data-originalId' }, ['a.']), el('article', { class: 'listArticle' }, ['første', el('aside', { class: 'pagenumber', 'aria-label': 'side 4' }, ['Side 4']), ' punkt'])]),
      el('li', { value: '2', 'data-name': 'b.', 'data-list-id-style': 'i' }, [el('span', { class: 'data-originalId', 'data-list-id-style': 'i' }, ['b.']), el('article', { class: 'listArticle' }, ['andre punkt'])]),
    ]),
    // Lovtidend (LTI): the label only in the span, no data-name, in a <ul>.
    el('ul', { class: 'defaultList' }, [
      el('li', {}, [el('span', { class: 'data-originalId' }, ['a)']), el('article', { class: 'listArticle' }, ['kunngjort punkt'])]),
    ]),
  ],
};

const NOU = {
  version: 2,
  header: el('header', { class: 'documentHeader', id: 'hode' }, [el('dl', { class: 'data-document-key-info' }, [
    el('dt', { class: 'caseID' }, ['Dokument' + String.fromCharCode(0xad) + 'nummer']), el('dd', { class: 'caseID' }, ['NOU 2000: 1']),
  ])]),
  toc: el('ul', { class: 'tocTopUl' }, []),
  mainTags: [
    el('section', { class: 'section', id: 'kapittel-1', 'data-part-id': 'k1', 'data-name': 'kap1' }, [
      el('h2', { 'data-text-align': 'center' }, ['Inn', el('br', {}, []), 'ledning', el('aside', { class: 'pagenumber', 'aria-label': 'side 11', 'data-pagenumbervalue': '11' }, ['Side 11'])]),
      el('article', { class: 'defaultP' }, ['Tekst i kapittel 1', el('sup', { class: 'footnotereference', 'data-footnotereferencevalue': '1' }, ['1']), '.']),
      el('section', { class: 'section', id: 'kapittel-1-kapittel-1', 'data-part-id': 'k1-1' }, [
        el('h3', {}, ['Bakgrunn']),
        el('article', { class: 'defaultP' }, ['m', el('sup', {}, ['2']), ' og tabell:']),
        el('table', {}, [el('tbody', {}, [el('tr', {}, [el('td', {}, ['A']), el('td', {}, ['B'])])])]),
      ]),
    ]),
    el('section', { class: 'section', id: 'kapittel-2', 'data-part-id': 'k2' }, [
      el('h2', {}, ['Lovforslag']),
      el('article', { class: 'futureLegalArticle', 'data-name': '§1-1', 'data-part-id': '§1-1' }, [
        el('span', { class: 'futureLegalArticleHeader' }, [el('span', { class: 'legalArticleValue' }, ['§ 1-1']), '. ', el('span', { class: 'legalArticleTitle' }, ['Formål'])]),
        el('article', { class: 'legalP' }, ['Loven skal fremme noe.']),
      ]),
      el('footer', { class: 'footnotes' }, [
        el('article', { class: 'footnote', 'data-name': '1' }, [el('span', { class: 'footnoteLabel' }, ['1']), ' Fotnotetekst.']),
      ]),
    ]),
  ],
};

// --- a fake pro2 tab ----------------------------------------------------------

function makeTab({ loggedIn = true, host = 'pro2.lovdata.no', pathname = '/', apiRoot = 'https://pro2.lovdata.no/api/', vite = true } = {}) {
  const calls = [];
  const down = {}; // {status, only, body}: every call, or those beginning with `only`, answers this
  const json = (status, body) => ({ status, text: async () => JSON.stringify(body) });
  const routes = {
    ping: () => ({ status: 200, text: async () => 'Pong' }),
    'auth/user': () => (loggedIn ? json(200, { userID: 7, name: 'Navn Navnesen', email: 'x@example.org' }) : json(401, {})),
    'checkDocument/HRSIV/avgjorelse/hr-2016-1-a': () => json(200, { type: 'Success' }),
    'checkDocument/HRSTR/avgjorelse/hr-2016-1-a': () => json(200, { type: 'RedirectTo', documentURI: { base: 'HRSIV', type: 'avgjorelse', id: 'hr-2016-1-a', part: null } }),
    'checkDocument/HRSIV/avgjorelse/rt-2000-1': () => json(200, { type: 'RedirectTo', documentURI: { base: 'HRSIV', type: 'avgjorelse', id: 'hr-2000-1-b', part: null } }),
    'checkDocument/NOU/forarbeid/nou-2000-1': () => json(200, { type: 'Success' }),
    'checkDocument/PROP/forarbeid/stprp-1-200001': () => json(200, { type: 'DocumentNotFound' }),
    'checkDocument/PUBG/forarbeid/nou-1980-1': () => json(200, { type: 'MissingJSON', proURL: '/pro/#document/PUBG/forarbeid/nou-1980-1' }),
    'references/avgjorelse/rt-2000-1': () => json(200, [{ title: 'HR-2000-1-B - Rt-2000-1', base: 'HRSIV', documentURI: { base: 'HRSIV', type: 'avgjorelse', id: 'hr-2000-1-b', part: null } }]),
    'references/avgjorelse/rt-2000-1/s5': () => json(200, [{ title: 'HR-2000-1-B - Rt-2000-1', base: 'HRSIV', documentURI: { base: 'HRSIV', type: 'avgjorelse', id: 'hr-2000-1-b', part: 's5' } }]),
    'references/forarbeid/stprp-1-200001': () => json(200, []),
    'documentContent/HRSIV/avgjorelse/hr-2016-1-a': () => json(200, JUDGMENT),
    'documentMeta/HRSIV/avgjorelse/hr-2016-1-a': () => json(200, { title: 'HR-2016-1-A', shortTitle: 'HR-2016-1-A' }),
    'documentContent/HRSIV/avgjorelse/hr-2000-1-b': () => json(200, JUDGMENT),
    'documentMeta/HRSIV/avgjorelse/hr-2000-1-b': () => json(200, { title: 'HR-2000-1-B - Rt-2000-1' }),
    'documentContent/NOU/forarbeid/nou-2000-1': () => json(200, NOU),
    'documentMeta/NOU/forarbeid/nou-2000-1': () => json(200, { title: 'NOU 2000: 1 Et utvalg' }),
    // A PDF-only Stortingsdokument, a header-only record whose text is in a
    // publication, and an ND report whose id has a suffix the citation lacks.
    'checkDocument/SDOK/forarbeid/dok5-200001': () => json(200, { type: 'Success' }),
    'documentContent/SDOK/forarbeid/dok5-200001': () => json(200, { version: 2, header: el('header'), toc: el('ul'), mainTags: [el('article', {}, ['Se PDF'])] }),
    'documentMeta/SDOK/forarbeid/dok5-200001': () => json(200, { title: 'Dokument 5 (2000-2001)', externalVersions: [{ type: 'ORIGINAL_PDF', url: '/static/SDOK/dok5-200001.pdf' }] }),
    'checkDocument/HKOM/avgjorelse/rt-1944-1-1': () => json(200, { type: 'Success' }),
    'documentContent/HKOM/avgjorelse/rt-1944-1-1': () => json(200, { version: 2, header: el('header'), toc: el('ul'), mainTags: [] }),
    'documentMeta/HKOM/avgjorelse/rt-1944-1-1': () => json(200, { title: 'Rt-1944-1', publication: { brand: 'RT_PUBLISHED', url: 'https://lovdata.no/publikasjoner/retstidende/document/HKOM/avgjorelse/rt-1944-1-1' } }),
    'checkDocument/NDS/avgjorelse/nd-2000-1': () => json(200, { type: 'DocumentNotFound' }),
    'references/avgjorelse/nd-2000-1': () => json(200, [{ title: 'ND-2000-1', documentURI: { base: 'NDS', type: 'avgjorelse', id: 'nd-2000-1-1s', part: null } }]),
    'documentContent/NDS/avgjorelse/nd-2000-1-1s': () => json(200, JUDGMENT),
    'documentMeta/NDS/avgjorelse/nd-2000-1-1s': () => json(200, { title: 'ND-2000-1' }),
    // A law with two historical versions and the current text; a § history.
    'checkDocument/NL/lov/2000-01-01-1': () => json(200, { type: 'Success' }),
    'backLinks/historisk/NL/lov/2000-01-01-1': () => json(200, [
      { base: 'HIST', documentURI: { base: 'HIST', type: 'lov', id: '2000-01-01-1', historicDateString: '20050101' }, isoDate: '2005-01-01' },
      { base: 'HIST', documentURI: { base: 'HIST', type: 'lov', id: '2000-01-01-1', historicDateString: '20000701' }, isoDate: '2000-07-01' },
      { base: 'NL', documentURI: { base: 'NL', type: 'lov', id: '2000-01-01-1' } },
    ]),
    'paragraphHistory?dokID=NL/lov/2000-01-01-1&partID=§2': () => json(200, { partTitle: '§ 2', versions: [
      { documentParagraphURI: { base: 'HIST', type: 'lov', id: '2000-01-01-1', part: '§2', historicDateString: '20000701' }, isoDate: '2000-07-01' },
    ] }),
    'paragraphHistory?dokID=NL/lov/2000-01-01-1&partID=§9': () => json(200, { versions: [] }),
    'checkDocument/HIST/lov/2000-01-01-1-20020202': () => json(200, { type: 'RedirectTo', documentURI: { base: 'NL', type: 'lov', id: '2000-01-01-1' } }),
    'references/lov/1814-05-17': () => json(200, ['1814-05-17-nn', '1814-05-17'].map((id) => ({ documentURI: { base: 'NL', type: 'lov', id } }))),
    'references/lov/1814-05-17-nn': () => json(200, [{ documentURI: { base: 'NL', type: 'lov', id: '1814-05-17-nn' } }]),
    'references/lov/2000-01-01-1': () => json(200, [{ title: 'Lov X', documentURI: { base: 'NL', type: 'lov', id: '2000-01-01-1' } }]),
    'backLinks/endringslover/NL/lov/2000-01-01-1': () => json(200, { totalCount: 2, truncated: false, references: { LTI: [
      { documentURI: { base: 'LTI', type: 'lov', id: '2005-01-01-9' }, title: 'Endringslov', isoDate: '2005-01-01' },
      { documentURI: { base: 'LTI', type: 'lov', id: '2000-01-01-1' }, title: 'Lov X', isoDate: '2000-01-01' },
    ] } }),
    'search?minimal=true': (init) => {
      const body = JSON.parse(init.body);
      calls[calls.length - 1].body = body;
      return json(200, { totalHits: 100, results: [
        { documentURI: { base: 'COMMENT', type: 'karnov', id: 'x' }, documentTitles: { title: 'Kommentar' } },
        { documentURI: { base: 'HRSIV', type: 'avgjorelse', id: 'hr-2016-1-a' }, documentTitles: { title: 'HR-2016-1-A' }, isoDate: '2016-01-01', documentSummary: { keywords: 'Emne  - spørsmålet' } },
        { documentURI: { base: 'NOU', type: 'forarbeid', id: 'nou-2000-1' }, documentTitles: { title: 'NOU 2000: 1' } },
        { documentURI: { base: 'PUBG', type: null, id: 'pubg-200001-stprp-1' }, documentTitles: { title: 'St.prp.nr.1' } },
      ] });
    },
  };
  const API = apiRoot;
  const fetch = async (url, init = {}) => {
    calls.push({ url, method: init.method || 'GET' });
    if (!url.startsWith(API)) throw new TypeError('Failed to fetch');
    const key = decodeURIComponent(url.slice(API.length)).replace(/\?frontendVersion=.*$/, '');
    if (down.status && !key.startsWith('auth/') && (!down.only || key.startsWith(down.only))) {
      return { status: down.status, text: async () => down.body || '' };
    }
    const route = routes[key];
    return route ? route(init) : json(404, {});
  };
  const head = vite ? '<script type="module" src="/assets/index-X.js"></script>' : '';
  const { document } = parseHTML(`<html><head>${head}</head><body></body></html>`);
  const location = { hostname: host, origin: `https://${host}`, hash: '', pathname };
  const ctx = { location, document, DOMParser, fetch, setTimeout, console };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(SRC, ctx);
  return { lp: ctx.__lp, calls, location, document, down, routes, json };
}

async function main() {
  const { lp, calls } = makeTab();

  check('backend on pro2', lp._internal.backend().kind, 'pro2');
  check('logged in, no personal data returned', await lp.isLoggedIn(), { loggedIn: true, source: 'api', site: 'pro2' });
  check('logged out', (await makeTab({ loggedIn: false }).lp.isLoggedIn()).loggedIn, false);

  // Judgment by full path; then the STR candidate redirects to SIV.
  let r = await lp.load(['HRSIV/avgjorelse/hr-2016-1-a', 'HRSTR/avgjorelse/hr-2016-1-a']);
  check('load judgment', [r.path, r.title, r.site, r.toc.length === 0, r.metadata.Instans, r.metadata.Parter, r.metadata.Saksnummer],
    ['HRSIV/avgjorelse/hr-2016-1-a', 'HR-2016-1-A', 'pro2', true, 'Høyesterett – dom.', 'Part A (advokat X)\nmot\nPart B', '2016/1']);
  const t = (await lp.page(r.path, 0)).text;
  check('judgment text', t, [
    'Innledende tekst.',
    '(1) Første avsnitt med *kursiv* og **fet** skrift.',
    '(2) Andre avsnitt, jf. § 2.',
    'a. første',
    'Side 4',
    '  punkt',
    '*b.* andre punkt',
    'a) kunngjort punkt',
  ].join('\n'));
  check('grep "(2)" finds the paragraph', (await lp.grep(r.path, '(2)', 20, 5)).matches, 1);
  const cq = await lp.checkQuotes(r.path, ['Første avsnitt med kursiv og fet skrift.', 'første avsnitt med', 'Ikke i teksten']);
  check('checkQuotes: emphasis tolerated, case counts, no text returned',
    [cq.allFound, cq.quotes.map(q => [q.matches, q.ignoringCase])], [false, [[1, undefined], [0, 1], [0, 0]]]);
  check('checkQuotes: all found', (await lp.checkQuotes(r.path, '(2) Andre avsnitt,' + String.fromCharCode(10) + 'jf. § 2.')).allFound, true);

  const { lp: lp2 } = makeTab();
  r = await lp2.load(['HRSTR/avgjorelse/hr-2016-1-a']);
  check('RedirectTo followed', [r.path, r.redirectedFrom], ['HRSIV/avgjorelse/hr-2016-1-a', 'HRSTR/avgjorelse/hr-2016-1-a']);

  // Rt. by short form through references, with a page pinpoint.
  r = await lp.load('avgjorelse/rt-2000-1/s5');
  check('Rt short form via references', [r.path, r.part, r.via, r.title], ['HRSIV/avgjorelse/hr-2000-1-b', 's5', 'references avgjorelse/rt-2000-1/s5', 'HR-2000-1-B - Rt-2000-1']);

  // Not found anywhere; MissingJSON points to Klassisk.
  r = await lp.load(['PROP/forarbeid/stprp-1-200001']);
  check('not found after checkDocument + references', [r.error, /references forarbeid\/stprp-1-200001/.test(r.detail)], ['not_found', true]);
  r = await lp.load(['PUBG/forarbeid/nou-1980-1']);
  check('MissingJSON', [r.error, /forceFullVersion/.test(r.detail)], ['missing_json', true]);

  // NOU: headings, page markers, footnotes, superscript, table, §-title.
  r = await lp.load(['NOU/forarbeid/nou-2000-1']);
  check('NOU toc', r.toc.map(e => [e.level, e.title]), [[2, 'Inn ledning'], [3, 'Bakgrunn'], [2, 'Lovforslag']]);
  check('NOU metadata', r.metadata, { Dokumentnummer: 'NOU 2000: 1' });
  const toc0 = r.toc[0].title;
  const mq = await lp.checkQuotes(r.path, [toc0, 'NOU 2000: 1', 'Tekst i kapittel 1']);
  check('checkQuotes: a toc title, a metadata value and body text are all found',
    [mq.allFound, mq.checked, mq.quotes.map(q => [q.matches > 0, q.inMetadata || 0])], [true, 3, [[true, 0], [true, 2], [true, 0]]]);
  check('NOU text', (await lp.page(r.path, 0)).text, [
    '## Inn ledning',
    'Side 11',
    'Tekst i kapittel 1[fn 1].',
    '### Bakgrunn',
    'm² og tabell:',
    '| A | B |',
    '## Lovforslag',
    '§ 1-1. *Formål*',
    'Loven skal fremme noe.',
    '[fn 1] Fotnotetekst.',
  ].join('\n'));

  // The printed page of a section, whose "Side N" line is outside its text.
  const I = lp._internal, paged = 'Side 9\nTekst\nSide 10\n## A\nTekst\n## B\nSide 11\nTekst\n### C';
  check('page of a heading', I.headingOffsets(paged).map((o) => I.pageOfHeading(paged, o)), [10, 11, 11]);
  check('no page numbers', I.pageOfHeading('## A\nTekst', 0), null);

  // Records without text point to the original PDF or the publication.
  r = await lp.load(['SDOK/forarbeid/dok5-200001']);
  check('PDF-only record', [r.metadataOnly, r.originalFile, /PDF/.test(r.warning)], [true, 'https://pro2.lovdata.no/api/static/SDOK/dok5-200001.pdf', true]);
  r = await lp.load(['HKOM/avgjorelse/rt-1944-1-1']);
  check('header-only record with publication', [r.metadataOnly, r.publication, r.originalFile], [true, 'https://lovdata.no/publikasjoner/retstidende/document/HKOM/avgjorelse/rt-1944-1-1', undefined]);
  r = await lp.load(['NDS/avgjorelse/nd-2000-1', 'NDSENG/avgjorelse/nd-2000-1']);
  check('suffixed id found through the short form', [r.path, r.via], ['NDS/avgjorelse/nd-2000-1-1s', 'references avgjorelse/nd-2000-1']);

  // Laws: versions, the version in force at a date, a § history, backlinks.
  let v = await lp.versions('lov/2000-01-01-1');
  check('versions oldest first, current last', [v.path, v.count, v.versions.map(e => [e.path, e.from, e.current])],
    ['NL/lov/2000-01-01-1', 3, [['HIST/lov/2000-01-01-1-20000701', '20000701', false], ['HIST/lov/2000-01-01-1-20050101', '20050101', false], ['NL/lov/2000-01-01-1', null, true]]]);
  v = await lp.versions('NL/lov/2000-01-01-1', { asOf: '2003-06-30' });
  check('asOf between versions', [v.asOf.path, v.checkCurrent], ['HIST/lov/2000-01-01-1-20000701', undefined]);
  v = await lp.versions('NL/lov/2000-01-01-1', { asOf: '2010-01-01' });
  check('asOf after the last version flags the current text', [v.asOf.path, !!v.checkCurrent], ['HIST/lov/2000-01-01-1-20050101', true]);
  v = await lp.versions('NL/lov/2000-01-01-1', { asOf: '1999-01-01' });
  check('asOf before the first version', v.error, 'before_first_version');
  check('asOf on the whole law reminds of part', !!(await lp.versions('NL/lov/2000-01-01-1', { asOf: '2003-06-30' })).checkSection, true);
  for (const d of ['31.12.2019', '15.03.2019', '2019-13-45', '2019-02-30']) {
    check(`asOf ${d} is bad_date`, (await lp.versions('NL/lov/2000-01-01-1', { asOf: d })).error, 'bad_date');
  }
  v = await lp.versions('NL/lov/2000-01-01-1', { part: '§ 2' });
  check('part with a space', [v.part, v.count, v.note], ['§2', 1, undefined]);
  v = await lp.versions('NL/lov/2000-01-01-1', { part: '§9' });
  check('part without versions has a note', [v.count, !!v.note], [0, true]);
  r = await lp.load(['HIST/lov/2000-01-01-1-20020202']);
  check('a made-up HIST date is an error, not the current text', [r.error, /NL\/lov\/2000-01-01-1/.test(r.detail)], ['no_such_version', true]);
  const g = lp._internal.pro2Locate;
  check('-nn first in references: the text without suffix is taken', await g(['lov/1814-05-17']),
    { path: 'NL/lov/1814-05-17', part: null, via: 'references lov/1814-05-17', alternatives: ['NL/lov/1814-05-17-nn'] });
  check('-nn asked for is kept', (await g(['lov/1814-05-17-nn'])).path, 'NL/lov/1814-05-17-nn');
  v = await lp.versions('NL/lov/2000-01-01-1', { part: '§2' });
  check('§ history', v.versions.map(e => e.path), ['HIST/lov/2000-01-01-1-20000701']);
  const bl = await lp.backlinks('NL/lov/2000-01-01-1', 'endringslover');
  check('endringslover', [bl.total, bl.results.map(e => e.path)], [2, ['LTI/lov/2005-01-01-9', 'LTI/lov/2000-01-01-1']]);
  check('backlink kinds limited', (await lp.backlinks('NL/lov/2000-01-01-1', 'litteratur')).error, 'unsupported_kind');
  check('HIST uri path', lp._internal.uriPath({ base: 'HIST', type: 'lov', id: '1', historicDateString: '20190101' }), 'HIST/lov/1-20190101');

  // Search: relevance order requested, Karnov comments dropped, bases passed.
  const s = await lp.search('HR-2016-1-A', 10, { bases: ['HRA'] });
  const sc = calls.find(c => /search\?minimal=true$/.test(c.url));
  check('search request', [sc.method, sc.body.sortField, sc.body.sortOrder, sc.body.filterBases, sc.body.term], ['POST', 'relevance', 'desc', ['HRA'], 'HR-2016-1-A']);
  check('search hit subject from documentSummary.keywords, no row field', [s.results[0].subject, s.results[1].subject, 'row' in s.results[0]], ['Emne - spørsmålet', undefined, false]);
  check('search results', s.results.map(x => [x.path, !!x.noDocument]), [['HRSIV/avgjorelse/hr-2016-1-a', false], ['NOU/forarbeid/nou-2000-1', false], ['PUBG/null/pubg-200001-stprp-1', true]]);
  // sort 'date' and offset go to the server; nextOffset continues after the
  // rows this reply used (the Karnov row counts: it is a server row).
  const s2tab = makeTab();
  const s2 = await s2tab.lp.search('x', 1, { sort: 'date', offset: 40 });
  const s2c = s2tab.calls.find(c => /search\?minimal=true$/.test(c.url));
  check('search by date with offset', [s2c.body.sortField, s2c.body.offset, s2.results.map(x => x.path), s2.nextOffset], ['date', 40, ['HRSIV/avgjorelse/hr-2016-1-a'], 42]);
  check('no nextOffset past totalHits', (await s2tab.lp.search('x', 10, { offset: 96 })).nextOffset, undefined);
  check('bad sort', (await s2tab.lp.search('x', 10, { sort: 'isoDate' })).error, 'bad_sort');
  check('readSearchResults not needed', (await lp.readSearchResults()).error, 'not_needed');

  // Never: breadcrumbs (writes the user's history) or KI services.
  const forbidden = calls.filter(c => /\/(breadcrumbs|ai-search|ai-chat|v2\/ai-chat|reference-preview|ai-search-migrate)\b/.test(c.url));
  check('no breadcrumbs or KI calls', forbidden, []);
  check('only GET or search POST', calls.filter(c => c.method !== 'GET' && !/search\?minimal=true$/.test(c.url)), []);

  // The meter counts calls, returned characters and fetches; reset zeroes it.
  const st = await lp.stats({ reset: true });
  check('stats', [st.site, st.calls.load.n >= 5, st.calls.search.n, st.returnedChars > 1000, st.fetches === calls.length, st.fetchBytes > 0],
    ['pro2', true, 1, true, true, true]);
  const st2 = lp.stats();
  check('stats reset', [st2.returnedChars, st2.fetches, Object.keys(st2.calls).length], [0, 0, 0]);

  {
  // Audit of 25 December 2026.
  for (const status of [429, 500, 503]) {
    const t = makeTab(); t.down.status = status;
    const e = await t.lp.load(['HRSIV/avgjorelse/hr-2016-1-a']);
    check(`${status} is not not_found`, [e.error, /does not mean/.test(e.detail)], [`http_${status}`, true]);
    t.down.only = 'references/';
    check(`${status} on references`, (await t.lp.load(['avgjorelse/rt-2000-1'])).error, `http_${status}`);
  }
  const page = makeTab(); page.down.status = 200; page.down.body = '<html>Logg inn</html>';
  check('a page instead of data', (await page.lp.load(['HRSIV/avgjorelse/hr-2016-1-a'])).error, 'unexpected_reply');
  const u = makeTab();
  Object.assign(u.routes, {
    'checkDocument/LTI/forskrift/2026-1': () => u.json(200, { type: 'Success' }),
    'documentContent/LTI/forskrift/2026-1': () => u.json(200, { version: 2, header: el('header', {}, [el('dl', {}, [
      el('dt', { class: 'changesToDocuments' }, ['Endrer']), el('dd', {}, [el('ul', {}, [el('li', {}, ['lov/1990-06-29-50']), el('li', {}, ['lov/2000-11-24-82'])])])])]),
      toc: el('ul'), mainTags: [el('h2', {}, ['Ikraftsetting']), el('article', {}, ['Loven trer i kraft 1. april 2026.'])] }),
    'checkDocument/PROP/forarbeid/a': () => u.json(200, { type: 'MissingJSON' }),
  });
  u.down.status = 500; u.down.only = 'documentMeta/';
  let d = await u.lp.load(['LTI/forskrift/2026-1']);
  check('a short text is a text', [d.shortText, d.metadataOnly, (await u.lp.page(d.path)).text], [true, undefined, '## Ikraftsetting\nLoven trer i kraft 1. april 2026.']);
  // LTI/forskrift/2026-02-06-148 (live test 2026-12-25): a sentence and a PDF.
  const s = makeTab();
  const shortDoc = (id, line, meta) => Object.assign(s.routes, {
    [`checkDocument/LTI/forskrift/${id}`]: () => s.json(200, { type: 'Success' }),
    [`documentContent/LTI/forskrift/${id}`]: () => s.json(200, { version: 2, header: el('header'), toc: el('ul'), mainTags: [el('article', {}, [line])] }),
    [`documentMeta/LTI/forskrift/${id}`]: () => s.json(200, Object.assign({ title: 'T' }, meta)),
  });
  const pdf = { externalVersions: [{ type: 'ORIGINAL_PDF', url: '/static/LTI/x.pdf' }] };
  shortDoc('2026-2', 'Loven trer i kraft 1. april 2026.', pdf);
  shortDoc('2026-3', 'Se PDF', pdf);
  shortDoc('2026-4', 'Loven trer i kraft straks.', { publication: { url: 'https://lovdata.no/p' } });
  let e2 = await s.lp.load(['LTI/forskrift/2026-2']);
  check('a short text with a PDF beside it is a text', [e2.shortText, e2.metadataOnly, e2.warning, /x[.]pdf$/.test(e2.originalFile)], [true, undefined, undefined, true]);
  e2 = await s.lp.load(['LTI/forskrift/2026-3']);
  check('a line that only points is not', [e2.shortText, e2.metadataOnly], [undefined, true]);
  e2 = await s.lp.load(['LTI/forskrift/2026-4']);
  check('a short text with a publication is a text', [e2.shortText, e2.metadataOnly, e2.publication], [true, undefined, 'https://lovdata.no/p']);
  check('lists in the metadata', d.metadata.Endrer, 'lov/1990-06-29-50\nlov/2000-11-24-82');
  check('a title that could not be read is said, and read again', !!d.titleMissing, true);
  u.down.status = 0;
  u.routes['documentMeta/LTI/forskrift/2026-1'] = () => u.json(200, { title: 'Ikraftsetting av lov' });
  d = await u.lp.load(['LTI/forskrift/2026-1']);
  check('... on the next load', [d.title, d.titleMissing], ['Ikraftsetting av lov', undefined]);
  check('the next candidate after MissingJSON', (await u.lp.load(['PROP/forarbeid/a', 'LTI/forskrift/2026-1'])).path, 'LTI/forskrift/2026-1');
  const cq = await u.lp.checkQuotes(d.path, ['Loven trer i kra', 'Loven trer i kraft']);
  check('a quotation that stops inside a word', cq.quotes.map((x) => [x.matches, !!x.partialWord]), [[1, true], [1, false]]);
  await u.lp.load(['NOU/forarbeid/nou-2000-1']);
  check('a quotation without the footnote mark', (await u.lp.checkQuotes('NOU/forarbeid/nou-2000-1', ['kapittel 1.'])).quotes[0].matches, 1);
  }

  // lovdata.no: Klassisk unless the page is the new app's Vite bundle.
  const k = makeTab();
  k.location.hostname = 'lovdata.no'; k.location.origin = 'https://lovdata.no'; k.location.pathname = '/pro/';
  check('lovdata.no/pro with Vite bundle is pro2, /pro/api first', k.lp._internal.backend(), { kind: 'pro2', apis: ['https://lovdata.no/pro/api', 'https://lovdata.no/api'] });
  k.document.querySelector('script').remove();
  check('lovdata.no without it is Klassisk', k.lp._internal.backend(), { kind: 'klassisk' });
  k.location.hostname = 'example.org';
  check('other host is wrong_site', (await k.lp.isLoggedIn()).error, 'wrong_site');

  // After the launch the new app may sit at lovdata.no/pro with its API at
  // /api rather than /pro/api: the base is found by /ping, not guessed.
  const moved = makeTab({ host: 'lovdata.no', pathname: '/pro/dokument/x', apiRoot: 'https://lovdata.no/api/' });
  check('moved app: logged in via the API that answers ping', (await moved.lp.isLoggedIn()).loggedIn, true);
  check('moved app: /pro/api tried first, then /api, then remembered',
    moved.calls.map(c => c.url.replace(/\?.*$/, '')),
    ['https://lovdata.no/pro/api/ping', 'https://lovdata.no/api/ping', 'https://lovdata.no/api/auth/user']);
  check('moved app: load works there', (await moved.lp.load(['HRSIV/avgjorelse/hr-2016-1-a'])).path, 'HRSIV/avgjorelse/hr-2016-1-a');
  check('another lovdata.no host with the bundle is pro2', makeTab({ host: 'pro.lovdata.no' }).lp._internal.backend().kind, 'pro2');
  check('another lovdata.no host without it is wrong_site', (await makeTab({ host: 'pro.lovdata.no', vite: false }).lp.isLoggedIn()).error, 'wrong_site');

  console.log(failures ? `${failures} failure(s)` : 'all ok');
  process.exit(failures ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(1); });
