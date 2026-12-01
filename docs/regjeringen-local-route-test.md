# regjeringen: local-route reachability test (pre-build check 1)

Pre-build check 1 in `docs/regjeringen.md`: before any code is written,
confirm that the Cowork local shell (`device_bash`, the user's own
connection) reaches www.regjeringen.no with the skill's honest User-Agent,
from both clients the skill could use (curl and Python's urllib). The
decision for the local route (decision 1) rests on probes from the
maintainer's desktop on 2026-12-01; the VM's requests may look different
to Cloudflare (another TLS stack, another client).

## What is tested

| # | Request | Expect |
|---|---|---|
| E1 | Where the VM's traffic exits (Cloudflare trace, `loc=` only) | `loc=NO` |
| P1 | `/id/PRP201220130171000DDDEPIS` (Prop. 171 L (2012–2013)), following redirects | 200, title "Prop. 171 L (2012–2013) - regjeringen.no" |
| P2 | Its reading view, `?ch=1` | 200, HTML |
| P3 | Its PDF (`/contentassets/f9e11a7b22764b0e8ec11a8e1b7ee4a1/no/pdfs/prp201220130171000dddpdfs.pdf`) | 200, starts `%PDF`, ~516 kB |
| P4 | A scanned NOU PDF, 3.8 MB (`/contentassets/2d46c50e08c3476e93772b75e7908e59/nou199119910001000dddpdfs.pdf`) | 200, `%PDF` |
| P5 | Search: `/no/dokument/prop/id1753/?term=adopsjon` | 200, a "treff" count |
| P6 | Rundskriv list: `/no/dokument/lover_regler/rundskriv/id1762/` | 200 |
| P7 | A missing id (control): `/id/PRP202420250001000DDDEPIS` | **404**, not 403 |
| B1 | Burst: `?ch=1` … `?ch=14` of P1, 1 s apart (one document read in full) | 14 × 200, no challenge appears partway |
| U1 | P1, P3, P5 again with Python `urllib` | Same as curl |
| C1 | **All of the above again from the cloud sandbox** (`Bash`): E1, P1–P7, B1, U1 | 403 challenge everywhere (as on 2026-11-30), `loc` not NO |

The cloud run is not just a control: on 2026-11-30 only the `/id/`
resolver and one PDF were tried from the cloud. If some paths or one
client get through there (e.g. the PDFs, or urllib but not curl), a mixed
route without the mandatory folder becomes possible.

A challenge shows as status 403 or 503, a `cf-mitigated: challenge`
header, or "Just a moment" in the body.

## Pass, fail, and what follows

- **Pass:** E1 `NO`; P1–P6, B1 and U1 all 200 with no challenge; P7 404.
  The local route stands; the build can start.
- **curl passes, urllib is challenged:** the skill fetches with curl
  through `subprocess` (as nbno does for some calls), or the build looks at
  why; report it, do not work around it with a browser UA (repo rule:
  honest UA, no faked fingerprints).
- **Challenged partway through B1:** note after how many requests; the
  skill's per-run caps and gap (decision 3) are then set below that.
- **P1 challenged from the VM:** the local route fails; decision 1 goes
  back to the maintainer (browser helper or hybrid).
- **E1 not `NO`** (VPN, or the VM exits elsewhere): note it; the result
  then says nothing about Norwegian users in general.
- **C1 all 200:** the cloud block has lifted; the maintainer reconsiders
  the route (the cloud sandbox needs no folder at all). Rerun C1 on
  another day before relying on it: Cloudflare rules change.
- **C1 partly 200** (some paths or one client): note which; the
  maintainer weighs a mixed route (e.g. PDFs from the cloud, pages
  locally).

## Cost and setup

One ordinary Cowork conversation, no subagents, no browser: about 50
requests to regjeringen.no (25 from each side) and some 40–70 k tokens. Needs the desktop app
open (for `device_bash`). No connected folder is needed: everything is
written under `/tmp` in the VM and deleted at the end. Nothing in the
report contains document text beyond titles.

## Prompt to paste into Cowork

````
This is a reachability test for a planned skill, not a task for any
installed skill. Do not load or use a skill. Run exactly the steps below,
nothing else, and report in the RESULT format at the end. Do not retry a
failed request with another User-Agent, and do not use the browser.

Step 1. Load the local-shell tool with one ToolSearch call:
select:mcp__remote-devices__device_bash
If it returns nothing, call the enable__mcp__remote-devices__… tool if you
have one and repeat the select. If there is still no device_bash, stop and
report "no device_bash".

Step 2. Run this with device_bash (one call):

cd /tmp
UA='regjeringen-skill/0.1.0 (+https://github.com/StianOby/claude-legal-tools)'
B=https://www.regjeringen.no
echo "E1 $(curl -s https://www.cloudflare.com/cdn-cgi/trace | grep '^loc=')"
echo "ENV $(curl --version | head -1 | cut -d' ' -f1-2) / $(python3 --version 2>&1)"
probe() {
  r=$(curl -s -L -A "$UA" -D rg_h -o rg_b -w '%{http_code} %{size_download}B %{time_total}s' "$2")
  cf=$(grep -i '^cf-mitigated' rg_h | tr -d '[:cntrl:]' | tail -1)
  jm=$(grep -c 'Just a moment' rg_b)
  mg=$(head -c 4 rg_b | tr -dc '[:print:]')
  ti=$(grep -o '<title>[^<]*' rg_b | head -1 | cut -c8-70)
  echo "$1 | $r | ${cf:-no-cf-mitigated} | justamoment=$jm | magic=$mg | $ti"
  sleep 1
}
probe P1 "$B/id/PRP201220130171000DDDEPIS"
probe P2 "$B/no/dokumenter/prop-171-l-20122013/id728365/?ch=1"
probe P3 "$B/contentassets/f9e11a7b22764b0e8ec11a8e1b7ee4a1/no/pdfs/prp201220130171000dddpdfs.pdf"
probe P4 "$B/contentassets/2d46c50e08c3476e93772b75e7908e59/nou199119910001000dddpdfs.pdf"
probe P5 "$B/no/dokument/prop/id1753/?term=adopsjon"
echo "P5 treff: $(grep -o '[0-9 ]* treff' rg_b | head -1)"
probe P6 "$B/no/dokument/lover_regler/rundskriv/id1762/"
probe P7 "$B/id/PRP202420250001000DDDEPIS"
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do
  probe "B1-ch$n" "$B/no/dokumenter/prop-171-l-20122013/id728365/?ch=$n"
done
rm -f rg_h rg_b

Step 3. Run this with device_bash (one call):

cd /tmp
cat > rg_probe.py <<'EOF'
import time, urllib.request, urllib.error
UA = "regjeringen-skill/0.1.0 (+https://github.com/StianOby/claude-legal-tools)"
B = "https://www.regjeringen.no"
for label, path in [
    ("U1-P1", "/id/PRP201220130171000DDDEPIS"),
    ("U1-P3", "/contentassets/f9e11a7b22764b0e8ec11a8e1b7ee4a1/no/pdfs/prp201220130171000dddpdfs.pdf"),
    ("U1-P5", "/no/dokument/prop/id1753/?term=adopsjon"),
]:
    req = urllib.request.Request(B + path, headers={"User-Agent": UA})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body, code, cf = r.read(), r.status, r.headers.get("cf-mitigated")
    except urllib.error.HTTPError as e:
        body, code, cf = e.read(), e.code, e.headers.get("cf-mitigated")
    jm = b"Just a moment" in body
    print(f"{label} | {code} | {len(body)}B {time.time() - t:.2f}s | cf-mitigated={cf} | justamoment={jm} | magic={body[:4]!r}")
    time.sleep(1)
EOF
python3 rg_probe.py; rm -f rg_probe.py

Step 4. The cloud sandbox: run the Step 2 script and then the Step 3
script again, unchanged, with your ordinary Bash tool (not device_bash).
Prefix every output line with "C1 ". If the cloud sandbox has no python3
or no curl, say so and run what it has.

RESULT format (paste the raw output lines; no document text):

RESULT regjeringen local-route test
date: <today>
device_bash: yes/no
LOCAL (device_bash)
<every line from Step 2 and Step 3, verbatim>
CLOUD (Bash)
<every line from Step 4, verbatim>
local verdict: PASS if E1 is NO, P1–P6, all B1 and all U1 lines are 200
with justamoment=0/False and no cf-mitigated, and P7 is 404; else FAIL
with the failing lines named.
cloud verdict: BLOCKED if every C1 probe is challenged; OPEN if they all
pass as above; PARTLY OPEN naming which lines passed.
````

## Results

### 2026-12-01: local PASS, cloud BLOCKED

Run in Cowork with the prompt above; one conversation, no subagents.

- **Local (`device_bash`):** exits in Norway (`loc=NO`); curl 7.81.0,
  Python 3.10.12. P1–P6 200, all 14 B1 chapters 200 (0.18–0.34 s each, no
  challenge appeared), U1 (urllib) identical to curl, P7 a real 404. P3
  516,080 B and P4 3,822,331 B, both `%PDF`; the P4 scan took 0.45 s. P5
  ("adopsjon" in the Prop. list): 522 treff.
- **Cloud (`Bash`):** exits in the US (`loc=US`); curl 8.5.0, Python
  3.13.18. **Every request** (P1–P7, all of B1, all of U1) got 403 with
  `cf-mitigated: challenge` and "Just a moment…", the PDFs and the
  missing-id control included. The block is Cloudflare's, not the
  sandbox's network filter. No mixed route.

**Outcome: the local route stands (decision 1); the build can start.**
B1 sets no lower limit for the per-run caps (decision 3): 14 requests at
a 1 s gap passed.

Raw lines (the 14 identical cloud B1 lines condensed by the run; the
verbatim report is the maintainer's
`claude/2026-12-01_regjeringen-local-route-test-report.md`):

```
LOCAL (device_bash)
E1 loc=NO
ENV curl 7.81.0 / Python 3.10.12
P1 | 200 57598B 0.580015s | no-cf-mitigated | justamoment=0 | magic=<!DO | Prop. 171 L (2012&#x2013;2013) - regjeringen.no
P2 | 200 90345B 0.394661s | no-cf-mitigated | justamoment=0 | magic=<!DO | Prop. 171 L (2012&#x2013;2013) - regjeringen.no
P3 | 200 516080B 0.158846s | no-cf-mitigated | justamoment=0 | magic=%PDF |
P4 | 200 3822331B 0.454321s | no-cf-mitigated | justamoment=0 | magic=%PDF |
P5 | 200 129315B 0.854409s | no-cf-mitigated | justamoment=0 | magic=<!DO | Proposisjonar til Stortinget - regjeringen.no
P5 treff:  522 treff
P6 | 200 105425B 0.178639s | no-cf-mitigated | justamoment=0 | magic=<!DO | Rundskriv - regjeringen.no
P7 | 404 41567B 0.188480s | no-cf-mitigated | justamoment=0 | magic=<!DO | Beklager, siden finnes ikke - regjeringen.no
B1-ch1 … B1-ch14 | 200, 87,799–169,560 B, 0.18–0.34 s | no-cf-mitigated | justamoment=0 | magic=<!DO | Prop. 171 L (2012&#x2013;2013) - regjeringen.no
U1-P1 | 200 | 57598B 0.45s | cf-mitigated=None | justamoment=False | magic=b'<!DO'
U1-P3 | 200 | 516080B 0.10s | cf-mitigated=None | justamoment=False | magic=b'%PDF'
U1-P5 | 200 | 129300B 0.84s | cf-mitigated=None | justamoment=False | magic=b'<!DO'
CLOUD (Bash)
C1 E1 loc=US
C1 ENV curl 8.5.0 / Python 3.13.18
C1 P1–P7, B1-ch1 … B1-ch14 | 403 ~5,650–5,906 B | cf-mitigated: challenge | justamoment=1 | Just a moment...
C1 U1-P1, U1-P3, U1-P5 | 403 | cf-mitigated=challenge | justamoment=True
local verdict: PASS
cloud verdict: BLOCKED
```
