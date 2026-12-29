#!/usr/bin/env node
// Tests for scripts/browser/triblex.js, the helper that runs in a Triblex tab.
// No network, no npm packages: fetch, the clock and the location are stubbed.
// The fixtures are cuts of pages saved on 2026-12-29.
// Run with `node tests/iat/test_browser.js`.

const assert = require('assert');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const tx = require(path.join(__dirname, '..', '..', 'plugins', 'iat', 'skills', 'iat', 'scripts', 'browser', 'triblex.js'));
const read = (f) => fs.readFileSync(path.join(__dirname, 'fixtures', f), 'utf8');
const { toParam, toLabel, ownParam, parseList, parseDetail } = tx._internal;

let clock = 0; let slept = []; let asked = []; let answer = () => '';
tx._deps.location = () => ({ origin: 'https://wwwex.ilo.org' });
tx._deps.now = () => clock;
tx._deps.sleep = async (ms) => { slept.push(ms); clock += ms; };
tx._deps.digest = async (b) => crypto.createHash('sha256').update(b).digest();
tx._deps.fetch = async (url) => {
  asked.push(url);
  const a = answer(url);
  if (typeof a === 'object' && !Buffer.isBuffer(a)) return { headers: { get: () => a.mitigated || null }, status: a.status, text: async () => a.text || '' };
  const b = Buffer.from(a);
  return { status: 200, headers: { get: () => null }, text: async () => b.toString('utf8'), arrayBuffer: async () => new Uint8Array(b).buffer };
};
const pages = (map) => { answer = (url) => { const k = Object.keys(map).find((x) => url.includes(x)); return k ? map[k] : ''; }; asked = []; slept = []; };
// The open search form, its keywords filled in by the page's own script; and the form as fetch() gets it, without them.
const FORM = read('triblex-form.html');
const BARE = FORM.replace(/(name="p_keyword_id">\s*<option value="">[^\n]*\n)[\s\S]*?(<\/select>)/, '$1<script language="JavaScript">\nKeywordListWriter();\n</script>$2');
const open = (html) => { tx._state.form = null; tx._deps.menu = (name) => { const m = new RegExp('name="' + name + '"[\\s\\S]*?</select>').exec(html || ''); return m ? [...m[0].matchAll(/value="([^"]*)">([^<]*)/g)].map((x) => ({ id: x[1], name: x[2] })) : []; }; };
 const SEARCH = read('triblex-search.html'); const KEYWORD = read('triblex-keyword.html'); const DETAIL = read('triblex-detail.html');

const tests = {
  'numbers, also the League of Nations tribunal\'s'() {
    assert.deepStrictEqual(['4000', 'ILOAT Judgment No. 4000', 11, 'LON.37', 'LON.30', 'LON 3', 'LON.10'].map(toParam), ['4000', '4000', '11', '.37', '.3', '.03', '.1']);
    assert.deepStrictEqual(['4000', '.37', '.3', '.03', '.1'].map(toLabel), ['4000', 'LON.37', 'LON.30', 'LON.03', 'LON.10']);
    assert.deepStrictEqual(['Judgment No. 4000', 'Judgment No. .3', 'Judgment .37', 'LON.30', 'LON.03', 'Judgment'].map(ownParam), ['4000', '.3', '.37', '.3', '.03', '']);
    for (const bad of ['LON.38', '', 'x', '.3']) assert.throws(() => toParam(bad), undefined, bad);
  },
  'a list of hits'() {
    const p = parseList(SEARCH, 1);
    assert.deepStrictEqual([p.total, p.searchedFor, p.hits.length], [1076, 'Words: "abuse of authority"', 2]);
    const h = p.hits[0];
    assert.deepStrictEqual([h.number, h.session, h.org, h.languages], ['5217', '142nd Session, 2026', 'International Organization for Migration', ['EN', 'FR']]);
    assert.ok(h.summary.startsWith('The complainant challenges the decision to abolish his post'));
    assert.deepStrictEqual([h.snippets, h.moreSnippets], [['... constituted an {{abuse of authority}}, he argued ...'], 1]);
    assert.deepStrictEqual(parseList(read('triblex-none.html'), 1), { total: 0, searchedFor: 'Words: "zebra waiver"', hits: [] });
    assert.strictEqual(parseList('<html><h1>Error</h1></html>', 1), null);
  },
  'a list of hits: the League of Nations tribunal, and hits under a keyword'() {
    const as = (n) => parseList(SEARCH.replace('Judgment 5217<', n + '<'), 1).hits[0].number;
    assert.deepStrictEqual(['Judgment .3', 'Judgment .03', 'Judgment .37', 'Judgment 11'].map(as), ['LON.30', 'LON.03', 'LON.37', '11']);
    const p = parseList(KEYWORD, 1);
    assert.deepStrictEqual([p.total, p.searchedFor], [177, 'Keywords: Abuse of power']);
    assert.deepStrictEqual(p.hits.map((x) => [x.number, x.session, x.org, x.extracts.map((e) => e.of)]), [
      ['5156', '141st Session, 2026', 'World Health Organization', ['Consideration 18']],
      ['5119', '141st Session, 2026', 'International Telecommunication Union', ['Judgment keywords']]]);
    const e = p.hits[0].extracts[0];
    assert.ok(e.text.startsWith(String.fromCharCode(0x201c) + '[T]he Tribunal reiterates its firm case law') && e.text.endsWith('consideration 10).' + String.fromCharCode(0x201d)));
    assert.ok(e.cites.startsWith('ILOAT Judgment(s): 2163, 2264'));
    assert.deepStrictEqual(Object.keys(p.hits[1].extracts[0]), ['of']);
  },
  async 'a search by keyword: long extracts are cut, and it is said'() {
    open(FORM); pages({ showList: KEYWORD });
    let r = await tx.search('', { keyword: 'abuse of power' });
    assert.deepStrictEqual([r.total, r.hits.length, r.extractsCut, /as a whole/.test(r.noText)], [177, 2, undefined, true]);
    pages({ showList: KEYWORD.replace('[T]he Tribunal', 'word '.repeat(10000)) });
    r = await tx.search('', { keyword: 'abuse of power' });
    assert.ok(r.hits[0].extracts[0].text.endsWith(' [...]') && /detail/.test(r.extractsCut));
  },
  'an entry'() {
    const d = parseDetail(DETAIL);
    assert.deepStrictEqual(d.data, { Organization: 'World Intellectual Property Organization (WIPO)', Date: '26.06.2018', Original: 'English', Judges: 'Barbagallo, Hansen, Rawlins' });
    assert.deepStrictEqual([d.decision, d.keywords, d.languages], ['The complaint is dismissed.', 'post classification; complaint dismissed', ['EN', 'FR']]);
    assert.deepStrictEqual(d.extracts.map((x) => x.of), ['Consideration 2', 'Consideration 6', 'Considerations 7-9']);
    assert.strictEqual(d.extracts[1].cites, 'ILOAT Judgment(s): 3912');
    assert.strictEqual(d.extracts[2].text, 'First paragraph, *ratione materiae*.\nSecond paragraph.');
    assert.strictEqual(parseDetail('<h1>Down for maintenance</h1>'), null);
  },
  async 'search: the address, and the pause'() {
    pages({ showList: SEARCH });
    clock = 1000; tx._state.last = 0;
    const r = await tx.search('"abuse of authority"', { year: 2018, page: 2 });
    assert.strictEqual(asked[0], 'https://wwwex.ilo.org/dyn/triblex/triblexmain.showList?p_lang=en&p_and_or=AND&p_advanced=Y&p_word=%22abuse%20of%20authority%22&p_judgment_year=2018&p_page=2');
    assert.deepStrictEqual([slept, r.total, r.shown, r.more], [[9000], 1076, '21-22', '1054 more: {page: 3}']);
    assert.strictEqual(r.note, undefined);
  },
  async 'search: never another search\'s answer, nor an unknown page'() {
    pages({ showList: SEARCH });
    assert.strictEqual((await tx.search('comity')).error, 'unexpected');
    pages({ showList: '<html>Sorry</html>' });
    assert.strictEqual((await tx.search('comity')).error, 'unexpected');
    assert.strictEqual((await tx.search('comity', { until: 2018 })).error, 'bad_option');
    assert.strictEqual((await tx.search('')).error, 'bad_option');
  },
  async 'names of organisations and keywords'() {
    open(FORM);
    pages({ showList: SEARCH });
    let r = await tx.search('"abuse of authority"', { org: 'epo', keyword: 'abolition of post' });
    assert.ok(asked[0].includes('p_org_id=22&p_keyword_id=379'), asked[0]);
    assert.deepStrictEqual(r.filters, ['EPO - European Patent Organisation (1,190)', 'Abolition of post (341 extracts)']);
    r = await tx.search('x', { org: 'ICGEB' });
    assert.deepStrictEqual([r.error, r.choices.map((c) => c.id), /once for each/.test(r.detail)], ['several', ['6', '78'], true]);
    r = await tx.search('"abuse of authority"', { org: 78 });
    assert.ok(asked[asked.length - 1].includes('p_org_id=78'));
    assert.strictEqual((await tx.search('x', { org: 'NATO' })).error, 'unknown_org');
    assert.deepStrictEqual((await tx.lists('keyword', 'abuse')).entries.map((e) => e.id), ['927', '922']);
    assert.strictEqual(asked.filter((u) => u.includes('advancedSearch')).length, 0);
  },
  async 'on another page than the form: organisations yes, keywords only from the form'() {
    assert.ok(!BARE.includes('Abuse of power') && BARE.includes('EPO'));
    open('');
    pages({ advancedSearch: BARE, showList: SEARCH });
    assert.strictEqual((await tx.lists('org', 'epo')).matching, 1);
    assert.strictEqual((await tx.search('"abuse of authority"', { org: 'EPO' })).error, undefined);
    const r = await tx.lists('keyword', 'abuse');
    assert.deepStrictEqual([r.error, /Navigate the tab to .*advancedSearch/.test(r.detail)], ['no_menu', true]);
    assert.strictEqual((await tx.lists('judge')).error, 'bad_list');
  },
  async 'accents in a search are refused'() {
    pages({ showList: { status: 400 } });
    assert.strictEqual((await tx.search('d\xe9tournement')).error, 'accents');
    assert.strictEqual((await tx.search('comity')).error, 'http_400');
    pages({ showList: SEARCH });
    assert.strictEqual((await tx.search(String.fromCharCode(0x201c) + 'abuse of authority' + String.fromCharCode(0x201d))).total, 1076);
  },
  async 'an entry that links one language only, and has no decision'() {
    pages({ detail: DETAIL.replace(/<a [^>]*p_language_code=EN[^>]*>[^<]*<\/a>/g, '').replace(/(<h2[^>]*>)Decision/, '$1Other') });
    const r = await tx.detail('4000');
    assert.deepStrictEqual([r.languages, /pdf\("4000", "EN"\)/.test(r.languageNote), /gives none/.test(r.decision)], [['FR'], true, true]);
    pages({ detail: DETAIL });
    assert.strictEqual((await tx.detail('4000')).languageNote, undefined);
  },
  async 'a judgment that does not exist'() {
    pages({ detail: '', fullText: 'Translation not yet available.' });
    assert.strictEqual((await tx.detail('9999')).error, 'not_found');
    assert.strictEqual((await tx.pdf('9999')).error, 'not_found');
    pages({ detail: DETAIL, fullText: 'Translation not yet available.' });
    const r = await tx.pdf('4000', 'fr');
    assert.deepStrictEqual([r.error, /EN, FR/.test(r.detail)], ['no_pdf', true]);
    assert.strictEqual((await tx.detail('4001')).error, 'unexpected'); // another judgment's entry
  },
  async 'a PDF: whole, checked and long enough to be saved'() {
    const bytes = Buffer.concat([Buffer.from('%PDF-1.5\n'), crypto.randomBytes(70000)]);
    pages({ fullText: bytes });
    const s = await tx.pdf('LON.30', 'en');
    assert.ok(asked[0].endsWith('p_judgment_no=.3&p_language_code=EN'));
    const m = /^TRIBLEX-PDF;(LON\.30);(EN);(\d+);([0-9a-f]{64});([^;]+);END;\.+$/.exec(s);
    assert.ok(m && s.length === 135000);
    assert.ok(Buffer.from(m[5], 'base64').equals(bytes) && +m[3] === bytes.length);
    assert.strictEqual(m[4], crypto.createHash('sha256').update(bytes).digest('hex'));
    assert.strictEqual((await tx.pdf('4000', 'de')).error, 'bad_language');
  },
  async 'a challenge stops it, and so does another site'() {
    pages({ detail: { status: 403, mitigated: 'challenge' } });
    assert.strictEqual((await tx.detail('4000')).error, 'challenge');
    assert.strictEqual(asked.length, 1);
    pages({ detail: { status: 200, mitigated: 'challenge' } });
    assert.strictEqual((await tx.detail('4000')).error, 'challenge');
    pages({ detail: { status: 503 } });
    assert.strictEqual((await tx.detail('4000')).error, 'http_503');
    tx._deps.location = () => ({ origin: 'https://www.ilo.org' });
    assert.strictEqual((await tx.detail('4000')).error, 'wrong_origin');
    tx._deps.location = () => ({ origin: 'https://wwwex.ilo.org' });
  },
};

(async () => {
  let failures = 0;
  for (const [name, run] of Object.entries(tests)) {
    try { await run(); console.log('  ok   ' + name); } catch (e) { failures += 1; console.log(`  FAIL ${name}: ${e.message}`); }
  }
  console.log(failures ? `${failures} failure(s)` : 'all ok');
  process.exit(failures ? 1 : 0);
})();
