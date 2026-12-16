#!/usr/bin/env node
// Tests for scripts/browser/nbno_auth.js (the nb.no in-page helper). No
// network and no npm dependencies: the page (window, fetch, XMLHttpRequest,
// location, document) is a stub, and nb.no's app is played by calls to the
// wrapped fetch and XMLHttpRequest that carry an Authorization header, as
// the app's DPoP-signed requests do.
//
// Run with `node tests/nbno/test_browser.js`.

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const SRC = path.join(__dirname, '..', '..', 'plugins', 'nbno', 'skills', 'nbno', 'scripts', 'browser', 'nbno_auth.js');
const RESOLVE = path.join(path.dirname(SRC), 'nbno_resolve.js');
// The hash URLs below are not this item's real ones; the pairing is made up.
const ID = 'digibok_2026030948010';
const ITEM_URL = 'https://api.nb.no/catalog/v1/items/URN:NBN:no-nb_' + ID;

let failures = 0;
function check(name, got, want) {
  const g = JSON.stringify(got); const w = JSON.stringify(want);
  if (g === w) console.log('  ok   ' + name);
  else { console.log(`  FAIL ${name}: got ${g}, want ${w}`); failures += 1; }
}

const tick = () => new Promise((r) => setTimeout(r, 0));

// A page. A request with an Authorization header (the app's) gets the
// logged-in answers `me` and `item`; any other request (the helper's own)
// gets the anonymous ones, plus `anonItem` for the item record.
function page({ pathname = '/items/URN:NBN:no-nb_' + ID, me = {}, item = {}, anonItem = {} } = {}) {
  const log = [];
  function fetchStub(url, init) {
    const h = init && init.headers;
    const auth = !!(h && (typeof h.get === 'function' ? h.get('Authorization') : h.Authorization));
    log.push({ url: String(url), auth });
    let body;
    if (String(url).indexOf('https://api.nb.no/me/v1') === 0) body = Object.assign({ ip: '1.2.3.4' }, auth ? me : {});
    else if (String(url).indexOf('https://api.nb.no/catalog/v1/items/') === 0) {
      body = { id: 'abc123hash', metadata: { title: 'T', identifiers: { urn: 'URN:NBN:no-nb_' + ID } },
               accessInfo: Object.assign({ accessAllowedFrom: 'NB' }, auth ? item : anonItem) };
    } else body = {};
    const res = { ok: true, status: 200, json: () => Promise.resolve(body),
                  text: () => Promise.resolve(JSON.stringify(body)) };
    res.clone = () => res;
    return Promise.resolve(res);
  }
  class XHR {
    constructor() { this.listeners = []; this.responseType = ''; this.status = 200; }
    open() {}
    setRequestHeader() {}
    addEventListener(name, fn) { if (name === 'load') this.listeners.push(fn); }
    fireLoad(text) { this.responseText = text; this.listeners.forEach((fn) => fn.call(this)); }
  }
  const ctx = {
    fetch: fetchStub, XMLHttpRequest: XHR,
    setTimeout, location: { hostname: 'www.nb.no', pathname, href: 'https://www.nb.no' + pathname },
    document: { querySelector: () => null, querySelectorAll: () => [], documentElement: { innerHTML: '' } },
    console,
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(SRC, 'utf8'), ctx);
  return { ctx, log };
}

const APP = { headers: { Authorization: 'DPoP x', DPoP: 'proof' } };

(async () => {
  console.log('paste: defines __nb, wraps fetch and XHR once');
  {
    const { ctx } = page();
    check('VERSION set', typeof ctx.__nb.VERSION, 'string');
    const f = ctx.fetch;
    vm.runInContext(fs.readFileSync(SRC, 'utf8'), ctx);
    check('same version: fetch not wrapped again', ctx.fetch === f, true);
    check('no token() any more', ctx.__nb.token, undefined);
    check('no cookies() any more', ctx.__nb.cookies, undefined);
  }

  console.log('status(): nothing seen -> loggedIn null, never false');
  {
    const { ctx } = page();
    const s = await ctx.__nb.status();
    check('loggedIn null', s.loggedIn, null);
    check('no login provider from the helper\'s own request', s.loginProvider, null);
    check('ip from the helper\'s own request', s.ip, '1.2.3.4');
    check('says to act in the app', /search/.test(s.note) && /not "logged out"/.test(s.note), true);
  }

  console.log('status(): off the app page, the note says to go to the item page');
  {
    const { ctx } = page({ pathname: '/' });
    check('item page note', /item page/.test((await ctx.__nb.status()).note), true);
  }

  console.log('tap: the app\'s own /me/v1 answer (fetch)');
  {
    const { ctx } = page({ me: { loginProvider: 'FEIDE', displayName: 'A' } });
    const res = await ctx.fetch('https://api.nb.no/me/v1', APP);
    await tick();
    check('the app still gets its answer', (await res.json()).loginProvider, 'FEIDE');
    const s = await ctx.__nb.status();
    check('loggedIn true', s.loggedIn, true);
    check('provider', s.loginProvider, 'FEIDE');
    check('seen just now', s.seenMinutesAgo, 0);
    check('no note', s.note, undefined);
  }

  console.log('tap: the app\'s /me/v1 answer via XHR (Angular\'s HttpClient)');
  {
    const { ctx } = page();
    const x = new ctx.XMLHttpRequest();
    x.open('GET', 'https://api.nb.no/me/v1');
    x.setRequestHeader('Authorization', 'DPoP x');
    x.fireLoad(JSON.stringify({ loginProvider: 'IDPORTEN', ip: '1.2.3.4' }));
    check('loggedIn true', (await ctx.__nb.status()).loggedIn, true);
  }

  console.log('tap: requests without the app\'s Authorization are ignored');
  {
    const { ctx } = page({ me: { loginProvider: 'FEIDE' } });
    await ctx.fetch('https://api.nb.no/me/v1');
    await tick();
    check('still null', (await ctx.__nb.status()).loggedIn, null);
  }

  console.log('loanStatus(): the app\'s own record of the item shows the loan');
  {
    const { ctx } = page({ item: { legalDepositReservationStatus: 'TAKENBYCURRENTUSER', viewability: 'ALL' } });
    await ctx.fetch(ITEM_URL, APP);
    await tick();
    const l = await ctx.__nb.loanStatus(ID, { waitMs: 0 });
    check('verified', l.verified, true);
    check('from the app', l.source, 'app');
    check('loan seen', l.legalDepositReservationStatus, 'TAKENBYCURRENTUSER');
  }

  console.log('loanStatus(): the app reads the item by its opaque hash (2026-12-09)');
  {
    const { ctx } = page();
    const x = new ctx.XMLHttpRequest();
    x.open('GET', 'https://api.nb.no/catalog/v1/items/8326363fb5ebbc471c4eb5302b8cacbf');
    x.setRequestHeader('Authorization', 'DPoP x');
    x.fireLoad(JSON.stringify({ id: '8326363fb5ebbc471c4eb5302b8cacbf',
      metadata: { identifiers: { urn: 'URN:NBN:no-nb_' + ID } },
      accessInfo: { accessAllowedFrom: 'NB', legalDepositReservationStatus: 'TAKENBYCURRENTUSER' } }));
    const l = await ctx.__nb.loanStatus(ID, { waitMs: 0 });
    check('found by the record\'s URN', [l.source, l.legalDepositReservationStatus], ['app', 'TAKENBYCURRENTUSER']);
  }

  console.log('status(): any signed API request means logged in (no /me/v1 call)');
  {
    const { ctx } = page();
    const x = new ctx.XMLHttpRequest();
    x.open('GET', 'https://api.nb.no/catalog/v1/legaldeposit/reservation/abc');
    x.setRequestHeader('Authorization', 'DPoP x');
    const s = await ctx.__nb.status();
    check('loggedIn true', s.loggedIn, true);
    check('provider unknown', s.loginProvider, null);
    const { ctx: c2 } = page();
    await c2.fetch('https://example.org/x', APP);
    check('another host does not count', (await c2.__nb.status()).loggedIn, null);
  }

  console.log('loanStatus(): the app\'s manifest request is not an item record');
  {
    const { ctx } = page({ item: { legalDepositReservationStatus: 'TAKENBYCURRENTUSER' } });
    await ctx.fetch(ITEM_URL + '/manifest', APP);
    await tick();
    const l = await ctx.__nb.loanStatus(ID, { waitMs: 0 });
    check('not from the app', l.source, 'helper');
  }

  console.log('loanStatus(): waits for the app to re-read the item after the loan');
  {
    const { ctx } = page({ item: { legalDepositReservationStatus: 'TAKENBYCURRENTUSER' } });
    const pending = ctx.__nb.loanStatus(ID, { waitMs: 2000 });
    setTimeout(() => ctx.fetch(ITEM_URL, APP), 100);
    check('seen', (await pending).source, 'app');
  }

  console.log('loanStatus(): nothing from the app -> not verified, ask the user');
  {
    const { ctx } = page();
    const l = await ctx.__nb.loanStatus(ID, { waitMs: 0 });
    check('verified false', l.verified, false);
    check('no loan visible', l.legalDepositReservationStatus, null);
    check('note', /ask the user/.test(l.note), true);
  }

  console.log('loanStatus(): the helper\'s own request shows the loan -> verified');
  {
    const { ctx } = page({ anonItem: { legalDepositReservationStatus: 'TAKENBYCURRENTUSER' } });
    const l = await ctx.__nb.loanStatus(ID, { waitMs: 0 });
    check('verified', l.verified, true);
    check('from the helper', l.source, 'helper');
  }

  console.log('a newer helper takes over the tap without wrapping again');
  {
    const { ctx } = page({ me: { loginProvider: 'FEIDE' } });
    const f = ctx.fetch;
    ctx.__nb.VERSION = 'old';
    vm.runInContext(fs.readFileSync(SRC, 'utf8'), ctx);
    check('fetch kept', ctx.fetch === f, true);
    await ctx.fetch('https://api.nb.no/me/v1', APP);
    await tick();
    check('new helper sees it', (await ctx.__nb.status()).loggedIn, true);
  }

  console.log('normId');
  {
    const { ctx } = page();
    check('urn', ctx.__nb._internal.normId('URN:NBN:no-nb_digibok_2008051600041'), 'digibok_2008051600041');
  }

  console.log('__nbresolve(): url, catalog, page scan, ambiguous, no helper');
  {
    const load = (ctx) => vm.runInContext(fs.readFileSync(RESOLVE, 'utf8'), ctx);
    const run = async (opts, html, catalogDown) => {
      const { ctx } = page(opts);
      if (catalogDown) ctx.fetch = () => Promise.resolve({ ok: false, status: 404 });
      ctx.document.documentElement.innerHTML = html || '';
      load(ctx);
      return ctx.__nbresolve({ waitMs: 0 });
    };
    const hash = { pathname: '/items/8326363fb5ebbc471c4eb5302b8cacbf' };
    const u = await run({});
    check('url', [u.id, u.via], [ID, 'url']);
    const c = await run(hash, 'digibok_1 digibok_2');
    check('catalog before the page', [c.id, c.via], [ID, 'catalog']);
    const p = await run(hash, 'digibok_1_C1 digibok_1', true);
    check('one id on the page, covers folded', [p.id, p.via], ['digibok_1', 'page']);
    const a = await run(hash, 'digibok_1 digibok_2', true);
    check('several ids: ambiguous', [a.error, a.candidates], ['ambiguous', ['digibok_1', 'digibok_2']]);
    check('none: not_found', (await run(hash, '', true)).error, 'not_found');
    const { ctx } = page();
    ctx.__nb = undefined;
    load(ctx);
    check('without nbno_auth.js', (await ctx.__nbresolve()).error, 'no_helper');
  }

  console.log(failures ? `${failures} failure(s)` : 'all ok');
  process.exit(failures ? 1 : 0);
})();
