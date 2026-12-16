// nb.no URN resolver: paste into javascript_tool on an nb.no/items/<hash>
// page, after nbno_auth.js (it uses that helper's functions), then
// `await __nbresolve()`. Separate because only such links need it, while
// nbno_auth.js is pasted again after every navigation and login.
//
// Never throws; returns {id, urn, via, waitedMs} or {error: 'no_helper' |
// 'not_found' | 'ambiguous', detail}.
(() => {
  // Follows the plugin version like nbno_auth.js's; CI checks it.
  const HELPER_VERSION = '2.3.1';

  window.__nbresolve = async (opts) => {
    if (!window.__nb || !window.__nb._internal) {
      return { error: 'no_helper', detail: 'paste nbno_auth.js first, then call again' };
    }
    const { API, ID_RE, normId, urnForm, getJson, sleep } = window.__nb._internal;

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

    // Turn the opaque https://www.nb.no/items/<hash> URL the user pasted into
    // a canonical id. Run this with the tab parked on that page, after nbno_auth.js.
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
    async function resolve(opts) {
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

    return resolve(opts);
  };
  window.__nbresolve.VERSION = HELPER_VERSION;
})();
