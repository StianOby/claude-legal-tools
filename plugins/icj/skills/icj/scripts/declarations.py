"""
Article 36(2) optional-clause declarations.

The /declarations index lists every state currently shown by the
Court. Each state has a per-state page at /declarations/<cc> with the
verbatim text the Court publishes (English version, with translator note
where relevant).
"""

from __future__ import annotations

import re
import time

from _common import BASE, abs_url, fetch_cached, resolve_state
from _html import main_content, parse

INDEX_URL = f"{BASE}/declarations"

_DECL_HREF = re.compile(r"^(?:https?://[^/]+)?/declarations/([a-z]{2})/?$")


def _per_state_url(cc: str) -> str:
    return f"{BASE}/declarations/{cc.lower()}"


# --- Index ---------------------------------------------------------------

def index(*, force_refresh: bool = False) -> dict:
    """Return the list of states with deposited declarations.

    Each entry: {state, deposit_date, court_code, url}. The code is the Court's
    own: mostly ISO 3166, but not always (NOT_ISO).
    """
    html, entry, _ = fetch_cached(INDEX_URL, force_refresh=force_refresh)
    main = main_content(parse(html))
    items: list[dict] = []
    seen: set[str] = set()
    # The index renders each state as a link to /declarations/<cc> whose text
    # reads "Norway 24 June 1996".
    for a in main.find_all("a"):
        m = _DECL_HREF.match(a.get("href") or "")
        if not m:
            continue
        cc = m.group(1)
        text = a.get_text()
        if not text or cc in seen:
            continue
        seen.add(cc)
        parts = re.split(r"\s+(?=\d)", text, maxsplit=1)
        if len(parts) == 2:
            state_name, deposit_date = parts[0].strip(), parts[1].strip()
        else:
            state_name, deposit_date = text, ""
        items.append(
            {
                "state": state_name,
                "court_code": cc,
                "deposit_date": deposit_date,
                "url": abs_url(a["href"]),
            }
        )
    # Pull the introductory paragraph(s)
    intro_parts = []
    for p in main.find_all("p", limit=8):
        t = p.get_text(emphasis=True)
        if t and len(t) > 30:
            intro_parts.append(t)
    return {
        "url": INDEX_URL,
        "fetched_at": entry.fetched_at,
        "count": len(items),
        "intro": "\n\n".join(intro_parts[:4]),
        "states": items,
    }


# --- Per-state text ------------------------------------------------------

# Codes the Court's site uses for another State than ISO 3166 does.
# code: (the warning, the start of the other State's name on the Court's list).
NOT_ISO = {"cg": ("'cg' is the Court's code for the Democratic Republic of the Congo. In ISO 3166 it is the Republic of "
                  "the Congo (Brazzaville), which is another State", r"(?:republic of the )?congo\b")}


def _not_iso(code: str, idx: dict) -> str:
    said, other = NOT_ISO[code]
    if found := next((s["state"] for s in idx["states"] if re.match(other, s["state"], re.I)), None):
        return f"{said}: for that one, ask for {found!r}."
    return f"{said}, and has no declaration on the Court's list ({idx['count']} States)."


def show(name_or_code: str, *, force_refresh: bool = False) -> dict:
    """Return the full text of one state's declaration."""
    idx = index(force_refresh=force_refresh)
    if not idx["states"]:
        return {"error": f"no declarations found on {INDEX_URL}: has the page changed?"}
    q = name_or_code.strip().lower()
    cc = resolve_state(name_or_code)
    if cc not in {s["court_code"] for s in idx["states"]}:
        # The first whole words of a name on the live list. Never a substring:
        # "Mali" is in "Somalia", "Oman" in "Romania".
        found = [s for s in idx["states"] if q and re.match(re.escape(q) + r"(?![\w-])", s["state"].lower())]
        if len(found) > 1:
            return {"error": "ambiguous state", "matches": found}
        if not found:
            near = [s["state"] for s in idx["states"] if q and re.search(rf"(?<!\w){re.escape(q)}(?!\w)", s["state"].lower())]
            day = time.strftime("%Y-%m-%d", time.gmtime(idx["fetched_at"]))
            return {
                "error": f"{name_or_code!r} is not on the Court's list of declarations ({idx['count']} States, fetched "
                         f"{day}, {INDEX_URL}). If that is the State's English name or the Court's two-letter code, it "
                         "has no declaration in force there; the list does not say whether it ever had one.",
                "hint": (f"Another State on the list has a similar name: {'; '.join(near)}. " if near else "")
                        + "See `declarations list` for the names and codes.",
            }
        cc = found[0]["court_code"]
    url = _per_state_url(cc)
    try:
        html, entry, _ = fetch_cached(url, force_refresh=force_refresh)
    except RuntimeError as e:
        # Usually a 404: a two-letter code with no declaration behind it.
        return {
            "error": f"no declaration page for {name_or_code!r} ({cc}): {e}",
            "hint": "That state may not have a declaration in force. See `declarations list` "
                    "for the states and their codes (the United Kingdom is gb).",
        }
    main = main_content(parse(html))
    # The declaration text sits inside the page body, after the H1
    # (which is generic) and an H3 with the state name.
    h3 = main.find("h3")
    state_name = h3.get_text() if h3 else cc.upper()
    parts: list[str] = []
    started = h3 is None
    for el in main.iter():
        if el is h3:
            started = True
            continue
        if not started or el.tag is None:
            continue
        if el.tag in ("p", "li"):
            t = el.get_text(emphasis=True)
            # Stop when we hit the secondary navigation block.
            if t.strip("*") in ("Jurisdiction", "Top Menu", "Footer menu"):
                break
            if t:
                parts.append(t)
        elif el.tag in ("h2", "h3"):
            t = el.get_text()
            if t and t not in ("Jurisdiction",):
                parts.append(f"## {t}")
    text = "\n\n".join(parts).strip()
    if not text:
        return {"error": f"no declaration text found on {url}: has the page changed?"}
    return {
        **({"warning": _not_iso(q, idx)} if q in NOT_ISO else {}),
        "url": url,
        "court_code": cc,
        "state": state_name,
        "deposit_date": next((s["deposit_date"] for s in idx["states"] if s["court_code"] == cc), ""),
        "fetched_at": entry.fetched_at,
        "text": text,
    }


def compare(states: list[str], *, force_refresh: bool = False) -> dict:
    """Return the text of two or more declarations side by side."""
    return {"declarations": [show(s, force_refresh=force_refresh) for s in states]}
