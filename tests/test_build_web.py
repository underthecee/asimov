"""scripts/build_web.py offline: the pins it reads, where templates go, what it extracts, and the export step
against a fake Godot (no network, no real Godot)."""
import hashlib
import importlib.util
import json
import os
import re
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
            f.write(open(os.environ["FAKE_GODOT_HTML"], "rb").read() if ext == "html" and os.environ.get("FAKE_GODOT_HTML")
                    else b"x")
if os.environ.get("FAKE_GODOT_PACK") == "1":
    pack = os.path.join(project, "bundled", "playback.json.gz")
    with open(os.path.join(out, "index.pck"), "wb") as f:
        f.write(open(pack, "rb").read() if os.path.exists(pack) else b"none")
sys.exit(int(os.environ.get("FAKE_GODOT_RC", "0")))
"""

FAKE_MAKE_PLAYBACK = """import os, sys
if os.environ.get("FAKE_MP_RC"):
    sys.exit(int(os.environ["FAKE_MP_RC"]))
with open(sys.argv[2], "wb") as f:
    f.write(b"PACK:" + os.path.basename(sys.argv[1]).encode())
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


# Godot 4.3's web shell (export template godot.html) as the export writes it, its boot script cut to the lines that
# drive the loading screen.
GODOT_INDEX = """<!DOCTYPE html>
<html lang="en">
\t<head>
\t\t<meta charset="utf-8">
\t\t<meta name="viewport" content="width=device-width, user-scalable=no, initial-scale=1.0">
\t\t<title>asiimov client</title>
\t\t<style>
html, body, #canvas {
\tmargin: 0;
\tpadding: 0;
\tborder: 0;
}

body {
\tcolor: white;
\tbackground-color: black;
\toverflow: hidden;
\ttouch-action: none;
}

#status {
\tbackground-color: #242424;
\tdisplay: flex;
\tvisibility: hidden;
}

#status-splash {
\tmax-height: 100%;
\tmax-width: 100%;
\tmargin: auto;
}

#status-progress {
\tbottom: 10%;
\twidth: 50%;
\tmargin: 0 auto;
}
\t\t</style>
\t\t
\t</head>
\t<body>
\t\t<canvas id="canvas">
\t\t\tYour browser does not support the canvas tag.
\t\t</canvas>

\t\t<noscript>
\t\t\tYour browser does not support JavaScript.
\t\t</noscript>

\t\t<div id="status">
\t\t\t<img id="status-splash" src="index.png" alt="">
\t\t\t<progress id="status-progress"></progress>
\t\t\t<div id="status-notice"></div>
\t\t</div>

\t\t<script src="index.js"></script>
\t\t<script>
const GODOT_CONFIG = {"args":[],"canvasResizePolicy":2,"executable":"index","fileSizes":{"index.pck":1,"index.wasm":1}};
const engine = new Engine(GODOT_CONFIG);
(function () {
\tconst statusOverlay = document.getElementById('status');
\tconst statusProgress = document.getElementById('status-progress');
\tconst statusNotice = document.getElementById('status-notice');
\tstatusOverlay.style.visibility = 'visible';
\tstatusProgress.style.display = 'block';
\tengine.startGame({}).then(() => { statusOverlay.remove(); });
}());
\t\t</script>
\t</body>
</html>
"""
SCRIPTS = re.compile(r"<script\b.*?</script>", re.S)


def test_style_index_html_dresses_the_loading_screen_and_leaves_godots_boot_alone(tmp_path):
    (tmp_path / "index.html").write_text(GODOT_INDEX, encoding="utf-8")
    assert bw.style_index_html(str(tmp_path)) is True
    out = (tmp_path / "index.html").read_text(encoding="utf-8")
    head, body = out.split("</head>")
    assert "<title>AORANGI</title>" in head and "asiimov client" not in out
    assert "#242424" not in out and "background-color: black" not in out
    assert "linear-gradient(180deg, #4b86c4 0%, #8fc2e6 55%, #3c5f50 100%)" in head
    assert "object-fit: cover" in head and "object-position: center bottom" in head
    for part in ("::-webkit-progress-bar", "::-webkit-progress-value", "::-moz-progress-bar",
                 "linear-gradient(90deg, #b87333, #eab96e)", "bottom: 11%", "width: min(76vw, 380px)"):
        assert part in head, part
    assert head.count("<style>") == 1 and head.count("</style>") == 1
    # Godot's boot script, canvas and status ids are as they were; one caption sits inside #status
    assert SCRIPTS.findall(out) == SCRIPTS.findall(GODOT_INDEX)
    for i in ("canvas", "status", "status-splash", "status-progress", "status-notice", "status-label"):
        assert body.count(f'id="{i}"') == 1, i
    status = body[body.index('<div id="status">'):body.index('<div id="status-notice">')]
    assert status.index('id="status-label"') < status.index('id="status-progress"')
    assert body.replace(bw.LOADING_LABEL + "\n\t\t\t", "") == GODOT_INDEX.split("</head>")[1]
    # nothing outside the build: the splash is index.png, beside index.html
    for outside in ("http://", "https://", "//", "url(", "@import", "@font-face"):
        assert outside not in out.replace('<!DOCTYPE html>', ""), outside
    # again: the same bytes
    assert bw.style_index_html(str(tmp_path)) is True
    assert (tmp_path / "index.html").read_text(encoding="utf-8") == out


def test_style_index_html_leaves_a_page_that_is_not_godots_shell(tmp_path):
    (tmp_path / "index.html").write_bytes(b"x")
    assert bw.style_index_html(str(tmp_path)) is False
    assert (tmp_path / "index.html").read_bytes() == b"x"


def test_the_loading_screen_names_the_start_pages_title():
    with open(os.path.join(HERE, "..", "scripts", "web_play.py"), encoding="utf-8") as f:
        wp_title = re.search(r'^GAME_TITLE = "([^"]*)"', f.read(), re.M).group(1)
    assert bw.GAME_TITLE == wp_title == "AORANGI"


def test_export_styles_the_loading_screen_before_stamping(tmp_path, monkeypatch):
    project, presets, godot = _project(tmp_path)
    shell = tmp_path / "godot.html"
    shell.write_text(GODOT_INDEX, encoding="utf-8")
    monkeypatch.setenv("FAKE_GODOT_HTML", str(shell))
    out = tmp_path / "out"
    bw.export_web(godot, str(project), str(out))
    page = (out / "index.html").read_text(encoding="utf-8")
    assert "<title>AORANGI</title>" in page and "#242424" not in page and bw.LOADING_LABEL in page
    assert SCRIPTS.findall(page) == SCRIPTS.findall(GODOT_INDEX)
    assert set(json.loads((out / ".asiimov-build.json").read_text())) == {"git_sha", "built_at"}
    assert (project / "export_presets.cfg").read_bytes() == presets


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


def _bundle_setup(tmp_path, monkeypatch):
    """A project with the fake Godot and make_playback, a run directory, and main() wired to them."""
    project, presets, godot = _project(tmp_path)
    run = tmp_path / "runs" / "demo"
    run.mkdir(parents=True)
    (run / "events.jsonl").write_bytes(b'{"kind": "genesis"}\n')
    mp = tmp_path / "make_playback.py"
    mp.write_text(FAKE_MAKE_PLAYBACK)
    monkeypatch.setattr(bw, "find_godot", lambda override=None: godot)
    monkeypatch.setattr(bw, "godot_version", lambda g: bw.parse_workflow_pins()["GODOT_VERSION"])
    monkeypatch.setattr(bw, "templates_dir", lambda: str(tmp_path / "templates"))
    monkeypatch.setattr(bw, "missing_templates", lambda dest: [])
    monkeypatch.setattr(bw, "import_project", lambda g, p=None: None)
    monkeypatch.setattr(bw, "PROJECT", str(project))
    monkeypatch.setattr(bw, "MAKE_PLAYBACK", str(mp))
    monkeypatch.setenv("FAKE_GODOT_PACK", "1")
    return project, presets, run


def test_bundle_exports_the_pack_and_leaves_the_project_as_it_was(tmp_path, monkeypatch):
    project, presets, run = _bundle_setup(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert bw.main(["--bundle", str(run), "--out", str(out)]) == 0
    assert (out / "index.pck").read_bytes() == b"PACK:demo"
    assert not (project / "bundled").exists()
    assert (project / "export_presets.cfg").read_bytes() == presets
    text = (out / ".asiimov-build.json").read_text()
    stamp = json.loads(text)
    assert set(stamp) == {"git_sha", "built_at", "bundled_from"}
    assert stamp["bundled_from"] == {
        "run": "demo",
        "events_sha256": hashlib.sha256((run / "events.jsonl").read_bytes()).hexdigest(),
        "pack_sha256": hashlib.sha256(b"PACK:demo").hexdigest(),
        "pack_bytes": len(b"PACK:demo")}
    assert str(tmp_path) not in text and os.path.realpath(tmp_path) not in text
    # a direct path to the log names the same run
    assert bw.main(["--bundle", str(run / "events.jsonl"), "--out", str(out)]) == 0
    assert json.loads((out / ".asiimov-build.json").read_text())["bundled_from"]["run"] == "demo"
    assert not (project / "bundled").exists()


def test_bundle_restores_a_pack_that_was_there(tmp_path, monkeypatch):
    project, presets, run = _bundle_setup(tmp_path, monkeypatch)
    pack = project / "bundled" / "playback.json.gz"
    pack.parent.mkdir()
    pack.write_bytes(b"OLD")
    out = tmp_path / "out"
    assert bw.main(["--bundle", str(run), "--out", str(out)]) == 0
    assert (out / "index.pck").read_bytes() == b"PACK:demo"
    assert pack.read_bytes() == b"OLD" and os.listdir(pack.parent) == ["playback.json.gz"]
    monkeypatch.setenv("FAKE_GODOT_RC", "1")
    assert bw.main(["--bundle", str(run), "--out", str(out)]) == 1
    assert pack.read_bytes() == b"OLD" and os.listdir(pack.parent) == ["playback.json.gz"]
    monkeypatch.delenv("FAKE_GODOT_RC")
    monkeypatch.setenv("FAKE_MP_RC", "2")
    out2 = tmp_path / "out2"
    assert bw.main(["--bundle", str(run), "--out", str(out2)]) == 1
    assert not out2.exists()  # Godot never ran
    assert pack.read_bytes() == b"OLD" and os.listdir(pack.parent) == ["playback.json.gz"]
    assert (project / "export_presets.cfg").read_bytes() == presets


def test_bundle_refusals(tmp_path, monkeypatch):
    project, presets, run = _bundle_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(bw, "export_web", lambda *a, **k: pytest.fail("must not export"))
    with pytest.raises(SystemExit) as e:
        bw.main(["--bundle", str(run), "--out", str(run / "web")])
    assert e.value.code == 2
    upper = tmp_path / "runs" / "DEMO"
    if upper.exists() and os.path.samefile(upper, run):  # a case-insensitive filesystem
        with pytest.raises(SystemExit) as e:
            bw.main(["--bundle", str(run), "--out", str(upper / "web")])
        assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        bw.main(["--bundle", str(run), "--out", str(project / "web")])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        bw.main(["--out", str(project / "web")])
    assert e.value.code == 2
    empty = tmp_path / "runs" / "empty"
    empty.mkdir()
    with pytest.raises(SystemExit) as e:
        bw.main(["--bundle", str(empty), "--out", str(tmp_path / "out")])
    assert e.value.code == 2
    assert not (tmp_path / "out").exists() and not (project / "bundled").exists()
    assert sorted(os.listdir(run)) == ["events.jsonl"]


def test_bundle_default_out_is_web_demo(tmp_path, monkeypatch):
    project, presets, run = _bundle_setup(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(bw, "export_web", lambda godot, project_dir, out_dir, stamp_extra=None:
                        seen.append((out_dir, stamp_extra)) or out_dir)
    monkeypatch.chdir(tmp_path)
    assert bw.main(["--bundle", str(run)]) == 0
    assert bw.main([]) == 0
    assert [o for o, _ in seen] == [os.path.join("build", "web-demo"), os.path.join("build", "web-live")]
    assert set(seen[0][1]) == {"bundled_from"} and seen[1][1] is None


def test_build_web_is_stdlib_only():
    import ast
    with open(os.path.join(HERE, "..", "scripts", "build_web.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [n.name for n in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import"
            names.append(node.module)
    assert names and not [n for n in names if n == "asiimov" or n.startswith("asiimov.")]
    assert all(n.split(".")[0] in sys.stdlib_module_names for n in names)
