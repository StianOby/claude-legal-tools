#!/usr/bin/env node
// Tests for scripts/browser/norges_traktater.js (the in-page helper). No
// network and no npm dependencies: fetch and location are stubbed with the
// saved lovdata.no pages in fixtures/ (routing in fixtures/routes.json).
//
// Cases: fixtures/cases.json, expected results in fixtures/expected.json
// (first produced by the Python script the helper was ported from, which was
// dropped in 1.3.0). After a deliberate change to the helper's output,
// regenerate with --write and review the diff.
//
// Run with `node tests/norges-traktater/test_browser.js [--write]`.

const fs = require('fs');
const path = require('path');

const nt = require(path.join(__dirname, '..', '..', 'plugins', 'norges-traktater', 'skills', 'norges-traktater', 'scripts', 'browser', 'norges_traktater.js'));
const FIX = path.join(__dirname, 'fixtures');
const ROUTES = JSON.parse(fs.readFileSync(path.join(FIX, 'routes.json'), 'utf8'));
const CASES = JSON.parse(fs.readFileSync(path.join(FIX, 'cases.json'), 'utf8'));
const WRITE = process.argv.includes('--write');
const EXPECTED = WRITE ? [] : JSON.parse(fs.readFileSync(path.join(FIX, 'expected.json'), 'utf8'));

let failures = 0;
function check(name, got, want) {
  const g = JSON.stringify(got); const w = JSON.stringify(want);
  if (g === w) console.log('  ok   ' + name);
  else {
    console.log(`  FAIL ${name}`);
    if (g.length + w.length < 600) console.log(`       got  ${g}\n       want ${w}`);
    else {
      let i = 0; while (i < g.length && g[i] === w[i]) i++;
      console.log(`       first difference at char ${i}:\n       got  ...${g.slice(Math.max(0, i - 60), i + 100)}\n       want ...${w.slice(Math.max(0, i - 60), i + 100)}`);
    }
    failures += 1;
  }
}

const read = (name) => {
  const p = path.join(FIX, name);
  return fs.existsSync(p) ? fs.readFileSync(p, 'utf8') : null;
};

// Canonical request: path plus sorted query parameters.
function canon(url) {
  const u = new URL(url, 'https://lovdata.no');
  const q = [...u.searchParams.entries()].sort((a, b) => (a[0] + '=' + a[1]).localeCompare(b[0] + '=' + b[1]));
  return u.pathname + (q.length ? '?' + new URLSearchParams(q).toString() : '');
}

// Sort the canonical strings by code point.
const sortedUnique = (xs) => [...new Set(xs)].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));

let requests = [];
let status = {};
function route(url) {
  const u = new URL(url, 'https://lovdata.no');
  if (u.pathname === '/register/traktater') {
    if (![...u.searchParams.keys()].length) return read('register.html');
    if (u.searchParams.get('search') === 'menneskerett') {
      return read(`search_menneskerett_${u.searchParams.get('offset') || '0'}.html`);
    }
    return read('search_wien_0.html');
  }
  const tid = u.pathname.split('/').pop();
  return read(`doc_${ROUTES.aliases[tid] || tid}.html`);
}
nt._deps.location = () => ({ origin: 'https://lovdata.no' });
nt._deps.fetch = async (url) => {
  requests.push(canon(url));
  if (status.all) return { ok: false, status: status.all, text: async () => '' };
  const body = route(url);
  if (body === null) return { ok: false, status: 404, text: async () => '' };
  return { ok: true, status: 200, text: async () => body };
};

// Collect a chunked text/article result into one whole result, checking
// the size limit on every chunk.
async function collect(fn) {
  let res = await fn(0);
  if (res.error && !res.available_articles) return res;
  if (!('next' in res)) return res; // available:false etc. carry no chunk keys
  let body = res.body; let chunks = 1;
  while (true) {
    if (JSON.stringify(res).length > nt.PAGE_SIZE) throw new Error('chunk over PAGE_SIZE');
    if (res.next === null) break;
    res = await fn(res.next);
    body += res.body; chunks += 1;
  }
  const { total, offset, next, ...rest } = res;
  return { ...rest, body, _chunks: chunks, _total: total };
}

async function runCase(c) {
  const a = c.args;
  nt.cache.clear();
  requests = [];
  let got;
  if (c.op === 'search') {
    got = await nt.search(a.query || '', { year: a.year, country: a.country, context: a.context, max: a.max, full: a.full });
  } else if (c.op === 'meta') {
    got = await nt.meta(a.id);
  } else if (c.op === 'meta_batch') {
    got = await nt.meta(a.ids);
  } else if (c.op === 'text') {
    got = await collect((offset) => nt.text(a.id, { offset, length: 20000 }));
  } else if (c.op === 'article') {
    got = await collect((offset) => nt.article(a.id, a.article, { offset, length: 20000 }));
  } else if (c.op === 'countries') {
    got = await nt.countries(a.query);
  } else if (c.op === 'status') {
    const s = await nt.status();
    got = { reachable: s.reachable, total: s.total, years: s.years, countries: s.countries };
  }
  // Errors are recorded as {__error: detail}.
  if (got && got.error && got.detail !== undefined && !got.available_articles && !Array.isArray(got)) {
    got = { __error: got.detail };
  }
  return got;
}

(async () => {
  console.log('Cases (fixtures/cases.json against fixtures/expected.json)');
  const written = [];
  for (let i = 0; i < CASES.length; i++) {
    const c = CASES[i];
    const got = await runCase(c);
    // Chunk bookkeeping is checked separately below.
    if (got && typeof got === 'object') { delete got._chunks; delete got._total; }
    const cleaned = JSON.parse(JSON.stringify(got));
    if (cleaned && cleaned.full_title_failures !== undefined) delete cleaned.full_title_failures;
    if (WRITE) { written.push({ name: c.name, result: cleaned, requests: sortedUnique(requests) }); continue; }
    const want = EXPECTED[i];
    if (!want || c.name !== want.name) { console.log('  FAIL cases.json and expected.json differ: run with --write'); failures++; break; }
    check(c.name, cleaned, want.result);
    check('  requests: ' + c.name, sortedUnique(requests), want.requests);
  }
  if (WRITE) {
    fs.writeFileSync(path.join(FIX, 'expected.json'), JSON.stringify(written, null, 1) + String.fromCharCode(10));
    console.log(`  wrote ${written.length} cases to fixtures/expected.json`);
  }

  console.log('Chunking');
  nt.cache.clear();
  const big = await collect((offset) => nt.text('1992-05-02-1', { offset }));
  check('EEA text needs several chunks (default size)', big._chunks > 1, true);
  const first = await nt.text('1992-05-02-1');
  check('first chunk reports total and next', [first.total > first.body.length, first.next === first.body.length, first.offset], [true, true, 0]);
  check('every default-size chunk fits', JSON.stringify(first).length <= nt.PAGE_SIZE, true);
  const tail = await nt.text('1992-05-02-1', { offset: first.total - 10, length: 5000 });
  check('last chunk ends with next:null', [tail.body.length, tail.next], [10, null]);
  const short = await nt.text('1948-12-09-1');
  check('short text is one chunk', short.next, null);

  console.log('Amended treaties, article bounds, dotted numbers');
  const c46 = await nt.article('1951-07-28-1', '46');
  check('last article stops before the annex', [/VEDLEGG/.test(c46.body), /Underskrifter/.test(c46.body)], [false, true]);
  check('next chapter heading left out', /Del IX/.test((await nt.article('1992-05-02-1', '117')).body), false);
  check('Endret/tillegg gives a warning', [!!c46.amended, !!c46.warning, !!(await nt.text('1992-05-02-1')).warning], [true, true, true]);
  check('no warning without the field', 'warning' in (await nt.article('1948-12-09-1', 'II')), false);
  const para = await nt.article('1951-07-28-1', '1.1');
  check('"1.1" falls back to article 1 with a note', [/^Artikkel 1\b/.test(para.body), /nr\. 1/.test(para.note)], [true, true]);
  const artDiv = (key, head, t) => `<a name="ARTIKKEL_${key}"></a><div data-id="ARTIKKEL_${key}" class="paragraf"><h3 class="x"><span><span>${head}</span></span></h3><p>${t} som er lang nok til å telle som tekst.</p></div>`;
  const realFetch = nt._deps.fetch;
  nt._deps.fetch = async () => ({ ok: true, status: 200, text: async () => '<div id="documentBody"><div>'
    + artDiv('1', 'Artikkel 1.', 'Hoveddel') + artDiv('1_1', 'Artikkel 1.', 'Protokoll') + artDiv('2_1', 'Artikkel 2.1 Virkeområde', 'Kapittel') + '</div><ul class="pager"></ul>' });
  nt.cache.clear();
  check('"2.1" as the article is numbered', /^Artikkel 2\.1/.test((await nt.article('2099-01-01-1', '2.1')).body), true);
  check('"1.1" is not a second article 1', /Hoveddel/.test((await nt.article('2099-01-01-1', '1.1')).body), true);
  check('"1_1" still is', /Protokoll/.test((await nt.article('2099-01-01-1', '1_1')).body), true);
  nt._deps.fetch = realFetch;
  nt.cache.clear();

  console.log('Audit of 25 December 2026');
  const forms = await nt.meta(['1948-12-09-1', '1950-11-4 nr 1', '04-11-1950 nr 1', '28.07.1951 nr. 1', 'tull']);
  check('ID forms, and an error row for the unreadable', forms.map((r) => [r.id, !!r.error]),
    [['1948-12-09-1', false], ['1950-11-04-1', false], ['1951-07-28-1', false], ['tull', true]]);
  const page2 = await nt.search('menneskerett', { offset: 20, max: 10 });
  check('offset', [page2.results.length, page2.offset, 'next' in page2, requests.some((r) => /offset=20/.test(r))], [6, 20, false, true]);
  const five = await nt.search('menneskerett', { offset: 5, max: 3 });
  const eight = await nt.search('menneskerett', { max: 8 });
  check('offset inside a page', [five.results, five.next], [eight.results.slice(5), 8]);
  check('unknown context', (await nt.search('Wien', { context: 'fulltekst' })).error, 'invalid');
  for (const pin of ['31(1)', '31 bokstav a']) {
    const r = await nt.article('1951-07-28-1', pin);
    check(`pinpoint ${pin}`, [/^Artikkel 31/.test(r.body), !!r.note], [true, true]);
  }
  const page = (rows) => async () => ({ ok: true, status: 200, text: async () => `<table class="meta">${rows.map(([a, b]) => `<tr><th>${a}</th><td>${b}</td></tr>`).join('')}</table>` });
  nt._deps.fetch = page([['Avtalens ikrafttredelsesdato', '01-04-2005'], ['Undertegningsdato Norge', '15-01-2003'], ['Ikrafttredelsesdato Norge', '']]);
  nt.cache.clear();
  check('not ratified is said', (await nt.meta('2000-11-04-1')).notes.map((n) => n.slice(0, 24)),
    ['Uten verdi i registeret:', 'Registeret har ingen nor', '«Avtalens ikrafttredelse']);
  nt._deps.fetch = page([['Ikrafttredelsesdato Norge', '23-10-2003'], ['Dato for dep av rat.dok el.likn', '23-09-2003'],
    ['Parter', 'Part: Island<br>Ratifisert/tiltrådt/godkjent etc.:<br>Ikrafttredelsesdato:<br>Part: Norge<br>Ratifisert/tiltrådt/godkjent etc.:<br>Ikrafttredelsesdato:<br>Merknad:']]);
  nt.cache.clear();
  check('blank dates in the list of parties', (await nt.meta('2000-05-25-2')).notes,
    ['Partslisten mangler datoer for Norge som registerets egne felter har. Bruk feltene: Dato for dep av rat.dok el.likn: 23-09-2003; Ikrafttredelsesdato Norge: 23-10-2003.']);
  nt._deps.fetch = async () => ({ ok: true, status: 200, text: async () => '<p>0 treff</p><select name="country"></select>' });
  nt.cache.clear();
  check('no hits gives a hint', /stamme/.test((await nt.search('menneskerettigheter')).hint), true);
  nt._deps.fetch = realFetch;
  nt.cache.clear();
  const all51 = await nt.text('1951-07-28-1');
  check('images are said to be missing', all51.images, 8);
  nt.cache.clear();
  nt._deps.fetch = async () => ({ ok: true, status: 200, text: async () => '<h1>Vedlikehold</h1>' });
  check('another page is an error', [(await nt.text('1948-12-09-1')).error, (await nt.meta('1948-12-09-1')).error, (await nt.search('Wien')).error, nt.cache.size],
    ['unexpected_page', 'unexpected_page', 'unexpected_page', 0]);
  nt._deps.fetch = realFetch;

  console.log('Errors are returned, not thrown');
  status = { all: 405 };
  nt.cache.clear();
  check('405 -> http_405 on search', (await nt.search('Wien')).error, 'http_405');
  check('405 -> http_405 on text', (await nt.text('1948-12-09-1')).error, 'http_405');
  check('405 -> http_405 on status', (await nt.status()).error, 'http_405');
  status = {};
  nt._deps.location = () => ({ origin: 'https://example.org' });
  check('wrong tab origin', (await nt.status()).error, 'wrong_origin');
  nt._deps.location = () => ({ origin: 'https://lovdata.no' });
  check('bad id', (await nt.text('foo')).error, 'invalid');
  check('empty batch', (await nt.meta([' ', '# nothing'])).error, 'invalid');

  console.log('Result-size guard');
  nt.cache.clear();
  const many = await nt.meta(Array.from({ length: 4 }, () => '1992-05-02-1').concat(['1951-07-28-1']));
  check('a small batch is returned whole', Array.isArray(many), true);
  const ids = ['1992-05-02-1', '1951-07-28-1', '1948-12-09-1', '1950-11-04-1'];
  const total = JSON.stringify(await Promise.all(ids.map((i) => nt.meta(i)))).length;
  console.log(`       (four metas together: ${total} chars)`);

  console.log('Idempotent guard');
  check('VERSION set', typeof nt.VERSION, 'string');
  const before = nt;
  global.window = { __nt: before };
  delete require.cache[require.resolve(path.join(__dirname, '..', '..', 'plugins', 'norges-traktater', 'skills', 'norges-traktater', 'scripts', 'browser', 'norges_traktater.js'))];
  const again = require(path.join(__dirname, '..', '..', 'plugins', 'norges-traktater', 'skills', 'norges-traktater', 'scripts', 'browser', 'norges_traktater.js'));
  check('same version already on window is left alone', global.window.__nt === before, true);
  void again;

  console.log(failures ? `${failures} failure(s)` : 'all ok');
  process.exit(failures ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
