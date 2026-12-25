#!/usr/bin/env node
// Tests for scripts/browser/lovdata_pro.js (the in-page helper). No network
// and no npm dependencies: the helper runs in a vm context with a stub
// window/location/document, and documents are put straight into its cache,
// so load() (cached), toc(), page() and grep() run without a DOM. section()
// needs a real DOM Range and is only exercised in the browser.
//
// Checks that every reply stays under PAGE_SIZE once JSON-encoded, that the
// paging continues where the last reply stopped, and that search() reads
// only results rendered by its own query.
//
// Run with `node tests/lovdata-pro/test_browser.js`.

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const SRC = fs.readFileSync(path.join(__dirname, '..', '..', 'plugins', 'lovdata-pro', 'skills', 'lovdata-pro', 'scripts', 'browser', 'lovdata_pro.js'), 'utf8');

let failures = 0;
function check(name, got, want) {
  const g = JSON.stringify(got); const w = JSON.stringify(want);
  if (g === w) console.log('  ok   ' + name);
  else { console.log(`  FAIL ${name}: got ${g.slice(0, 200)}, want ${w.slice(0, 200)}`); failures += 1; }
}

// --- a fake Pro tab ---------------------------------------------------------

function anchor(href, title) {
  return { dataset: {}, textContent: title, getAttribute: (k) => (k === 'href' ? href : null) };
}

function makeTab() {
  const tab = { anchors: [], onEnter: null };
  const location = { hash: '#myPage' };
  const input = {
    value: '',
    focus() {},
    dispatchEvent(ev) { if (ev.type === 'keyup' && tab.onEnter) tab.onEnter(this.value); },
  };
  const document = {
    title: 'Min side - Lovdata Pro',
    querySelector: (sel) => (sel === '#quickSearchField-input' ? input : null),
    querySelectorAll: () => tab.anchors.slice(),
  };
  class Event { constructor(type) { this.type = type; } }
  class KeyboardEvent extends Event {}
  const HTMLInputElement = { prototype: {} };
  const ctx = { window: {}, location, document, Event, KeyboardEvent, HTMLInputElement, setTimeout, console };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(SRC, ctx);
  return { lp: ctx.__lp, tab, location, input };
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const { lp, tab, location } = makeTab();
  const LIMIT = lp.PAGE_SIZE;

  // Text that is expensive to JSON-encode: many newlines and quotes.
  const line = 'Avsnitt «x» med "sitat" og \\ skråstrek\n';
  const big = line.repeat(4000);
  const toc = Array.from({ length: 708 }, (_, i) => ({
    i, id: `kapittel-${i}`, level: 2 + (i % 3), title: `${i}.${i % 7} Forholdet til folkeretten og urfolks rettigheter`, chars: 1000,
  }));
  lp.cache['NOU/forarbeid/nou-2022-8'] = { title: 'NOU 2022: 8', metadata: { Dato: '2022-06-01' }, toc, fullText: big };

  console.log('load() / toc()');
  const d = await lp.load('NOU/forarbeid/nou-2022-8');
  check('load reply under PAGE_SIZE', JSON.stringify(d).length <= LIMIT, true);
  check('load gives the upper headings only', [d.tocTotal, d.tocLevel, d.tocNext, d.toc.length < 708, d.toc.every(t => t.level <= d.tocLevel), /toc\(path\)/.test(d.tocHint)],
    [708, 2, undefined, true, true, true]);
  const I = lp._internal;
  const lv = (levels) => levels.map((level, i) => ({ i, level, title: 'x' }));
  check('upper levels that fit', [I.topLevels(lv([2, 3, 2, 4]), 90, 90).level, I.topLevels(lv([2, 2, 2]), 10, 10), I.topLevels(lv([2, 3, 2]), 10, 900).level, I.topLevels([], 10, 10).items], [2, null, 2, []]);
  lp.cache['NOU/forarbeid/sider'] = { title: 'x', metadata: {}, fullText: 'Side 9\nTekst\nSide 10\n## 3 Bakgrunn\nTekst\n## 4 Rett\nSide 11\nTekst\n### 4.1 bakgrunn',
    toc: [{ i: 0, level: 2, title: '3 Bakgrunn' }, { i: 1, level: 2, title: '4 Rett' }, { i: 2, level: 3, title: '4.1 bakgrunn' }] };
  const w = await lp.toc('NOU/forarbeid/sider', 0, 'BAKGRUNN');
  check('toc with words gives the printed page', [w.matches, w.total, w.toc.map(t => [t.i, t.startsOnPage])], [2, 3, [[0, 10], [2, 11]]]);
  check('pages of all headings', I.headingPages(lp.cache['NOU/forarbeid/sider']), [10, 11, 11]);
  check('no page numbers in the text', (await lp.toc('NOU/forarbeid/nou-2022-8', 0, '700.')).toc.map(t => 'startsOnPage' in t), [false]);
  const all = [];
  for (let next = 0; next !== null;) {
    const t = await lp.toc('NOU/forarbeid/nou-2022-8', next);
    check(`toc(${next}) under PAGE_SIZE`, JSON.stringify(t).length <= LIMIT, true);
    all.push(...t.toc);
    next = t.next;
  }
  check('toc pages rebuild the whole toc', JSON.stringify(all) === JSON.stringify(toc), true);

  console.log('page()');
  let text = '';
  let pages = 0;
  for (let offset = 0; offset !== null; pages++) {
    const p = await lp.page('NOU/forarbeid/nou-2022-8', offset);
    if (JSON.stringify(p).length > LIMIT) check(`page(${offset}) under PAGE_SIZE`, JSON.stringify(p).length, `<= ${LIMIT}`);
    text += p.text;
    offset = p.next;
  }
  check('every page under PAGE_SIZE', failures, 0);
  check('pages rebuild the whole text', text === big, true);
  check('a raw PAGE_SIZE slice of this text would be over the limit', JSON.stringify(big.slice(0, LIMIT)).length > LIMIT, true);
  check('so page() returns shorter slices', pages > big.length / LIMIT, true);

  console.log('grep()');
  const g = await lp.grep('NOU/forarbeid/nou-2022-8', 'sitat', 600, 1000);
  check('grep reply under PAGE_SIZE', JSON.stringify(g).length <= LIMIT, true);
  check('grep counts every match', g.matches, 4000);
  check('grep flags truncation', [g.truncated, g.hits.length < 1000], [true, true]);
  check('hit offset points at the match', big.substr(g.hits[3].offset, 5), 'sitat');
  const g2 = await lp.grep('NOU/forarbeid/nou-2022-8', 'sitat', 20, 5);
  check('small grep is not truncated', [g2.matches, g2.hits.length, g2.truncated], [4000, 5, undefined]);
  lp.cache['HR/avgjorelse/hr-2016-2554-p'] = { title: 'Holship', metadata: {}, toc: [],
    fullText: 'Jeg viser til *Holship*-dommen og **særlig** til *Rt. 2015 s. 93* avsnitt 40.' };
  const ge = await lp.grep('HR/avgjorelse/hr-2016-2554-p', 'Holship-dommen og særlig', 10);
  check('grep: a phrase across emphasis markers', ge.matches, 1);
  check('grep: typed markers are ignored', (await lp.grep('HR/avgjorelse/hr-2016-2554-p', '*Rt. 2015 s. 93*')).matches, 1);

  // A page marker is its own line, also inside a paragraph (comparison test
  // C3/C4/C6, 2026-12-01): a quotation typed without it still matches, and
  // a regex with ^…$ sees every line.
  const NL = String.fromCharCode(10);
  lp.cache['NOU/forarbeid/nou-2023-1'] = { title: 'NOU 2023: 1', metadata: {}, toc: [],
    fullText: ['Side 152', 'Utvalget mener at spenningene', 'Side 153', 'bør løses lokalt.', 'Side 154', 'Neste side.'].join(NL) };
  const pq = await lp.checkQuotes('NOU/forarbeid/nou-2023-1', ['Utvalget mener at spenningene bør løses lokalt.', 'spenningene Side 153 bør']);
  check('checkQuotes: a quotation across a page break, without the marker', pq.quotes[0].matches, 1);
  check('checkQuotes: with the marker typed, still found', pq.quotes[1].matches, 1);
  // Receipts: the same cases as in tests/kildesjekk/test_quote_check.py.
  const rc = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'kildesjekk', 'receipts.json'), 'utf8'));
  lp.cache[rc.path] = { title: 'Oppdiktet dom', metadata: {}, toc: [], fullText: rc.document };
  const rq = await lp.checkQuotes(rc.path, rc.quotes.map((x) => x.quote));
  check('checkQuotes: receipts as kildesjekk reads them', rq.quotes.map((x) => x.receipt || null), rc.quotes.map((x) => x.receipt));
  check('checkQuotes: no receipt says why', rq.quotes.every((x) => !!x.receipt !== !!x.noReceipt), true);
  check('checkQuotes: a quotation with its marks and an ellipsis is found', [rq.quotes[4].matches, rq.quotes[1].matches], [1, 0]);
  check('checkQuotes: a final full stop that the source lacks is told', [rq.quotes[7].matches, rq.quotes[7].finalPunctuation], [0, 'not in the source']);
  check('grep: a literal phrase across a page break', (await lp.grep('NOU/forarbeid/nou-2023-1', 'spenningene bør løses')).matches, 1);
  const pm = await lp.grep('NOU/forarbeid/nou-2023-1', '^Side \\d+$', 0, 10, true);
  check('grep regex: ^…$ match at every line (m flag)', pm.matches, 3);

  console.log('search()');
  // Old results on screen; the new query changes the hash at once but
  // renders its list 600 ms later. search() must not return the old list.
  tab.anchors = [anchor('#document/OLD/avgjorelse/old-1?rowNumber=1', 'Gammelt treff')];
  location.hash = '#result&id=1&q=gammel*';
  tab.onEnter = (q) => {
    location.hash = `#result&id=2&q=${encodeURIComponent(q.toLowerCase())}*`;
    setTimeout(() => { tab.anchors = [anchor('#document/HRSIV/avgjorelse/rt-2000-1811-x?rowNumber=1', 'Rt. 2000 s. 1811')]; }, 600);
  };
  let s = await lp.search('Rt-2000-1811', 10, { timeoutMs: 3000 });
  check('search waits for the new list', s.results && s.results.map((r) => r.path), ['HRSIV/avgjorelse/rt-2000-1811-x']);

  // Same query again, re-rendered with the same hrefs and hash: new nodes count.
  tab.onEnter = () => { setTimeout(() => { tab.anchors = [anchor('#document/HRSIV/avgjorelse/rt-2000-1811-x?rowNumber=1', 'Rt. 2000 s. 1811')]; }, 300); };
  s = await lp.search('Rt-2000-1811', 10, { timeoutMs: 3000 });
  check('repeated query with re-render', [s.error, s.results && s.results.length, s.reused], [undefined, 1, undefined]);

  // Same query again and the SPA does nothing: the results on screen are
  // this query's, so they are returned with reused:true.
  tab.onEnter = () => {};
  s = await lp.search('Rt-2000-1811', 10, { timeoutMs: 1000 });
  check('repeated query without re-render', [s.error, s.results && s.results.length, s.reused], [undefined, 1, true]);

  // A different query that never renders: timeout, not the stale list.
  s = await lp.search('HR-2016-2554-P', 10, { timeoutMs: 1000 });
  check('different query without results times out', s.error, 'search_timeout');

  // A query whose result page comes up empty: the hash moves to this
  // query's results but no document links appear — no hits, not a timeout.
  tab.onEnter = (q) => { setTimeout(() => { tab.anchors = []; location.hash = `#result&id=3&q=${encodeURIComponent(q.toLowerCase())}*`; }, 200); };
  s = await lp.search('Ingen treff her', 10, { timeoutMs: 1000 });
  check('empty result page is noHits', [s.error, s.noHits, s.results && s.results.length], [undefined, true, 0]);

  // Exactly one hit: Klassisk opens the document instead of a result list.
  tab.onEnter = () => { setTimeout(() => { location.hash = '#document/LGSIV/avgjorelse/lg-2008-135938?searchResultContext=1&totalHits=1'; }, 200); };
  s = await lp.search('LG-2008-135938', 10, { timeoutMs: 1000 });
  check('single hit opens the document: returned as the one result', [s.error, s.singleHit, s.results && s.results.map((r) => r.path)],
    [undefined, true, ['LGSIV/avgjorelse/lg-2008-135938']]);

  // A tab on a site that is neither Lovdata Pro gets wrong_site from every
  // entry point that would fetch or search, not a bare CORS error. (The
  // new Lovdata Pro has its own backend: tests/lovdata-pro/pro2.js.)
  location.hostname = 'example.org';
  const wl = await lp.isLoggedIn();
  check('wrong_site from isLoggedIn', [wl.loggedIn, wl.error, wl.host], [false, 'wrong_site', 'example.org']);
  check('wrong_site from load', (await lp.load(['HRSIV/avgjorelse/hr-2016-2554-p'])).error, 'wrong_site');
  check('wrong_site from search', (await lp.search('HR-2016-2554-P', 10, { timeoutMs: 500 })).error, 'wrong_site');
  check('wrong_site names both sites', [/forceFullVersion=true/.test(wl.detail), /pro2\.lovdata\.no/.test(wl.detail)], [true, true]);
  location.hostname = 'lovdata.no';
  check('lovdata.no is fine', (await lp.isLoggedIn()).loggedIn, true);

  console.log(failures ? `${failures} failure(s)` : 'all ok');
  process.exit(failures ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(1); });
