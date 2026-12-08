"""scripts/build_web.py offline: the pins it reads, where templates go, what it extracts, and the export step
against a fake Godot (no network, no real Godot)."""
import hashlib
import importlib.util
import json
import os
import stat
import sys
import zipfile

import pytest

HERE = os.path.dirname(__file__)
spec = importlib.util.spec_from_file_location("build_web", os.path.join(HERE, "..", "scripts", "build_web.py"))
bw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bw)

FAKE_GODOT = f"""#!{sys.executable}
import os, sys
args = sys.argv[1:]
if "--version" in args:
    print("4.3.stable.official.77dcf97d8")
    sys.exit(0)
project = args[args.index("--path") + 1]
with open(os.path.join(project, "export_presets.cfg"), "a") as f:
    f.write("\\n[preset.9]\\nname=\\"rewritten\\"\\n")
out = os.path.dirname(args[args.index("--export-release") + 2])
skip = os.environ.get("FAKE_GODOT_SKIP", "")
for ext in ("html", "js", "wasm", "pck"):
    if ext != skip:
        with open(os.path.join(out, "index." + ext), "wb") as f:
            f.write(b"x")
sys.exit(int(os.environ.get("FAKE_GODOT_RC", "0")))
"""


def test_pins_from_the_real_workflow():
    pins = bw.parse_workflow_pins()
    assert pins["GODOT_VERSION"].startswith("4.3.stable")
    assert pins["TEMPLATES_URL"].startswith("https://") and pins["TEMPLATES_URL"].endswith(".tpz")
    assert len(pins["TEMPLATES_SHA512"]) == 128
    int(pins["TEMPLATES_SHA512"], 16)


def test_templates_dir_per_platform():
    home = os.path.expanduser("~")
    assert bw.templates_dir("darwin") == os.path.join(
        home, "Library", "Application Support", "Godot", "export_templates", "4.3.stable")
    assert bw.templates_dir("linux") == os.path.join(home, ".local", "share", "godot", "export_templates", "4.3.stable")


def _tpz(path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("templates/version.txt", "4.3.stable\n")
        zf.writestr("templates/web_nothreads_release.zip", b"web template bytes")
        zf.writestr("templates/linux_release.x86_64", b"not wanted")
        zf.writestr("../evil.txt", b"escape")
    with open(path, "rb") as f:
        return hashlib.sha512(f.read()).hexdigest()


def test_extract_takes_only_the_web_members(tmp_path):
    tpz = tmp_path / "t.tpz"
    digest = _tpz(tpz)
    dest = tmp_path / "a" / "templates"
    bw.extract_web_template(str(tpz), digest, str(dest))
    assert sorted(os.listdir(dest)) == ["version.txt", "web_nothreads_release.zip"]
    assert (dest / "web_nothreads_release.zip").read_bytes() == b"web template bytes"
    assert not (tmp_path / "a" / "evil.txt").exists() and not (tmp_path / "evil.txt").exists()
    assert bw.missing_templates(str(dest)) == []
    assert tpz.exists()  # only install_web_template removes the archive


def test_extract_with_a_wrong_hash_deletes_the_archive(tmp_path):
    tpz = tmp_path / "t.tpz"
    _tpz(tpz)
    dest = tmp_path / "templates"
    with pytest.raises(bw.TemplateHashError) as e:
        bw.extract_web_template(str(tpz), "0" * 128, str(dest))
    assert e.value.code == 2
    assert not tpz.exists() and not dest.exists()


def test_cli_exits_2_on_a_wrong_hash(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    _tpz(cache / "Godot_v4.3-stable_export_templates.tpz")  # already downloaded, but not the pinned file
    monkeypatch.setattr(bw, "find_godot", lambda override=None: sys.executable)
    monkeypatch.setattr(bw, "godot_version", lambda g: bw.parse_workflow_pins()["GODOT_VERSION"])
    monkeypatch.setattr(bw, "templates_dir", lambda: str(tmp_path / "templates"))
    monkeypatch.setattr(bw, "cache_dir", lambda: str(cache))
    monkeypatch.setattr(bw, "download", lambda url, path: pytest.fail("must not download"))
    assert bw.main(["--install-template"]) == 2
    assert os.listdir(cache) == []
    assert bw.main([]) == 1  # still missing, and no --install-template


def _project(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    presets = b'[preset.0]\n\nname="Web"\nplatform="Web"\r\n'
    (project / "export_presets.cfg").write_bytes(presets)
    godot = tmp_path / "godot"
    godot.write_text(FAKE_GODOT)
    godot.chmod(godot.stat().st_mode | stat.S_IXUSR)
    return project, presets, str(godot)


def test_export_restores_presets_and_stamps_the_build(tmp_path):
    project, presets, godot = _project(tmp_path)
    out = tmp_path / "out"
    assert bw.export_web(godot, str(project), str(out)) == str(out)
    assert (project / "export_presets.cfg").read_bytes() == presets
    for name in bw.OUTPUTS:
        assert (out / name).stat().st_size > 0
    stamp = json.loads((out / ".asiimov-build.json").read_text())
    assert set(stamp) == {"git_sha", "built_at"} and stamp["built_at"].endswith("Z")


def test_export_fails_on_a_missing_output(tmp_path, monkeypatch):
    project, presets, godot = _project(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "index.wasm").write_bytes(b"stale")  # a previous build's file must not pass for this one's
    monkeypatch.setenv("FAKE_GODOT_SKIP", "wasm")
    with pytest.raises(bw.BuildError, match="index.wasm"):
        bw.export_web(godot, str(project), str(out))
    assert (project / "export_presets.cfg").read_bytes() == presets
    assert not (out / ".asiimov-build.json").exists()


def test_export_fails_when_godot_fails(tmp_path, monkeypatch):
    project, presets, godot = _project(tmp_path)
    monkeypatch.setenv("FAKE_GODOT_RC", "1")
    with pytest.raises(bw.BuildError, match="exited 1"):
        bw.export_web(godot, str(project), str(tmp_path / "out"))
    assert (project / "export_presets.cfg").read_bytes() == presets


@pytest.mark.parametrize("ranges", [True, False])
def test_download_resumes_a_partial_file(tmp_path, ranges):
    import http.server
    import threading
    body = bytes(range(256)) * 4096
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            r = self.headers.get("Range")
            seen.append(r)
            start = int(r[6:-1]) if r and ranges else 0
            self.send_response(206 if start else 200)
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(body) - 1}/{len(body)}")
            self.send_header("Content-Length", str(len(body) - start))
            self.end_headers()
            self.wfile.write(body[start:])

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        path = tmp_path / "t.tpz"
        (tmp_path / "t.tpz.part").write_bytes(body[:1000])
        bw.download(f"http://127.0.0.1:{srv.server_address[1]}/t.tpz", str(path))
    finally:
        srv.shutdown()
    assert seen == ["bytes=1000-"]
    assert path.read_bytes() == body and not (tmp_path / "t.tpz.part").exists()
