#!/usr/bin/env node
// Tests for scripts/browser/nbno_auth.js (the nb.no in-page helper). No
// network and no npm dependencies: the page (window, fetch, XMLHttpRequest,
// location, document) is a stub, and nb.no's app is played by calls to the
// wrapped fetch and XMLHttpRequest with an Authorization header.
//
// Run with `node tests/nbno/test_browser.js`.

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const SRC = path.join(__dirname, '..', '..', 'plugins', 'nbno', 'skills', 'nbno', 'scripts', 'browser', 'nbno_auth.js');

let failures = 0;
function check(name, got, want) {
  const g = JSON.stringify(got); const w = JSON.stringify(want);
  if (g === w) console.log('  ok   ' + name);
  else { console.log(`  FAIL ${name}: got ${g}, want ${w}`); failures += 1; }
}

const b64url = (o) => Buffer.from(JSON.stringify(o)).toString('base64')
  .split('+').join('-').split('/').join('_').split('=').join('');
const jwt = (expSec) => b64url({ alg: 'RS256' }) + '.' + b64url({ exp: expSec, sub: 'x' }) + '.sig';

// A page. `answers` maps URL prefixes to JSON bodies; every request the
// helper makes is logged with its Authorization header.
function page({ pathname = '/items/URN:NBN:no-nb_digibok_2026030948010', legacy = '', me = {}, item = {}, tokenResponse = {} } = {}) {
  const log = [];
  function fetchStub(url, init) {
    const auth = init && init.headers && init.headers.Authorization || null;
    log.push({ url: String(url), auth });
    let body;
    if (String(url).indexOf('https://www.nb.no/nbssotoken') === 0) body = { access_token: legacy, token_type: 'Bearer', expires_in: 86400 };
    else if (String(url).indexOf('https://api.nb.no/me/v1') === 0) body = Object.assign({ ip: '1.2.3.4' }, auth ? me : {});
    else if (String(url).indexOf('https://api.nb.no/catalog/v1/items/') === 0) body = { metadata: { title: 'T' }, accessInfo: Object.assign({ accessAllowedFrom: 'NB' }, auth ? item : {}) };
    else if (String(url).indexOf('https://www.nb.no/iam/realms/nbno/protocol/openid-connect/token') === 0) body = tokenResponse;
    else body = {};
    const res = { ok: true, status: 200, json: () => Promise.resolve(body),
                  text: () => Promise.resolve(JSON.stringify(body)) };
    res.clone = () => res;
    return Promise.resolve(res);
  }
  class XHR {
    constructor() { this.listeners = []; this.responseType = ''; }
    open() {}
    setRequestHeader() {}
    addEventListener(name, fn) { if (name === 'load') this.listeners.push(fn); }
    fireLoad(text) { this.responseText = text; this.listeners.forEach((fn) => fn.call(this)); }
  }
  const ctx = {
    fetch: fetchStub, XMLHttpRequest: XHR, atob: (s) => Buffer.from(s, 'base64').toString('binary'),
    setTimeout, location: { hostname: 'www.nb.no', pathname, href: 'https://www.nb.no' + pathname },
    document: { querySelector: () => null, querySelectorAll: () => [], documentElement: { innerHTML: '' } },
    console,
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(SRC, 'utf8'), ctx);
  return { ctx, log };
}

(async () => {
  const soon = Math.floor(Date.now() / 1000) + 30 * 60;

  console.log('paste: defines __nb, wraps fetch and XHR once');
  {
    const { ctx } = page();
    check('VERSION set', typeof ctx.__nb.VERSION, 'string');
    const f = ctx.fetch;
    vm.runInContext(fs.readFileSync(SRC, 'utf8'), ctx);
    check('same version: fetch not wrapped again', ctx.fetch === f, true);
    check('no cookies() any more', ctx.__nb.cookies, undefined);
  }

  console.log('jwtExpiry');
  {
    const { ctx } = page();
    check('reads exp', ctx.__nb._internal.jwtExpiry(jwt(1800000000)), 1800000000 * 1000);
    check('not a JWT', ctx.__nb._internal.jwtExpiry('opaque'), null);
  }

  console.log('status(): no token anywhere -> loggedIn null, never false');
  {
    const { ctx } = page();
    const s = await ctx.__nb.status({ waitMs: 0 });
    check('loggedIn null', s.loggedIn, null);
    check('says what to do', /turn a page/.test(s.note), true);
    check('no token object', s.token, null);
  }

  console.log('status(): off the app page, the note says to go to the item page');
  {
    const { ctx } = page({ pathname: '/' });
    const s = await ctx.__nb.status({ waitMs: 0 });
    check('item page note', /item page/.test(s.note), true);
  }

  console.log('tap: the app sends a Bearer to api.nb.no via fetch');
  {
    const { ctx, log } = page({ me: { loginProvider: 'feide', displayName: 'A' } });
    const tok = jwt(soon);
    await ctx.fetch('https://api.nb.no/catalog/v1/search', { headers: { Authorization: 'Bearer ' + tok } });
    const s = await ctx.__nb.status({ waitMs: 0 });
    check('loggedIn true', s.loggedIn, true);
    check('via oidc', s.token.via, 'oidc');
    check('minutes left ~30', s.token.minutesLeft >= 29 && s.token.minutesLeft <= 30, true);
    check('status does not return the token value', JSON.stringify(s).indexOf(tok), -1);
    check('/me/v1 asked with the token', log.filter((r) => r.url.indexOf('/me/v1') > 0).pop().auth, 'Bearer ' + tok);
    const t = await ctx.__nb.token({ waitMs: 0 });
    check('token() returns it', t.token, tok);
  }

  console.log('tap: XHR to the image resolver (the viewer\'s tiles)');
  {
    const { ctx } = page();
    const tok = jwt(soon);
    const x = new ctx.XMLHttpRequest();
    x.open('GET', 'https://www.nb.no/services/image/resolver/URN:NBN:no-nb_digibok_1_0001/info.json');
    x.setRequestHeader('Authorization', 'Bearer ' + tok);
    check('seen', (await ctx.__nb.token({ waitMs: 0 })).token, tok);
  }

  console.log('tap: a renewed token from the Keycloak token endpoint (fetch)');
  {
    const old = jwt(Math.floor(Date.now() / 1000) + 90);   // about to go stale
    const renewed = jwt(soon);
    const { ctx } = page({ tokenResponse: { access_token: renewed, expires_in: 300, refresh_token: 'r' } });
    await ctx.fetch('https://api.nb.no/x', { headers: { Authorization: 'Bearer ' + old } });
    const res = await ctx.fetch('https://www.nb.no/iam/realms/nbno/protocol/openid-connect/token', { method: 'POST' });
    await new Promise((r) => setTimeout(r, 0));
    check('the app still gets its response', !!(await res.json()).access_token, true);
    check('token() gives the renewed token', (await ctx.__nb.token({ waitMs: 0 })).token, renewed);
  }

  console.log('tap: a renewed token from the token endpoint (XHR)');
  {
    const { ctx } = page();
    const renewed = jwt(soon);
    const x = new ctx.XMLHttpRequest();
    x.open('POST', 'https://www.nb.no/iam/realms/nbno/protocol/openid-connect/token');
    x.fireLoad(JSON.stringify({ access_token: renewed }));
    check('seen', (await ctx.__nb.token({ waitMs: 0 })).token, renewed);
  }

  console.log('tap: a token-endpoint error answer is ignored');
  {
    const { ctx } = page({ tokenResponse: { error: 'invalid_grant' } });
    await ctx.fetch('https://www.nb.no/iam/realms/nbno/protocol/openid-connect/token', { method: 'POST' });
    await new Promise((r) => setTimeout(r, 0));
    check('no token', (await ctx.__nb.token({ waitMs: 0 })).error, 'no_token');
  }

  console.log('tap: a Bearer to another host is ignored');
  {
    const { ctx } = page();
    await ctx.fetch('https://example.org/x', { headers: { Authorization: 'Bearer ' + jwt(soon) } });
    check('no token', (await ctx.__nb.token({ waitMs: 0 })).error, 'no_token');
  }

  console.log('tap: an expired token does not count');
  {
    const { ctx } = page();
    await ctx.fetch('https://api.nb.no/x', { headers: { Authorization: 'Bearer ' + jwt(Math.floor(Date.now() / 1000) - 5) } });
    check('no token', (await ctx.__nb.token({ waitMs: 0 })).error, 'no_token');
  }

  console.log('legacy: /nbssotoken hands out a token');
  {
    const { ctx } = page({ legacy: 'legacytoken' });
    const t = await ctx.__nb.token({ waitMs: 0 });
    check('via legacy', t.via, 'legacy');
    check('value', t.token, 'legacytoken');
    check('expiry from expires_in', t.minutesLeft, 1440);
  }

  console.log('loanStatus(): asks the catalogue with the token');
  {
    const { ctx } = page({ item: { legalDepositReservationStatus: 'TAKENBYCURRENTUSER', viewability: 'ALL' } });
    await ctx.fetch('https://api.nb.no/x', { headers: new Map([['Authorization', 'Bearer ' + jwt(soon)]]) });
    const l = await ctx.__nb.loanStatus('digibok_2026030948010', { waitMs: 0 });
    check('verified', l.verified, true);
    check('loan seen', l.legalDepositReservationStatus, 'TAKENBYCURRENTUSER');
  }

  console.log('loanStatus(): no token -> not verified');
  {
    const { ctx } = page();
    const l = await ctx.__nb.loanStatus('digibok_2026030948010', { waitMs: 0 });
    check('verified false', l.verified, false);
    check('no loan visible', l.legalDepositReservationStatus, null);
  }

  console.log('a newer helper takes over the tap without wrapping again');
  {
    const { ctx } = page();
    const f = ctx.fetch;
    ctx.__nb.VERSION = 'old';
    vm.runInContext(fs.readFileSync(SRC, 'utf8'), ctx);
    check('fetch kept', ctx.fetch === f, true);
    await ctx.fetch('https://api.nb.no/x', { headers: { Authorization: 'Bearer ' + jwt(soon) } });
    check('new helper sees it', !!(await ctx.__nb.token({ waitMs: 0 })).token, true);
  }

  console.log('normId / distinctIds');
  {
    const { ctx } = page();
    check('urn', ctx.__nb._internal.normId('URN:NBN:no-nb_digibok_2008051600041'), 'digibok_2008051600041');
    check('covers folded', ctx.__nb._internal.distinctIds('digibok_1_C1 digibok_1 digibok_2'), ['digibok_1', 'digibok_2']);
  }

  console.log(failures ? `${failures} failure(s)` : 'all ok');
  process.exit(failures ? 1 : 0);
})();
