// nb.no in-page helper — paste into javascript_tool once per tab.
//
// Idempotent: re-pasting is a no-op if the same version of window.__nb
// already exists (see HELPER_VERSION below). All functions are async and
// return plain JSON-serialisable objects (that is what javascript_tool hands
// back to the caller — no DOM nodes, no functions, no page bytes).
//
// Scope, deliberately narrow: session check and access/loan status. It is
// pasted again after every navigation and login, so it holds only what those
// steps need; keep it small. Resolving an items/<hash> URL is a separate
// file, nbno_resolve.js; manifests are read by the shell. Page images
// are NEVER fetched here; base64 through the tool channel is not viable for
// a book. The shell does all downloading, and needs no token from the
// browser (auth.md).
//
// How nb.no authenticates (read from its config, scripts and live answers,
// 2026-12-08): the item viewer (www.nb.no/nbweb/, an Angular app on
// oidc-spa) logs in through Keycloak (realm and client nbno). Its access
// tokens are DPoP-bound: each request must carry a proof signed by a key
// the browser keeps, and api.nb.no ignores a plain Bearer header. So a
// token is of no use outside the app, and none is read here. What the
// helper can see are the app's own requests and the answers nb.no sends
// back to them: on paste it wraps fetch and XMLHttpRequest and keeps, from
// requests that carried the app's Authorization header: that such a
// request was made (someone is logged in), the answer of
// https://api.nb.no/me/v1 when the app asks it, and the catalogue record
// of an item (its accessInfo, with the user's loan). That only works on an
// nbweb page (an item page, search), where the app runs, and only for
// requests the app makes after the paste.
//
// Error convention: functions never throw to the caller. They return
// {error: 'http_<n>' | 'cors' | 'bad_id', detail}.

// HELPER_VERSION follows the plugin version and changes whenever this file
// does (bump it by hand; CI checks it). A helper of another
// version already in the tab — pasted before a skill update — is replaced,
// dropping its cache; the same version is left alone.
(() => {
  const HELPER_VERSION = '2.3.2';
  if (window.__nb && window.__nb.VERSION === HELPER_VERSION) return;

  const ME = 'https://api.nb.no/me/v1';
  const ITEMS = 'https://api.nb.no/catalog/v1/items/';

  // The tap reports to whichever __nb is current, so a helper replaced by a
  // newer version keeps receiving without wrapping fetch twice.
  const report = (url, authed, body) => {
    const nb = window.__nb;
    if (nb && nb._saw) nb._saw(String(url || ''), authed, body);
  };
  const wanted = (url) => {
    const u = String(url || '');
    return u.indexOf(ME) === 0 || u.indexOf(ITEMS) === 0;
  };
  // Any request the app signs for nb.no's API: it carries the app's
  // Authorization header only when someone is logged in.
  const isApi = (url) => String(url || '').indexOf('https://api.nb.no/') === 0;
  const parse = (body) => {
    try {
      return typeof body === 'string' ? JSON.parse(body) : body;
    } catch (e) {
      return null;
    }
  };
  const hasAuth = (h) => {
    if (!h) return false;
    if (typeof h.get === 'function') return !!h.get('Authorization');
    const pairs = Array.isArray(h) ? h : Object.keys(h).map((k) => [k, h[k]]);
    return pairs.some((p) => String(p[0]).toLowerCase() === 'authorization' && !!p[1]);
  };
  if (typeof window.fetch === 'function' && !window.fetch.__nbTap) {
    const origFetch = window.fetch;
    const tapped = function (input, init) {
      let url = '';
      let authed = false;
      try {
        url = typeof input === 'string' ? input : (input && input.url) || String(input);
        authed = hasAuth(init && init.headers) || hasAuth(input && input.headers);
      } catch (e) { /* never break the page's own request */ }
      const pending = origFetch.apply(this, arguments);
      if (authed && isApi(url)) report(url, true, null);
      if (authed && wanted(url)) {
        // A copy of the response, so the app still reads its own body.
        pending.then((res) => (res.ok ? res.clone().text() : null))
          .then((t) => { if (t) report(url, true, parse(t)); })
          .catch(() => {});
      }
      return pending;
    };
    tapped.__nbTap = true;
    window.fetch = tapped;
  }
  const XP = window.XMLHttpRequest && window.XMLHttpRequest.prototype;
  if (XP && !XP.__nbTap) {
    const origOpen = XP.open;
    const origSet = XP.setRequestHeader;
    XP.open = function (method, url) {
      this.__nbUrl = String(url);
      this.__nbAuthed = false;
      if (wanted(this.__nbUrl) && !this.__nbListening) {
        this.__nbListening = true;
        this.addEventListener('load', function () {
          try {
            if (this.__nbAuthed && (!this.status || this.status === 200)) {
              report(this.__nbUrl, true,
                parse(this.responseType === 'json' ? this.response : this.responseText));
            }
          } catch (e) { /* as above */ }
        });
      }
      return origOpen.apply(this, arguments);
    };
    XP.setRequestHeader = function (name, value) {
      try {
        if (String(name).toLowerCase() === 'authorization' && value) {
          this.__nbAuthed = true;
          if (isApi(this.__nbUrl)) report(this.__nbUrl, true, null);
        }
      } catch (e) { /* as above */ }
      return origSet.apply(this, arguments);
    };
    XP.__nbTap = true;
  }

  window.__nb = (() => {
    const API = 'https://api.nb.no/catalog/v1';

    const TYPES = [
      'digibok', 'digavis', 'digifoto', 'digitidsskrift', 'digikart',
      'digimanus', 'digiprogramrapport', 'pliktmonografi', 'pliktperiodika',
    ];
    // e.g. digibok_2008051600041 — the type prefix keeps a stray opaque
    // items-hash from matching.
    const ID_RE = new RegExp('(?:' + TYPES.join('|') + ')_[0-9A-Za-z_]+');

    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

    // --- id handling -------------------------------------------------------

    // Accepts a canonical id, a URN in any casing, an https://urn.nb.no/...
    // link, or an https://www.nb.no/items/URN:NBN:no-nb_... URL. Returns the
    // canonical `<type>_<key>` form (the key may contain underscores:
    // digavis_aftenposten_morgen_1_20150107_156_7_2), or null.
    function normId(raw) {
      if (!raw) return null;
      const m = String(raw).match(ID_RE);
      return m ? m[0] : null;
    }

    function urnForm(id) {
      return 'URN:NBN:no-nb_' + id;
    }

    // --- what the app was told ---------------------------------------------

    let me = null;          // {json, at}: the app's own /me/v1 answer
    let signedAt = null;    // when the app last sent a signed API request
    const records = {};     // id -> {accessInfo, at}: the app's catalogue answers

    // Called by the tap for a request the app made with its own credentials
    // (json null: only that it was made). The app calls /me/v1 only when it
    // starts, before any paste, so a signed request is the usual sign of a
    // login (Cowork test, 2026-12-09). The app reads items by their opaque
    // hash (catalog/v1/items/<hash>), so the record's own identifiers name
    // the item, not the URL. Manifests and other sub-paths are not item
    // records: only a record with accessInfo is kept.
    function _saw(url, authed, json) {
      if (!authed) return;
      signedAt = Date.now();
      if (!json || typeof json !== 'object') return;
      if (url.indexOf(ME) === 0) {
        me = { json: json, at: Date.now() };
        return;
      }
      if (url.indexOf(ITEMS) !== 0 || !json.accessInfo) return;
      if (url.slice(ITEMS.length).split('?')[0].indexOf('/') !== -1) return;
      const ids = (json.metadata && json.metadata.identifiers) || {};
      const id = normId(ids.urn) || normId(json.id) || normId(url);
      if (id) records[id] = { accessInfo: json.accessInfo, at: Date.now() };
    }

    const minutesAgo = (at) => Math.round((Date.now() - at) / 60000);

    // The nbweb app (item pages, search), where the login lives.
    const onAppPage = () => location.hostname === 'www.nb.no' &&
      ['/items/', '/search', '/nbweb/'].some((p) => location.pathname.indexOf(p) === 0);

    const NOTHING_SEEN = 'No signed request from the app since the paste; not "logged out". ' +
      'Open the item from a search in the site\'s own search field (no navigate or reload), ' +
      'then call again. Still null: ask the user to log in.';
    const NOT_APP = 'Not on an nb.no item or search page: go to the item page, paste the ' +
      'helper again, open the item from a search in the app, then call again.';

    // --- fetch -------------------------------------------------------------

    // No explicit Accept header: /me/v1 serves only application/hal+json and
    // answers 406 to `Accept: application/json`. The browser's default
    // (…, */*;q=0.8) matches everything nb.no offers, so leave it alone.
    // These requests are the helper's own, without the app's DPoP proof:
    // nb.no answers them as it answers anyone at this IP.
    async function getJson(url) {
      try {
        const res = await fetch(url, { credentials: 'include' });
        if (!res.ok) return { error: 'http_' + res.status, detail: url };
        return { json: await res.json() };
      } catch (e) {
        // Cross-origin failures surface here as an opaque TypeError.
        return { error: 'cors', detail: String((e && e.message) || e) };
      }
    }

    // --- public API --------------------------------------------------------

    // Is someone logged in, by what the app did since the paste? loggedIn is
    // true when the app sent a signed API request (or its /me/v1 answer
    // names a login provider), else null: nothing seen yet, which is not
    // "logged out" (follow `note`). It is never false. loginProvider and
    // displayName come only from an app /me/v1 answer, usually absent. `ip`
    // is the browser's egress IP, from the helper's own request.
    async function status() {
      const r = await getJson(ME);
      const ip = r.json ? r.json.ip || null : null;
      const j = me ? me.json : {};
      const out = {
        loggedIn: signedAt || j.loginProvider ? true : null,
        loginProvider: j.loginProvider || null,
        displayName: j.displayName || null,
        ip: ip,
        seenMinutesAgo: signedAt ? minutesAgo(signedAt) : null,
      };
      if (!out.loggedIn) out.note = onAppPage() ? NOTHING_SEEN : NOT_APP;
      return out;
    }

    // The catalogue record as nb.no shows it to anyone at this IP.
    // accessInfo is IP-dependent: the same item reports viewability NONE
    // from abroad and ALL from Norway. accessAllowedFrom (what
    // classification uses) is the same for everyone.
    async function access(idOrUrl) {
      const id = normId(idOrUrl);
      if (!id) return { error: 'bad_id', detail: String(idOrUrl) };
      const r = await getJson(API + '/items/' + urnForm(id));
      if (r.error) return r;
      const j = r.json || {};
      const md = j.metadata || {};
      return {
        id: id,
        urn: urnForm(id),
        title: md.title || null,
        accessInfo: j.accessInfo || null,
      };
    }

    // Polled after the user clicks OK in the digital-loan dialog. Never take
    // the loan on their behalf — it accepts terms and consumes one of the
    // item's licences. The loan shows only in the app's own answer for the
    // item (the app re-reads the record when the loan is taken): `verified`
    // is true when that answer was seen, or when nb.no shows the loan to
    // the helper's own request. Otherwise ask the user.
    async function loanStatus(idOrUrl, opts) {
      const o = opts || {};
      const id = normId(idOrUrl);
      if (!id) return { error: 'bad_id', detail: String(idOrUrl) };
      const waitMs = o.waitMs === undefined ? 5000 : Math.max(0, Number(o.waitMs) || 0);
      const deadline = Date.now() + waitMs;
      while (!records[id] && Date.now() < deadline) await sleep(300);
      let ai = records[id] ? records[id].accessInfo : null;
      const fromApp = !!ai;
      if (!ai) {
        const a = await access(id);
        if (a.error) return a;
        ai = a.accessInfo || {};
      }
      const loan = ai.legalDepositReservationStatus || null;
      const out = {
        id: id,
        verified: fromApp || loan === 'TAKENBYCURRENTUSER',
        source: fromApp ? 'app' : 'helper',
        legalDepositReservationStatus: loan,
        viewability: ai.viewability || null,
        accessAllowedFrom: ai.accessAllowedFrom || null,
        isPublicDomain: !!ai.isPublicDomain,
      };
      if (fromApp) out.seenMinutesAgo = minutesAgo(records[id].at);
      else out.note = 'The app has not read this item since the paste. Reopen it from a ' +
        'search in the app (no reload) and call again. If that fails, ask the user whether ' +
        'they hold the loan.';
      return out;
    }

    return {
      VERSION: HELPER_VERSION,
      status: status,
      access: access,
      loanStatus: loanStatus,
      _saw: _saw,
      // used by nbno_resolve.js and the tests:
      _internal: { API: API, ID_RE: ID_RE, normId: normId, urnForm: urnForm,
                   getJson: getJson, sleep: sleep },
    };
  })();
})();
