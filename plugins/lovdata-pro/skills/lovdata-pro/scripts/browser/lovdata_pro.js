// Lovdata Pro in-page helper — paste into javascript_tool once per tab.
//
// Idempotent: re-pasting is a no-op if the same version of window.__lp
// already exists (see HELPER_VERSION below). All
// functions are async and return plain JSON-serialisable objects (this is
// what javascript_tool returns to the caller — no DOM nodes, no functions).
//
// Keep this tab parked on the new Lovdata Pro (https://pro2.lovdata.no/, the
// default since 1.5.0) or on Klassisk (https://lovdata.no/pro/?forceFullVersion=true)
// and never navigate it away — window.__lp.cache dies on navigation, and every load()/section()/
// grep() after the first for a given path reuses the cached parsed
// Document instead of re-fetching.
//
// Error convention: functions never throw to the caller. They return
// {error: 'not_logged_in' | 'not_found' | 'collection_mismatch' | 'cors' | 'wrong_site' | 'http_<n>', detail}.

// HELPER_VERSION follows the plugin version and changes whenever this file
// does (bump it by hand; CI checks it). A helper of another
// version already in the tab — pasted before a skill update — is replaced,
// dropping its cache; the same version is left alone.
//
// One source, two pasted copies. Blocks between "//#site pro2" (or
// "//#site klassisk") and "//#end" belong to one backend; paste_site.py
// <pro2|klassisk> drops the other backend's blocks and sets HELPER_SITE, so
// each tab gets only the code it runs (the new-Pro copy is ~18 % smaller).
// This file as it stands, with HELPER_SITE 'all', is what the tests load.
// The markers must be on lines of their own and never nest; no code outside
// a block may name anything defined inside one.
(() => {
  const HELPER_VERSION = '1.6.0';
  const HELPER_SITE = 'all';
  // When Lovdata has no text of a Storting document, resolve's `stortinget`
  // link points to it on stortinget.no (SKILL.md, Feilhåndtering).
  const STORTINGET_HINT = 'If lovdata_ref.py resolve gave a stortinget link for this reference, '
    + 'Lovdata has no text: give the user that link (do not fetch it) and stop; no search, no Klassisk.';
  if (window.__lp && window.__lp.VERSION === HELPER_VERSION && window.__lp.SITE === HELPER_SITE) return;
  window.__lp = (() => {
    // javascript_tool errors above ~49-50K raw characters ("result exceeds
    // maximum allowed tokens") rather than truncating silently — measured
    // empirically (spikes/README.md #1). 45000 leaves headroom for the
    // tool's own wrapper text and for JSON-escaping expansion of special
    // characters (Norwegian letters, embedded quotes).
    const PAGE_SIZE = 45000;

    // Every function below keeps its whole JSON result under PAGE_SIZE, not
    // just its main text field: newlines and quotes double in size when
    // JSON-escaped, and a big toc or many grep hits add up the same way.
    const jsonLen = (v) => JSON.stringify(v).length;

    // --- meter -----------------------------------------------------------------
    // Counts, per public function, the calls and the characters returned to
    // the conversation (JSON, as javascript_tool sends it), plus every
    // network fetch's time and size. The same meter on both backends, for
    // the default-site comparison (docs/lovdata-pro-default-test.md).
    // __lp.stats() reads it; __lp.stats({ reset: true }) reads and zeroes it.
    const meter = { since: Date.now(), calls: {}, returnedChars: 0, fetches: 0, fetchMs: 0, fetchBytes: 0 };

    function metered(name, fn) {
      return async (...args) => {
        const t0 = Date.now();
        const out = await fn(...args);
        const m = meter.calls[name] || (meter.calls[name] = { n: 0, chars: 0, ms: 0 });
        let len = 0;
        try { len = jsonLen(out === undefined ? null : out); } catch (e) { /* not serialisable */ }
        m.n += 1; m.chars += len; m.ms += Date.now() - t0;
        meter.returnedChars += len;
        return out;
      };
    }

    async function meteredFetch(url, init) {
      const t0 = Date.now();
      const res = await fetch(url, init);
      const text = await res.text();
      meter.fetches += 1; meter.fetchMs += Date.now() - t0; meter.fetchBytes += text.length;
      return { status: res.status, text };
    }

    function stats({ reset = false } = {}) {
      const out = { ...meter, calls: JSON.parse(JSON.stringify(meter.calls)), site: (backend() || {}).kind || null, ms: Date.now() - meter.since };
      if (reset) Object.assign(meter, { since: Date.now(), calls: {}, returnedChars: 0, fetches: 0, fetchMs: 0, fetchBytes: 0 });
      return out;
    }

    // Longest slice of text from `offset` (at most `size` chars) whose JSON
    // encoding fits in `budget`. An escaped char costs at least 2, so cutting
    // the overshoot converges in a few rounds.
    function fitSlice(text, offset, size, budget) {
      let end = Math.min(text.length, offset + size);
      let slice = text.slice(offset, end);
      let over;
      while ((over = jsonLen(slice) - budget) > 0) {
        end -= over;
        slice = text.slice(offset, end);
      }
      return slice;
    }

    // As many toc entries from `start` as fit in `budget`; next is null when
    // the rest of the toc fitted.
    function fitToc(toc, start, budget) {
      const items = [];
      let used = 2;
      for (let k = start; k < toc.length; k++) {
        const len = jsonLen(toc[k]) + 1;
        if (used + len > budget) return { items, next: k };
        items.push(toc[k]);
        used += len;
      }
      return { items, next: null };
    }

    //#site klassisk
    // --- login detection --------------------------------------------------
    // #myPage is present in location.hash in BOTH the logged-in and
    // logged-out states (Lovdata swaps rendered content client-side without
    // changing the hash) — confirmed empirically, spikes/README.md #2. Only
    // document.title distinguishes them: "Min side - Lovdata Pro" vs bare
    // "Lovdata".
    //
    // The title check is only meaningful while the tab shows #myPage. On a
    // reused tab that is parked on a document view, document.title is the
    // document's title, so we fall back to a probe: fetch a small known
    // document and classify the response (real document = logged in, login
    // redirect = logged out). One 42 KB request; result is not cached
    // because the session can expire between turns.
    const PROBE_PATH = 'LGSIV/avgjorelse/lg-2008-135938';
    //#end

    // --- which Lovdata Pro this tab is on ----------------------------------
    // Two backends behind the same functions:
    // - 'klassisk': the GWT app at lovdata.no/pro ("Lovdata Pro Klassisk"
    //   from 2026-11-26), HTML documents and the Hurtigsøk field.
    // - 'pro2': the new Lovdata Pro, an Elm app over a JSON API, at
    //   pro2.lovdata.no (docs/lovdata-pro2.md). Its bundle also names
    //   https://lovdata.no/pro/api as an API base, so after the launch
    //   (2026-11-26) the new app may be served from lovdata.no/pro or another
    //   lovdata.no host. Any lovdata.no page with its Vite bundle
    //   (<script src=".../assets/index-…">) counts as the new Pro, and the API
    //   base is found by asking /ping at each candidate (apiBase()), not
    //   guessed. Klassisk has no such bundle.
    const KLASSISK_URL = 'https://lovdata.no/pro/?forceFullVersion=true';
    const PRO2_URL = 'https://pro2.lovdata.no/';

    function backend() {
      const host = location.hostname;
      if (!host) return { kind: 'klassisk' }; // unit-test stubs
      if (host !== 'lovdata.no' && !host.endsWith('.lovdata.no')) return null;
      const vite = document.querySelector && document.querySelector('script[src*="/assets/index-"]');
      if (host === 'pro2.lovdata.no' || vite) {
        const origin = location.origin;
        const underPro = /^\/pro(\/|$)/.test(location.pathname || '');
        return { kind: 'pro2', apis: underPro ? [`${origin}/pro/api`, `${origin}/api`] : [`${origin}/api`, `${origin}/pro/api`] };
      }
      return host === 'lovdata.no' ? { kind: 'klassisk' } : null;
    }

    //#site pro2
    // The first candidate whose /ping answers "Pong" (pro2's health check),
    // remembered for the tab; with no answer, the first candidate.
    let apiBaseCache = null;
    async function apiBase() {
      const { apis } = backend();
      if (apiBaseCache && apis.includes(apiBaseCache)) return apiBaseCache;
      if (apis.length > 1) {
        for (const base of apis) {
          try {
            const r = await meteredFetch(`${base}/ping`, { credentials: 'include' });
            if (r.status === 200 && /^\s*pong\s*$/i.test(r.text)) { apiBaseCache = base; return base; }
          } catch (e) { /* next candidate */ }
        }
      }
      apiBaseCache = apis[0];
      return apiBaseCache;
    }
    //#end

    // Also refuses a copy made for the other backend (paste_site.py).
    function wrongSite() {
      const b = backend();
      if (!b) {
        return { error: 'wrong_site', host: location.hostname,
                 detail: `this helper works on Lovdata Pro (${PRO2_URL}) or Lovdata Pro Klassisk (${KLASSISK_URL}); navigate the tab there and paste the helper again` };
      }
      if (HELPER_SITE !== 'all' && b.kind !== HELPER_SITE) {
        return { error: 'wrong_site', host: location.hostname, site: b.kind, pasted: HELPER_SITE,
                 detail: `this tab is on ${b.kind === 'pro2' ? 'the new Lovdata Pro' : 'Lovdata Pro Klassisk'} but the pasted copy is for ${HELPER_SITE}: run paste_site.py ${b.kind} and paste that copy` };
      }
      return null;
    }

    const isPro2 = () => { const b = backend(); return !!b && b.kind === 'pro2'; };

    //#site pro2
    // --- pro2: JSON API -----------------------------------------------------
    // Read-only calls only: auth/user, checkDocument, references,
    // documentContent, documentMeta and search. Never breadcrumbs (that
    // writes the user's Smulesti) and never Lovdata's KI services
    // (ai-search, ai-chat, reference-preview): their rules forbid automated
    // queries (docs/lovdata-pro-terms.md).
    async function api(path, init) {
      try {
        const res = await meteredFetch(`${await apiBase()}/${path}`, { credentials: 'include', ...init });
        const { text } = res;
        let json = null;
        try { json = JSON.parse(text); } catch (e) { /* not JSON */ }
        return { status: res.status, json };
      } catch (e) {
        return { status: 0, json: null, fetchError: String(e && e.message || e) };
      }
    }

    const encPath = (p) => p.split('/').map(encodeURIComponent).join('/');
    // A historical version (base HIST) carries its date apart from the id:
    // {base: 'HIST', id: '2005-06-17-62', historicDateString: '20190101'} is
    // HIST/lov/2005-06-17-62-20190101.
    const uriPath = (u) => [u.base, u.type, u.historicDateString ? `${u.id}-${u.historicDateString}` : u.id].join('/');
    const isBase = (s) => /^[A-Z0-9]+$/.test(s);
    const denied = (status) => status === 401 || status === 403;

    async function pro2IsLoggedIn() {
      const r = await api('auth/user?frontendVersion=lovdata-pro-skill');
      if (r.fetchError) return { loggedIn: false, source: 'api', site: 'pro2', error: 'cors', detail: r.fetchError };
      // Only the yes/no leaves the tab: the reply also carries the user's
      // name and e-mail.
      if (r.status === 200 && r.json && r.json.userID != null) return { loggedIn: true, source: 'api', site: 'pro2' };
      return { loggedIn: false, source: 'api', site: 'pro2', detail: `auth/user returned ${r.status}` };
    }

    // Finds the document for a list of candidates. A full path
    // (BASE/type/id) goes to checkDocument, which also answers RedirectTo
    // for the wrong collection (HRSTR for an HRSIV case). A short form
    // without the collection (avgjorelse/rt-2000-1811, the form Lovdata's
    // own links use) goes to references, which resolves Rt./RG citations
    // to the underlying judgment; a full path that checkDocument does not
    // know is retried there too.
    // An answer that says nothing about the document: overload, a server
    // error, or a page instead of data (an expired session).
    const failed = (r, tried) => ({
      error: r.status === 200 ? 'unexpected_reply' : `http_${r.status}`,
      detail: `Lovdata did not answer as expected (${tried[tried.length - 1]}, status ${r.status}). This does not mean that the document is missing: `
        + 'wait a little, check isLoggedIn(), and try once more',
    });

    async function pro2Locate(candidates) {
      let noText = null; // MissingJSON or StaticFile: a later candidate may have the text
      const tried = [];
      const shorts = [];
      for (const c of candidates) {
        const parts = String(c).split('/').filter(Boolean);
        if (parts.length >= 3 && isBase(parts[0])) {
          const path = parts.slice(0, 3).join('/');
          tried.push(`checkDocument ${path}`);
          const r = await api('checkDocument/' + encPath(path));
          if (r.fetchError) return { error: 'cors', detail: r.fetchError };
          if (denied(r.status)) return { error: 'not_logged_in' };
          if (![200, 400, 404].includes(r.status)) return failed(r, tried);
          const t = r.json && r.json.type;
          if (r.status === 200 && typeof t !== 'string') return failed(r, tried);
          if (t === 'Success') return { path, part: parts.slice(3).join('/') || null };
          if (t === 'RedirectTo' && r.json.documentURI) return { path: uriPath(r.json.documentURI), part: r.json.documentURI.part || null, redirectedFrom: path };
          if (t === 'StaticFile') noText = noText || { error: 'static_file', detail: `${path} is a static file in Lovdata Pro, not a text document`, file: r.json.url || null, fileType: r.json.fileType || null };
          if (t === 'MissingJSON') noText = noText || { error: 'missing_json', detail: `${path} has no text version in the new Lovdata Pro; try Lovdata Pro Klassisk (${KLASSISK_URL}). ${STORTINGET_HINT}`, proURL: r.json.proURL || null };
          if (t === 'StaticFile' || t === 'MissingJSON') continue;
          shorts.push(parts.slice(1).join('/'));
        } else if (parts.length >= 2) {
          shorts.push(parts.join('/'));
        }
      }
      for (const s of noText ? [] : new Set(shorts)) {
        tried.push(`references ${s}`);
        const r = await api('references/' + encPath(s));
        if (r.fetchError) return { error: 'cors', detail: r.fetchError };
        if (denied(r.status)) return { error: 'not_logged_in' };
        if (![200, 400, 404].includes(r.status) || (r.status === 200 && !Array.isArray(r.json))) return failed(r, tried);
        const hits = Array.isArray(r.json) ? r.json.filter(h => h && h.documentURI) : [];
        if (hits.length) {
          // Grunnloven: the reference lists the Nynorsk text (-nn, history
          // from 2014 only) before the one without a suffix. Unless -nn was
          // asked for, take the latter; the other stays in alternatives.
          const nn = /^(.+)-nn$/.exec(hits[0].documentURI.id || '');
          if (nn && !/-nn(?:\/|$)/.test(s)) {
            const k = hits.findIndex(h => h.documentURI.id === nn[1] && h.documentURI.base === hits[0].documentURI.base);
            if (k > 0) hits.unshift(...hits.splice(k, 1));
          }
          const u = hits[0].documentURI;
          const out = { path: uriPath(u), part: u.part || null, via: `references ${s}` };
          if (hits.length > 1) out.alternatives = hits.slice(1, 6).map(h => uriPath(h.documentURI));
          return out;
        }
      }
      return noText || { error: 'not_found', detail: `tried: ${tried.join('; ')}. ${STORTINGET_HINT}` };
    }

    // documentContent is JSON-ML: an element is [tag, {attrs}, [children]],
    // a child a string or an element. It is rebuilt as DOM nodes in an inert
    // document (nothing loads, no scripts run), so toText(), buildToc() and
    // section() read it exactly as they read a Klassisk page.
    const isEl = (n) => Array.isArray(n) && n.length === 3 && typeof n[0] === 'string'
      && !!n[1] && typeof n[1] === 'object' && !Array.isArray(n[1]) && Array.isArray(n[2]);

    function jsonmlToDom(doc, node) {
      if (typeof node === 'string') return doc.createTextNode(node);
      if (!isEl(node)) return null;
      const [tag, attrs, kids] = node;
      let el;
      try { el = doc.createElement(tag); } catch (e) { el = doc.createElement('span'); }
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || typeof v === 'object') continue;
        try { el.setAttribute(k, String(v)); } catch (e) { /* attribute name the DOM refuses */ }
      }
      for (const c of kids) {
        const n = jsonmlToDom(doc, c);
        if (n) el.appendChild(n);
      }
      return el;
    }

    // Header field labels as the page shows them, for a <dt> that comes
    // without text (the JSON's own <dt> text wins when there is some).
    const PRO2_META_LABELS = {
      court: 'Instans', dateVerdictPublished: 'Avsagt', publishedLovdata: 'Publisert (Lovdata)', caseNumber: 'Saksnummer',
      keywords: 'Stikkord', summary: 'Sammendrag', proceedings: 'Saksgang', parties: 'Parter', membersOfTheCourt: 'Rettsmedlemmer',
      dateLastUpdated: 'Sist oppdatert', quotedlegislation: 'Sitert regelverk', caseID: 'Dokumentnummer', title: 'Tittel',
      advised: 'Tilrådet', ministry: 'Departement', numberOfPages: 'Antall sider', note: 'Merknad', titleShort: 'Korttittel',
      changestodocuments: 'Foreslåtte endringer', documenttype: 'Dokumenttype', nemndMembers: 'Nemndsmedlemmer',
      ombudsman: 'Sivilombud', a11yStatus: 'Tilgjengelighetsstatus', legalArea: 'Rettsområde', subunit: 'Etat',
      dateInForce: 'I kraft fra', stortingspresident: 'Stortingspresident', eeaReferences: 'EU/EØS-henvisning',
      legacyID: 'Datokode', advisedAction: 'Tilrådning', publishedIn: 'Publisert i',
      lastChangeInForce: 'Ikrafttredelse av siste endring', lastChangedBy: 'Sist endret ved', changesToDocuments: 'Endrer',
      appliesTo: 'Gjelder for', basedOn: 'Hjemmel', dateOfPublication: 'Kunngjort', lastupdated: 'Siste rettelse',
      journalNumber: 'Journalnummer', eli: 'European Legislative Identifier',
    };

    // A record without text in the new Pro can still point somewhere:
    // documentMeta.externalVersions to the original PDF (recent
    // Stortingsdokumenter, SDOK), documentMeta.publication to the
    // publication that holds the text (Kommissariske Høyesterett: Retstidende).
    // The PDF link is relative (static/SDOK/….pdf) and served under the API
    // base; the shape around it is not documented, so any string that looks
    // like one is taken.
    function findStaticPdf(v, depth = 0) {
      if (depth > 4 || v == null) return null;
      if (typeof v === 'string') return /^\/?(?:api\/)?static\/\S+\.pdf$/i.test(v) ? v : null;
      if (typeof v !== 'object') return null;
      for (const x of Object.values(v)) { const f = findStaticPdf(x, depth + 1); if (f) return f; }
      return null;
    }

    async function pro2Pointers(m) {
      const out = {};
      const pdf = findStaticPdf(m.externalVersions);
      if (pdf) out.originalFile = `${await apiBase()}/${pdf.replace(/^\/?(?:api\/)?/, '')}`;
      if (m.publication && typeof m.publication.url === 'string') out.publication = m.publication.url;
      return out;
    }

    function pro2Metadata(header) {
      const meta = {};
      if (!header) return meta;
      for (const dt of header.querySelectorAll('dt')) {
        const dd = dt.nextElementSibling;
        if (!dd || dd.tagName.toLowerCase() !== 'dd') continue;
        const cls = String(dt.getAttribute('class') || '').split(/\s+/)[0];
        // Lovdata's own <dt> text can carry a soft hyphen ("Dokument-
        // nummer" with U+00AD): a key, not source text, so it goes.
        const key = inlineText(dt).split(String.fromCharCode(0xad)).join('').replace(/\s+/g, ' ').replace(/:$/, '').trim() || PRO2_META_LABELS[cls] || cls;
        const items = Array.from(dd.querySelectorAll('li')).filter((li) => !li.querySelector('li'));
        const val = items.length ? items.map((li) => inlineText(li)).filter(Boolean).join('\n') : inlineText(dd);
        if (key && val) meta[key] = val;
      }
      return meta;
    }

    async function pro2Load(candidates) {
      const loc = await pro2Locate(candidates);
      if (loc.error) return loc;
      const { path } = loc;
      if (/^HIST\//.test(loc.redirectedFrom || '') && !path.startsWith('HIST/')) {
        return { error: 'no_such_version', detail: `${loc.redirectedFrom} does not exist (Pro redirects to ${path}, the current text): find the version with versions(path, { asOf })` };
      }
      if (cache[path] && !cache[path].titleMissing) return describe(path, cache[path], loc);
      const [content, metaRes] = await Promise.all([
        api('documentContent/' + encPath(path)),
        api('documentMeta/' + encPath(path)),
      ]);
      if (content.fetchError) return { error: 'cors', detail: content.fetchError };
      if (denied(content.status)) return { error: 'not_logged_in' };
      if (content.status === 404) return { error: 'not_found', detail: `${path}: no document content (Karnov comments and other non-document records have none)` };
      if (content.status !== 200 || !content.json) return { error: `http_${content.status}`, detail: `documentContent ${path}` };
      const c = content.json;
      if (c.version !== 1 && c.version !== 2) return { error: 'unsupported_format', detail: `documentContent version ${c.version} for ${path}; the helper knows versions 1 and 2` };
      const doc = new DOMParser().parseFromString('<!doctype html><html><body></body></html>', 'text/html');
      const body = doc.createElement('div');
      body.id = 'documentBody';
      if (!Array.isArray(c.mainTags)) return { error: 'unsupported_format', detail: `documentContent of ${path} has no mainTags list: Lovdata may have changed the format. Say so; it does not mean that there is no text` };
      const main = isEl(c.mainTags) ? [c.mainTags] : (Array.isArray(c.mainTags) ? c.mainTags : []);
      for (const n of main) { const el = jsonmlToDom(doc, n); if (el) body.appendChild(el); }
      doc.body.appendChild(body);
      const header = jsonmlToDom(doc, c.header);
      const m = metaRes.status === 200 && metaRes.json ? metaRes.json : {};
      const title = m.title || m.shortTitle || path;
      const metadata = pro2Metadata(header);
      const toc = buildToc(body);
      const fullText = toText(body);
      const pointers = fullText.length < 200 ? await pro2Pointers(m) : {};
      cache[path] = { doc, body, title, metadata, toc, fullText, site: 'pro2', ...pointers };
      if (metaRes.status !== 200) cache[path].titleMissing = true;
      return describe(path, cache[path], loc);
    }

    // POST /api/search ranks by relevance only when asked to: without
    // sortField/sortOrder an exact reference comes behind Karnov comments.
    // filterBases takes Lovdata's collection or group codes (HRA = all
    // Høyesterett, AVG = all court decisions, LBSIV, NOU, PROP, INNST …).
    // Karnov comments (base COMMENT) and literature are dropped: they are
    // not documents by public bodies, the skill's scope under the terms.
    // sort 'date' is newest first (sortField "date"; "isoDate" and
    // "dateVerdictPublished" answer 422, measured 2026-11-26). offset counts
    // the server's rows; one request returns one page of them (its size is
    // the server's), so nextOffset is where the rows this reply used end
    // and search(…, {offset: nextOffset}) continues without duplicates.
    const SEARCH_SORTS = { relevance: 'relevance', date: 'date' };
    async function pro2Search(query, n, bases, { sort = 'relevance', offset = 0 } = {}) {
      if (!SEARCH_SORTS[sort]) return { error: 'bad_sort', detail: `sort must be ${Object.keys(SEARCH_SORTS).join(' or ')}` };
      offset = Math.max(0, offset | 0);
      if (typeof bases === 'string') bases = [bases];
      const body = { offset, term: query, sortField: SEARCH_SORTS[sort], sortOrder: 'desc', filterBases: bases || [] };
      const r = await api('search?minimal=true', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
      if (r.fetchError) return { error: 'cors', detail: r.fetchError };
      if (denied(r.status)) return { error: 'not_logged_in' };
      if (r.status !== 200 || !r.json) return { error: `http_${r.status}`, detail: 'search' };
      const results = [];
      if (!Array.isArray(r.json.results) && r.json.totalHits !== 0) return { error: 'unexpected_reply', detail: 'search answered without a list of results: this does not mean that there are no hits' };
      const rows = r.json.results || [];
      let used = 0;
      for (const h of rows) {
        used += 1;
        const u = h.documentURI;
        if (!u || u.base === 'COMMENT' || /^(karnov|litteratur)$/.test(u.type)) continue;
        const hit = { path: uriPath(u), title: (h.documentTitles && h.documentTitles.title) || undefined, date: h.isoDate || undefined };
        // Register and list entries (PUBG, SPHPM, FKU lists) have no type
        // and cannot be opened: say so rather than let load() fail on them.
        if (!u.type || u.type === 'null') { hit.path = [u.base, 'null', u.id].join('/'); hit.noDocument = true; }
        // REPEALED, ORIGINALLY_PROMULGATED (Lovtidend), NOT_IN_FORCE …
        const status = (h.documentSummary && h.documentSummary.documentStatus) || h.documentStatus;
        if (status) hit.status = status;
        // The title of a decision or statement is often just its id
        // (JDLOV, SOMB, KOFA); documentSummary.keywords is the one-line
        // subject (the record's Stikkord), filled in every row measured
        // 2026-11-27, ~70-180 chars.
        const subject = h.documentSummary && h.documentSummary.keywords;
        if (typeof subject === 'string' && subject.trim()) hit.subject = subject.replace(/\s+/g, ' ').trim();
        hit.row = used;
        results.push(hit);
        if (results.length >= n) break;
      }
      const out = { query, site: 'pro2', filterBases: body.filterBases, sort, offset, totalHits: r.json.totalHits };
      // Many hits with subjects can pass PAGE_SIZE: keep what fits and let
      // nextOffset continue after the last hit kept.
      const { items } = fitList(results, PAGE_SIZE - 500 - jsonLen(out));
      const end = offset + (items.length === results.length ? used : (items.length ? items[items.length - 1].row : 0));
      out.results = items.map(({ row, ...hit }) => hit);
      if (items.length < results.length) out.truncated = true;
      if (rows.length && (r.json.totalHits == null || end < r.json.totalHits)) out.nextOffset = end;
      return out;
    }

    // --- pro2: versions and backlinks of laws and regulations ---------------
    // A consolidated law or regulation (NL, NLO, SF, SFO, LF, LFO …) keeps
    // its earlier versions in base HIST, at HIST/<type>/<id>-<YYYYMMDD>, the
    // date the version took effect. backLinks/historisk lists them with the
    // current text last; paragraphHistory lists only the versions where one
    // § changed. The server has no "as at date": checkDocument sends any
    // date that is not a version date to the current text. So asOf picks the
    // last version that took effect on or before the date.
    // As many list entries as fit in budget (JSON characters).
    function fitList(list, budget) {
      const items = [];
      let used = 2;
      for (const e of list) {
        const l = jsonLen(e) + 1;
        if (used + l > budget) break;
        items.push(e); used += l;
      }
      return { items, next: items.length < list.length ? items.length : null };
    }

    const ymd = (s) => String(s || '').replace(/[^0-9]/g, '').slice(0, 8);

    // YYYY-MM-DD, a date that exists; "31.12.2019" as digits would sort after
    // every version and give the current law.
    function isIsoDate(s) {
      const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s));
      if (!m) return false;
      const d = new Date(`${s}T00:00:00Z`);
      return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === String(s);
    }

    function uriOf(o) {
      if (!o || typeof o !== 'object') return null;
      for (const k of ['documentURI', 'documentParagraphURI', 'documentReference']) {
        const u = o[k];
        if (u && typeof u === 'object' && u.base && u.id) return u;
      }
      return o.base && o.id && typeof o.base === 'string' && o.type ? o : null;
    }

    function collectLinked(v, out, depth = 0) {
      if (depth > 5 || !v || typeof v !== 'object') return;
      if (Array.isArray(v)) { for (const x of v) collectLinked(x, out, depth + 1); return; }
      const u = uriOf(v);
      if (u && u !== v) {
        const titles = v.documentSummary && v.documentSummary.titles;
        out.push({
          path: uriPath(u),
          title: v.title || (v.documentTitles && v.documentTitles.title) || (titles && (titles.title || titles.shortTitle)) || undefined,
          date: v.isoDate || undefined,
          part: u.part || undefined,
          historicDate: u.historicDateString || undefined,
        });
        return;
      }
      for (const x of Object.values(v)) collectLinked(x, out, depth + 1);
    }

    async function pro2DocPath(path) {
      const loc = await pro2Locate([path]);
      return loc.error ? loc : { path: loc.path };
    }

    async function versions(path, { asOf = null, part = null } = {}) {
      if (!isPro2()) return { error: 'pro2_only', detail: `versions are read from the new Lovdata Pro (${PRO2_URL})` };
      if (asOf && !isIsoDate(asOf)) return { error: 'bad_date', detail: `asOf must be an existing date as YYYY-MM-DD, got ${asOf}` };
      // Lovdata's id has no spaces: "§ 14-9" is §14-9.
      if (part) part = String(part).replace(/\s+/g, '').replace(/^(?=\d)/, '§');
      const doc = await pro2DocPath(path);
      if (doc.error) return doc;
      const r = part
        ? await api(`paragraphHistory?dokID=${encodeURIComponent(doc.path)}&partID=${encodeURIComponent(part)}`)
        : await api('backLinks/historisk/' + encPath(doc.path));
      if (r.fetchError) return { error: 'cors', detail: r.fetchError };
      if (denied(r.status)) return { error: 'not_logged_in' };
      if (r.status !== 200 || !r.json) return { error: `http_${r.status}`, detail: part ? 'paragraphHistory' : 'backLinks/historisk' };
      const found = [];
      collectLinked(part ? r.json.versions : r.json, found);
      const list = found.map(e => ({
        path: e.path,
        from: ymd(e.historicDate || e.date) || null,
        current: !e.path.startsWith('HIST/'),
      }));
      // Oldest first, the current text last (its start date is not always given).
      list.sort((a, b) => (a.current - b.current) || String(a.from).localeCompare(String(b.from)));
      const out = { path: doc.path, part: part || undefined, count: list.length };
      if (part && !list.length) {
        out.note = `no versions for ${part}: either it has no recorded changes in Pro or there is no such § in this text; check the id in the text`;
      }
      if (asOf) {
        const d = ymd(asOf);
        const cur = list.find(e => e.current) || { path: doc.path, from: null, current: true };
        const hist = list.filter(e => !e.current);
        const before = hist.filter(e => e.from && e.from <= d);
        if (cur.from && cur.from <= d) {
          out.asOf = cur;
        } else if (!hist.length) {
          out.asOf = cur;
          out.checkCurrent = 'Pro has no earlier versions of this text: the current (or last) text is the only one; check its history notes before relying on it for that date';
        } else if (!before.length) {
          return { ...out, error: 'before_first_version', detail: `no version of ${doc.path} in Pro took effect on or before ${asOf}`, versions: list.slice(0, 5) };
        } else {
          out.asOf = before[before.length - 1];
          if (out.asOf === hist[hist.length - 1] && !cur.from) {
            out.checkCurrent = 'the date is after the last historical version and the start date of the current text is not given: the current text may already have applied then; compare the two';
          }
        }
      }
      // The law's list can lack a date one § has in paragraphHistory:
      // arbeidsmiljøloven § 12-5 changed on 2007-06-15, but the law has no
      // version between 20070301 and 20070701 (2026-12-25).
      if (out.asOf && !part) {
        out.checkSection = 'the list of whole-law versions can lack a change to a single §: before quoting a §, ask again with part';
      }
      // A long history (folketrygdloven has 167 versions) still fits: each
      // entry is ~70 characters.
      const { items, next } = fitList(list, PAGE_SIZE - 500 - jsonLen(out));
      out.versions = items;
      if (next !== null) out.truncated = true;
      return out;
    }

    // Lists that hang off a law in the new Pro. Only these kinds: the
    // others (litteratur, tariff, henvisninger) lead to material outside
    // the skill's scope or have not been mapped.
    const BACKLINK_KINDS = ['historisk', 'endringslover', 'lovspeil'];

    async function backlinks(path, kind, n = 50) {
      if (!isPro2()) return { error: 'pro2_only', detail: `backlinks are read from the new Lovdata Pro (${PRO2_URL})` };
      if (!BACKLINK_KINDS.includes(kind)) return { error: 'unsupported_kind', detail: `kind must be one of ${BACKLINK_KINDS.join(', ')}` };
      const doc = await pro2DocPath(path);
      if (doc.error) return doc;
      const r = await api(`backLinks/${kind}/` + encPath(doc.path));
      if (r.fetchError) return { error: 'cors', detail: r.fetchError };
      if (denied(r.status)) return { error: 'not_logged_in' };
      if (r.status !== 200 || !r.json) return { error: `http_${r.status}`, detail: `backLinks/${kind}` };
      const found = [];
      collectLinked(r.json, found);
      const seen = new Set();
      const all = found.filter(e => !seen.has(e.path + (e.part || '')) && seen.add(e.path + (e.part || '')));
      const out = { path: doc.path, kind, total: r.json.totalCount != null ? r.json.totalCount : all.length };
      if (r.json.truncated) out.serverTruncated = true;
      const { items } = fitList(all.slice(0, n), PAGE_SIZE - 500 - jsonLen(out));
      out.results = items;
      if (all.length > items.length) out.more = all.length - items.length;
      return out;
    }
    //#end

    async function isLoggedIn({ probe = true } = {}) {
      const wrong = wrongSite();
      if (wrong) return { loggedIn: false, ...wrong };
      //#site pro2
      if (isPro2()) return pro2IsLoggedIn();
      //#end
      //#site klassisk
      const hash = location.hash;
      const title = document.title;
      if (/Min side/i.test(title)) return { loggedIn: true, source: 'title', hash, title };
      if (/^\s*Lovdata\s*$/i.test(title) && /#myPage/.test(hash)) {
        return { loggedIn: false, source: 'title', hash, title };
      }
      if (!probe) return { loggedIn: false, source: 'title', hash, title, detail: 'not on #myPage; pass {probe:true} or navigate to https://lovdata.no/pro/#myPage' };
      const { status, html, fetchError } = await fetchHtml(docUrl(PROBE_PATH));
      if (fetchError) return { loggedIn: false, source: 'probe', hash, title, error: 'cors', detail: fetchError };
      if (status === 200 && looksLikeRealDoc(html)) return { loggedIn: true, source: 'probe', hash, title };
      if (status === 200 && isLoginPage(html)) return { loggedIn: false, source: 'probe', hash, title };
      return { loggedIn: false, source: 'probe', hash, title, detail: `probe returned status ${status}, ${html.length} bytes` };
      //#end
    }

    //#site klassisk
    // --- fetch + path helpers ----------------------------------------------

    function docUrl(path) {
      return `https://lovdata.no/pro/document/${path}/*`;
    }

    async function fetchHtml(url) {
      try {
        const res = await meteredFetch(url, { credentials: 'include' });
        return { status: res.status, html: res.text };
      } catch (e) {
        return { status: 0, html: '', fetchError: String(e && e.message || e) };
      }
    }

    const NOT_FOUND_TITLE = /feilmelding/i;
    const REDIRECT_STUB_TITLE = /^\s*LovdataPro\s*$/i;
    const JS_REQUIRED_FRAGMENT = 'Javascript aktivert';

    function looksLikeRealDoc(html) {
      const m = html.match(/<title>([^<]+)<\/title>/);
      const title = (m ? m[1] : '').trim();
      if (NOT_FOUND_TITLE.test(title)) return false;
      if (REDIRECT_STUB_TITLE.test(title)) return false;
      // Every rendered Pro document carries one of these containers (see
      // references/lovdata-pro-mapping.md). A small page without either is
      // some shell/landing page, not a document.
      const hasDocContainer = /id="(documentBody|lovdataDocument)"/.test(html);
      if (!hasDocContainer && html.length < 5000) return false;
      if (!hasDocContainer && html.length < 20000) return false;
      return true;
    }

    function isCollectionMismatch(html) {
      return html.includes(JS_REQUIRED_FRAGMENT) && html.length < 500;
    }

    function isLoginPage(html) {
      // A logged-out session gets redirected to a login/SSO page rather
      // than the document. Distinct from collection-mismatch and
      // not-found: neither of those mention innlogging.
      return /logg inn|innlogging|feide|sign in/i.test(html) && html.length < 20000
        && !looksLikeRealDoc(html);
    }

    function swapSivStr(path) {
      const parts = path.split('/');
      if (parts.length < 2) return null;
      const collection = parts[0];
      if (collection.endsWith('SIV')) return collection.slice(0, -3) + 'STR/' + parts.slice(1).join('/');
      if (collection.endsWith('STR')) return collection.slice(0, -3) + 'SIV/' + parts.slice(1).join('/');
      return null;
    }

    async function tryPaths(paths) {
      const wrong = wrongSite();
      if (wrong) return wrong;
      const queue = [...paths];
      const seen = new Set(paths);
      for (let i = 0; i < queue.length; i++) {
        const path = queue[i];
        const { status, html, fetchError } = await fetchHtml(docUrl(path));
        if (fetchError) return { error: 'cors', detail: fetchError };
        if (status === 200 && isLoginPage(html)) return { error: 'not_logged_in' };
        if (status === 401 || status === 403) return { error: 'not_logged_in' };
        if (status === 429 || status >= 500) {
          return { error: `http_${status}`, detail: `Lovdata answered ${status} for ${path}. This does not mean that the document is missing: wait a little and try once more` };
        }
        if (status === 200 && looksLikeRealDoc(html)) return { path, html };
        if (isCollectionMismatch(html)) {
          const alt = swapSivStr(path);
          if (alt && !seen.has(alt)) { seen.add(alt); queue.push(alt); }
        }
      }
      return { error: 'not_found', detail: `tried: ${queue.join(', ')}. ${STORTINGET_HINT}` };
    }

    // --- HTML -> text --------------------------------------------------------

    const NOISE_SELECTORS = '.documentButtonsBar, #textNotes, .commentBubble, .shareLinkButton, .writeNoteButton, script, style';

    function stripNoise(root) {
      root.querySelectorAll(NOISE_SELECTORS).forEach(el => el.remove());
    }

    function documentBody(doc) {
      // #documentBody is the content-only container (see references/lovdata-
      // pro-mapping.md — "DOM — extracting the document body"). This must
      // NOT resolve to #lovdataDocument, which also wraps the separate
      // #documentMeta sidebar/table — including it would leak metadata rows
      // into every section()/page()/grep() call on the body text.
      return doc.querySelector('#documentBody') || doc.querySelector('#lovdataDocument') || doc.body;
    }
    //#end

    // --- source text (canonical copy: shared/source-text/source_text.js) ---
    // The JavaScript side of shared/source-text/source_text.py, embedded as is
    // in the browser helpers (tests/source-text/test_source_text.js checks the
    // copies and that both give the same results). Emphasis placeholders
    // around <i>/<em> and <b>/<strong> text become *italic* and **bold** in
    // stFinish(); stSuperscript() writes m², 10⁻¹ or ^text^; stMarkLists()
    // writes the numbers the browser draws for an <ol>; ST_SPACES are the
    // non-breaking spaces that become plain spaces; stFold() is the text as
    // search matches it.
    const ST_EM = String.fromCharCode(2); const ST_EM_END = String.fromCharCode(3);
    const ST_STRONG = String.fromCharCode(4); const ST_STRONG_END = String.fromCharCode(5);
    const ST_MARKERS = ST_EM + ST_EM_END + ST_STRONG + ST_STRONG_END;
    const ST_WS = ' \t\r\f\v';
    const ST_SPACES = new RegExp('[' + String.fromCharCode(0xa0, 0x202f) + ']', 'g');
    const ST_SUP = new Map(Array.from('0123456789+-−=()', (c, k) => [c, '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾'[k]]));
    const ST_EMPHASIS = { i: [ST_EM, ST_EM_END], em: [ST_EM, ST_EM_END], b: [ST_STRONG, ST_STRONG_END], strong: [ST_STRONG, ST_STRONG_END] };

    // clean_controls() in source_text.py: stray control characters would be
    // taken for the placeholders; U+0002 between letters is a lost hyphen.
    function stCleanControls(html) {
      return html.replace(/(?<=\p{L})\x02(?=\p{L})/gu, '-').replace(/[\x00-\x08\x0e-\x1f]/g, '');
    }

    function stMarkEmphasis(html) {
      return stCleanControls(html).replace(/<[^>]*>/g, (tag) => {
        const e = /^<(\/?)(i|em|b|strong)(?:\s[^>]*)?>$/i.exec(tag);
        return e ? ST_EMPHASIS[e[2].toLowerCase()][e[1] ? 1 : 0] : tag;
      });
    }

    function stFinish(text) {
      if (!Array.from(ST_MARKERS).some((c) => text.includes(c))) return text;
      const out = []; const opened = []; let ws = [];
      let italic = 0; let bold = 0;
      const closeTo = (target) => {
        let keep = 0;
        while (keep < opened.length && target.has(opened[keep])) keep += 1;
        for (let k = opened.length - 1; k >= keep; k -= 1) out.push(opened[k]);
        opened.length = keep;
      };
      for (const c of text) {
        if (c === ST_EM) { italic += 1; continue; }
        if (c === ST_EM_END) { italic = Math.max(0, italic - 1); continue; }
        if (c === ST_STRONG) { bold += 1; continue; }
        if (c === ST_STRONG_END) { bold = Math.max(0, bold - 1); continue; }
        if (c === '\n') { closeTo(new Set()); out.push(...ws); ws = []; out.push(c); continue; }
        if (ST_WS.includes(c)) { ws.push(c); continue; }
        const target = new Set();
        if (bold > 0) target.add('**');
        if (italic > 0) target.add('*');
        closeTo(target);
        out.push(...ws); ws = [];
        for (const mark of ['**', '*']) {
          if (target.has(mark) && !opened.includes(mark)) { out.push(mark); opened.push(mark); }
        }
        out.push(c);
      }
      closeTo(new Set());
      out.push(...ws);
      return out.join('');
    }

    function stPlain(text) {
      return Array.from(text).filter((c) => !ST_MARKERS.includes(c)).join('');
    }

    function stSuperscript(text) {
      const core = text.replace(/^[ \t\r\f\v\n]+|[ \t\r\f\v\n]+$/g, '');
      if (!core) return text;
      const at = text.indexOf(core);
      const lead = text.slice(0, at); const trail = text.slice(at + core.length);
      if (Array.from(core).every((c) => ST_SUP.has(c))) return lead + Array.from(core, (c) => ST_SUP.get(c)).join('') + trail;
      return `${lead}^${core}^${trail}`;
    }

    const ST_ROMAN = [[1000, 'M'], [900, 'CM'], [500, 'D'], [400, 'CD'], [100, 'C'], [90, 'XC'],
      [50, 'L'], [40, 'XL'], [10, 'X'], [9, 'IX'], [5, 'V'], [4, 'IV'], [1, 'I']];
    const ST_STYLE_KIND = { 'lower-alpha': 'a', 'lower-latin': 'a', 'upper-alpha': 'A', 'upper-latin': 'A', 'lower-roman': 'i', 'upper-roman': 'I', decimal: '1' };

    function stListLabel(n, kind) {
      if (n < 1) return String(n);
      if (kind === 'I' || kind === 'i') {
        let out = '';
        for (const [value, numeral] of ST_ROMAN) {
          while (n >= value) { out += numeral; n -= value; }
        }
        return kind === 'I' ? out : out.toLowerCase();
      }
      if (kind === 'A' || kind === 'a') {
        let out = '';
        while (n > 0) {
          const r = (n - 1) % 26;
          n = Math.floor((n - 1) / 26);
          out = String.fromCharCode(kind.charCodeAt(0) + r) + out;
        }
        return out;
      }
      return String(n);
    }

    function stAttr(attrs, name) {
      const m = new RegExp('(?:^|[\\s"\'])' + name + '\\s*=\\s*(?:"([^"]*)"|\'([^\']*)\'|([^\\s"\'>]+))', 'i').exec(attrs);
      return m ? (m[1] || m[2] || m[3] || '').trim() : '';
    }

    function stListStyle(attrs) {
      const m = /list-style(?:-type)?\s*:\s*([^;]+)/i.exec(stAttr(attrs, 'style'));
      const words = m ? m[1].toLowerCase().trim().split(/\s+/) : [];
      const known = words.find((w) => ST_STYLE_KIND[w]);
      return known ? ST_STYLE_KIND[known] : (words.includes('none') ? 'none' : '');
    }

    function stOlKind(attrs) {
      const style = stListStyle(attrs);
      if (style && style !== 'none') return style;
      const kind = stAttr(attrs, 'type');
      return ['a', 'A', 'i', 'I', '1'].includes(kind) ? kind : '1';
    }

    function stMarkLists(html, bullet = '- ') {
      const stack = [];
      return html.replace(/<!--[\s\S]*?-->|<(\/?)(ol|ul|li)\b([^>]*)>/gi, (tag, closing, name, attrs) => {
        if (!name) return tag; // a comment
        name = name.toLowerCase();
        if (name === 'ol' || name === 'ul') {
          if (closing) stack.pop();
          else {
            const hidden = stListStyle(attrs) === 'none';
            const start = /^-?\d+/.exec(stAttr(attrs, 'start'));
            if (name === 'ul') stack.push(hidden ? ['', 0, true] : null);
            else stack.push([stOlKind(attrs), start ? Number(start[0]) : 1, hidden]);
          }
          return tag;
        }
        if (closing) return tag;
        const top = stack.length ? stack[stack.length - 1] : null;
        if (!top) return tag + '\n' + bullet;
        const value = /^-?\d+/.exec(stAttr(attrs, 'value'));
        if (value) top[1] = Number(value[0]);
        const own = stListStyle(attrs);
        const label = stListLabel(top[1], (own && own !== 'none') || stAttr(attrs, 'type') ? stOlKind(attrs) : top[0]);
        top[1] += 1;
        if (own === 'none' || (top[2] && !own)) return tag + '\n';
        return `${tag}\n${label}. `;
      });
    }

    function stFold(text) {
      return text.replace(/\*/g, '').split(String.fromCharCode(0xad)).join('').normalize('NFC')
        .replace(new RegExp('[' + String.fromCharCode(0x2010, 0x2011) + ']', 'g'), '-');
    }
    // --- end source text ---

    // Lovdata's footnote markers: <sup class="footnotereference">5</sup> in
    // the text, <span class="footnoteLabel">5</span> on the note. Both are
    // written "[fn 5]" (as in lovdata-api), so a reference pairs with its note.
    function footnoteLabel(n) {
      const cls = String(n.className || '');
      return /\bfootnote(?:reference|Label)\b/.test(cls) ? n.textContent.replace(/\s+/g, ' ').trim() : null;
    }

    // Renders a block element's inline content as the page shows it:
    // *italic* and **bold** kept (part of the text: case names, the Court's
    // emphasis in quotations, bold §-titles in statute text quoted inside
    // forarbeider), nested as Markdown nests them (stFinish); superscript as
    // m² or ^text^; footnote markers as [fn N]. A newline in the markup is a
    // space; <br> becomes a line break (party lists in judgments:
    // "A (advokat X)<br>mot<br>B"). Nested lists are skipped when skipLists
    // is set so toText() can render them as their own lines. emphasis:false
    // gives plain text (headings, which toText() already marks).
    function inlineText(node, opts = {}) {
      return inlineNodes(node.childNodes, opts);
    }

    const hasClass = (n, c) => !!n.getAttribute && new RegExp(`(^|\\s)${c}(\\s|$)`).test(n.getAttribute('class') || '');

    // New Lovdata Pro (pro2) markup, drawn by its CSS rather than tags:
    // span.data-originalId is a list item's drawn label (also in the li's
    // data-name, which listMarker() writes, so the span itself is skipped);
    // a §-title (span.legalArticleTitle) and a figure caption are set in
    // italic, which is part of the text.
    const isListLabel = (n) => hasClass(n, 'data-originalId');
    const cssItalic = (n, tag) => tag === 'figcaption' || hasClass(n, 'legalArticleTitle');
    // Page markers ("Side 39"): aside.pagenumber in the new Lovdata Pro,
    // span.side in Klassisk forarbeider (an Innst. had "fraSide 39" glued
    // into a sentence before this was recognised).
    const isPageNumber = (n) => n.nodeType === 1 && (
      (n.tagName.toLowerCase() === 'aside' && hasClass(n, 'pagenumber'))
      || (n.tagName.toLowerCase() === 'span' && hasClass(n, 'side')));

    // A heading's text without the "Side N" page markers set inside it
    // (pro2 floats them to the right); those become their own lines.
    function headingParts(h) {
      const clone = h.cloneNode(true);
      const pages = [];
      for (const a of Array.from(clone.querySelectorAll('aside, span'))) {
        if (isPageNumber(a)) { pages.push(a.textContent.replace(/\s+/g, ' ').trim()); a.remove(); }
      }
      return { clone, pages: pages.filter(Boolean) };
    }

    function inlineNodes(nodes, { skipLists = false, emphasis = true } = {}) {
      const parts = [];
      const visit = (n) => {
        if (n.nodeType === 3) { parts.push(n.textContent.replace(/[\r\n\t]+/g, ' ').replace(ST_SPACES, ' ')); return; }
        if (n.nodeType !== 1) return;
        const tag = n.tagName.toLowerCase();
        if (tag === 'script' || tag === 'style') return;
        if (tag === 'br') { parts.push('\n'); return; }
        if (skipLists && (tag === 'ul' || tag === 'ol')) return;
        if (isListLabel(n)) return;
        // A page marker inside inline content (a list item's paragraph) is
        // its own line, as toText() gives it everywhere else.
        if (isPageNumber(n)) { parts.push('\n' + n.textContent.replace(/\s+/g, ' ').trim() + '\n'); return; }
        const fn = footnoteLabel(n);
        if (fn !== null) { parts.push(`[fn ${fn}]`); return; }
        if (tag === 'sup') { parts.push(stSuperscript(inlineText(n, { skipLists, emphasis: false }))); return; }
        // Two paragraphs, cells or items inside a cell are apart on the page.
        const block = BLOCK_TAGS.has(tag) || CELL_TAGS.has(tag);
        if (block) parts.push(' ');
        if (tag === 'li') parts.push(listMarker(n));
        const mark = emphasis ? (ST_EMPHASIS[tag] || (cssItalic(n, tag) ? ST_EMPHASIS.i : null)) : null;
        if (mark) parts.push(mark[0]);
        for (const child of n.childNodes) visit(child);
        if (mark) parts.push(mark[1]);
        if (block) parts.push(' ');
      };
      for (const child of nodes) visit(child);
      return stFinish(parts.join(''))
        .split('\n')
        .map(s => s.replace(/[ \t\r\f\v]+/g, ' ').trim())
        .filter(Boolean)
        .join('\n');
    }

    const BLOCK_TAGS = new Set(['address', 'article', 'aside', 'blockquote', 'dd', 'div', 'dl', 'dt', 'figure', 'footer', 'form',
      'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header', 'hr', 'li', 'main', 'nav', 'ol', 'p', 'pre', 'section', 'table', 'ul',
      'script', 'style']);
    const CELL_TAGS = new Set(['caption', 'td', 'th', 'tr']);

    // The marker the page draws before a list item: Lovdata's own label
    // (data-name="a."), else the drawn label span (Lovtidend items have
    // <span class="data-originalId">a)</span> and no data-name, 2026-11-27),
    // else the number of an <ol> item, else "- ".
    function listMarker(li) {
      const name = li.getAttribute && li.getAttribute('data-name');
      // pro2 sets some labels in italic (data-list-id-style="i").
      if (name) return li.getAttribute('data-list-id-style') === 'i' ? `*${name}* ` : name + ' ';
      const span = Array.from(li.children || []).find(isListLabel);
      const drawn = span ? span.textContent.replace(/\s+/g, ' ').trim() : '';
      if (drawn) return (span.getAttribute('data-list-id-style') === 'i' ? `*${drawn}*` : drawn) + ' ';
      const list = li.parentElement;
      if (!list || list.tagName.toLowerCase() !== 'ol') return '- ';
      let n = Number(list.getAttribute('start') || 1);
      for (const sib of list.children) {
        if (sib.tagName.toLowerCase() !== 'li') continue;
        const v = sib.getAttribute('value');
        if (v !== null) n = Number(v);
        if (sib === li) break;
        n += 1;
      }
      const kind = stOlKind(` type="${list.getAttribute('type') || ''}" style="${list.getAttribute('style') || ''}"`);
      return stListLabel(n, kind) + '. ';
    }

    function toText(el) {
      if (!el) return '';
      const lines = [];
      const walk = (node) => {
        if (node.nodeType === 3) { // text node
          const t = node.textContent.replace(ST_SPACES, ' ').replace(/[ \t\r\n\f\v]+/g, ' ').trim();
          if (t) lines.push(t);
          return;
        }
        if (node.nodeType !== 1) return;
        const tag = node.tagName.toLowerCase();
        if (tag === 'script' || tag === 'style') return;
        if (/^h[1-6]$/.test(tag)) {
          const level = Number(tag[1]);
          const { clone, pages } = headingParts(node);
          lines.push('#'.repeat(level) + ' ' + inlineText(clone, { emphasis: false }).replace(/\n/g, ' '));
          lines.push(...pages);
          return;
        }
        // pro2 judgments: a numbered paragraph is drawn as one row, the
        // "(77)" label (span.verdictNumberedPId) and then the paragraph.
        // Written "(77) text" on one line; Klassisk's table layout gave
        // "| (77) |" instead, and grep "(77)" finds both.
        if (hasClass(node, 'verdictNumberedP')) {
          const clone = node.cloneNode(true);
          const label = Array.from(clone.children).find(ch => hasClass(ch, 'verdictNumberedPId'));
          const num = label ? label.textContent.replace(/\s+/g, ' ').trim() : '';
          if (label) label.remove();
          clone.removeAttribute('class');
          const rest = toText(clone);
          lines.push(num && rest ? `${num} ${rest}` : (num || rest));
          return;
        }
        if (tag === 'table') {
          // Lovdata does not use <ul>/<li> for legal sub-lists. Litra and
          // numbered points are one-row tables, class "listeItem", with a
          // leftMargin_N class carrying the depth (confirmed live 2026-09).
          // Render those as indented "a. text" lines rather than pipe rows,
          // so "annet ledd bokstav b" stays quotable and locatable.
          // Only the table's own rows and cells: a table inside a cell is
          // part of that cell's text.
          const rows = Array.from(node.querySelectorAll('tr')).filter(tr => tr.closest('table') === node);
          const cellsOf = (tr) => Array.from(tr.children).filter(c => /^t[hd]$/i.test(c.tagName));
          const caption = Array.from(node.children).find(c => c.tagName.toLowerCase() === 'caption');
          if (caption) { const t = inlineText(caption); if (t) lines.push(t); }
          const cls = String(node.className || '');
          const isListItem = /\blisteItem\b/.test(cls) || !!node.querySelector('tr.listeItem, td.listeItem');
          if (isListItem) {
            const depthEl = /leftMargin_\d/.test(cls) ? node : node.querySelector('[class*="leftMargin_"]');
            const dm = String((depthEl && depthEl.className) || '').match(/leftMargin_(\d+)/);
            const indent = '  '.repeat(Math.max(0, (dm ? Number(dm[1]) : 1) - 1));
            for (const tr of rows) {
              const cells = cellsOf(tr).map((c) => inlineText(c)).filter(Boolean);
              if (cells.length) lines.push(indent + cells.join(' '));
            }
            return;
          }
          for (const tr of rows) {
            const cells = cellsOf(tr).map((c) => inlineText(c));
            if (cells.some(c => c)) lines.push('| ' + cells.join(' | ') + ' |');
          }
          return;
        }
        if (tag === 'li') {
          // The item's content is walked like any block, so a sub-list comes
          // with it at whatever depth it sits: the new Pro has it in
          // li > article.listArticle > article.legalP > ol (forvaltningsloven
          // § 6 letter e; lost without a trace before 1.5.10).
          const div = node.ownerDocument.createElement('div');
          for (const c of Array.from(node.childNodes)) {
            if (!(c.nodeType === 1 && isListLabel(c))) div.appendChild(c.cloneNode(true));
          }
          const body = toText(div).split('\n').filter(Boolean);
          const isPage = (l) => /^Side \d+$/.test(l);
          while (body.length && isPage(body[0])) lines.push(body.shift());
          if (body.length) lines.push(listMarker(node) + body[0], ...body.slice(1).map(l => (isPage(l) ? l : '  ' + l)));
          return;
        }
        if (tag === 'p') {
          const t = inlineText(node);
          if (t) lines.push(t);
          return;
        }
        // Inline content directly in a block (text, <i>, <a> … in a <div>)
        // is one line, rendered like a paragraph; block children are walked.
        const run = [];
        const flushRun = () => {
          const t = run.length ? inlineNodes(run) : '';
          if (t) lines.push(t);
          run.length = 0;
        };
        for (const child of node.childNodes) {
          if (child.nodeType === 1 && BLOCK_TAGS.has(child.tagName.toLowerCase())) { flushRun(); walk(child); }
          else run.push(child);
        }
        flushRun();
      };
      walk(el);
      return lines.filter(Boolean).join('\n');
    }

    //#site klassisk
    function extractMetadata(doc) {
      const meta = {};
      const metaRoot = doc.querySelector('#documentMeta') || doc.querySelector('#documentBody') || doc;
      for (const table of metaRoot.querySelectorAll('table')) {
        const rows = [];
        for (const tr of table.querySelectorAll('tr')) {
          const cells = Array.from(tr.querySelectorAll('th, td'));
          if (cells.length < 2) continue;
          // inlineText, not textContent: the Parter row separates each party
          // and its counsel with <br>, which textContent would run together
          // ("(partshjelper).Møter etter tvl. § 30-13").
          const key = inlineText(cells[0]).replace(/\s+/g, ' ').trim();
          const val = inlineText(cells[1]);
          if (key && val) rows.push([key, val]);
        }
        if (rows.length >= 3 && rows.every(([k]) => k.length <= 40)) {
          for (const [k, v] of rows) meta[k] = v;
          return meta;
        }
      }
      return meta;
    }
    //#end

    // A heading's section runs from itself to the next heading of
    // same-or-higher level, wherever that falls in the DOM — headings are
    // not reliably direct children of `body` (a subsection's <h3> often
    // sits inside the same wrapper div as its parent <h2>, not as a
    // sibling top-level div). Range boundary points can straddle any
    // depth, so use the native Range API instead of walking siblings.
    function headingRange(body, headings, toc, index) {
      const heading = headings[index];
      if (!heading) return null;
      const entry = toc[index];
      let nextHeading = null;
      for (let j = index + 1; j < toc.length; j++) {
        if (toc[j].level <= entry.level) { nextHeading = headings[j]; break; }
      }
      const range = body.ownerDocument.createRange();
      range.setStartBefore(heading);
      if (nextHeading) {
        range.setEndBefore(nextHeading);
      } else {
        range.setEnd(body, body.childNodes.length);
      }
      return range;
    }

    function buildToc(body) {
      const headings = Array.from(body.querySelectorAll('h1, h2, h3, h4, h5, h6'));
      const toc = headings.map((h, i) => ({
        i,
        id: h.closest('[id]') ? h.closest('[id]').id : (h.id || null),
        level: Number(h.tagName[1]),
        // As toText() writes the heading: textContent would join two text
        // nodes without the space the page draws ("Forslagtil", 2026-11-26).
        title: inlineText(headingParts(h).clone, { emphasis: false }).replace(/\s+/g, ' ').trim(),
      }));
      // Chars per section via Range.toString(): one linear pass per
      // section. (The earlier version summed textContent over every node
      // in the section, which is quadratic and took tens of seconds on a
      // multi-MB NOU.)
      // A DOM without full Range support (the test DOM) gets chars: null
      // rather than no ToC.
      toc.forEach((entry, idx) => {
        try {
          const range = headingRange(body, headings, toc, idx);
          entry.chars = range ? range.toString().length : 0;
        } catch (e) {
          entry.chars = null;
        }
      });
      return toc;
    }

    function sectionRange(body, toc, index) {
      const headings = Array.from(body.querySelectorAll('h1, h2, h3, h4, h5, h6'));
      const range = headingRange(body, headings, toc, index);
      if (!range) return null;
      const container = document.createElement('div');
      container.appendChild(range.cloneContents());
      return container;
    }

    // --- cache ---------------------------------------------------------------

    const cache = {}; // path -> { doc, body, title, metadata, toc, fullText }

    //#site klassisk
    function parseDoc(html) {
      const parser = new DOMParser();
      const doc = parser.parseFromString(html, 'text/html');
      stripNoise(doc);
      return doc;
    }

    function titleOf(html, doc) {
      const m = html.match(/<title>([^<]+)<\/title>/);
      return m ? m[1].trim() : (doc.title || null);
    }
    //#end

    // --- public API ------------------------------------------------------------

    // A big document's reply holds only the upper headings (see topLevels()).
    async function load(pathOrCandidates) {
      const candidates = Array.isArray(pathOrCandidates) ? pathOrCandidates : [pathOrCandidates];
      for (const c of candidates) {
        if (cache[c] && !cache[c].titleMissing) return describe(c, cache[c]);
      }
      const wrong = wrongSite();
      if (wrong) return wrong;
      //#site pro2
      if (isPro2()) return pro2Load(candidates);
      //#end
      //#site klassisk
      const result = await tryPaths(candidates);
      if (result.error) return result;

      const { path, html } = result;
      const doc = parseDoc(html);
      const body = documentBody(doc);
      const title = titleOf(html, doc);
      const metadata = extractMetadata(doc);
      const toc = buildToc(body);
      const fullText = toText(body);

      cache[path] = { doc, body, title, metadata, toc, fullText };
      return describe(path, cache[path]);
      //#end
    }

    function describe(path, entry, loc = null) {
      const out = {
        path,
        title: entry.title,
        metadata: entry.metadata,
        totalChars: entry.fullText.length,
      };
      if (entry.site) out.site = entry.site;
      if (entry.titleMissing) out.titleMissing = 'the title could not be read this time (title is only the path): load() again fetches it';
      // pro2 resolves a reference with a pinpoint (rt-2000-1811/s1820, a NOU
      // chapter) to a part id; it says where in the text, not what to load.
      if (loc && loc.part) out.part = loc.part;
      if (loc && loc.redirectedFrom) out.redirectedFrom = loc.redirectedFrom;
      if (loc && loc.via) out.via = loc.via;
      if (loc && loc.alternatives) out.alternatives = loc.alternatives;
      // Some Pro records are header-only (St.prp. and other non-law
      // propositions, pre-1985 NOUs under PUBG, Meld. St. shells): the page
      // loads, the title and metadata are real, but there is no body text.
      // Without this flag the caller sees a successful load and has nothing
      // to quote.
      // A short text is not a missing one: "Loven trer i kraft 1. april 2026."
      // is a whole commencement resolution, also when the record has the
      // original PDF beside it (LTI/forskrift/2026-02-06-148). Only a line that
      // does nothing but point ("Se PDF") leaves the record without text.
      const bodyText = entry.fullText.split('\n').filter(l => l && !/^(#{1,6} |Side \d+$)/.test(l)).join(' ').trim();
      const onlyPoints = !!(entry.originalFile || entry.publication) && /^se .{1,80}$/i.test(bodyText);
      if (out.totalChars < 200 && bodyText && !onlyPoints) {
        out.shortText = true;
        if (entry.originalFile) out.originalFile = entry.originalFile;
        if (entry.publication) out.publication = entry.publication;
        out.hint = 'a very short text: read it with page(). It can be the whole document (a commencement resolution), or only a line that points elsewhere ("Se PDF")';
      } else if (out.totalChars < 200) {
        out.metadataOnly = true;
        out.warning = 'no body text in Pro — this is a header/metadata-only record '
          + '(typically a non-law proposition or an older document available as PDF only). '
          + 'Do not quote from it; tell the user the full text is not in Lovdata Pro. '
          + STORTINGET_HINT;
        if (entry.originalFile) {
          out.originalFile = entry.originalFile;
          out.warning = 'no body text in Pro: this record has only metadata and the original PDF (originalFile, '
            + 'opened in the logged-in browser). Do not quote from the record; give the user the PDF link.';
        }
        if (entry.publication) {
          out.publication = entry.publication;
          out.warning = 'no body text in this record: the text is in the publication it points to (publication). '
            + 'Do not quote from the record; give the user that link.';
        }
      }
      // Judgments frequently have no <h1>-<h6> at all (HR-2016-2554-P and
      // LG-2008-135938 have zero), so section() cannot be used on them.
      if (!entry.toc.length && out.totalChars >= 200) {
        out.noHeadings = true;
        out.hint = 'this document has no headings — section() will not work; use grep() and page().';
      }
      // A big forarbeid has hundreds of sections (NOU 2022:8 has 708), which
      // alone can pass PAGE_SIZE. Give the upper headings; toc() has them all.
      const upper = topLevels(entry.toc, TOC_BUDGET, PAGE_SIZE - 500 - jsonLen(out));
      if (upper) {
        out.toc = upper.items;
        if (upper.items.length < entry.toc.length) {
          out.tocTotal = entry.toc.length;
          out.tocLevel = upper.level;
          out.tocHint = `only the ${upper.items.length} headings down to level ${upper.level}, of ${entry.toc.length}: `
            + 'toc(path, 0, "words") finds the headings with those words, toc(path) gives them all';
        }
        return out;
      }
      const { items, next } = fitToc(entry.toc, 0, PAGE_SIZE - 500 - jsonLen(out));
      out.toc = items;
      if (next !== null) {
        out.tocTotal = entry.toc.length;
        out.tocNext = next;
        out.tocHint = `toc truncated at ${next} of ${entry.toc.length} entries — call toc(path, ${next}) for the rest`;
      }
      return out;
    }

    const TOC_BUDGET = 12000;

    // The headings down to the deepest level that fits in budget; the top level
    // may take up to `most`. null when it does not fit there either.
    function topLevels(toc, budget, most) {
      let best = null;
      for (const level of [...new Set(toc.map(t => t.level))].sort((a, b) => a - b)) {
        const items = toc.filter(t => t.level <= level);
        if (fitToc(items, 0, best ? budget : most).next !== null) break;
        best = { items, level };
      }
      return toc.length ? best : { items: [], level: 0 };
    }

    // With words: only the headings that have them, each with the printed page
    // it stands on. `start` counts in the list the reply comes from.
    async function toc(path, start = 0, words = null) {
      const entry = requireCached(path);
      if (!entry) return { error: 'not_found', detail: `${path} not loaded — call load() first` };
      start = Math.max(0, start | 0);
      if (words) {
        const fold = s => String(s).toLowerCase().replace(/\s+/g, ' ').trim();
        const pages = headingPages(entry);
        const list = entry.toc.filter(t => fold(t.title).includes(fold(words)))
          .map(t => (pages && pages[t.i] ? { ...t, startsOnPage: pages[t.i] } : t));
        const found = fitToc(list, start, PAGE_SIZE - 500);
        return { path, words, start, next: found.next, matches: list.length, total: entry.toc.length, toc: found.items };
      }
      const { items, next } = fitToc(entry.toc, start, PAGE_SIZE - 500);
      return { path, start, next, total: entry.toc.length, toc: items };
    }

    function requireCached(path) {
      const entry = cache[path];
      if (!entry) return null;
      return entry;
    }

    // A section can be bigger than PAGE_SIZE (a whole NOU chapter, or a
    // top-level heading that spans the document). Then the result carries
    // {offset, next, total}: call section(path, i, next) for the rest.
    async function section(path, iOrId, offset = 0) {
      const entry = requireCached(path);
      if (!entry) return { error: 'not_found', detail: `${path} not loaded — call load() first` };
      if (!entry.toc.length) {
        return { error: 'no_headings', detail: `${path} has no h1-h6 headings (common for judgments) — use grep() and page() instead` };
      }
      const idx = typeof iOrId === 'number'
        ? iOrId
        : entry.toc.findIndex(t => t.id === iOrId);
      if (idx < 0 || idx >= entry.toc.length) return { error: 'not_found', detail: `no section ${iOrId}` };
      const title = entry.toc[idx].title;
      const text = toText(sectionRange(entry.body, entry.toc, idx));
      offset = Math.max(0, offset | 0);
      const slice = fitSlice(text, offset, PAGE_SIZE, PAGE_SIZE - 500 - jsonLen(title));
      const out = { i: idx, title, text: slice };
      const starts = headingOffsets(entry.fullText);
      const printed = starts.length === entry.toc.length ? pageOfHeading(entry.fullText, starts[idx]) : null;
      if (printed) out.startsOnPage = printed;
      const end = offset + slice.length;
      if (offset > 0 || end < text.length) {
        Object.assign(out, { offset, next: end < text.length ? end : null, total: text.length });
      }
      return out;
    }

    // The printed page a heading stands on, or null. Its "Side N" line comes
    // before the heading, so section() does not have it; or right after, when
    // the page number is inside the heading in the markup.
    function pageOfHeading(fullText, at) {
      const after = fullText.slice(at).match(/^[^\n]*\nSide (\d+)(?:\n|$)/);
      if (after) return Number(after[1]);
      const before = fullText.slice(0, at).match(/^Side \d+$/gm);
      return before ? Number(before[before.length - 1].slice(5)) : null;
    }

    // The printed page of every heading, in order, or null when the headings
    // of the text do not match the table of contents.
    function headingPages(entry) {
      const starts = headingOffsets(entry.fullText);
      if (starts.length !== entry.toc.length) return null;
      const sides = Array.from(entry.fullText.matchAll(/^Side (\d+)$/gm), m => [m.index, Number(m[1])]);
      let k = 0;
      return starts.map((at) => {
        while (k < sides.length && sides[k][0] < at) k += 1;
        const lineEnd = entry.fullText.indexOf('\n', at);
        if (k < sides.length && sides[k][0] === lineEnd + 1) return sides[k][1];
        return k ? sides[k - 1][1] : null;
      });
    }

    // Heading lines in toText()'s output ("## Title") appear in the same
    // document order as entry.toc, so zipping the two gives each heading's
    // character offset in entry.fullText without re-walking the DOM.
    function headingOffsets(fullText) {
      const re = /^(?: {2})*#{1,6} .*$/gm;
      const offsets = [];
      let m;
      while ((m = re.exec(fullText))) offsets.push(m.index);
      return offsets;
    }

    // `term` is matched literally (case-insensitive) unless regex=true —
    // legal search terms are full of regex metacharacters ("§ 4-6 (2)",
    // "art. 8(1)").
    //
    // Returns {matches, hits}: matches counts every occurrence in the
    // document, hits holds the first `max` of them as far as they fit in
    // PAGE_SIZE (truncated:true when they did not). Each hit's `offset` is
    // where the match starts in the text page() reads.
    // A literal phrase as a pattern. The text keeps the source's emphasis
    // (*…*, **…**) and soft hyphens, which can sit anywhere inside a
    // phrase: both are skipped between any two characters, and dropped from
    // the phrase itself; any whitespace matches any whitespace.
    const SOFT_HYPHEN = String.fromCharCode(0xad);
    // A page marker is a line of its own ("…word\nSide 153\nword…"), also
    // inside a paragraph: a quotation that crosses a page break, typed
    // without it, must still match (comparison test C3, 2026-12-01). So a
    // "Side N" line may sit in any gap between two words.
    const PAGE_GAP = '(?:\\s+Side\\s+\\d+)?';
    function literalPattern(term) {
      // A quotation leaves out the footnote marks too.
      const glue = '(?:[*' + SOFT_HYPHEN + ']|\\[fn [^\\]]{1,6}\\]){0,3}';
      return String(term).replace(/\*/g, '').split(SOFT_HYPHEN).join('').trim().split(/\s+/)
        .map((w) => Array.from(w, (c) => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join(glue)).join(glue + PAGE_GAP + '\\s+' + glue);
    }

    async function grep(path, term, ctx = 600, max = 20, regex = false) {
      const entry = requireCached(path);
      if (!entry) return { error: 'not_found', detail: `${path} not loaded — call load() first` };
      ctx = Math.min(Math.max(0, ctx | 0), 5000);
      let re;
      try {
        // m: ^ and $ match at every line ("^Side \d+$" finds every page
        // marker, not only one at offset 0; comparison test C4/C6).
        re = new RegExp(regex ? term : literalPattern(term), 'gim');
      } catch (e) {
        return { error: 'not_found', detail: `invalid regex: ${term}` };
      }
      const text = entry.fullText;
      // A heading written another way (in a table cell) would shift all the
      // later ones: then no section is named rather than the wrong one.
      const lined = headingOffsets(text);
      const offsets = lined.length === entry.toc.length ? lined : [];
      const sectionAt = (pos) => {
        let idx = -1;
        for (let k = 0; k < offsets.length; k++) {
          if (offsets[k] <= pos) idx = k; else break;
        }
        return idx;
      };
      const hits = [];
      const budget = PAGE_SIZE - 500;
      let used = 2, matches = 0, full = false;
      let m;
      while ((m = re.exec(text))) {
        matches++;
        if (hits.length < max && !full) {
          const start = Math.max(0, m.index - ctx);
          const end = Math.min(text.length, m.index + m[0].length + ctx);
          const idx = sectionAt(m.index);
          const hit = {
            i: idx >= 0 ? idx : null,
            sectionTitle: idx >= 0 ? entry.toc[idx].title : null,
            offset: m.index,
            snippet: text.slice(start, end),
          };
          const len = jsonLen(hit) + 1;
          if (used + len > budget) full = true;
          else { hits.push(hit); used += len; }
        }
        if (m.index === re.lastIndex) re.lastIndex += 1; // avoid infinite loop on zero-length match
      }
      const out = { matches, hits };
      if (full) {
        out.truncated = true;
        out.detail = `only ${hits.length} hits fit in one reply — lower ctx or max, or narrow the term`;
      }
      return out;
    }

    // A receipt: proof for kildesjekk's worklist, which cannot see this tab,
    // that a quotation stands in the document. The code covers the quotation,
    // so a receipt fits no other words. The rules are those of kildesjekk's
    // quote_check.py: ellipses and bracketed insertions split a quotation
    // into parts that come in order, straight and curly forms of a mark are
    // the same, a final full stop or comma may be missing in the source, and
    // emphasis must be the same. tests/kildesjekk/receipts.json is run
    // through both.
    const CURLY_DOUBLE = /[“”„‟]/g;
    const CURLY_SINGLE = /[‘’‚‛]/g;
    const QUOTE_GAP = /\[\s*(?:\.\s?\.\s?\.|…)\s*\]|\(\s*(?:\.\s?\.\s?\.|…)\s*\)|(?:\.\s?\.\s?\.|…)|\[[^\]]*\]/g;
    const ELLIPSIS = /^[[(]?\s*(?:\.\s?\.\s?\.|…)\s*[\])]?$/;
    const WORD_CHAR = /[\p{L}\p{N}]/u;
    const LETTER = /\p{L}/u;

    // Text without its emphasis marks; `flags` has 1 for italic, 2 for bold
    // for each character. `pages` is where each "Side N" line stood.
    function plainForm(text, isSource) {
      const lines = String(text).normalize('NFC').replace(/\[(?:fn|en) [^\]\s]{1,8}\]/g, '')
        .split(SOFT_HYPHEN).join('').replace(CURLY_DOUBLE, '"').replace(CURLY_SINGLE, "'").split(/\r?\n/);
      const out = { plain: '', flags: '', pages: [], emphasised: false };
      const plains = [], flagged = [];
      let size = 0;
      for (const raw of lines) {
        let line = raw.trim().split(/\s+/).join(' ');
        if (!line) continue;
        if (isSource) {
          const side = line.match(/^Side (\d+)$/);
          if (side) { out.pages.push([size, side[1]]); continue; }
          line = line.replace(/^(?:#{1,6}|>) /, '');
        }
        let plain = '', flags = '', state = 0;
        for (const run of line.split(/(\*+)/)) {
          if (run[0] === '*') state ^= run.length === 1 ? 1 : run.length === 2 ? 2 : 3;
          else { plain += run; flags += String(state).repeat(run.length); }
        }
        if (state) flags = '0'.repeat(plain.length);
        const lead = plain.length - plain.trimStart().length;
        plain = plain.trim();
        flags = flags.slice(lead, lead + plain.length);
        if (!plain) continue;
        if (/[1-3]/.test(flags)) out.emphasised = true;
        if (size) { plains.push(' '); flagged.push('0'); size += 1; }
        plains.push(plain); flagged.push(flags);
        size += plain.length;
      }
      out.plain = plains.join('');
      out.flags = flagged.join('');
      return out;
    }

    function trimForm(q, a, b) {
      while (a < b && q.plain[a] === ' ') a += 1;
      while (b > a && q.plain[b - 1] === ' ') b -= 1;
      return { plain: q.plain.slice(a, b), flags: q.flags.slice(a, b) };
    }

    // Without the quotation marks around it ("«a» og «b»" keeps them).
    function withoutMarks(q) {
      const first = q.plain[0], last = q.plain[q.plain.length - 1];
      if (q.plain.length < 3 || !['«»', '»«', '""', "''"].includes(first + last)) return q;
      if (first === '«') {
        let depth = 0;
        for (const c of q.plain.slice(1, -1)) {
          depth += c === '«' ? 1 : c === '»' ? -1 : 0;
          if (depth < 0) return q;
        }
      }
      return trimForm(q, 1, q.plain.length - 1);
    }

    function quoteParts(q) {
      const parts = [], gaps = Array.from(q.plain.matchAll(QUOTE_GAP));
      let pos = 0, before = null;
      for (const m of [...gaps, null]) {
        const end = m ? m.index : q.plain.length;
        let a = pos;
        if (before === '…') while (a < end && '. '.includes(q.plain[a])) a += 1;
        const part = trimForm(q, a, end);
        const gap = !m ? null : ELLIPSIS.test(m[0]) ? '…' : m[0].slice(1, -1).trim();
        if (WORD_CHAR.test(part.plain)) {
          part.before = before;
          part.gluedLeft = before !== null && before !== '…' && q.plain[pos] !== ' ';
          part.gluedRight = gap !== null && gap !== '…' && q.plain[end - 1] !== ' ';
          parts.push(part);
          before = gap;
        } else if (gap === '…' || before === null) before = gap;
        pos = m ? end + m[0].length : end;
      }
      return parts;
    }

    function placesOf(source, part) {
      const text = part.plain, out = [];
      const inWord = (i) => i >= 0 && i < source.plain.length && WORD_CHAR.test(source.plain[i]);
      for (let a = source.plain.indexOf(text); a !== -1 && out.length < 20000; a = source.plain.indexOf(text, a + 1)) {
        const b = a + text.length;
        let ok = part.gluedRight || !(WORD_CHAR.test(text[text.length - 1]) && inWord(b));
        if (!part.gluedLeft) ok = ok && !(WORD_CHAR.test(text[0]) && inWord(a - 1));
        else if (part.before.length === 1 && inWord(a - 1)) ok = ok && source.plain[a - 1].toLowerCase() === part.before.toLowerCase();
        if (ok) out.push([a, b]);
      }
      return out;
    }

    function receiptCode(text) {
      let h = 0x811c9dc5;
      for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 0x01000193);
      return (h >>> 0).toString(16).padStart(8, '0');
    }

    // {receipt, places, note} or {noReceipt: why}.
    function quoteReceipt(entry, path, quote) {
      if (!entry.quoteSource || entry.quoteSource.of !== entry.fullText) {
        entry.quoteSource = { of: entry.fullText, form: plainForm(entry.fullText, true) };
      }
      const source = entry.quoteSource.form;
      const q = withoutMarks(plainForm(quote, false));
      const parts = quoteParts(q);
      if (!parts.length) return { noReceipt: 'no words' };
      let note = '';
      const places = [];
      for (const [n, part] of parts.entries()) {
        let found = placesOf(source, part);
        const final = part.plain.match(/[.,](['"»]*)$/);
        if (!found.length && n === parts.length - 1 && !part.gluedRight && final) {
          const at = final.index;
          part.plain = part.plain.slice(0, at) + part.plain.slice(at + 1);
          part.flags = part.flags.slice(0, at) + part.flags.slice(at + 1);
          found = placesOf(source, part);
          note = 'final';
        }
        if (!found.length) return { noReceipt: 'not in the text as quoted' };
        places.push(found);
      }
      const chains = [];
      for (const first of places[0]) {
        const chain = [first];
        for (const next of places.slice(1)) {
          const end = chain[chain.length - 1][1];
          const hit = next.find((x) => x[0] >= end);
          if (!hit) break;
          chain.push(hit);
        }
        if (chain.length === places.length) chains.push(chain);
      }
      if (!chains.length) return { noReceipt: 'the parts stand in another order' };
      const span = (c) => c[c.length - 1][1] - c[0][0];
      if (parts.length > 1) chains.sort((x, y) => span(x) - span(y));
      const sameEmphasis = (chain) => chain.every(([a], n) => Array.from(parts[n].plain)
        .every((c, i) => !LETTER.test(c) || parts[n].flags[i] === source.flags[a + i]));
      // A quotation with emphasis from a document that has none is a
      // difference too: this text would have shown it.
      const right = chains.filter(sameEmphasis);
      if (!right.length) return { noReceipt: 'other emphasis (italics or bold)' };
      const pages = [];
      for (const chain of right) {
        const before = source.pages.filter((p) => p[0] <= chain[0][0]);
        const at = before.length ? before[before.length - 1][1] : '';
        if (at && !pages.includes(at) && pages.length < 6) pages.push(at);
      }
      const head = ['LP1', path, pages.join(','), note].join('|');
      return { receipt: head + '|' + receiptCode([head, q.plain, q.flags].join('|')), places: right.length, note };
    }

    // Checks quotations against the loaded text in one call: each quote is
    // matched as a literal phrase (emphasis markers, soft hyphens and
    // line breaks tolerated as in grep), but case-sensitively, since a changed
    // capital letter is a misquotation. The title and the metadata values
    // count too (a quoted document title, a "Beriktiget" note): `matches`
    // is the total, `inMetadata` the part found there. Returns only counts,
    // never text: {path, allFound, checked, quotes: [{n, chars, matches,
    // inMetadata?, ignoringCase?, receipt?, noReceipt?}]}. A quotation given
    // with its quotation marks, ellipses or insertions counts as found when
    // its receipt says that all its parts are there.
    async function checkQuotes(path, quotes) {
      const entry = requireCached(path);
      if (!entry) return { error: 'not_found', detail: `${path} not loaded — call load() first` };
      const list = Array.isArray(quotes) ? quotes : [quotes];
      const meta = [entry.title || '', ...Object.values(entry.metadata || {})].join('\n');
      const count = (s, re) => (s.match(re) || []).length;
      const out = list.map((q, n) => {
        const pattern = literalPattern(q);
        const r = { n, chars: String(q).length, matches: 0 };
        if (!pattern) return r;
        const re = new RegExp(pattern, 'g');
        const inMeta = count(meta, re);
        r.matches = count(entry.fullText, re) + inMeta;
        if (inMeta) r.inMetadata = inMeta;
        // "har plikt" is in "har pliktet", but is no quotation of it
        if (r.matches && !count([entry.fullText, meta].join('\n'), new RegExp('(?<![\\p{L}\\d])' + pattern + '(?![\\p{L}\\d])', 'gu'))) r.partialWord = true;
        if (!r.matches) {
          const ri = new RegExp(pattern, 'gi');
          r.ignoringCase = count(entry.fullText, ri) + count(meta, ri);
        }
        const proof = quoteReceipt(entry, path, q);
        if (proof.receipt) {
          r.receipt = proof.receipt;
          if (proof.note) r.finalPunctuation = 'not in the source';
          else if (!r.matches) { r.matches = proof.places; delete r.ignoringCase; }
        } else r.noReceipt = proof.noReceipt;
        return r;
      });
      return { path, allFound: out.every((r) => r.matches > 0), checked: out.length, quotes: out };
    }

    async function page(path, offset = 0, size = PAGE_SIZE) {
      const entry = requireCached(path);
      if (!entry) return { error: 'not_found', detail: `${path} not loaded — call load() first` };
      // Never exceed PAGE_SIZE: javascript_tool fails hard above ~49K chars.
      size = Math.min(Math.max(1, size | 0), PAGE_SIZE);
      offset = Math.max(0, offset | 0);
      const text = entry.fullText;
      const slice = fitSlice(text, offset, size, PAGE_SIZE - 200);
      const end = offset + slice.length;
      const next = end < text.length ? end : null;
      return { offset, next, total: text.length, text: slice };
    }

    //#site klassisk
    // There is no JSON/REST search endpoint: Pro search is GWT-RPC with
    // positional/obfuscated serialization, impractical to call directly.
    // The query must therefore go through the rendered SPA — but it CAN be
    // submitted from here: Lovdata's GWT handler listens for `keyup`.
    // Measured live (2026-09): an `input` event alone does not submit, nor
    // does a synthetic `keydown` or `keypress`, nor a real Enter keypress
    // from the computer tool; a synthetic `keyup` with key Enter does.
    // A real click on the 🔍 button also works and remains the fallback.
    const SEARCH_INPUT = '#quickSearchField-input';

    function setInputValue(input, value) {
      // Assign through the native setter so frameworks that shadow `value`
      // still see the change.
      const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
      if (desc && desc.set) desc.set.call(input, value); else input.value = value;
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }
    //#end

    // On pro2 search is one API call; `bases` (pro2 only) limits it to
    // Lovdata collection or group codes, e.g. ['HRA'] or ['NOU'].
    async function search(query, n = 10, { timeoutMs = 8000, bases = null, sort = 'relevance', offset = 0 } = {}) {
      const wrong = wrongSite();
      if (wrong) return wrong;
      //#site pro2
      if (isPro2()) return pro2Search(query, n, bases, { sort, offset });
      //#end
      //#site klassisk
      const input = document.querySelector(SEARCH_INPUT);
      if (!input) {
        return { error: 'no_search_field',
                 detail: `no ${SEARCH_INPUT} in this tab — the Hurtigsøk field is on https://lovdata.no/pro/ (hash routing keeps window.__lp alive, a full navigation does not)` };
      }
      // Waiting for the hash to change is not enough: the hash can change
      // before the new list renders (the old hits are still in the DOM), and
      // it may not change at all when the same query is run twice. So stamp
      // every result link now and accept only links that are new or whose
      // href changed — those come from this search.
      const RESULT_LINKS = "a[href^='#document/']";
      for (const a of document.querySelectorAll(RESULT_LINKS)) a.dataset.lpHref = a.getAttribute('href');
      const isFresh = (a) => a.dataset.lpHref !== a.getAttribute('href');
      const before = location.hash;
      input.focus();
      setInputValue(input, query);
      for (const type of ['keydown', 'keypress', 'keyup']) {
        input.dispatchEvent(new KeyboardEvent(type, {
          key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true,
        }));
      }
      const deadline = Date.now() + timeoutMs;
      while (Date.now() < deadline) {
        await new Promise(r => setTimeout(r, 250));
        // Exactly one hit: Klassisk skips the list and opens the document
        // (#document/STS/forarbeid/…?…&totalHits=1, seen 2026-11-27).
        const single = location.hash !== before && location.hash.match(/^#document\/([^/]+)\/([^/?#]+)\/([^/?#]+)/);
        if (single) {
          return { query, hash: location.hash, submitted: input.value, singleHit: true,
                   results: [{ path: `${single[1]}/${single[2]}/${single[3]}`, rowNumber: null, title: document.title || undefined }] };
        }
        if (!/^#result/.test(location.hash)) continue;
        if (Array.from(document.querySelectorAll(RESULT_LINKS)).some(isFresh)) {
          await new Promise(r => setTimeout(r, 400)); // let the rest of the list render
          const results = collectResults(n, isFresh);
          if (results.length) {
            // Pro rewrites what you typed: it lower-cases and appends a
            // truncation wildcard, so hash `q=` never equals `query`.
            return { query, hash: location.hash, submitted: input.value, results };
          }
        }
      }
      // Nothing re-rendered. If the tab was already showing the results of
      // this very query (same hash, and its q= is the query as Pro rewrites
      // it), the hits on screen are the right ones.
      const q = (location.hash.match(/[&?]q=([^&]*)/) || [])[1];
      let shown = null;
      try { shown = q == null ? null : decodeURIComponent(q.replace(/\+/g, ' ')); } catch (e) { shown = q; }
      const norm = (s) => String(s).toLowerCase().replace(/\*+$/, '').replace(/\s+/g, ' ').trim();
      if (location.hash === before && shown != null && norm(shown) === norm(query)) {
        const results = collectResults(n);
        if (results.length) {
          return { query, hash: location.hash, submitted: input.value, results, reused: true };
        }
      }
      // The hash moved to this query's result page but no result link came:
      // most likely a search without hits, which used to end as a timeout.
      if (location.hash !== before && shown != null && norm(shown) === norm(query)) {
        return { query, hash: location.hash, submitted: input.value, results: [], noHits: true,
                 hint: 'the result page for this query shows no document links — probably no hits; check with get_page_text if it matters' };
      }
      return {
        error: 'search_timeout', query, hash: location.hash,
        detail: `no new results within ${timeoutMs} ms — fall back to the computer.type + click flow in SKILL.md Steg 3`,
      };
      //#end
    }

    // Reads the result anchors already rendered in the DOM. search() calls
    // it; call it directly after submitting a query by hand (type + click).
    async function readSearchResults(n = 10) {
      if (isPro2()) return { error: 'not_needed', detail: 'on the new Lovdata Pro, search() returns the results itself' };
      //#site klassisk
      return collectResults(n);
      //#end
    }

    //#site klassisk
    function collectResults(n, keep = () => true) {
      const anchors = Array.from(document.querySelectorAll("a[href^='#document/']")).filter(keep);
      const seen = new Set();
      const out = [];
      for (const a of anchors) {
        const href = a.getAttribute('href');
        const m = href.match(/^#document\/([^/]+)\/([^/?#]+)\/([^/?#]+)/);
        if (!m) continue;
        const path = `${m[1]}/${m[2]}/${m[3]}`;
        if (seen.has(path)) continue;
        seen.add(path);
        const rn = href.match(/rowNumber=(\d+)/);
        out.push({ path, rowNumber: rn ? Number(rn[1]) : null, title: a.textContent.trim() || undefined });
        if (out.length >= n) break;
      }
      return out;
    }
    //#end

    // versions() and backlinks() read the new Pro only; a Klassisk copy
    // answers pro2_only (the pro2 block below replaces these).
    const pro2Only = (name) => async () => ({ error: 'pro2_only', detail: `${name} are read from the new Lovdata Pro (${PRO2_URL})` });
    const lp = {
      VERSION: HELPER_VERSION,
      SITE: HELPER_SITE,
      cache,
      isLoggedIn: metered('isLoggedIn', isLoggedIn),
      load: metered('load', load),
      toc: metered('toc', toc),
      section: metered('section', section),
      grep: metered('grep', grep),
      checkQuotes: metered('checkQuotes', checkQuotes),
      page: metered('page', page),
      search: metered('search', search),
      readSearchResults: metered('readSearchResults', readSearchResults),
      versions: metered('versions', pro2Only('versions')),
      backlinks: metered('backlinks', pro2Only('backlinks')),
      stats,
      PAGE_SIZE,
      // exposed for unit testing / debugging only:
      _internal: { fitSlice, fitToc, toText, inlineText, buildToc, headingRange, headingOffsets, headingPages, topLevels, pageOfHeading, backend },
    };
    //#site pro2
    lp.versions = metered('versions', versions);
    lp.backlinks = metered('backlinks', backlinks);
    Object.assign(lp._internal, { isEl, jsonmlToDom, pro2Metadata, uriPath, pro2Locate });
    //#end
    //#site klassisk
    lp.docUrl = docUrl;
    Object.assign(lp._internal, { extractMetadata, looksLikeRealDoc, isCollectionMismatch, swapSivStr, isLoginPage });
    //#end
    return lp;
  })();
})();
