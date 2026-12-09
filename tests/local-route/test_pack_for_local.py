#!/usr/bin/env python3
"""Tests for shared/local-route/pack_for_local.sh: the GitHub mode fetches,
checks and installs the scripts; the --bundle commands
arrive in files small enough for one tool result, each checks its own chunk,
and together they rebuild the scripts exactly; the GitHub mode removes its
run directory on a MISMATCH. Runs the script with bash on a throwaway skill;
no network (the GitHub mode is pointed at a file:// URL).
Run: python tests/local-route/test_pack_for_local.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "shared" / "local-route" / "pack_for_local.sh"

failures = 0


def check(name, got, want):
    global failures
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        failures += 1


BASH = shutil.which("bash")
if not BASH or not shutil.which("sha256sum") or not shutil.which("base64"):
    print("SKIP: bash, sha256sum or base64 not available")
    sys.exit(0)

tmp = Path(tempfile.mkdtemp())
home = tmp / "home"
home.mkdir()
skill = tmp / "plugins" / "demo" / "skills" / "demo"
(skill / "scripts").mkdir(parents=True)
(skill / "SKILL.md").write_text("---\nname: demo\n---\n", encoding="utf-8")
# Random bytes do not compress: ~45 kB of base64, so several chunks.
(skill / "scripts" / "big.bin").write_bytes(os.urandom(33000))
(skill / "scripts" / "tool.py").write_text("print('hi')\n", encoding="utf-8")
env = {**os.environ, "HOME": str(home)}


def host_path(p):
    """A path bash printed, as Python sees it (Git Bash on Windows prints
    /tmp/... and /c/...)."""
    if os.name == "nt" and shutil.which("cygpath"):
        p = subprocess.run(["cygpath", "-w", p], capture_output=True, text=True).stdout.strip()
    return Path(p)


def sh(cmd, **kw):
    # On stdin, as device_bash gets it: a 15k-character -c argument is
    # mangled by Windows' command-line quoting on the way to Git Bash.
    return subprocess.run([BASH], input=cmd, capture_output=True, text=True, env=env, **kw)


def posix(p):
    """A path bash on this OS understands (Git Bash on Windows needs /c/...)."""
    if os.name == "nt" and shutil.which("cygpath"):
        return subprocess.run(["cygpath", "-u", str(p)], capture_output=True, text=True).stdout.strip()
    return str(p)


# tmp stands in for the repo root on raw.githubusercontent.com.
genv = {**env, "HOME": posix(home), "CLT_RAW_BASE": tmp.as_uri()}
(skill / "scripts" / "browser").mkdir()
(skill / "scripts" / "browser" / "x.js").write_text("// browser only\n", encoding="utf-8")

print("GitHub mode: one command fetches, checks and installs the scripts")
r = subprocess.run([BASH, posix(PACK), posix(skill)], capture_output=True, text=True, env=genv)
check("exit 0", r.returncode, 0)
check("browser helper not in manifest", "browser/x.js" in r.stdout, False)
r1 = subprocess.run([BASH], input=r.stdout, capture_output=True, text=True, env=genv)
check("local side exits 0", r1.returncode, 0)
ready = [l for l in r1.stdout.splitlines() if l.startswith("READY ")]
check("prints READY <dir>", len(ready), 1)
runs = list((home / ".clt").glob("demo-*"))
check("one run dir under $HOME/.clt", len(runs), 1)
check("files copied", (runs[0] / "scripts" / "tool.py").read_bytes() == (skill / "scripts" / "tool.py").read_bytes(), True)
check(".ready written", (runs[0] / ".ready").exists(), True)

print("GitHub mode, no skill_dir argument: found from the script's own location")
shutil.rmtree(home / ".clt")
shutil.copy(PACK, skill / "scripts" / "pack_for_local.sh")
r = subprocess.run([BASH, posix(skill / "scripts" / "pack_for_local.sh")], capture_output=True,
                   text=True, env=genv, cwd=tmp)
check("exit 0", r.returncode, 0)
r1 = subprocess.run([BASH], input=r.stdout, capture_output=True, text=True, env=genv)
check("local side exits 0", r1.returncode, 0)
check("READY under demo-", "/.clt/demo-" in r1.stdout, True)
(skill / "scripts" / "pack_for_local.sh").unlink()
shutil.rmtree(home / ".clt")
shutil.rmtree(skill / "scripts" / "browser")


print("--bundle: commands in files, each under ~16k characters")
r = subprocess.run([BASH, str(PACK), "--bundle", str(skill)], capture_output=True, text=True, env=env)
check("exit 0", r.returncode, 0)
m = re.search(r"# (\d+) command\(s\) in (\S+):", r.stdout)
check("names the files", bool(m), True)
parts, out = int(m.group(1)), host_path(m.group(2))
cmds = [(out / f"cmd_{i}.sh").read_text(encoding="utf-8") for i in range(1, parts + 1)]
check("several parts", parts >= 3, True)
check("each command fits one tool result", max(len(c) for c in cmds) < 16000, True)
check("printed output is short", len(r.stdout) < 1000, True)

print("--bundle: a damaged chunk fails at once")
bad = cmds[1]
i = bad.index("printf %s '") + len("printf %s '") + 10
bad = bad[:i] + ("A" if bad[i] != "A" else "B") + bad[i + 1:]
first = sh(cmds[0])
check("command 1 ok", (first.returncode, "chunk 1/" in first.stdout), (0, True))
r2 = sh(bad)
check("damaged command 2 fails", r2.returncode != 0, True)
check("no 'ok' for it", "chunk 2/" in r2.stdout, False)

print("--bundle: pasted in order, the scripts arrive intact")
for c in cmds[1:]:
    r3 = sh(c)
last = r3.stdout.strip().splitlines()[-1]
check("READY", last.startswith("READY "), True)
run = host_path(last.split(" ", 1)[1])
check("files identical", [(run / "scripts" / n).read_bytes() == (skill / "scripts" / n).read_bytes()
                          for n in ("big.bin", "tool.py")], [True, True])
check(".ready written", (run / ".ready").exists(), True)
check("chunk files removed", sorted(p.name for p in run.glob("b.*")), [])

print("--bundle: a later command without command 1 says so")
other = subprocess.run([BASH, str(PACK), "--bundle", str(skill)], capture_output=True, text=True, env=env)
out2 = host_path(re.search(r"in (\S+):", other.stdout).group(1))
r4 = sh((out2 / "cmd_2.sh").read_text(encoding="utf-8"))
check("refuses", (r4.returncode, "run command 1 first" in r4.stdout), (4, True))

print("GitHub mode: a MISMATCH leaves no run directory behind")
if shutil.which("python3"):
    served = tmp / "served" / "plugins" / "demo" / "skills" / "demo" / "scripts"
    served.mkdir(parents=True)
    (served / "big.bin").write_bytes(b"something else")
    (served / "tool.py").write_text("print('hi')\n", encoding="utf-8")
    shutil.rmtree(home / ".clt", ignore_errors=True)
    api = tmp / "api"   # stands in for api.github.com/repos/<owner>/<repo>
    (api / "git" / "blobs").mkdir(parents=True)
    genv = {**env, "CLT_RAW_BASE": (tmp / "served").as_uri(), "CLT_API_BASE": api.as_uri()}
    cmd = subprocess.run([BASH, str(PACK), str(skill)], capture_output=True, text=True, env=genv).stdout
    r5 = subprocess.run([BASH], input=cmd, capture_output=True, text=True, env=genv)
    check("exit 3", r5.returncode, 3)
    check("names the file", "big.bin" in r5.stdout, True)
    check("nothing left under $HOME/.clt", list((home / ".clt").glob("*")) if (home / ".clt").exists() else [], [])

    print("GitHub mode: a file that differs on main is fetched by its git hash")
    import hashlib
    data = (skill / "scripts" / "big.bin").read_bytes()
    blob = hashlib.sha1(b"blob %d" % len(data) + bytes([0]) + data).hexdigest()
    check("manifest carries the git blob hash", blob in cmd, True)
    (api / "git" / "blobs" / blob).write_bytes(data)
    r7 = subprocess.run([BASH], input=cmd, capture_output=True, text=True, env=genv)
    check("exit 0", r7.returncode, 0)
    check("says one file came by hash", "1 file(s) differ from main" in r7.stdout, True)
    last = r7.stdout.strip().splitlines()[-1]
    check("READY", last.startswith("READY "), True)
    run = host_path(last.split(" ", 1)[1])
    check("the right bytes", (run / "scripts" / "big.bin").read_bytes() == data, True)
    shutil.rmtree(home / ".clt", ignore_errors=True)

    print("GitHub mode: a blob with other content is refused")
    (api / "git" / "blobs" / blob).write_bytes(b"tampered")
    r8 = subprocess.run([BASH], input=cmd, capture_output=True, text=True, env=genv)
    check("exit 3", r8.returncode, 3)
else:
    print("  skip (no python3)")

print("--bundle: over the hard limit it refuses")
(skill / "scripts" / "huge.bin").write_bytes(os.urandom(800_000))
r6 = subprocess.run([BASH, str(PACK), "--bundle", str(skill)], capture_output=True, text=True, env=env)
check("exit 4", r6.returncode, 4)

shutil.rmtree(tmp, ignore_errors=True)
print(f"{failures} failure(s)" if failures else "all ok")
sys.exit(1 if failures else 0)
