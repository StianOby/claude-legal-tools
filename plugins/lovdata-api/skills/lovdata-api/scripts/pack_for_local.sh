#!/usr/bin/env bash
# pack_for_local.sh — run in the CLOUD sandbox. Prints the command to paste
# into the local shell (device_bash) so it gets an exact copy of this skill's
# scripts. See local-route.md.
#
# Shared file: the canonical copy is shared/local-route/ in the repo; every
# plugin that uses the local route carries an identical copy (CI checks it).
#
# Usage:
#   bash <skill_dir>/scripts/pack_for_local.sh              # GitHub + sha256 check (default)
#   bash <skill_dir>/scripts/pack_for_local.sh --bundle     # fallback: base64 copy
# <skill_dir> is found from the script's own location; passing it as a last
# argument still works.
#
# Default mode prints ONE command. The local shell downloads the scripts from
# the public repo and checks each file against the sha256 of the copy synced
# into this sandbox, so the version is exact. It asks `main` first; a file
# that differs there (an installed copy older than main, or a test build from
# a pushed branch) is fetched by its git blob hash from GitHub's API, which
# serves any blob ever pushed to the repo (one API request per such file; 60
# an hour per IP without a login). Only when that fails too (no network, a
# file never pushed) does it remove what it fetched, exit 3 and ask for
# --bundle.
#
# --bundle writes the commands to files of at most ~15,000 characters
# (refuses above 1,000,000) and prints where they are. Print each with `cat`
# in its own call and paste it into device_bash unchanged, in order: a tool
# result carries only ~20-30k characters, so 64,000-character commands
# arrived cut short (Cowork test, 2026-12-08). Each command checks its own
# chunk's sha256 and prints "chunk i/N ok"; the last one joins them, checks
# the whole bundle and prints READY.
#
# Every printed command uses one literal directory under $HOME/.clt/, created
# here with a random suffix; shell state does not carry across device_bash
# calls, so later commands must use that literal path too. The last line the
# local shell prints is "READY <dir>".
set -euo pipefail

REPO_RAW="${CLT_RAW_BASE:-https://raw.githubusercontent.com/StianOby/claude-legal-tools/main}"
REPO_API="${CLT_API_BASE:-https://api.github.com/repos/StianOby/claude-legal-tools}"
UA="claude-legal-tools-local-route (+https://github.com/StianOby/claude-legal-tools)"
CHUNK=15000
LIMIT=1000000

mode=github
if [ "${1:-}" = "--bundle" ]; then mode=bundle; shift; fi
# Default: the skill this copy of the script belongs to (<skill_dir>/scripts/).
dir="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
dir="${dir%/}"
[ -f "$dir/SKILL.md" ] || { echo "pack_for_local: no SKILL.md in $dir" >&2; exit 2; }
skill=$(basename "$dir")
rand=$(head -c 6 /dev/urandom | od -An -tx1 | tr -d ' \n')
run="\$HOME/.clt/$skill-$rand"

# Everything under scripts/ except the browser helpers (they run in the
# browser pane, never in a shell) and caches.
files=$(cd "$dir" && find scripts -type f ! -path 'scripts/browser/*' \
          ! -path '*/__pycache__/*' ! -name '*.pyc' | LC_ALL=C sort)
[ -n "$files" ] || { echo "pack_for_local: nothing under $dir/scripts" >&2; exit 2; }

if [ "$mode" = github ]; then
  # "<sha256> <git blob sha1> <path>" per file: the blob hash is what git
  # names the file's content by (sha1 of "blob <size>\0" + the bytes).
  manifest=$(cd "$dir" && for f in $files; do
    sum=$(sha256sum "$f" | cut -c1-64)
    blob=$({ printf 'blob %s\0' "$(wc -c < "$f" | tr -d ' ')"; cat "$f"; } | sha1sum | cut -c1-40)
    printf '%s %s %s\n' "$sum" "$blob" "$f"
  done)
  cat <<EOF
R="$run"; mkdir -p "\$R" && chmod 700 "\$R" && python3 - "\$R" <<'PY'
import hashlib, os, sys, urllib.request
root = sys.argv[1]
base = "$REPO_RAW/plugins/$skill/skills/$skill/"
blobs = "$REPO_API/git/blobs/"
manifest = """$manifest"""
def get(url, accept=None):
    headers = {"User-Agent": "$UA"}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=30).read()
bad = []
by_hash = 0
for line in manifest.strip().splitlines():
    want, blob, name = line.split(None, 2)
    data = None
    try:
        data = get(base + name)
    except Exception:
        pass
    if data is None or hashlib.sha256(data).hexdigest() != want:
        # Not main's version: ask for this exact content by its blob hash.
        try:
            data = get(blobs + blob, "application/vnd.github.raw")
        except Exception as e:
            bad.append(f"{name} ({e})"); continue
        if hashlib.sha256(data).hexdigest() != want:
            bad.append(name); continue
        by_hash += 1
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
if bad:
    import shutil
    shutil.rmtree(root, ignore_errors=True)   # no half-filled run directory
    try:
        os.rmdir(os.path.dirname(root))       # $HOME/.clt, when now empty
    except OSError:
        pass
    print("MISMATCH (use pack_for_local.sh --bundle):", *bad, sep="\n  ")
    sys.exit(3)
open(os.path.join(root, ".ready"), "w").write("ok\n")
if by_hash:
    print(f"{by_hash} file(s) differ from main: fetched by their git hash")
print("READY", root)
PY
EOF
  exit 0
fi

# --bundle
tgz=$(mktemp)
trap 'rm -f "$tgz"' EXIT
(cd "$dir" && tar czf - $files) > "$tgz"
sum=$(sha256sum "$tgz" | cut -d' ' -f1)
b64=$(base64 -w0 < "$tgz")
n=${#b64}
if [ "$n" -gt "$LIMIT" ]; then
  echo "pack_for_local: bundle is $n characters (limit $LIMIT); too big to paste." >&2
  exit 4
fi
parts=$(( (n + CHUNK - 1) / CHUNK ))
out=$(mktemp -d)
names=""
for ((i = 0; i < parts; i++)); do names="$names \"\$R/b.$i\""; done
for ((i = 0; i < parts; i++)); do
  chunk=${b64:i*CHUNK:CHUNK}
  csum=$(printf %s "$chunk" | sha256sum | cut -d' ' -f1)
  if [ "$i" -eq 0 ]; then
    pre="R=\"$run\"; mkdir -p \"\$R\" && chmod 700 \"\$R\" && "
  else
    pre="R=\"$run\"; test -d \"\$R\" || { echo \"run command 1 first\"; exit 4; }; "
  fi
  post=" && echo \"chunk $((i + 1))/$parts ok\""
  [ "$i" -eq $((parts - 1)) ] && post="$post && cat$names > \"\$R/b.b64\" && base64 -d \"\$R/b.b64\" > \"\$R/b.tgz\" && echo \"$sum  \$R/b.tgz\" | sha256sum -c --quiet && tar xzf \"\$R/b.tgz\" -C \"\$R\" && rm \"\$R\"/b.* && echo ok > \"\$R/.ready\" && echo \"READY \$R\""
  printf '%s\n' "${pre}printf %s '$chunk' > \"\$R/b.$i\" && echo \"$csum  \$R/b.$i\" | sha256sum -c --quiet${post}" > "$out/cmd_$((i + 1)).sh"
done
echo "# $parts command(s) in $out: cmd_1.sh ... cmd_$parts.sh"
echo "# Print each with: cat $out/cmd_<i>.sh   (one per call), then paste it"
echo "# into device_bash unchanged, in order. Each prints \"chunk i/$parts ok\";"
echo "# the last also prints READY <dir>."
