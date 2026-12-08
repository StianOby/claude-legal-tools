// nb.no in-page helper — paste into javascript_tool once per tab.
//
// Idempotent: re-pasting is a no-op if the same version of window.__nb
// already exists (see HELPER_VERSION below). All functions are async and
// return plain JSON-serialisable objects (that is what javascript_tool hands
// back to the caller — no DOM nodes, no functions, no page bytes).
//
// Scope, deliberately narrow: session check, access/loan status, URN
// resolution and — only when the item needs it — the user's nb.no access
// token. Page images are NEVER fetched here; base64 through the tool channel
// is not viable for a book. The shell does all downloading.
//
// How nb.no authenticates (read from its config and scripts, 2026-12-08):
// the item viewer (www.nb.no/nbweb/, an Angular app) logs in through
// Keycloak (realm nbno, client nbno) and keeps the access token in page
// memory. It sends it as `Authorization: Bearer <token>` to the protected
// URLs: https://api.nb.no and https://www.nb.no/services (the image
// resolver). Older sessions get a token from https://www.nb.no/nbssotoken
// instead (the "legacy" path in nb.no's code); it travels the same way. No
// cookie is readable for either, so the helper taps the app's own requests:
// on paste it wraps fetch and XMLHttpRequest and remembers the last Bearer
// sent to a protected URL. Keycloak's tokens last about 5 minutes and the
// app renews them with a POST to the realm's token endpoint (oidc-client-ts
// calls the global fetch), so the tap also reads access_token from those
// responses: without that, the token seen first went stale and token()
// found nothing after a few minutes (Cowork test, 2026-12-08). That only
// works on an nbweb page (an item page), where the app runs; the WordPress
// pages (www.nb.no/) have no app.
//
// Error convention: functions never throw to the caller. They return
// {error: 'http_<n>' | 'cors' | 'bad_id' | 'not_found' | 'ambiguous' |
// 'no_token', detail}.

// HELPER_VERSION follows the plugin version and changes whenever this file
// does (bump it by hand; CI checks it). A helper of another
// version already in the tab — pasted before a skill update — is replaced,
// dropping its cache; the same version is left alone.
(() => {
  const HELPER_VERSION = '2.2.1';
  if (window.__nb && window.__nb.VERSION === HELPER_VERSION) return;

  // URL prefixes nb.no's app sends its token to (its config's
  // oidc.protectedResourceUrls, minus video and the test host).
  const PROTECTED = ['https://api.nb.no/', 'https://www.nb.no/services/'];
  const isProtected = (url) => PROTECTED.some((p) => String(url || '').indexOf(p) === 0);

  // Keycloak's token endpoint: its responses carry each renewed token.
  const TOKEN_ENDPOINT = 'https://www.nb.no/iam/realms/nbno/protocol/openid-connect/token';
  const isTokenEndpoint = (url) => String(url || '').indexOf(TOKEN_ENDPOINT) === 0;

  // The tap reports to whichever __nb is current, so a helper replaced by a
  // newer version keeps receiving tokens without wrapping fetch twice.
  const report = (url, auth) => {
    const nb = window.__nb;
    if (nb && nb._see && isProtected(url)) nb._see(auth);
  };
  const reportBody = (body) => {
    try {
      const j = typeof body === 'string' ? JSON.parse(body) : body;
      const nb = window.__nb;
      if (j && j.access_token && nb && nb._see) nb._see('Bearer ' + j.access_token);
    } catch (e) { /* not JSON: not a token response */ }
  };
  const authOf = (h) => {
    if (!h) return null;
    if (typeof h.get === 'function') return h.get('Authorization');
    const pairs = Array.isArray(h) ? h : Object.keys(h).map((k) => [k, h[k]]);
    for (let i = 0; i < pairs.length; i++) {
      if (String(pairs[i][0]).toLowerCase() === 'authorization') return pairs[i][1];
    }
    return null;
  };
  if (typeof window.fetch === 'function' && !window.fetch.__nbTap) {
    const origFetch = window.fetch;
    const tapped = function (input, init) {
      let url = '';
      try {
        url = typeof input === 'string' ? input : (input && input.url) || String(input);
        const auth = authOf(init && init.headers) || authOf(input && input.headers);
        if (auth) report(url, auth);
      } catch (e) { /* never break the page's own request */ }
      const pending = origFetch.apply(this, arguments);
      if (isTokenEndpoint(url)) {
        // A copy of the response, so the app still reads its own body.
        pending.then((res) => res.clone().text()).then(reportBody).catch(() => {});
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
      if (isTokenEndpoint(this.__nbUrl) && !this.__nbListening) {
        this.__nbListening = true;
        this.addEventListener('load', function () {
          try {
            reportBody(this.responseType === 'json' ? this.response : this.responseText);
          } catch (e) { /* as above */ }
        });
      }
      return origOpen.apply(this, arguments);
    };
    XP.setRequestHeader = function (name, value) {
      try {
        if (String(name).toLowerCase() === 'authorization') report(this.__nbUrl, value);
      } catch (e) { /* as above */ }
      return origSet.apply(this, arguments);
    };
    XP.__nbTap = true;
  }

  window.__nb = (() => {
    // javascript_tool errors above ~49-50K raw characters ("result exceeds
    // maximum allowed tokens") rather than truncating silently. 45000 leaves
    // headroom for the tool's own wrapper text and for JSON-escaping.
    const MAX_CHARS = 45000;

    const API = 'https://api.nb.no/catalog/v1';
    const ME = 'https://api.nb.no/me/v1';
    const LEGACY_TOKEN = 'https://www.nb.no/nbssotoken';
    // A token with less than this left is treated as gone.
    const MIN_LEFT_MS = 60 * 1000;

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

    // Every distinct item id in a blob of text, in order of first
    // appearance. Cover-page ids (`<id>_C1`, `_C2`, `_C3`) are folded into
    // their item: they sit next to the base id in the catalog JSON and in
    // page markup and are not a second item.
    const ID_RE_G = new RegExp(ID_RE.source, 'g');
    function distinctIds(text) {
      const all = (String(text || '').match(ID_RE_G) || [])
        .map((id) => id.replace(new RegExp('_C[0-9]+$'), ''));
      return Array.from(new Set(all));
    }

    // --- token -------------------------------------------------------------

    let seen = null;   // {token, via, expiresAt|null} from the tap

    // Expiry of a JWT (ms since epoch) from its payload, or null. Read, not
    // verified: it only decides when to ask for a fresh token.
    function jwtExpiry(token) {
      const parts = String(token || '').split('.');
      if (parts.length !== 3) return null;
      try {
        let b64 = parts[1].split('-').join('+').split('_').join('/');
        while (b64.length % 4) b64 += '=';
        const exp = JSON.parse(atob(b64)).exp;
        return typeof exp === 'number' ? exp * 1000 : null;
      } catch (e) {
        return null;
      }
    }

    function _see(auth) {
      const m = String(auth || '').match(new RegExp('^Bearer\\s+(\\S+)', 'i'));
      if (m) seen = { token: m[1], via: 'oidc', expiresAt: jwtExpiry(m[1]) };
    }

    const fresh = (t) => !!(t && t.token && (!t.expiresAt || t.expiresAt - Date.now() > MIN_LEFT_MS));

    // An older nb.no session: the server hands its token out here (an
    // empty access_token when there is none).
    async function legacyToken() {
      try {
        const res = await fetch(LEGACY_TOKEN, { credentials: 'include' });
        if (!res.ok) return null;
        const j = await res.json();
        if (!j || !j.access_token) return null;
        const exp = jwtExpiry(j.access_token) ||
          (j.expires_in ? Date.now() + Number(j.expires_in) * 1000 : null);
        return { token: j.access_token, via: 'legacy', expiresAt: exp };
      } catch (e) {
        return null;
      }
    }

    // Make the viewer fetch a tile, so the tap sees its Authorization
    // header: a wheel event over the OpenSeadragon canvas zooms in, and a
    // second one zooms back. Returns whether a viewer was found.
    function nudgeViewer() {
      const el = document.querySelector('.openseadragon-canvas');
      if (!el || typeof WheelEvent !== 'function') return false;
      const r = el.getBoundingClientRect();
      const at = { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2,
                   bubbles: true, cancelable: true };
      el.dispatchEvent(new WheelEvent('wheel', Object.assign({ deltaY: -120 }, at)));
      setTimeout(() => el.dispatchEvent(new WheelEvent('wheel', Object.assign({ deltaY: 120 }, at))), 800);
      return true;
    }

    // The session's token, or null: one the tap has seen, else the legacy
    // one, else wait up to waitMs for the app to send one (nudging the
    // viewer once). Internal: the value leaves the page only via token().
    async function findToken(waitMs) {
      if (fresh(seen)) return seen;
      const legacy = await legacyToken();
      if (fresh(legacy)) return legacy;
      const deadline = Date.now() + waitMs;
      let nudged = false;
      while (Date.now() < deadline) {
        if (fresh(seen)) return seen;
        if (!nudged) {
          nudgeViewer();
          nudged = true;
        }
        await sleep(300);
      }
      return fresh(seen) ? seen : null;
    }

    const minutesLeft = (t) => (t && t.expiresAt
      ? Math.max(0, Math.round((t.expiresAt - Date.now()) / 60000)) : null);

    // The nbweb app (item pages, search), where the login lives.
    const onAppPage = () => location.hostname === 'www.nb.no' &&
      ['/items/', '/search', '/nbweb/'].some((p) => location.pathname.indexOf(p) === 0);

    // --- fetch -------------------------------------------------------------

    // No explicit Accept header: /me/v1 serves only application/hal+json and
    // answers 406 to `Accept: application/json`. The browser's default
    // (…, */*;q=0.8) matches everything nb.no offers, so leave it alone.
    async function getJson(url, token) {
      try {
        const init = { credentials: 'include' };
        if (token) init.headers = { Authorization: 'Bearer ' + token };
        const res = await fetch(url, init);
        if (!res.ok) return { error: 'http_' + res.status, detail: url };
        return { json: await res.json() };
      } catch (e) {
        // Cross-origin failures surface here as an opaque TypeError.
        return { error: 'cors', detail: String((e && e.message) || e) };
      }
    }

    // --- public API --------------------------------------------------------

    // Who is nb.no serving this browser as? loggedIn is true when the app
    // holds a token (or /me/v1 names a login provider), else null: no
    // token seen (not on an item page, or the viewer has sent nothing yet).
    // It is never false — the old cookie check said "not logged in" to a
    // live Keycloak session (2026-12-08). /me/v1 is asked with the token;
    // `ip` is the browser's egress IP. The token itself is not returned
    // (token() does that).
    async function status(opts) {
      const o = opts || {};
      const t = await findToken(o.waitMs === undefined ? 8000 : Math.max(0, Number(o.waitMs) || 0));
      const r = await getJson(ME, t && t.token);
      if (r.error) return r;
      const j = r.json || {};
      const out = {
        loggedIn: t || j.loginProvider ? true : null,
        loginProvider: j.loginProvider || null,
        displayName: j.displayName || null,
        roles: j.roles || null,
        ip: j.ip || null,
        token: t ? { via: t.via, minutesLeft: minutesLeft(t) } : null,
      };
      if (!t) {
        out.note = onAppPage()
          ? 'No token seen yet. If the user is logged in, ask them to turn a page in the ' +
            'viewer, then call status() again.'
          : 'Not on an nb.no item page, where the login lives: navigate to the item page, ' +
            'paste the helper again and call status() again.';
      }
      return out;
    }

    // accessInfo is both IP- and session-dependent: the same item reports
    // viewability NONE from abroad and ALL from Norway, and the loan shows
    // only to a request carrying the token. accessAllowedFrom (what
    // classification uses) is the same for everyone.
    async function access(idOrUrl, token) {
      const id = normId(idOrUrl);
      if (!id) return { error: 'bad_id', detail: String(idOrUrl) };
      const r = await getJson(API + '/items/' + urnForm(id), token);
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
    // item's licences. `verified` is false when no token was available, so
    // the catalogue could not see the user's loan at all.
    async function loanStatus(idOrUrl, opts) {
      const o = opts || {};
      const t = await findToken(o.waitMs === undefined ? 8000 : Math.max(0, Number(o.waitMs) || 0));
      const a = await access(idOrUrl, t && t.token);
      if (a.error) return a;
      const ai = a.accessInfo || {};
      return {
        id: a.id,
        verified: !!t,
        legalDepositReservationStatus: ai.legalDepositReservationStatus || null,
        viewability: ai.viewability || null,
        accessAllowedFrom: ai.accessAllowedFrom || null,
        isPublicDomain: !!ai.isPublicDomain,
      };
    }

    // The session's access token, for the download in the local shell. Only
    // after the user has asked for it in their own words (SKILL.md Step 0.7).
    async function token(opts) {
      const o = opts || {};
      const t = await findToken(o.waitMs === undefined ? 8000 : Math.max(0, Number(o.waitMs) || 0));
      if (!t) {
        return { error: 'no_token', detail: 'no nb.no token seen: is the user logged in, and is ' +
          'the tab on the item page? Ask them to turn a page in the viewer and try again.' };
      }
      return {
        token: t.token,
        via: t.via,
        expiresAt: t.expiresAt ? new Date(t.expiresAt).toISOString() : null,
        minutesLeft: minutesLeft(t),
      };
    }

    // Turn the opaque https://www.nb.no/items/<hash> URL the user pasted into
    // a canonical id. Run this with the tab parked on that page.
    //
    // Order matters. The catalog is asked about the opaque hash BEFORE the
    // rendered page is scanned: an item page routinely embeds ids of other
    // editions (an opaque-hash page for Hamsun's Sult carried another
    // digibok_ of the same novel first in its HTML, 2026-09-12), and the
    // title check downstream cannot tell two copies of the same book apart.
    // The page scan is kept as a fallback but refuses to guess when it sees
    // more than one distinct id.
    //
    // nb.no is client-rendered, so calling this straight after a navigate
    // races the render. Rather than making every caller sleep first, the DOM
    // branches are polled until something answers or waitMs (default 5000)
    // runs out. Pass {waitMs: 0} to check once and return.
    async function resolveUrn(opts) {
      const o = opts || {};
      const waitMs = o.waitMs === undefined ? 5000 : Math.max(0, Number(o.waitMs) || 0);
      const started = Date.now();
      const deadline = started + waitMs;
      const waited = () => Date.now() - started;

      // 1. The URL itself may already carry the URN.
      const fromUrl = normId(location.href);
      if (fromUrl) {
        return { id: fromUrl, urn: urnForm(fromUrl), via: 'url', waitedMs: waited() };
      }

      // 2. Ask the catalog about the opaque path segment. One request, and
      //    the answer is the record for exactly this item.
      const seg = location.pathname.split('/').filter(Boolean).pop();
      if (seg && seg !== 'items') {
        const r = await getJson(API + '/items/' + encodeURIComponent(seg));
        if (!r.error) {
          const j = r.json || {};
          const ids = (j.metadata && j.metadata.identifiers) || {};
          const id = normId(ids.urn) || normId(j.id);
          if (id) return { id: id, urn: urnForm(id), via: 'catalog', waitedMs: waited() };
        }
      }

      let ambiguous = null;
      for (;;) {
        // 3. A urn.nb.no anchor (the "Referere/Sitere" block). Page-dependent:
        //    present on some fully rendered item pages, absent on others.
        const links = document.querySelectorAll('a[href*="urn.nb.no"]');
        for (let i = 0; i < links.length; i++) {
          const id = normId(links[i].getAttribute('href'));
          if (id) return { id: id, urn: urnForm(id), via: 'urn-link', waitedMs: waited() };
        }

        // 4. Ids embedded in the rendered HTML. Trusted only when the page
        //    contains exactly one; several means related items are on the
        //    page and the first hit is no better than a coin toss.
        const seenIds = distinctIds(document.documentElement.innerHTML);
        if (seenIds.length === 1) {
          return { id: seenIds[0], urn: urnForm(seenIds[0]), via: 'page', waitedMs: waited() };
        }
        if (seenIds.length > 1) ambiguous = seenIds;

        if (Date.now() >= deadline) break;
        await sleep(300);
      }

      if (ambiguous) {
        return {
          error: 'ambiguous',
          candidates: ambiguous.slice(0, 10),
          detail: 'page holds ' + ambiguous.length + ' distinct ids and the catalog ' +
                  'did not answer for ' + location.href +
                  '; ask the user for the URN (Referere/Sitere) or try __nb.access() on ' +
                  'each candidate and compare the full record, not just the title',
        };
      }
      return {
        error: 'not_found',
        detail: 'no URN on ' + location.href + ' after ' + waited() + 'ms',
      };
    }

    // Compact IIIF manifest: canvas name + image service id only. Optional —
    // the shell can fetch the manifest itself without any auth. Use this
    // only if that ever fails.
    //
    // opts: {offset, limit} to page through a long book. A full manifest
    // would not survive the tool channel, so the result is always compact.
    //
    // Canvas ids are heterogeneous (_C1, _I1, _0001…, _C2). Always read them
    // from here; never construct them.
    async function manifest(idOrUrl, opts) {
      const o = opts || {};
      const id = normId(idOrUrl);
      if (!id) return { error: 'bad_id', detail: String(idOrUrl) };

      let r = await getJson(API + '/items/' + id + '/manifest');
      if (r.error === 'http_404') {
        // Required for many items.
        r = await getJson(API + '/iiif/' + urnForm(id) + '/manifest');
      }
      if (r.error) return r;

      let canvases;
      try {
        canvases = r.json.sequences[0].canvases;
      } catch (e) {
        return { error: 'not_found', detail: 'no sequences[0].canvases' };
      }

      const all = canvases.map((c) => ({
        name: String(c['@id']).split('/').pop(),
        serviceId: c.images[0].resource.service['@id'],
      }));

      const offset = Number(o.offset) || 0;
      const limit = Number(o.limit) || all.length;
      let items = all.slice(offset, offset + limit);
      // Trim until the serialised payload fits one javascript_tool response.
      while (items.length > 1 && JSON.stringify(items).length > MAX_CHARS) {
        items = items.slice(0, Math.floor(items.length * 0.8));
      }
      const next = offset + items.length < all.length
        ? offset + items.length
        : null;
      return { id: id, count: all.length, offset: offset, next: next, canvases: items };
    }

    return {
      VERSION: HELPER_VERSION,
      status: status,
      access: (idOrUrl) => access(idOrUrl, fresh(seen) ? seen.token : null),
      loanStatus: loanStatus,
      token: token,
      resolveUrn: resolveUrn,
      manifest: manifest,
      _see: _see,
      // exposed for debugging and tests only:
      _internal: { normId: normId, urnForm: urnForm, distinctIds: distinctIds,
                   jwtExpiry: jwtExpiry, MAX_CHARS: MAX_CHARS },
    };
  })();
})();
