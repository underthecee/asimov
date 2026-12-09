"""Build the web client for the gateway (scripts/web_play.py) with the pinned Godot, on a Mac or Linux box.

    python scripts/build_web.py [--godot PATH] [--out build/web-live] [--install-template] [--keep-archive] [--any-version]
    python scripts/build_web.py --bundle RUN_DIR [--out build/web-demo] ...

The pins (GODOT_VERSION, TEMPLATES_URL, TEMPLATES_SHA512) are read from .github/workflows/godot.yml, so the
local build uses exactly what CI uses. Godot is found from --godot, then $GODOT, then the macOS app bundle,
then `godot` on PATH; its `--version` must equal GODOT_VERSION unless --any-version.

The Web preset needs two files from the export templates: version.txt and web_nothreads_release.zip. When
they are missing, --install-template downloads the 1 GB templates archive (resuming a partial download),
checks its SHA-512 against the pin, and extracts only those two members under fixed names. Exits 0 on a
build, 1 on a missing tool, template or output, 2 when the downloaded archive's SHA-512 is wrong (the
archive is deleted; run again to download it afresh).

Godot may rewrite client/godot/export_presets.cfg while exporting; its exact bytes are restored afterwards.
The build is unbundled (no client/godot/bundled/playback.json.gz needed): the gateway serves it live.

--bundle RUN_DIR (a run directory, or its events.jsonl(.gz)) builds a static replay demo instead: the run is
packed with client/godot/tools/make_playback.py into client/godot/bundled/playback.json.gz for the export only,
and the project is left as it was (a pack that was there is restored byte for byte, one that wasn't is removed).
The stamp names the run by its directory name and the hashes of the log and pack, never a local path.
"""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "godot.yml")
PROJECT = os.path.join(ROOT, "client", "godot")
MAKE_PLAYBACK = os.path.join(PROJECT, "tools", "make_playback.py")
MAC_GODOT = "/Applications/Godot.app/Contents/MacOS/Godot"
TEMPLATE_VERSION = "4.3.stable"
# templates archive member -> name in the templates dir; nothing else is ever extracted
WEB_MEMBERS = {"templates/version.txt": "version.txt",
               "templates/web_nothreads_release.zip": "web_nothreads_release.zip"}
OUTPUTS = ("index.html", "index.js", "index.wasm", "index.pck")
CHUNK = 1 << 20


class BuildError(Exception):
    code = 1


class TemplateHashError(BuildError):
    code = 2


def parse_workflow_pins(path=WORKFLOW):
    """{"GODOT_VERSION", "TEMPLATES_URL", "TEMPLATES_SHA512"} from the workflow's env block."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    pins = {}
    for key in ("GODOT_VERSION", "TEMPLATES_URL", "TEMPLATES_SHA512"):
        m = re.search(rf"^\s*{key}:\s*['\"]?([^'\"\s#]+)", text, re.M)
        if not m:
            raise BuildError(f"{key} not found in {path}")
        pins[key] = m.group(1)
    if not re.fullmatch(r"[0-9a-f]{128}", pins["TEMPLATES_SHA512"]):
        raise BuildError(f"TEMPLATES_SHA512 in {path} is not a SHA-512 hex digest")
    return pins


def find_godot(override=None):
    """The Godot binary to use, or None."""
    if override:
        return override
    if os.environ.get("GODOT"):
        return os.environ["GODOT"]
    if sys.platform == "darwin" and os.access(MAC_GODOT, os.X_OK):
        return MAC_GODOT
    return shutil.which("godot")


def godot_version(godot):
    p = subprocess.run([godot, "--headless", "--version"], capture_output=True, text=True)
    lines = p.stdout.strip().splitlines()
    return lines[-1].strip() if lines else ""


def templates_dir(platform=sys.platform, version=TEMPLATE_VERSION):
    """Where the Godot editor looks for export templates on this platform."""
    home = os.path.expanduser("~")
    if platform == "darwin":
        return os.path.join(home, "Library", "Application Support", "Godot", "export_templates", version)
    return os.path.join(home, ".local", "share", "godot", "export_templates", version)


def cache_dir(platform=sys.platform):
    home = os.path.expanduser("~")
    if platform == "darwin":
        return os.path.join(home, "Library", "Caches", "asiimov")
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(home, ".cache"), "asiimov")


def missing_templates(dest_dir, version=TEMPLATE_VERSION):
    """What is wrong with the web templates in dest_dir, as a list of reasons (empty when usable)."""
    bad = []
    try:
        with open(os.path.join(dest_dir, "version.txt"), encoding="utf-8") as f:
            if f.read().strip() != version:
                bad.append(f"version.txt is not {version}")
    except OSError:
        bad.append("version.txt is missing")
    web = os.path.join(dest_dir, "web_nothreads_release.zip")
    if not os.path.isfile(web) or os.path.getsize(web) == 0:
        bad.append("web_nothreads_release.zip is missing or empty")
    return bad


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def sha512_file(path):
    h = hashlib.sha512()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def download(url, path):
    """Stream url to path, resuming from path + ".part" when a partial download is there."""
    part = path + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    req = urllib.request.Request(url, headers={"User-Agent": "asiimov-build-web"})
    if have:
        req.add_header("Range", f"bytes={have}-")
    try:
        resp = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 416 and have:  # nothing past what we have: the part is the whole file (the hash decides)
            os.replace(part, path)
            return path
        raise BuildError(f"download failed: HTTP {e.code} for {url}") from e
    except urllib.error.URLError as e:
        raise BuildError(f"download failed: {e.reason} for {url}") from e
    with resp:
        if have and resp.status == 206 and resp.headers.get("Content-Range", "").startswith(f"bytes {have}-"):
            mode, done = "ab", have
            print(f"resuming the download at {have} bytes", file=sys.stderr)
        else:  # 200: the server sent the whole file, so start over
            mode, done = "wb", 0
        left = resp.headers.get("Content-Length")
        total = done + int(left) if left and left.isdigit() else None
        shown = -1
        with open(part, mode) as f:
            while chunk := resp.read(CHUNK):
                f.write(chunk)
                done += len(chunk)
                if total and (pct := done * 100 // total) // 5 != shown:
                    shown = pct // 5
                    print(f"  {pct}% of {total >> 20} MB", file=sys.stderr)
        if total is not None and done != total:
            raise BuildError(f"download stopped at {done} of {total} bytes; run again to resume")
    os.replace(part, path)
    return path


def extract_web_template(tpz_path, expected_sha512, dest_dir):
    """Check the archive's SHA-512, then extract only the web members under fixed names into dest_dir.

    A wrong hash deletes the archive and raises TemplateHashError. Member names from the archive are never
    used as paths, so no member can land outside dest_dir."""
    got = sha512_file(tpz_path)
    if got != expected_sha512.lower():
        os.remove(tpz_path)
        raise TemplateHashError(f"{tpz_path}: SHA-512 {got[:16]}... is not the pinned {expected_sha512[:16]}...; "
                                "the archive was deleted, run again to download it afresh")
    os.makedirs(dest_dir, exist_ok=True)
    with zipfile.ZipFile(tpz_path) as zf:
        for member, name in WEB_MEMBERS.items():
            try:
                info = zf.getinfo(member)
            except KeyError:
                raise BuildError(f"{tpz_path} has no {member}") from None
            fd, tmp = tempfile.mkstemp(dir=dest_dir, prefix=f".{name}.")
            try:
                with os.fdopen(fd, "wb") as out, zf.open(info) as src:
                    shutil.copyfileobj(src, out, CHUNK)
                os.replace(tmp, os.path.join(dest_dir, name))
            except BaseException:
                if os.path.exists(tmp):
                    os.remove(tmp)
                raise
    return dest_dir


def install_web_template(url, expected_sha512, dest_dir, cache_dir, keep_archive=False):
    os.makedirs(cache_dir, exist_ok=True)
    tpz = os.path.join(cache_dir, os.path.basename(url.split("?")[0]) or "templates.tpz")
    if os.path.exists(tpz):
        print(f"using the archive already at {tpz}", file=sys.stderr)
    else:
        print(f"downloading {url}\n  to {tpz}", file=sys.stderr)
        download(url, tpz)
    extract_web_template(tpz, expected_sha512, dest_dir)
    if not keep_archive:
        os.remove(tpz)
    return dest_dir


def import_project(godot, project_dir=PROJECT):
    """A fresh checkout has no .godot/imported; an export before importing misses resources."""
    if os.path.isdir(os.path.join(project_dir, ".godot", "imported")):
        return
    print("importing the project (first build in this checkout)", file=sys.stderr)
    if subprocess.run([godot, "--headless", "--path", project_dir, "--import"]).returncode != 0:
        print("--import failed; trying --editor --quit", file=sys.stderr)
        if subprocess.run([godot, "--headless", "--path", project_dir, "--editor", "--quit"]).returncode != 0:
            raise BuildError("the project import failed")


def git_sha(cwd=ROOT):
    try:
        p = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=cwd, capture_output=True, text=True)
    except OSError:
        return "unknown"
    return p.stdout.strip() if p.returncode == 0 and p.stdout.strip() else "unknown"


def _inside(path: str, root: str) -> bool:  # same as playtest_digest._inside
    p, r = os.path.realpath(path), os.path.realpath(root)
    if p == r or p.startswith(r.rstrip(os.sep) + os.sep):
        return True
    if not os.path.exists(r):
        return False
    # Identity check via os.path.samefile handles case-insensitive filesystems (macOS/Windows) where realpath
    # preserves the caller's letter case instead of the on-disk case.
    cur = p
    while True:
        if os.path.exists(cur):
            try:
                if os.path.samefile(cur, r):
                    return True
            except OSError:
                pass
        parent = os.path.dirname(cur)
        if parent == cur:
            return False
        cur = parent


def run_events(run_path):
    """(run_dir, events_file) for a run directory or a path to its events.jsonl(.gz); events_file is None
    when there is no log."""
    if os.path.isdir(run_path):
        for name in ("events.jsonl", "events.jsonl.gz"):
            if os.path.isfile(os.path.join(run_path, name)):
                return run_path, os.path.join(run_path, name)
        return run_path, None
    run_dir = os.path.dirname(os.path.abspath(run_path))
    if os.path.basename(run_path) in ("events.jsonl", "events.jsonl.gz") and os.path.isfile(run_path):
        return run_dir, run_path
    return run_dir, None


@contextlib.contextmanager
def bundled_pack(run_path: str, pack_path: str):
    """Pack the run into pack_path for the length of the block; yields the stamp's bundled_from (no paths).
    Afterwards pack_path holds its old bytes again, or is gone when there were none. The old bytes are kept in
    memory, never beside the pack: everything in bundled/ is exported."""
    run_dir, events_file = run_events(run_path)
    if events_file is None:
        raise BuildError(f"no events.jsonl or events.jsonl.gz in {run_dir}")
    pack_dir = os.path.dirname(pack_path)
    had_dir = os.path.isdir(pack_dir)
    old = None
    if os.path.exists(pack_path):
        with open(pack_path, "rb") as f:
            old = f.read()
    prev = None
    try:  # a SIGTERM still runs the cleanup below
        prev = signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
    except ValueError:  # not the main thread
        pass
    try:
        os.makedirs(pack_dir, exist_ok=True)
        r = subprocess.run([sys.executable, MAKE_PLAYBACK, os.path.abspath(run_path), os.path.abspath(pack_path)],
                           cwd=ROOT)
        if r.returncode != 0:
            raise BuildError(f"make_playback.py exited {r.returncode}")
        yield {"run": os.path.basename(os.path.normpath(os.path.abspath(run_dir))),
               "events_sha256": sha256_file(events_file),
               "pack_sha256": sha256_file(pack_path),
               "pack_bytes": os.path.getsize(pack_path)}
    finally:
        try:
            if old is not None:
                with open(pack_path, "wb") as f:
                    f.write(old)
            elif os.path.exists(pack_path):
                os.unlink(pack_path)
            if not had_dir and os.path.isdir(pack_dir):
                try:
                    os.rmdir(pack_dir)
                except OSError:
                    pass
        finally:
            if prev is not None:
                signal.signal(signal.SIGTERM, prev)


def export_web(godot, project_dir, out_dir, stamp_extra=None):
    """Export the Web preset to out_dir/index.html; export_presets.cfg keeps its exact bytes. stamp_extra
    adds keys to .asiimov-build.json."""
    out_dir = os.path.abspath(out_dir)
    presets = os.path.join(project_dir, "export_presets.cfg")
    with open(presets, "rb") as f:
        before = f.read()
    os.makedirs(out_dir, exist_ok=True)
    for name in OUTPUTS + (".asiimov-build.json",):  # a stale file must not pass for this build's output
        if os.path.exists(os.path.join(out_dir, name)):
            os.remove(os.path.join(out_dir, name))
    try:
        rc = subprocess.run([godot, "--headless", "--path", project_dir, "--export-release", "Web",
                             os.path.join(out_dir, "index.html")]).returncode
    finally:
        with open(presets, "rb") as f:
            after = f.read()
        if after != before:
            with open(presets, "wb") as f:
                f.write(before)
            print(f"warning: Godot rewrote {presets}; restored its original bytes", file=sys.stderr)
    if rc != 0:
        raise BuildError(f"Godot export exited {rc}")
    bad = [n for n in OUTPUTS if not os.path.isfile(os.path.join(out_dir, n))
           or os.path.getsize(os.path.join(out_dir, n)) == 0]
    if bad:
        raise BuildError(f"the export left these missing or empty in {out_dir}: {', '.join(bad)}")
    stamp = {"git_sha": git_sha(project_dir),
             "built_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    stamp.update(stamp_extra or {})
    with open(os.path.join(out_dir, ".asiimov-build.json"), "w", encoding="utf-8") as f:
        json.dump(stamp, f)
        f.write("\n")
    return out_dir


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--godot", help="the Godot 4.3-stable binary (default: $GODOT, the macOS app, or godot on PATH)")
    ap.add_argument("--out", help="the output directory (default: build/web-live, or build/web-demo with --bundle)")
    ap.add_argument("--bundle", metavar="RUN_DIR",
                    help="bundle this run (a run directory or its events.jsonl(.gz)) as a static replay demo")
    ap.add_argument("--install-template", action="store_true",
                    help="download and install the pinned web export template when it is missing")
    ap.add_argument("--keep-archive", action="store_true", help="keep the downloaded .tpz in the cache")
    ap.add_argument("--any-version", action="store_true", help="skip the Godot version check")
    a = ap.parse_args(argv)
    out_dir = a.out or os.path.join("build", "web-demo" if a.bundle else "web-live")
    if a.bundle:
        run_dir, events_file = run_events(a.bundle)
        if events_file is None:
            ap.error(f"--bundle {a.bundle}: no events.jsonl or events.jsonl.gz there")
        if _inside(out_dir, run_dir):
            ap.error("--out is inside the run directory; refusing to write there")
    if _inside(out_dir, PROJECT):
        ap.error("--out is inside client/godot; refusing to export into the Godot project")
    pack_path = os.path.join(PROJECT, "bundled", "playback.json.gz")
    if not a.bundle and os.path.exists(pack_path):
        print(f"warning: {pack_path} is there and will be included in this build (it is not live-only)",
              file=sys.stderr)
    try:
        pins = parse_workflow_pins()
        godot = find_godot(a.godot)
        if not godot or not (os.access(godot, os.X_OK) or shutil.which(godot)):
            raise BuildError("Godot not found: pass --godot PATH or set $GODOT "
                             f"(the pinned build is {pins['GODOT_VERSION']})")
        if not a.any_version:
            got = godot_version(godot)
            if got != pins["GODOT_VERSION"]:
                raise BuildError(f"{godot} is {got or 'unreadable'}, not the pinned {pins['GODOT_VERSION']} "
                                 "(--any-version to build anyway)")
        dest = templates_dir()
        if bad := missing_templates(dest):
            if not a.install_template:
                raise BuildError(f"the Godot web export template is not installed in {dest} ({'; '.join(bad)}).\n"
                                 "Re-run with --install-template to download the pinned templates (1 GB, "
                                 "SHA-512 checked) and install only the web template.")
            install_web_template(pins["TEMPLATES_URL"], pins["TEMPLATES_SHA512"], dest, cache_dir(), a.keep_archive)
            if bad := missing_templates(dest):
                raise BuildError(f"the installed templates in {dest} are not usable: {'; '.join(bad)}")
        import_project(godot, PROJECT)
        if a.bundle:
            with bundled_pack(a.bundle, pack_path) as meta:
                out = export_web(godot, PROJECT, out_dir, {"bundled_from": meta})
        else:
            out = export_web(godot, PROJECT, out_dir)
    except BuildError as e:
        print(f"build_web: {e}", file=sys.stderr)
        return e.code
    print(f"built {out} ({', '.join(OUTPUTS)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
