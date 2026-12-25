#!/usr/bin/env node
// Tests for scripts/browser/hudoc.js (the in-page fallback helper). No
// network and no npm dependencies: fetch and location are stubbed, and the
// HTML fixture is a tiny synthetic page in the markup HUDOC's reading view
// serves, with the constructs the converter has to handle — entities,
// non-breaking spaces and hyphens, <ol start type> headings, Symbol-font
// bullets, line breaks, a table, footnote references and footnote <div>s.
//
// The conversion must match html_to_text() in scripts/hudoc.py character for
// character; tests/test_html.py checks the same fixture on the Python side.
//
// Run with `node tests/hudoc/test_browser.js`.

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const SRC = path.join(__dirname, '..', '..', 'plugins', 'hudoc', 'skills', 'hudoc', 'scripts', 'browser', 'hudoc.js');
const hd = require(SRC);
const FIX = path.join(__dirname, 'fixtures');

let failures = 0;
function check(name, got, want) {
  const g = JSON.stringify(got); const w = JSON.stringify(want);
  if (g === w) console.log('  ok   ' + name);
  else { console.log(`  FAIL ${name}: got ${g}, want ${w}`); failures += 1; }
}

// Same string as MINI_TEXT in tests/test_html.py. The Court's non-breaking
// hyphens stay as they are.
const NBH = String.fromCharCode(0x2011);
const MINI_TEXT =
  'CASE OF TEST v. NORWAY\n\n' +
  '1. The applicant & his wife complained [fn *].\n\n' +
  '(a) a sub-paragraph that belongs to paragraph 1 [fn 1]\n\n' +
  'II. ALLEGED VIOLATION OF ARTICLE 8\n\n' +
  '2. The Court reiterates “margin of appreciation” [fn *], see paragraphs 142' + NBH + '49 and ECHR 2006' + NBH + 'XI.\n\n' +
  '• A bulleted point\n\n' +
  'a. first lettered point\n\n' +
  'b. second lettered point\n\n' +
  'Mr A. Judge, President,\nMr B. Judge, judges,\n\n' +
  'Application no.\n\n' +
  'Applicant\n\n' +
  '1/01\n\n' +
  'Person A\n\n' +
  'FOR THESE REASONS, THE COURT\n\n' +
  '1. *Holds*, unanimously, that there has been a violation of Article 8;\n\n' +
  'FOOTNOTES\n\n' +
  '[fn *] See Smith v. Norway, no. 1/01. Second paragraph of the note.\n\n' +
  '[fn *] Case-law cited.\n\n' +
  '[fn 1] The first numbered note.\n';

const ROWS = [
  { itemid: '003-1', docname: 'Press release', doctype: 'PR', doctypebranch: 'GRANDCHAMBER', languageisocode: 'ENG', kpdate: '2021-05-25T00:00:00' },
  { itemid: '001-2', docname: 'CASE OF X v. Y', doctype: 'HEJUD', doctypebranch: 'CHAMBER', languageisocode: 'ENG', kpdate: '2018-09-13T00:00:00' },
  { itemid: '001-3', docname: 'AFFAIRE X c. Y', doctype: 'HFJUD', doctypebranch: 'GRANDCHAMBER', languageisocode: 'FRE', kpdate: '2021-05-25T00:00:00' },
  { itemid: '001-4', docname: 'CASE OF X v. Y', doctype: 'HEJUD', doctypebranch: 'GRANDCHAMBER', languageisocode: 'ENG', kpdate: '2021-05-25T00:00:00',
    scl: 'Klass and Others v. Germany, 6 September 1978, Series A no. 28; Roman Zakharov v. Russia [GC], no. 47143/06, § 232, ECHR 2015',
    sclappnos: '47143/06;5029/71' },
  { itemid: '001-5', docname: 'CASE OF X v. Y (dec.)', doctype: 'HEDEC', doctypebranch: 'ADMISSIBILITY', languageisocode: 'ENG', kpdate: '2015-01-01T00:00:00' },
];

const MINI_HTML = fs.readFileSync(path.join(FIX, 'mini.html'), 'utf8');

// Stub the page: query answers with ROWS, the HTML endpoint with `html`.
function stub({ html = MINI_HTML, queryStatus = 200, queryBody = null, htmlStatus = 200 } = {}) {
  const seen = [];
  hd._deps.location = () => ({ origin: 'https://hudoc.echr.coe.int' });
  hd._deps.fetch = async (url) => {
    seen.push(url);
    if (url.startsWith('/app/query/results')) {
      const body = queryBody || JSON.stringify({ resultcount: ROWS.length, results: ROWS.map((c) => ({ columns: c })) });
      return { ok: queryStatus === 200, status: queryStatus, text: async () => body };
    }
    const b = htmlStatus === 403 ? '<html><title>Just a moment...</title></html>' : (htmlStatus === 200 ? html : '');
    return { ok: htmlStatus >= 200 && htmlStatus < 300, status: htmlStatus, text: async () => b };
  };
  for (const k of Object.keys(hd.cache.items)) delete hd.cache.items[k];
  return seen;
}

(async () => {
  console.log('HTML conversion (must match hudoc.py html_to_text)');
  check('mini.html', hd._internal.htmlToText(MINI_HTML), MINI_TEXT);
  check('CRLF in the markup is whitespace too', hd._internal.htmlToText(MINI_HTML.replace('his\nwife', 'his\r\nwife')), MINI_TEXT);
  check('converting twice gives the same text', hd._internal.htmlToText(MINI_HTML), MINI_TEXT);
  // Same markup and text as STYLED in tests/hudoc/test_html.py.
  const STYLED = '<style>.sI { font-family:Arial; font-style:italic } .sB { font-weight:bold }' +
    ' .sN { font-style:normal } .sU { vertical-align:super; font-size:6pt }</style>' +
    '<p class="sB">A. <span class="sI">Bulk</span> interception</p>' +
    '<p class="sI">see <span class="sN">Klass</span>, cited above</p>' +
    '<p>the 1<span class="sU">st</span> and 10<span class="sU">-</span><span class="sU">3</span>' +
    ' <span class="sI">ipso&nbsp;facto </span>(a)</p>';
  check('classes, overrides, superscript', hd._internal.htmlToText(STYLED),
    '**A. *Bulk* interception**\n\n*see* Klass*, cited above*\n\nthe 1^st^ and 10⁻³ *ipso facto* (a)\n');

  console.log('Reference forms');
  const rc = hd._internal.referenceClause;
  // field="x" is an exact match; HUDOC's field:"x" matches inside values
  // (appno:"1/10" also finds 47821/10).
  check('itemid', rc('001-57619'), { clause: 'itemid="001-57619"', length: 1 });
  check('appno (first of several)', rc('58170/13;62322/14').clause, 'appno="58170/13"');
  check('ECLI upper-cased', rc('ecli:ce:echr:1989:0707jud001403888').clause, 'ecli="ECLI:CE:ECHR:1989:0707JUD001403888"');
  check('Lucene passes through', rc('docname:(big brother)').clause, 'docname:(big brother)');
  // Same table as tests/test_references.py runs through hudoc.py.
  const REFS = JSON.parse(fs.readFileSync(path.join(FIX, 'references.json'), 'utf8'));
  for (const [ref, clause, fallback] of REFS) {
    const got = rc(ref);
    check(ref, [got.clause, got.fallback ?? null], [clause, fallback]);
  }
  check('query URL has the site filter and brackets',
    decodeURIComponent(hd._internal.queryUrl('itemid:"1"', { fields: ['itemid'], length: 1 })),
    '/app/query/results?query=(contentsitename=ECHR) AND (itemid:"1")&select=itemid&sort=&start=0&length=1');

  console.log('resolve() picks the best row, as hudoc.py does');
  stub();
  check('English GC judgment beats press release, French and Chamber', (await hd.resolve('X v. Y')).itemid, '001-4');
  check('language preference', (await hd.resolve('X v. Y', { langPref: ['FRE', 'ENG'] })).itemid, '001-3');
  check('doctype filter', (await hd.resolve('X v. Y', { doctype: 'ADMISSIBILITY' })).itemid, '001-5');
  check('doctype filter with no row', (await hd.resolve('X v. Y', { doctype: 'COMMITTEE' })).error, 'no_match');
  // A respondent-narrowed query that finds nothing is retried without it.
  const urls = stub();
  const empty = JSON.stringify({ resultcount: 0, results: [] });
  const full = JSON.stringify({ resultcount: ROWS.length, results: ROWS.map((c) => ({ columns: c })) });
  const plainFetch = hd._deps.fetch;
  hd._deps.fetch = async (url) => {
    const r = await plainFetch(url);
    if (!url.startsWith('/app/query/results')) return r;
    const body = decodeURIComponent(url).includes('respondent="TUR"') ? empty : full;
    return { ok: true, status: 200, text: async () => body };
  };
  check('respondent fallback', (await hd.resolve('X v. Turkey')).itemid, '001-4');
  check('narrowed query tried first', urls.map((u) => decodeURIComponent(u).includes('respondent="TUR"')), [true, false]);
  // "Kurt v. Turkey": 213 hits because docname:Kurt matches inside Özkurt,
  // Bozkurt …; the judgment is on page 2 and older than the Özkurt one.
  const kurt = [{ itemid: '001-145119', docname: 'CASE OF BELEK AND ÖZKURT v. TURKEY (No. 7)', doctype: 'HEJUD', doctypebranch: 'COMMITTEE', languageisocode: 'ENG', kpdate: '2014-07-01T00:00:00' }];
  for (let i = 0; i < 150; i++) kurt.push({ itemid: `001-9${i}`, docname: `CASE OF BOZKURT ${i} v. TURKEY`, doctype: 'HEJUD', doctypebranch: 'CHAMBER', languageisocode: 'ENG', kpdate: '2010-01-01T00:00:00' });
  kurt.push({ itemid: '001-58198', docname: 'CASE OF KURT v. TURKEY', doctype: 'HEJUD', doctypebranch: 'CHAMBER', languageisocode: 'ENG', kpdate: '1998-05-25T00:00:00' });
  for (let i = 0; i < 61; i++) kurt.push({ itemid: `001-8${i}`, docname: `CASE OF KIZILKURT ${i} v. TURKEY`, doctype: 'HEJUD', doctypebranch: 'CHAMBER', languageisocode: 'ENG', kpdate: '2012-01-01T00:00:00' });
  const kurtUrls = stub();
  hd._deps.fetch = async (url) => {
    kurtUrls.push(url);
    const q = new URLSearchParams(url.split('?')[1]);
    const start = Number(q.get('start')); const length = Number(q.get('length'));
    const body = JSON.stringify({ resultcount: kurt.length, results: kurt.slice(start, start + length).map((c) => ({ columns: c })) });
    return { ok: true, status: 200, text: async () => body };
  };
  check('Kurt v. Turkey finds the whole-word match past page 1', (await hd.resolve('Kurt v. Turkey')).itemid, '001-58198');
  check('pages read up to the hit count', kurtUrls.map((u) => new URLSearchParams(u.split('?')[1]).get('start')), ['0', '50', '150']);
  stub();
  const cit = await hd.citations('X v. Y');
  check('citations parsed from scl', cit.cited.map((c) => [c.name, c.appnos]),
    [['Klass and Others v. Germany', []], ['Roman Zakharov v. Russia [GC]', ['47143/06']]]);
  check('other_appnos from sclappnos', cit.other_appnos, ['5029/71']);
  // Same table as tests/hudoc/test_references.py runs through parse_scl.
  for (const [raw, name, appnos, date] of JSON.parse(fs.readFileSync(path.join(FIX, 'scl.json'), 'utf8'))) {
    const got = hd._internal.parseScl(raw)[0];
    check('scl: ' + name, [got.name, got.appnos, got.date], [name, appnos, date]);
  }

  // Links: same table as test_references.py runs through search_link.
  for (const [opts, url] of JSON.parse(fs.readFileSync(path.join(FIX, 'links.json'), 'utf8'))) {
    check('link ' + Object.keys(opts).join(','), hd.link(opts).url, url);
  }
  check('link: unknown option', hd.link({ section: 'x' }).error, 'not_found');
  // Section search, same strings as test_references.py.
  check('zone: law', hd._internal.zoneClause('law', ' "margin of appreciation" '),
    '("THE LAW" ONEAR(n=1000) "margin of appreciation" OR "EN DROIT" ONEAR(n=1000) "margin of appreciation")');
  check('zone: separate opinion', hd._internal.zoneClause('opinion', 'dissent'),
    '(("SEPARATE OPINION" OR "SEPARATE OPINIONS") ONEAR(n=5000) dissent OR "OPINION SÉPARÉE" ONEAR(n=5000) dissent)');
  const zUrls = stub();
  await hd.search('respondent="NOR"', { law: 'best interests' });
  check('search() adds the zone clause', decodeURIComponent(zUrls[0]).includes('AND ((respondent="NOR") AND ("THE LAW" ONEAR(n=1000) best interests OR'), true);
  check('search(): unknown section', (await hd.search('x', { lawz: 'y' })).error, 'not_found');
  // Counting judgments; same rows and result as test_references.py.
  const TALLY = [{ appno: '1/20', kpdate: '2021-05-25T00:00:00', isplaceholder: 'False' },
    { appno: '1/20', kpdate: '2021-05-25T00:00:00', isplaceholder: 'False' },
    { appno: '1/20', kpdate: '2023-01-10T00:00:00', isplaceholder: 'False' },
    { appno: '2/20', kpdate: '2022-01-01T00:00:00', isplaceholder: 'True' }];
  check('tallyJudgments', hd._internal.tallyJudgments(TALLY), { rows: 4, stubs: 1, judgments: 2 });
  stub();
  hd._deps.fetch = async (url) => {
    const q = new URLSearchParams(url.split('?')[1]);
    const start = Number(q.get('start'));
    const body = JSON.stringify({ resultcount: 4, results: TALLY.slice(start, start + Number(q.get('length'))).map((c) => ({ columns: c })) });
    return { ok: true, status: 200, text: async () => body };
  };
  const cnt = await hd.search('article="8"', { countJudgments: true });
  check('search(countJudgments)', [cnt.resultcount, cnt.judgments, cnt.stubs], [4, 2, 1]);
  // Keyword codes from a stubbed Taxonomy endpoint.
  stub();
  hd._deps.fetch = async (url) => {
    const rows = [{ TermValue: '451', TermName: '(Art. 8) Right to respect for private and family life', TermParent: '' },
      { TermValue: '429', TermName: '(Art. 8-1) Respect for private life', TermParent: '451' }];
    const ok = url.startsWith('/app/odata/resources?endpoint=Taxonomy') && decodeURIComponent(url).includes('Title[ECHR Keywords]');
    return { ok: true, status: 200, text: async () => JSON.stringify(ok ? rows : []) };
  };
  const kw = await hd.keywords('private life');
  check('keywords by label words, with parent', kw.keywords.map((k) => [k.code, k.parent]),
    [['429', '(Art. 8) Right to respect for private and family life'], ['451', null]]);

  // Advisory opinions: the opinion outranks its legal summary (same doctype)
  // and the press release; see test_references.py.
  const sk = (c) => hd._internal.scoreKey(c, ['ENG', 'FRE']);
  check('advisory opinion > its legal summary > press release',
    [sk({ doctype: 'ADVPRO16OPENG', docname: 'Advisory opinion concerning' })[0],
      sk({ doctype: 'ADVPRO16OPENG', docname: 'Legal summary - Advisory opinion' })[0],
      sk({ doctype: 'PR', docname: 'Advisory opinion P16-2018-001' })[0]], [2, 3, 6]);

  // Placeholders: an English stub of a French-only judgment (Montecuollo v.
  // Italy, live 2026-11-30) has metadata but no text; see test_references.py.
  const STUB = { itemid: '001-253989', docname: 'CASE OF MONTECUOLLO v. ITALY', doctype: 'HEJUD', doctypebranch: 'COMMITTEE', languageisocode: 'ENG', isplaceholder: 'True', appno: '22025/24', kpdate: '2026-11-26T00:00:00' };
  const REAL = { itemid: '001-253646', docname: 'AFFAIRE MONTECUOLLO c. ITALIE', doctype: 'HFJUD', doctypebranch: 'COMMITTEE', languageisocode: 'FRE', isplaceholder: 'False', appno: '22025/24', kpdate: '2026-11-26T00:00:00' };
  const stubUrls = stub();
  hd._deps.fetch = async (url) => {
    stubUrls.push(url);
    const rows = decodeURIComponent(url).includes('itemid="001-253989"') ? [STUB] : [STUB, REAL];
    const body = JSON.stringify({ resultcount: rows.length, results: rows.map((c) => ({ columns: c })) });
    return { ok: true, status: 200, text: async () => body };
  };
  check('placeholder loses to the French text', (await hd.resolve('22025/24')).itemid, '001-253646');
  const viaStub = await hd.resolve('001-253989');
  check('placeholder itemid falls back, with a note', [viaStub.itemid, /empty placeholder/.test(viaStub.note)], ['001-253646', true]);
  hd._deps.fetch = async (url) => {
    const body = JSON.stringify({ resultcount: 1, results: [{ columns: STUB }] });
    return { ok: true, status: 200, text: async () => body };
  };
  check('only a placeholder: no_html, said plainly', [(await hd.load('001-253989')).error, /empty placeholder/.test((await hd.load('001-253989')).detail)], ['no_html', true]);

  console.log('load(), paragraph(), grep(), page()');
  const seen = stub();
  const info = await hd.load('X v. Y');
  check('load summary', [info.itemid, info.totalChars, info.numberedBlocks], ['001-4', MINI_TEXT.length, 3]);
  // Same link as pdf_url() in hudoc.py.
  check('PDF link for the user', info.pdf_url, 'https://hudoc.echr.coe.int/app/conversion/pdf/?library=ECHR&id=001-4&filename=001-4.pdf');
  check('HTML URL', seen.some((u) => u === '/app/conversion/docx/html/body?library=ECHR&id=001-4'), true);
  const p1 = await hd.paragraph('001-4', 1);
  check('paragraph 1 with its sub-paragraph, heading dropped',
    p1.text, '1. The applicant & his wife complained [fn *].\n\n(a) a sub-paragraph that belongs to paragraph 1 [fn 1]');
  check('restarted numbering is flagged', [p1.part, p1.also_in], ['judgment', ['operative part']]);
  const fx = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'opinions.json'), 'utf8'));
  for (const [block, want] of fx.headings) check('heading: ' + block, hd._internal.opinionHeading(block), want);
  hd.cache.items['001-op'] = { meta: {}, text: fx.text };
  check('parts', hd._internal.parts(fx.text.trimEnd().split('\n\n')).map((p) => p.part), fx.parts);
  for (const [n, which, part, want] of fx.cases) {
    const r = await hd.paragraph('001-op', n, 1, which);
    check(`${n} in ${which}`, [r.part === undefined ? null : r.part, r.text || r.error], [part, want]);
  }
  check('ambiguous_part gives the numbers', (await hd.paragraph('001-op', 1, 1, 'judge')).parts, fx.choices);
  check('no_such_part lists every part', (await hd.paragraph('001-op', 1, 1, 'delta')).parts.map((c) => c.in), [null, 'operative', '1', '2']);
  hd.cache.items['001-un'] = { meta: {}, text: fx.unnumbered };
  check('an unnumbered opinion is said to be so',
    [/no numbered paragraphs/.test((await hd.paragraph('001-un', 1, 1, '1')).note), (await hd.paragraph('001-op', 9, 1, '1')).note], [true, undefined]);
  hd.cache.items['001-late'] = { meta: {}, text: fx.late };
  check('a list in an unnumbered opinion is flagged',
    [/may be a list/.test((await hd.paragraph('001-late', 1, 1, '1')).note), /may be a list/.test((await hd.opinions('001-late')).opinions[0].note), (await hd.paragraph('001-op', 1, 1, '1')).note], [true, true, undefined]);
  const ops = (await hd.opinions('001-op')).opinions;
  check('opinions(): offsets and last paragraph', ops.map((o) => [o.last_paragraph, fx.text.slice(o.offset).startsWith(o.n === 1 ? 'CONCURRING' : '**• Joint')]), [[3, true], [2, true]]);
  check('grep: a hit in a dissent is not the judgment\'s',
    (await hd.grep('001-op', 'dissent.', 10)).hits.map((h) => [h.part, h.paragraph]), [[fx.parts[3], 1], ['footnotes', null]]);
  const p2 = (await hd.paragraph('001-4', 2)).text;
  check('paragraph 2 stops at FOR THESE REASONS',
    [p2.startsWith('2. The Court reiterates'), p2.endsWith('Person A'), p2.split('\n\n').length], [true, true, 9]);
  check('missing paragraph', (await hd.paragraph('001-4', 9)).error, 'not_found');
  const g = await hd.grep('001-4', 'margin of  appreciation', 10);
  check('grep: literal, whitespace-tolerant, with paragraph number', [g.total, g.hits[0].paragraph], [1, 2]);
  check('grep: regex metacharacters are literal', (await hd.grep('001-4', '(a)')).total, 1);
  check('grep: a typed hyphen finds a non-breaking one', (await hd.grep('001-4', '142-49')).total, 1);
  hd.cache.items['001-em'] = { meta: {}, text: 'The Court **finds**, *see* Klass*, cited above*, a violation.\n' };
  const ge = await hd.grep('001-em', 'see Klass, cited above', 5);
  check('grep: a phrase across emphasis markers', [ge.total, ge.hits[0].snippet.includes('*see* Klass')], [1, true]);
  check('grep: typed markers are ignored', (await hd.grep('001-em', '**finds**')).total, 1);
  check('not loaded', (await hd.page('001-999')).error, 'not_loaded');

  // A long text full of quotes and newlines: JSON escaping must not push a
  // page over the tool limit.
  hd.cache.items['001-big'] = { meta: {}, text: ('"quoted"\n\n'.repeat(12000)) };
  let off = 0; let pages = 0; let maxLen = 0;
  for (;;) {
    const pg = await hd.page('001-big', off);
    maxLen = Math.max(maxLen, JSON.stringify(pg).length);
    pages += 1;
    if (pg.next === null) break;
    off = pg.next;
  }
  check('every page fits PAGE_SIZE once serialised', maxLen <= hd.PAGE_SIZE, true);
  check('pages cover the whole text', off + (await hd.page('001-big', off)).text.length, 12000 * 10);

  // Same fixtures as test_opinions.py and test_references.py.
  console.log('Own numbering, and which judgment is meant');
  const nf = JSON.parse(fs.readFileSync(path.join(FIX, 'numbering.json'), 'utf8'));
  const looks = [];
  const ntext = hd._internal.htmlToText(nf.html, looks);
  const nbl = ntext.trimEnd().split('\n\n');
  const nps = hd._internal.parts(nbl);
  check('looks', looks, nf.looks);
  check('a table of contents is not an opinion', nps.map((p) => p.part), nf.parts);
  check('own numbers', nps.map((p) => [...hd._internal.numbering(nbl, p, looks).keys()]), nf.numbers);
  hd.cache.items['001-num'] = { meta: {}, text: ntext, looks };
  for (const [n, which, start] of nf.starts) check('starts: ' + start, ((await hd.paragraph('001-num', n, 1, which)).text || '').slice(0, start.length), start);
  for (const [n, quoted] of nf.absent) {
    const r = await hd.paragraph('001-num', n);
    check(n + " is not the Court's", [r.error, (r.not_the_paragraph || [null])[0]], ['not_found', quoted]);
  }
  for (const [term, n] of nf.grep) check('grep: ' + term, (await hd.grep('001-num', term)).hits.map((h) => h.paragraph), [n]);
  const cf = JSON.parse(fs.readFileSync(path.join(FIX, 'choose.json'), 'utf8'));
  for (const [ref, want] of cf.cases) {
    const r = hd._internal.choose(ref, cf.rows, [ref.split(' v. ')[0]], ['ENG', 'FRE']);
    check('choose: ' + ref, r.row ? r.row.itemid : (r.error === 'ambiguous' ? r.candidates.map((c) => c.itemid).sort() : 'none fits'), want);
  }

  console.log('Errors');
  stub({ htmlStatus: 403 });
  check('challenge on the HTML', (await hd.load('X v. Y')).error, 'challenge');
  stub({ htmlStatus: 204 });
  check('no HTML (PDF-only item)', (await hd.load('X v. Y')).error, 'no_html');
  stub({ queryStatus: 403, queryBody: '<title>Just a moment...</title>' });
  check('challenge on the query', (await hd.search('article:"8"')).error, 'challenge');
  hd._deps.location = () => ({ origin: 'https://www.example.org' });
  check('wrong origin', (await hd.ready()).error, 'wrong_origin');

  console.log('Paste guard');
  const src = fs.readFileSync(SRC, 'utf8');
  const ctx = { location: { origin: 'https://hudoc.echr.coe.int' } };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  const first = ctx.__hd;
  vm.runInContext(src, ctx);
  check('same version is a no-op', ctx.__hd === first, true);
  ctx.__hd = { VERSION: '0.0.0-old' };
  vm.runInContext(src, ctx);
  check('older version is replaced', ctx.__hd.VERSION, first.VERSION);

  if (failures) { console.log(`\n${failures} failure(s)`); process.exit(1); }
  console.log('\nall passed');
})();
