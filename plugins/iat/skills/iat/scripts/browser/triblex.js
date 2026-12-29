// Triblex, the case-law database of the ILO Administrative Tribunal: in-page
// helper for the built-in browser of Claude Desktop (Cowork). Paste the whole
// file into a tab on https://wwwex.ilo.org/dyn/triblex/ via javascript_tool.
//
// Why in the browser: wwwex.ilo.org gives every script a Cloudflare challenge.
// A same-origin fetch() from an open Triblex page is answered. The helper does
// nothing to get past a challenge: it reports {error: 'challenge'} and stops.
//
// All functions are async, never throw, and return JSON, except pdf(), which
// returns a string: javascript_tool saves a result too long for the chat as a
// file in the cloud workspace, and `iat.py add <file>` takes the PDF from it.
// How the site behaves: docs/iat.md in the repo.
(function (root) {
  const HELPER_VERSION = '0.2.2';
  if (root.window && root.window.__tx && root.window.__tx.VERSION === HELPER_VERSION) return;

  const api = (() => {
    const ORIGIN = 'https://wwwex.ilo.org';
    const BASE = ORIGIN + '/dyn/triblex/triblexmain.';
    const GAP = 10000;          // ms between requests (robots.txt: Crawl-delay: 10)
    const PAGE_SIZE = 45000;    // characters that javascript_tool shows in the chat
    const SAVED_SIZE = 135000;  // and a length known to be saved as a file instead (2026-12-29)
    const HITS = 20;            // on one of Triblex's pages

    const deps = {
      fetch: (url, opts) => fetch(url, opts),
      location: () => (typeof location !== 'undefined' ? location : null),
      now: () => Date.now(),
      sleep: (ms) => new Promise((done) => { setTimeout(done, ms); }),
      digest: (bytes) => crypto.subtle.digest('SHA-256', bytes),
      // the open page's menu, and what an entity such as &mdash; draws
      menu: (name) => (typeof document === 'undefined' ? [] : [...((document.querySelector(`select[name="${name}"]`) || {}).options || [])].map((x) => ({ id: x.value, name: x.text }))),
      entity: (e) => { if (typeof document === 'undefined') return ''; const t = document.createElement('textarea'); t.innerHTML = e; return t.value; },
    };
    const state = { last: 0, form: null };

    const MESSAGES = {
      challenge: 'Cloudflare asks for a check. Let the tab settle or ask the user to reload it and pass the check; then once more. Do not repeat in a loop or look for a way around it.',
      wrong_origin: 'Run this in a tab on https://wwwex.ilo.org/dyn/triblex/',
      unexpected: 'The page was not in the form expected. This does not mean that there is nothing.',
    };
    const problem = (error, detail, more) => ({ error, detail: detail || MESSAGES[error] || '', ...(more || {}) });
    class Failure extends Error { constructor(body) { super(body.error); this.body = body; } }
    const guard = (run) => async (...args) => {
      try { return await run(...args); } catch (e) {
        return e instanceof Failure ? e.body : problem('failed', String((e && e.message) || e));
      }
    };

    async function request(url) {
      const here = deps.location();
      if (here && here.origin !== ORIGIN) throw new Failure(problem('wrong_origin'));
      const wait = state.last + GAP - deps.now();
      if (wait > 0) await deps.sleep(wait);
      let res;
      try { res = await deps.fetch(url, { credentials: 'include' }); } catch (e) {
        throw new Failure(problem('network', String((e && e.message) || e), { url }));
      } finally { state.last = deps.now(); }
      const mitigated = res.headers && res.headers.get && res.headers.get('cf-mitigated');
      if (mitigated === 'challenge' || res.status === 403) throw new Failure(problem('challenge', '', { url }));
      if (res.status >= 400) throw new Failure(problem('http_' + res.status, '', { url }));
      return res;
    }

    // --- text ---------------------------------------------------------------

    const pageText = async (url) => (await request(url)).text();

    const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
    const unescapeHtml = (s) => s.replace(/&(#x[0-9a-f]+|#\d+|[a-z][a-z0-9]*);/gi, (m, e) => {
      if (e[0] !== '#') return ENTITIES[e.toLowerCase()] || deps.entity(m) || m;
      const n = /^#x/i.test(e) ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return n > 0 && n < 0x110000 ? String.fromCodePoint(n) : m;
    });
    const squeeze = (s) => s.replace(/[\s\xa0]+/g, ' ').trim();
    const plain = (html) => squeeze(unescapeHtml(html.replace(/<(script|style)\b[\s\S]*?<\/\1>|<!--[\s\S]*?-->/gi, ' ').replace(/<[^>]*>/g, ' ')));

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

    // --- end of text helpers

    // An extract's text, a line per paragraph, with its emphasis.
    function rich(html) {
      const x = stSuperscriptTags(stMarkEmphasis(stCleanControls(html.replace(/\s+/g, ' '))));
      const lines = unescapeHtml(stMarkLists(x).replace(/<br\s*\/?>|<\/(?:p|div|li)>/gi, '\n').replace(/<[^>]*>/g, ''));
      return stFinish(lines.split('\n').map((l) => l.replace(ST_SPACES, ' ').replace(/[ \t]+/g, ' ').trim()).filter(Boolean).join('\n'));
    }
    const stSuperscriptTags = (html) => html.replace(/<sup\b[^>]*>([\s\S]*?)<\/sup>/gi, (m, t) => stSuperscript(t.replace(/<[^>]*>/g, '')));

    // --- numbers ------------------------------------------------------------

    // "4000", "ILOAT Judgment No. 4000" -> 4000; "LON.30" -> .3: the League of
    // Nations tribunal's judgments are decimals to Triblex, so LON.30 has lost
    // its zero there, while LON.03 is .03.
    function toParam(n) {
      const s = String(n == null ? '' : n).trim();
      let m = /(?:\bLON\b|\bLoN\b|League)\D*(\d{1,2})\s*$/i.exec(s);
      if (m) {
        const k = parseInt(m[1], 10);
        if (k < 1 || k > 37) throw new Failure(problem('not_found', 'The League of Nations tribunal gave 37 judgments: LON.1 to LON.37.'));
        return ('.' + String(k).padStart(2, '0')).replace(/0$/, '');
      }
      m = /^\D*(\d{1,4})\s*$/.exec(s);
      if (!m || /[.]\d/.test(s)) throw new Failure(problem('bad_number', 'Give a judgment number (4000) or a League of Nations one ("LON.37").'));
      return String(parseInt(m[1], 10));
    }
    // The number at the end of what Triblex writes ("Judgment No. 4000", "Judgment No. .3", "LON.30"), as it stands in an address.
    function ownParam(s) {
      const m = /(?:^|\s|LON)(\.\d{1,2}|\d{1,4})\s*$/i.exec(s);
      return !m ? '' : m[1][0] === '.' ? m[1].replace(/(\d)0$/, '$1') : m[1];
    }
    const toLabel = (p) => (p[0] === '.' ? 'LON.' + p.slice(1).padEnd(2, '0') : p);
    const FORM = `${BASE}advancedSearch?p_lang=en`;
    const pdfUrl = (p, lang) => `${BASE}fullText?p_lang=en&p_judgment_no=${p}&p_language_code=${lang}`;
    const detailUrl = (p) => `${BASE}detail?p_lang=en&p_judgment_no=${p}`;

    // --- the lists of the search form: organisations, keywords, sessions ----

    async function form() {
      if (state.form) return state.form;
      const names = [['org', 'p_org_id'], ['keyword', 'p_keyword_id'], ['session', 'p_session_id'], ['year', 'p_judgment_year']];
      const out = {};
      for (const [kind, name] of names) out[kind] = deps.menu(name).filter((x) => x.id).map((x) => ({ id: x.id, name: squeeze(x.name) }));
      if (!out.org.length) { // another page is open: ask for the form
        const html = await pageText(FORM);
        for (const [kind, name] of names) {
          const box = new RegExp('<select[^>]*name="' + name + '"[\\s\\S]*?</select>', 'i').exec(html);
          out[kind] = box ? [...box[0].matchAll(/<option[^>]*value="([^"]+)"[^>]*>([^<]*)/gi)].map((m) => ({ id: m[1], name: squeeze(unescapeHtml(m[2])) })) : [];
        }
        if (!out.org.length) throw new Failure(problem('unexpected', '', { url: FORM }));
      }
      state.form = out;
      return out;
    }

    // A script on the page fills in the keywords, so a fetched form has none: they can only be read from the open page.
    async function menu(kind) {
      const all = (await form())[kind];
      if (all && !all.length) {
        state.form = null;
        throw new Failure(problem('no_menu', `The list "${kind}" is only on the open search form. Navigate the tab to ${FORM}, paste the helper again, and repeat this.`));
      }
      return all;
    }

    const bare = (s) => s.toLowerCase().replace(/\s*\(\d[\d,]*(?: extracts?)?\)$/, '');
    // One entry of a list, by its number, its acronym, or words of its name. Several: the caller chooses.
    async function pick(kind, wanted) {
      const list = await menu(kind);
      const w = squeeze(String(wanted)).toLowerCase();
      const byId = list.find((x) => x.id === w);
      if (byId) return byId;
      const exact = list.filter((x) => bare(x.name) === w || bare(x.name).split(' - ')[0] === w);
      const found = exact.length ? exact : list.filter((x) => bare(x.name).includes(w));
      if (found.length === 1) return found[0];
      if (found.length && new Set(found.map((x) => bare(x.name))).size === 1) throw new Failure(problem('several', 'Triblex lists the same name more than once: search once for each id and put the results together.', { choices: found }));
      throw new Failure(found.length ? problem('several', `Several match ${JSON.stringify(wanted)}: search again with the id of the right one, or once for each.`, { choices: found.slice(0, 40), more: Math.max(0, found.length - 40) })
        : problem('unknown_' + kind, `Nothing in Triblex's list matches ${JSON.stringify(wanted)}. lists(${JSON.stringify(kind)}, "word") shows what there is.`));
    }

    async function lists(kind, find) {
      const all = await menu(kind);
      if (!all) throw new Failure(problem('bad_list', 'The lists are "org", "keyword", "session" and "year".'));
      const w = String(find || '').toLowerCase();
      const found = all.filter((x) => x.name.toLowerCase().includes(w));
      return { kind, total: all.length, matching: found.length, shown: Math.min(found.length, 150), entries: found.slice(0, 150) };
    }

    // --- search ---------------------------------------------------------------

    // o: org, keyword (one or a list), session, year, extractsOnly, match ('OR': any of the criteria), page, snippets
    async function search(words, o) {
      const opts = o || {};
      const known = ['org', 'keyword', 'children', 'session', 'year', 'extractsOnly', 'match', 'page', 'snippets'];
      const odd = Object.keys(opts).filter((k) => !known.includes(k));
      if (odd.length) throw new Failure(problem('bad_option', `Unknown: ${odd.join(', ')}. The options are ${known.join(', ')}.`));
      const page = opts.page || 1;
      const curly = String.fromCharCode(0x201c, 0x201d, 0x2018, 0x2019);
      const text = squeeze(String(words || '').replace(/[^\x00-\x7f]/g, (c) => ('""' + "''")[curly.indexOf(c)] || c));
      const q = [['p_lang', 'en'], ['p_and_or', opts.match === 'OR' ? 'OR' : 'AND'], ['p_advanced', 'Y']];
      const used = [];
      if (text) q.push(['p_word', text]);
      if (opts.org != null) { const x = await pick('org', opts.org); q.push(['p_org_id', x.id]); used.push(x.name); }
      const keywords = opts.keyword == null ? [] : [].concat(opts.keyword);
      if (keywords.length > 6) throw new Failure(problem('bad_option', 'Triblex takes at most six keywords.'));
      for (const k of keywords) { const x = await pick('keyword', k); q.push(['p_keyword_id', x.id]); used.push(x.name); }
      if (opts.children) q.push(['p_include_children', 'Y']);
      if (opts.session != null) q.push(['p_session_id', String(opts.session)]);
      if (opts.year != null) q.push(['p_judgment_year', String(opts.year)]);
      if (opts.extractsOnly) q.push(['p_extracts_only', 'Y']);
      if (q.length === 3) throw new Failure(problem('bad_option', 'Give words or a filter.'));
      if (page > 1) q.push(['p_page', String(page)]);
      const url = `${BASE}showList?` + q.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');
      const html = await pageText(url).catch((e) => {
        if (e instanceof Failure && e.body.error === 'http_400' && /[^\x00-\x7f]/.test(text)) throw new Failure(problem('accents', 'Triblex refuses words with accents and other special characters, so this is not "no hits". Use the English words ("abuse of authority"), or a keyword: lists("keyword", "abuse"), then search("", {keyword: "abuse of power"}), which finds extracts in French too.', { url }));
        throw e;
      });
      const out = parseList(html, opts.snippets == null ? 1 : opts.snippets);
      if (!out) throw new Failure(problem('unexpected', '', { url }));
      if (text && !fold(out.searchedFor).includes(fold(text))) throw new Failure(problem('unexpected', `The page is the answer to another search (${out.searchedFor}).`, { url }));
      const end = (page - 1) * HITS + out.hits.length;
      if (out.total > end && !out.hits.length) throw new Failure(problem('unexpected', 'The page has a total but no judgments that could be read.', { url }));
      const res = { total: out.total, searchedFor: out.searchedFor, filters: used, page, shown: out.hits.length ? `${(page - 1) * HITS + 1}-${end}` : '0', hits: out.hits, url };
      if (out.total > end) res.more = `${out.total - end} more: {page: ${page + 1}}`;
      if (text && /\s/.test(text) && !/"/.test(text)) res.note = 'Triblex looks for judgments with ALL of these words. Put "quotation marks" around a phrase.';
      while (JSON.stringify(res).length > PAGE_SIZE && res.hits.some((h) => h.snippets.length)) {
        res.hits.forEach((h) => { h.snippets = []; });
        res.snippetsLeftOut = 'too long for one answer: ask with a lower `snippets`';
      }
      if (res.hits.some((h) => (h.extracts || []).some((e) => !e.text))) res.noText = 'An extract without text ("Judgment keywords"): the keyword is given for the judgment as a whole.';
      const cut = res.hits.flatMap((h) => h.extracts || []).filter((e) => e.text && e.text.length > 400);
      if (JSON.stringify(res).length > PAGE_SIZE && cut.length) {
        cut.forEach((e) => { e.text = e.text.slice(0, 400) + ' [...]'; });
        res.extractsCut = 'Long extracts end with [...]: detail(number) has them whole.';
      }
      return res;
    }
    const fold = (s) => s.toLowerCase().replace(/["\s]+/g, ' ').trim();

    function parseList(html, most) {
      const total = /Total judgments found:\s*([\d,]+)/i.exec(html);
      if (!total) return null;
      const head = html.slice(html.lastIndexOf('You searched for', total.index), total.index);
      const hits = html.split(/<li[^>]*>\s*(?:<h\d[^>]*>\s*)?<strong class="large red">/i).slice(1).map((x) => {
        const number = ownParam(plain(x.slice(0, x.indexOf('</strong>'))));
        const lines = x.slice(x.indexOf('</strong>')).split(/Full Judgment Text/i)[0].split(/<br\s*\/?>/i).map(plain).filter(Boolean);
        const summary = /<em>\s*Summary:\s*([\s\S]*?)<\/em>/i.exec(x);
        const inner = x.search(/<ul class="lineTop/i);
        const snippets = inner < 0 ? [] : x.slice(inner).split(/<li>/i).slice(1).map((s) => around(s.split(/<\/ul>/i)[0]));
        return {
          number: toLabel(number), session: lines[0] || '', org: lines[1] || '',
          languages: [...new Set([...x.matchAll(/p_language_code=([A-Z]{2})/g)].map((m) => m[1]))],
          summary: summary ? plain(summary[1]) : '',
          ...(x.includes('<!--OPEN extract-->') ? { extracts: extractsOf(x.slice(x.indexOf('<!--OPEN extract-->')).split(/<h2[^>]*>/i).slice(1)) } : {}),
          snippets: snippets.slice(0, most), ...(snippets.length > most ? { moreSnippets: snippets.length - most } : {}),
        };
      });
      return { total: parseInt(total[1].replace(/,/g, ''), 10), searchedFor: plain(head).replace(/^You searched for:\s*/i, ''), hits };
    }

    // The Registry's extracts that a search by keyword lists: which consideration, the text, the judgments cited.
    function extractsOf(parts) {
      return parts.map((part) => { const { of, text, cites } = section(part.split(/<!--\s*CLOSE extract/i)[0]); return { of, ...(text ? { text } : {}), ...(cites ? { cites } : {}) }; });
    }

    // What stands under one <h2>: its name, and its fields under <h3>.
    function section(part) {
      const cut = part.search(/<\/h2>/i);
      const out = { of: plain(part.slice(0, cut)) };
      for (const f of part.slice(cut + 5).split(/<h3[^>]*>/i).slice(1)) {
        const end = f.search(/<\/h3>/i);
        const label = plain(f.slice(0, end)).toLowerCase();
        out[/^extract/.test(label) ? 'text' : /^ref/.test(label) ? 'cites' : /^key/.test(label) ? 'keywords' : label] = rich(f.slice(end + 5));
      }
      return out;
    }

    // The words found, with what stands around them.
    function around(html) {
      const marked = plain(html.replace(/<strong>/gi, '{{').replace(/<\/strong>/gi, '}}'));
      const at = Math.max(0, marked.indexOf('{{'));
      const from = Math.max(0, at - 220);
      return (from ? '... ' : '') + marked.slice(from, at + 280).trim() + (marked.length > at + 280 ? ' ...' : '');
    }

    // --- one judgment ---------------------------------------------------------

    async function detail(n) {
      const p = toParam(n);
      const url = detailUrl(p);
      const html = await pageText(url);
      if (!html.trim()) throw new Failure(problem('not_found', `Triblex has no entry for Judgment ${toLabel(p)}. Do not fill the gap from memory.`, { url }));
      const out = parseDetail(html);
      if (!out) throw new Failure(problem('unexpected', '', { url }));
      if (ownParam(out.number) !== p) throw new Failure(problem('unexpected', `The page is headed ${JSON.stringify(out.number)}.`, { url }));
      if (!out.decision) out.decision = '(Triblex gives none: see the judgment)';
      if (out.languages.length === 1) out.languageNote = `Only ${out.languages[0]} is linked here, but the other version can exist all the same: try pdf(${JSON.stringify(toLabel(p))}, "${out.languages[0] === 'FR' ? 'EN' : 'FR'}").`;
      return fit({ ...out, number: toLabel(p), url, pdf: out.languages.map((l) => pdfUrl(p, l)) });
    }

    function parseDetail(html) {
      const h1 = /<h1[^>]*>([\s\S]*?)<\/h1>/i.exec(html);
      if (!h1 || !/Judgment/i.test(h1[1])) return null;
      const body = html.slice(h1.index + h1[0].length).split(/<!--\s*CLOSE content/i)[0];
      const parts = body.split(/<h2[^>]*>/i);
      const out = { number: plain(h1[1]), languages: [], data: {}, extracts: [] };
      for (const m of parts[0].matchAll(/<li>\s*<em>([\s\S]*?)<\/em>([\s\S]*?)(?=<\/?li>|<\/ul>)/gi)) out.data[plain(m[1]).replace(/:$/, '')] = plain(m[2]);
      out.languages = [...new Set([...parts[0].matchAll(/p_language_code=([A-Z]{2})/g)].map((m) => m[1]))];
      for (const part of parts.slice(1)) {
        const cut = part.search(/<\/h2>/i);
        const name = plain(part.slice(0, cut));
        if (/^(Decision|Summary)$/i.test(name)) { out[name.toLowerCase()] = rich(part.slice(cut + 5)); continue; }
        const fields = section(part);
        if (/keywords/i.test(name)) out.keywords = fields.keywords || '';
        else out.extracts.push(fields);
      }
      return out;
    }

    // Long entries: the last extracts are left out, and it is said.
    function fit(entry) {
      const left = [];
      while (JSON.stringify(entry).length > PAGE_SIZE - 500 && entry.extracts.length > 1) left.unshift(entry.extracts.pop().of);
      return left.length ? { ...entry, extractsLeftOut: left } : entry;
    }

    const base64 = (bytes) => {
      let s = '';
      for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
      return btoa(s);
    };

    // The judgment's PDF, as one long string. Filled up with dots, so that it is
    // always long enough to be saved as a file rather than shown in the chat.
    async function pdf(n, lang) {
      const p = toParam(n);
      const l = String(lang || 'EN').toUpperCase();
      if (l !== 'EN' && l !== 'FR') throw new Failure(problem('bad_language', 'The judgments are in English and French: "EN" or "FR".'));
      const bytes = new Uint8Array(await (await request(pdfUrl(p, l))).arrayBuffer());
      const start = String.fromCharCode.apply(null, bytes.subarray(0, 1024));
      if (!start.includes('%PDF')) {
        const said = plain(start);
        const entry = await detail(n).catch((e) => (e instanceof Failure ? e.body : null)); // Triblex answers alike for a judgment that does not exist
        if (entry && entry.error === 'not_found') throw new Failure(entry);
        throw new Failure(problem('no_pdf', `Triblex gave no PDF in ${l}: ${JSON.stringify(said.slice(0, 200))}.` + (entry && entry.languages ? ` The entry lists: ${entry.languages.join(', ')}.` : ''), { url: pdfUrl(p, l) }));
      }
      const sum = [...new Uint8Array(await deps.digest(bytes))].map((b) => b.toString(16).padStart(2, '0')).join('');
      const out = `TRIBLEX-PDF;${toLabel(p)};${l};${bytes.length};${sum};${base64(bytes)};END;`;
      return out.padEnd(SAVED_SIZE, '.');
    }

    async function status() {
      const f = await form();
      return { version: HELPER_VERSION, organisations: f.org.length, keywords: f.keyword.length || 'only on the open search form', latestSession: (f.session[0] || {}).name || null };
    }

    return {
      VERSION: HELPER_VERSION,
      search: guard(search), detail: guard(detail), pdf: guard(pdf), lists: guard(lists), status: guard(status),
      // for the tests only:
      _deps: deps, _state: state, _internal: { toParam, toLabel, ownParam, parseList, parseDetail, rich },
    };
  })();

  if (root.window) root.window.__tx = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
