#!/usr/bin/env python3
"""
ocr_chunked.py — OCR a PDF in resumable chunks, each of which fits one Cowork
bash call. Calls have been cut off at ~180 s even with a 600 s timeout
requested, so the default --time-budget (140 s) stays under that.

Splits the input PDF into single-page PDFs, OCRs each with ocrmypdf
(--skip-text, full preprocessing — same quality as a one-shot ocrmypdf run),
caches per-page output on disk, and concatenates when every page is done.
Each invocation picks up where the previous one left off, so:

    # Call until exit 0:
    python ocr_chunked.py --pdf book.pdf --out book.searchable.pdf

works whether the book is 20 pages or 500.

Cache layout (under --cache-dir, default <pdf_dir>/.ocr_cache/<pdf_stem>/):

    pages/         single-page PDFs extracted from the input
      page-0001.pdf
      ...
    ocred/         per-page OCR output (idempotent — skipped if present)
      page-0001.pdf
      ...
    manifest.json  {input_path, input_mtime, total_pages, languages}

Exit codes:
    0  every page OCRed and the merged PDF was written.
    2  partial progress — re-invoke to continue.
    1  invalid arguments / unrecoverable error, including a call in which
       no page could be OCRed at all (the last ocrmypdf error is printed).

Re-invoke while the exit code is 2; stop on 0 or 1. In a chat sandbox, make
each invocation its own bash call.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import (FIRST_COMPLETED, ThreadPoolExecutor, wait)
from pathlib import Path
from typing import List, Optional, Tuple

# The plugin's version (plugin.json); tests/nbno checks that they agree.
VERSION = "2.2.0"
USER_AGENT = f"nbno-skill/{VERSION} (+https://github.com/StianOby/claude-legal-tools)"

# Mirror the install-target / preflight helpers from zotero_book.py.
# Kept inline so ocr_chunked.py is usable as a standalone script too.

def _pylib_target() -> Path:
    out = os.environ.get("NBNO_PYLIB")
    if out:
        return Path(out).expanduser().resolve()
    out_dir = os.environ.get("NBNO_OUT_DIR")
    if out_dir:
        return Path(out_dir).expanduser().resolve() / "_pylib"
    return Path.home() / ".local" / "share" / "nbno" / "_pylib"


def _ensure_pylib_on_path() -> Path:
    target = _pylib_target()
    target.mkdir(parents=True, exist_ok=True)
    if str(target) not in sys.path:
        sys.path.insert(0, str(target))
    bin_dir = target / "bin"
    bin_dir.mkdir(exist_ok=True)
    if str(bin_dir) not in os.environ.get("PATH", "").split(":"):
        os.environ["PATH"] = f"{bin_dir}:{os.environ.get('PATH', '')}"
    cur_pp = os.environ.get("PYTHONPATH", "")
    if str(target) not in cur_pp.split(":"):
        os.environ["PYTHONPATH"] = (
            f"{target}:{cur_pp}" if cur_pp else str(target)
        )
    return target


# The pinned versions (requirements.txt beside this script, kept current by
# Dependabot), used as constraints; as zotero_book.pip_install_pinned.
CONSTRAINTS = Path(__file__).resolve().parent / "requirements.txt"


def _pip_install(packages: List[str]) -> int:
    target = _ensure_pylib_on_path()
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--no-cache-dir",
           "--break-system-packages", "--target", str(target), "--upgrade"]
    if not CONSTRAINTS.exists():
        return subprocess.call(cmd + packages)
    rc = subprocess.call(cmd + ["-c", str(CONSTRAINTS)] + packages)
    if rc != 0:
        print(f"[ocr] WARNING: the pinned versions in {CONSTRAINTS.name} could not be installed "
              f"on Python {sys.version.split()[0]}; retrying {' '.join(packages)} without them",
              file=sys.stderr)
        rc = subprocess.call(cmd + packages)
    return rc


def _which(binary: str) -> Optional[str]:
    found = shutil.which(binary)
    if found:
        return found
    cand = _pylib_target() / "bin" / binary
    if cand.exists() and os.access(cand, os.X_OK):
        return str(cand)
    return None


def usable_cpus() -> int:
    """CPUs this process may actually use. os.cpu_count() reports the host's
    cores; a sandbox limited by CPU affinity or a cgroup quota gets fewer."""
    n = os.cpu_count() or 1
    try:
        n = min(n, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        pass
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            n = min(n, int(quota) // int(period))
    except (OSError, ValueError):
        pass
    return max(1, n)


def default_ocr_jobs() -> int:
    """Parallel ocrmypdf workers: the usable CPUs less one, at most 6, so one
    core is left for Ghostscript and the rest of the run (ocr_env holds each
    Tesseract to its share). On the Cowork local VM (4 CPUs) 3 jobs did ~48
    pages/min against ~15 with the old half-the-CPUs default (2026-12-08);
    the 2-vCPU cloud sandbox gets 1, as before (4 there thrashed to ~24
    s/page against ~4 s/page with 1)."""
    return max(1, min(6, usable_cpus() - 1))


def ocr_env(jobs: int) -> dict:
    """Environment for ocrmypdf: cap Tesseract's OpenMP threads so that
    jobs x threads stays within the usable CPUs."""
    env = os.environ.copy()
    env.setdefault("OMP_THREAD_LIMIT", str(max(1, usable_cpus() // jobs)))
    return env


# Language models come from tessdata_fast, the set Debian/Ubuntu package.
# Tried in order. Not github.com/<repo>/raw/...: the cloud sandbox's proxy
# answers 403 for any github.com repo path not attached to the session
# (Cowork probe 2026-11-27); raw.githubusercontent.com and jsDelivr pass.
TESSDATA_URLS = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{code}.traineddata",
    "https://cdn.jsdelivr.net/gh/tesseract-ocr/tessdata_fast@main/{code}.traineddata",
)


def fetch_tessdata(code: str) -> bytes:
    """The tessdata_fast model for `code`, from the first source that
    serves it. Raises the last error when none does."""
    last = None
    for url in TESSDATA_URLS:
        try:
            req = urllib.request.Request(url.format(code=code),
                                         headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except (OSError, http.client.HTTPException) as exc:
            last = exc
    raise last


def _tessdata_dir() -> Path:
    """Where fetched language models live: beside _pylib, so they survive
    across Cowork bash calls the same way the pip installs do."""
    return _pylib_target().parent / "_tessdata"


def _list_langs() -> Tuple[set, Optional[Path]]:
    """Installed tesseract languages, and the tessdata dir they come from
    (read from the 'List of available languages in "<dir>"' header)."""
    out = subprocess.run(["tesseract", "--list-langs"],
                         capture_output=True, text=True, timeout=10)
    langs, source = set(), None
    for ln in (out.stdout + out.stderr).splitlines():
        ln = ln.strip()
        if ln.startswith("List of available"):
            m = re.search(r'"([^"]+)"', ln)
            if m:
                source = Path(m.group(1))
        elif ln and " " not in ln:
            langs.add(ln)
    if source is None or source.resolve() == _tessdata_dir().resolve():
        # No dir printed, or it is our own fetch dir (TESSDATA_PREFIX from an
        # earlier run): find the system one so its files get copied along.
        source = _guess_tessdata_dir() or source
    return langs, source


# Tesseract 4.x prints "List of available languages (2):" without the
# directory (seen on the Cowork local VM, 4.1.1, 2026-09-30). Without it
# _fetch_tessdata() copied nothing and pointed TESSDATA_PREFIX at a dir with
# only the fetched model, so tesseract could not even load eng.
_TESSDATA_GLOBS = (
    "/usr/share/tesseract-ocr/*/tessdata",
    "/usr/share/tesseract-ocr/tessdata",
    "/usr/share/tessdata",
    "/usr/local/share/tessdata",
    "/usr/local/share/tesseract-ocr/*/tessdata",
    "/opt/homebrew/share/tessdata",
)


def _guess_tessdata_dir() -> Optional[Path]:
    """The system tessdata dir (the first standard location holding any
    model), for when tesseract did not say where it is."""
    import glob
    for pattern in _TESSDATA_GLOBS:
        for c in sorted(glob.glob(pattern), reverse=True):
            if any(Path(c).glob("*.traineddata")):
                return Path(c)
    return None


def _fetch_tessdata(codes: List[str], system_dir: Optional[Path]) -> List[str]:
    """Download missing language models into a private tessdata dir and
    point TESSDATA_PREFIX at it. Returns the codes now present there.

    Cowork sandboxes have shipped with only eng+osd and no root for apt-get,
    while github.com is reachable. ocrmypdf needs more than .traineddata
    files, so the system dir's models, configs/, tessconfigs/ and pdf.ttf
    are copied along — whichever of them exist; tessconfigs/ is missing on
    some installs.
    """
    target = _tessdata_dir()
    target.mkdir(parents=True, exist_ok=True)
    if (system_dir and system_dir.is_dir()
            and system_dir.resolve() != target.resolve()):
        for item in system_dir.iterdir():
            dst = target / item.name
            if dst.exists():
                continue
            try:
                if item.is_dir() and item.name in ("configs", "tessconfigs"):
                    shutil.copytree(item, dst, copy_function=shutil.copyfile)
                elif item.suffix == ".traineddata" or item.name == "pdf.ttf":
                    shutil.copyfile(item, dst)
            except OSError as exc:
                print(f"[ocr] could not copy {item} ({exc})", file=sys.stderr)
    present = []
    for code in codes:
        dst = target / f"{code}.traineddata"
        if not dst.exists():
            try:
                data = fetch_tessdata(code)
            except (OSError, http.client.HTTPException) as exc:
                print(f"[ocr] could not fetch {code}.traineddata ({exc})",
                      file=sys.stderr)
                continue
            if len(data) < 100_000:   # an error page, not a model
                print(f"[ocr] no tessdata_fast model for {code!r}",
                      file=sys.stderr)
                continue
            dst.write_bytes(data)
        present.append(code)
    if present:
        os.environ["TESSDATA_PREFIX"] = str(target)
    return present


def tesseract_preflight(requested: str) -> str:
    """Make the requested language packs available, or degrade.

    A pack that is not installed is fetched from tessdata_fast into
    _tessdata/ (see _fetch_tessdata); a model fetched by an earlier call —
    or by zotero_book.py — is reused. Codes that still cannot be had are
    dropped with a warning. When *none* of the requested packs is
    available, fall back to `eng` if that is, with a loud warning — a
    Norwegian book through the English model is worse than `nor`, but it is
    a text layer, and the alternative is ocrmypdf failing on every page.
    With no usable pack at all, exit with the install hint instead of
    letting tesseract fail per page.
    """
    if shutil.which("tesseract") is None:
        return requested
    tdir = _tessdata_dir()
    if not os.environ.get("TESSDATA_PREFIX") and any(tdir.glob("*.traineddata")):
        os.environ["TESSDATA_PREFIX"] = str(tdir)
    try:
        available, system_dir = _list_langs()
    except (subprocess.TimeoutExpired, OSError):
        return requested
    codes = [c for c in requested.split("+") if c]
    missing = [c for c in codes if c not in available]
    if missing:
        got = _fetch_tessdata(missing, system_dir)
        if got:
            print(f"[ocr] fetched {'+'.join(got)} from tessdata_fast into "
                  f"{tdir} (TESSDATA_PREFIX set)", file=sys.stderr)
            try:
                available, _ = _list_langs()
            except (subprocess.TimeoutExpired, OSError):
                available |= set(got)
    kept = [c for c in codes if c in available]
    missing = [c for c in codes if c not in available]
    if not missing:
        return requested
    if kept:
        print(f"[ocr] missing tesseract pack(s): {'+'.join(missing)}; "
              f"degrading to {'+'.join(kept)}", file=sys.stderr)
        return "+".join(kept)
    installed = ", ".join(sorted(available)) or "(none)"
    if "eng" in available:
        print(f"[ocr] WARNING: none of the requested tesseract pack(s) "
              f"({requested}) is installed or could be fetched (installed: "
              f"{installed}); falling back to eng. Expect worse recognition "
              f"of Norwegian text — install with: apt-get install "
              f"tesseract-ocr-nor", file=sys.stderr)
        return "eng"
    raise SystemExit(
        f"ERROR: none of the requested tesseract pack(s) ({requested}) is "
        f"installed or could be fetched, and eng is not available either "
        f"(installed: {installed}). Install with: apt-get install "
        f"tesseract-ocr-nor, or pass --langs with an installed code."
    )


def _ensure_ocrmypdf() -> str:
    binary = _which("ocrmypdf")
    if binary:
        return binary
    print("[ocr] installing ocrmypdf to persistent target...", file=sys.stderr)
    rc = _pip_install(["ocrmypdf"])
    binary = _which("ocrmypdf")
    if rc != 0 or binary is None:
        sys.exit(
            "ERROR: failed to install ocrmypdf. Install manually with: "
            f"pip install --target {_pylib_target()} -c {CONSTRAINTS} ocrmypdf"
        )
    return binary


def _ensure_pikepdf():
    try:
        import pikepdf  # type: ignore
        return pikepdf
    except ImportError:
        pass
    print("[ocr] installing pikepdf to persistent target...", file=sys.stderr)
    rc = _pip_install(["pikepdf"])
    if rc != 0:
        sys.exit(
            "ERROR: failed to install pikepdf. Install manually with: "
            f"pip install --target {_pylib_target()} -c {CONSTRAINTS} pikepdf"
        )
    _ensure_pylib_on_path()
    import pikepdf  # type: ignore
    return pikepdf


def _pdf_cache_key(pdf_path: Path) -> str:
    """Stable per-input-file key.

    Hashes (absolute_path, mtime, size) so re-OCRing the same file picks up
    where it left off, but a re-downloaded PDF with the same name correctly
    invalidates the cache.
    """
    st = pdf_path.stat()
    payload = f"{pdf_path.resolve()}::{st.st_mtime_ns}::{st.st_size}"
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def _split_pages(pikepdf, pdf_path: Path, pages_dir: Path) -> int:
    """Extract each page as page-NNNN.pdf. Skips files that already exist."""
    pages_dir.mkdir(parents=True, exist_ok=True)
    with pikepdf.Pdf.open(str(pdf_path)) as src:
        total = len(src.pages)
        for i, page in enumerate(src.pages, start=1):
            out = pages_dir / f"page-{i:04d}.pdf"
            if out.exists():
                continue
            single = pikepdf.Pdf.new()
            single.pages.append(page)
            single.save(str(out))
            single.close()
    return total


def _ocr_page(ocrmypdf_bin: str, src: Path, dst: Path,
              languages: str, env: dict) -> Tuple[Path, int, str]:
    """OCR a single-page PDF. Returns (dst, returncode, tail of stderr)."""
    proc = subprocess.run(
        # --output-type pdf: plain PDF, not PDF/A (see run_ocrmypdf in
        # zotero_book.py).
        [ocrmypdf_bin, "--language", languages, "--skip-text",
         "--optimize", "1", "--output-type", "pdf", "--jobs", "1", "--quiet",
         str(src), str(dst)],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env,
        text=True, errors="replace",
    )
    return dst, proc.returncode, "\n".join(proc.stderr.strip().splitlines()[-8:])


def _is_valid_pdf(pikepdf, path: Path) -> bool:
    """Quick structural check.

    Sandbox timeouts can kill ocrmypdf mid-write, leaving files that look
    fine in `ls` but raise "root of pages tree has no /Kids array" on open.
    Without this check the resumable batch treats them as done and skips,
    so the failure only surfaces during the final merge.
    """
    try:
        with pikepdf.Pdf.open(str(path)) as src:
            return len(src.pages) > 0
    except Exception:
        return False


def _purge_corrupt_cache(pikepdf, ocred_dir: Path) -> int:
    """Walk the OCR cache and delete any file that won't open.

    Run once at startup so partially-written files from a previous,
    killed call get regenerated on this pass.
    """
    removed = 0
    for p in sorted(ocred_dir.glob("page-*.pdf")):
        if not _is_valid_pdf(pikepdf, p):
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def _cleanup_cache(cache_dir: Path, keep: bool) -> None:
    """Delete the per-page cache directory after a successful merge.

    Called only on the success path; partial exits leave the cache so the
    next call can resume. Also prunes the empty parent (`.ocr_cache/<stem>/`)
    to avoid littering — but only if it's actually empty after our removal.
    """
    if keep:
        print(f"[ocr] keeping intermediates: {cache_dir}", file=sys.stderr)
        return
    parent = cache_dir.parent
    shutil.rmtree(cache_dir, ignore_errors=True)
    try:
        parent.rmdir()
    except OSError:
        pass


def _merge(pikepdf, ocred_dir: Path, out_path: Path, total: int) -> None:
    merged = pikepdf.Pdf.new()
    try:
        for i in range(1, total + 1):
            p = ocred_dir / f"page-{i:04d}.pdf"
            if not p.exists():
                raise SystemExit(
                    f"ERROR: page {i} missing from OCR cache ({p})"
                )
            # Each source is closed before merged.save() runs. That is safe
            # because pikepdf's pages.extend() copies foreign pages into
            # `merged` eagerly (verified on pikepdf 10.11 / libqpdf 12.3
            # with OCRed pages carrying fonts and image XObjects: the merged
            # file passes qpdf --check and keeps its text). Keeping hundreds
            # of single-page sources open until save() would instead risk
            # the file-descriptor limit on a long book.
            with pikepdf.Pdf.open(str(p)) as src:
                merged.pages.extend(src.pages)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        merged.save(str(out_path))
    finally:
        merged.close()


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--pdf", required=True, help="Input PDF to OCR.")
    ap.add_argument("--out", default=None,
                    help="Output PDF (default: overwrite --pdf in place).")
    ap.add_argument("--langs", default="nor",
                    help="Tesseract language string (default: nor; fetched "
                         "from tessdata_fast when not installed).")
    ap.add_argument("--cache-dir", default=None,
                    help="Per-page cache root (default: "
                         "<pdf_dir>/.ocr_cache/<pdf_stem>/<hash>).")
    ap.add_argument("--time-budget", type=float, default=140.0,
                    help="Stop launching new pages after this many seconds "
                         "(default: 140). Cowork has cut bash calls off at "
                         "~180 s whatever timeout was requested, so do not "
                         "go above ~150.")
    ap.add_argument("--jobs", type=int, default=None,
                    help="Parallel ocrmypdf workers (default: the usable "
                         "CPUs less one, at most 6 — 1 on a 2-vCPU sandbox, "
                         "3 on the 4-CPU local VM).")
    ap.add_argument("--keep-intermediates", action="store_true",
                    help="Keep the per-page cache directory after merging. "
                         "By default the cache is deleted on a successful "
                         "merge; partial exits always preserve the cache so "
                         "the next call can resume.")
    args = ap.parse_args(argv)
    if args.jobs is None:
        args.jobs = default_ocr_jobs()
    args.jobs = max(1, args.jobs)

    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.exists():
        sys.exit(f"ERROR: {pdf_path} does not exist.")
    out_path = Path(args.out).expanduser().resolve() if args.out else pdf_path

    # Pin pip --target installs to the output directory so they survive
    # across bash invocations in Cowork.
    os.environ.setdefault("NBNO_OUT_DIR", str(out_path.parent))
    # Always, not only when installing: an ocrmypdf found in _pylib/bin
    # cannot import its own package without _pylib on PYTHONPATH, and every
    # page then fails.
    _ensure_pylib_on_path()

    cache_root = (
        Path(args.cache_dir).expanduser().resolve()
        if args.cache_dir
        else pdf_path.parent / ".ocr_cache" / pdf_path.stem
    )
    key = _pdf_cache_key(pdf_path)
    cache_dir = cache_root / key
    pages_dir = cache_dir / "pages"
    ocred_dir = cache_dir / "ocred"
    ocred_dir.mkdir(parents=True, exist_ok=True)

    pikepdf = _ensure_pikepdf()
    ocrmypdf_bin = _ensure_ocrmypdf()
    langs = tesseract_preflight(args.langs)
    # After the preflight, which may point TESSDATA_PREFIX at a fetched
    # model: an env copied before it sent every page to ocrmypdf without
    # that variable, and every page failed for want of `nor` (2026-11-26).
    env = ocr_env(args.jobs)

    print(f"[ocr] splitting {pdf_path.name} into per-page PDFs...",
          file=sys.stderr)
    total = _split_pages(pikepdf, pdf_path, pages_dir)

    purged = _purge_corrupt_cache(pikepdf, ocred_dir)
    if purged:
        print(f"[ocr] removed {purged} corrupt cache file(s) from a prior "
              "killed run; they will be regenerated.", file=sys.stderr)

    manifest = {
        "input_path": str(pdf_path),
        "input_mtime_ns": pdf_path.stat().st_mtime_ns,
        "total_pages": total,
        "languages": langs,
    }
    (cache_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))

    pending: List[Path] = [
        pages_dir / f"page-{i:04d}.pdf"
        for i in range(1, total + 1)
        if not (ocred_dir / f"page-{i:04d}.pdf").exists()
    ]
    done_before = total - len(pending)
    print(f"[ocr] {done_before}/{total} pages already OCRed; "
          f"{len(pending)} pending. Budget: {args.time_budget:.0f}s, "
          f"jobs: {args.jobs} (usable CPUs: {usable_cpus()}).",
          file=sys.stderr)

    if not pending:
        print("[ocr] all pages cached; merging output...", file=sys.stderr)
        _merge(pikepdf, ocred_dir, out_path, total)
        _cleanup_cache(cache_dir, keep=args.keep_intermediates)
        print(f"[ocr] DONE: {out_path} ({out_path.stat().st_size/1e6:.1f} MB)")
        return 0

    t0 = time.time()
    ocred_now = 0
    # Keep at most `jobs` pages in flight and top up as they finish, so the
    # time budget actually bounds the call. Submitting the whole backlog up
    # front (as an earlier version did) queues every page in milliseconds:
    # the budget check then never fires and the call runs until the entire
    # book is OCRed — or, in a sandbox, until it is killed.
    pending_iter = iter(pending)
    failed_now = 0
    last_err = ""
    # Pages that failed in a row with none OCRed in this call: past this,
    # the cause is the setup, not the page, so stop rather than fail every
    # page until the budget runs out.
    give_up_after = max(4, 2 * args.jobs)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        in_flight = {}

        def submit_next() -> bool:
            if time.time() - t0 >= args.time_budget:
                return False
            if ocred_now == 0 and failed_now >= give_up_after:
                return False
            try:
                src = next(pending_iter)
            except StopIteration:
                return False
            dst = ocred_dir / src.name
            in_flight[pool.submit(_ocr_page, ocrmypdf_bin, src, dst, langs, env)] = dst
            return True

        for _ in range(args.jobs):
            if not submit_next():
                break

        while in_flight:
            done, _pending = wait(list(in_flight), return_when=FIRST_COMPLETED)
            for fut in done:
                dst = in_flight.pop(fut)
                try:
                    dst, rc, err = fut.result()
                except Exception as exc:      # noqa: BLE001 - report and retry later
                    rc, err = 1, f"{type(exc).__name__}: {exc}"
                if rc == 0 and dst.exists() and _is_valid_pdf(pikepdf, dst):
                    ocred_now += 1
                else:
                    failed_now += 1
                    last_err = (f"{dst.name}: ocrmypdf exit {rc}"
                                + (f"\n{err}" if err else ""))
                    # Remove partial / structurally-broken output so the next
                    # call retries. Without the _is_valid_pdf gate, sandbox
                    # timeouts that kill us mid-write would leave files that
                    # only fail at merge time.
                    try:
                        dst.unlink()
                    except OSError:
                        pass
                submit_next()

    elapsed = time.time() - t0
    done_now = sum(
        1 for i in range(1, total + 1)
        if (ocred_dir / f"page-{i:04d}.pdf").exists()
    )
    print(f"[ocr] this call: {ocred_now} pages in {elapsed:.1f}s "
          f"(budget {args.time_budget:.0f}s). "
          f"Total cached: {done_now}/{total}.", file=sys.stderr)
    if failed_now:
        print(f"[ocr] {failed_now} page(s) failed this call; last error:\n"
              f"{last_err}", file=sys.stderr)
    if ocred_now == 0 and failed_now:
        print("[ocr] ERROR: no page could be OCRed in this call, so re-running "
              "will not help. Fix the error above first.", file=sys.stderr)
        return 1

    if done_now < total:
        print("[ocr] PARTIAL — re-invoke to continue.", file=sys.stderr)
        return 2

    print("[ocr] all pages OCRed; merging output...", file=sys.stderr)
    _merge(pikepdf, ocred_dir, out_path, total)
    _cleanup_cache(cache_dir, keep=args.keep_intermediates)
    print(f"[ocr] DONE: {out_path} ({out_path.stat().st_size/1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
