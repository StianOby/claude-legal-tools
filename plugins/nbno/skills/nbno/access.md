# nbno — access and loans

Supplementary to [`SKILL.md`](SKILL.md): what each class of item needs, and
the rules for legal-deposit (`NB`) items. The scripts need no login, and the
skill never handles one.

## What each item class needs

| Item class | `accessAllowedFrom` | Page images | Needed |
|---|---|---|---|
| Open (`license: publicdomain`, `cc…`, a few `copyrighted`) | `EVERYWHERE` | served to anyone | nothing |
| Bokhylla (`license: bokhylla`) | `NORWAY` | served to Norwegian IPs | a Norwegian IP |
| Library item (`license: copyrighted`; seen on newspapers and pictures) | `LIBRARY` | served on a Norwegian library's network | such a network; no loan |
| Legal deposit (`license: copyrighted`) | `NB` | see below | a Norwegian IP and **the user's own digital loan** |

**Open is not the same as out of copyright.** In a sample of about 2,500
digitised books, newspapers and journals (2026-12-17), more than half of the
`EVERYWHERE` items were CC-licensed and a few `copyrighted`. `license` and
`isPublicDomain` say which. nb.no's own download is a third question:
`accessInfo.actions` in the single-item record (not in search results) holds
`download` where nb.no offers one, and the item page shows its **Last ned**
button on the same items. The file is at the manifest's `rendering` address
(`api.nb.no/catalog/v1/generate?urn=…`), which answers 401 for every other
item; `nb_file.py` fetches it. All public-domain and CC items sampled had it;
the `EVERYWHERE` books marked `copyrighted`, Bokhylla and legal deposit did not.

**Library items.** nb.no labels `LIBRARY` "Tilgang i norske bibliotek". Its
catalogue answers `viewability: ALL` on a network it accepts (seen on a
university network, 2026-12-17). The scripts read such an item only on that
answer, and never from the cloud.

## Digital loans (legal-deposit items)

The user takes the loan in their own browser: log in at nb.no (Feide, for
example), open the item, and accept the dialog:

> *Ved å klikke OK vil du foreta et tidsbegrenset digitalt lån*  — **OK** / **Avbryt**

A checkbox must be ticked before OK works: *"Jeg bekrefter med dette at min
bruk er til forsknings- og dokumentasjonsformål"* (the user declares research
or documentation use, under §§ 1-10a/1-10b of the regulation to the copyright
act). OK takes one of the item's few licences (four, on the items seen) in the
user's name, for a limited time (8 hours). Tell the user this *before* they
decide, not after.

- **Never take the loan for the user**, tick the box or click OK, also not if
  browser tools are at hand. The box is the user's own declaration.
- **The user's word is the confirmation.** A script cannot see the loan: the
  catalogue answers it as it answers anyone (`viewability: NONE`), loan or
  not. `nb_pages.py` refuses an `NB` item without `--loan-confirmed`; pass it
  only once the user has said they hold the loan for *this* item.
- The loan is personal and does not permit redistribution.

**Served pages are not permission.** On 2026-12-08 nb.no served full pages
deep inside `NB` books with no login or loan at all, to Norwegian IPs and even
to Anthropic's cloud, while Bokhylla (`NORWAY`) items stayed blocked from the
cloud and the catalogue still said "4 lisenser for Feide-brukere". Most likely
a fault in nb.no's new login. The skill does not build on it: an `NB` item is
read only on the user's own loan, from the user's machine.

**When nb.no closes the hole**, the deep-page probe from the user's machine
answers 403 (`route: norwegian-ip+loan`) and the skill cannot read
legal-deposit books at all: their pages will then be served only to nb.no's
own viewer. nb.no's login (Keycloak since December 2026) issues tokens bound to
the browser (DPoP, RFC 9449), so neither a token nor a cookie works in a
script. Tell the user so, and point them to the viewer. Do not look for ways
around it (copying tokens or keys, forging DPoP proofs, fetching pages in the
browser): the maintainer decided on 2026-12-08 to revisit the question then.

## Which `accessInfo` field to trust

`accessAllowedFrom` describes the **item** and reads the same for everyone.
`viewability`, `legalDepositLoginText` and `actions` describe **the current
request**: the same Bokhylla item reports `viewability: NONE` from Spain and
`ALL` from Norway, and a legal-deposit item reports `NONE` to every script.

**So classify on `accessAllowedFrom`, and use the rest for status only.**

## Geo is enforced at the image resolver, not at the API

Everything up to the first page image works from anywhere: the manifest loads
and `accessInfo` looks plausible. Then every page image 403s.
`accessAllowedFrom ∈ {NORWAY, NB}` plus a non-Norwegian egress IP means **the
pages cannot be had, whoever is logged in**.

Cowork's `Bash` egresses from Anthropic's cloud, never a Norwegian IP. That is
expected: read through the local shell on the user's machine (`SKILL.md`
**Routing**, [`local-route.md`](local-route.md)). Never suggest a VPN.

```bash
# Prints the egress IP as nb.no sees it, one item's accessInfo, a
# three-page deep probe and a route line. Talks only to nb.no — never a
# third-party geo service.
python {SKILL_DIR}/scripts/geo_check.py --id digibok_2008051600041
```

Other rules that still hold:

- **One request or tiles: nb.no has changed its mind.** On 2026-10-23 a
  one-request `/full/<size>/` was 403 for anything not public domain from
  half size up; on 2026-11-26 a loaned book got every page at half size in
  one request while its tiles broke at the right edge. Tiles are served
  scaled to at most 1024 px a side. So `nb_pages.py` tries one request
  first, checks the size it gets, and uses tiles where refused, empty or
  downsampled.
- **`referer` is not required.** Send it anyway; it is not what gates the
  resolver.
- **Thumbnails** (`/full/0,200/0/native.jpg`) and 256 px tiles are never
  gated: a liveness check, never an access check. The probe asks for
  1024 px tiles.
