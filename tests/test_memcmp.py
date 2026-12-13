"""The native arm is an independent consumer of records-off logs. No network or provider key is needed."""
from collections import Counter
from dataclasses import asdict
import io
import json
import shutil
import subprocess

import pytest

from asiimov import ablate, live, persist
from asiimov.events import read_jsonl
from asiimov.memory import prompt_hash
from asiimov.mind_v3 import MindV3LLMMind
from asiimov.minds import ReplayDivergence
from scripts import memcmp as m
from test_core_v2_unified import DAY, Script, population, script
from test_world import scripted_core


def test_every_prompt_hash_from_records_off(tmp_path, monkeypatch):
    worlds = []
    for enabled in (False, True):
        path = tmp_path / str(enabled)
        world = scripted_core(path, monkeypatch, records=enabled)
        world.advance(3 * DAY)
        world.finish()
        worlds.append(read_jsonl(path / "events.jsonl"))
    off, on = worlds

    def normalized(events):
        for e in events:
            data = asdict(e)
            if e.kind == "genesis":
                data["data"]["population"]["stakes"]["memory"].pop("records", None)
            if e.kind in ("checkpoint", "end"):
                del data["data"]["hash"]
            if e.mind:
                del data["mind"]["prompt_hash"], data["mind"]["prompt_tokens"]
            yield data

    assert list(normalized(off)) == list(normalized(on))
    rows = m.capture(off)
    prompts = m.native_prompts(off, rows)
    expected = {e.id: e.mind["prompt_hash"] for e in on if e.mind}
    assert any(e.mind and e.mind["prompt_hash"] != expected[e.id] for e in off)
    assert {eid: prompt_hash(prompt) for eid, prompt in prompts.items()} == expected
    assert m.capture(off[:-1]) == rows  # live sessions close without an end event
    off[rows[0]["event"]].mind["prompt_hash"] = "wrong"
    with pytest.raises(ReplayDivergence, match="mismatch"):
        m.capture(off)
    off[0].data["engine"] = "wrong"
    with pytest.raises(ValueError, match="engine mismatch"):
        m.capture(off)


def test_sealed_offline_read(tmp_path, monkeypatch, capsys):
    """Use an isolated local git repo so this exercises both checkout boundaries, even under xdist."""
    repo = tmp_path / "repo"
    shutil.copytree(m.ROOT / "asiimov", repo / "asiimov", ignore=shutil.ignore_patterns("__pycache__"))
    (repo / "deploy/fly").mkdir(parents=True)
    shutil.copy(m.ROOT / "deploy/fly/fly.toml", repo / "deploy/fly")
    for cmd in (["init", "-q"], ["add", "."], ["-c", "user.name=Test", "-c", "user.email=test@example.com",
                                               "-c", "commit.gpgsign=false", "commit", "-qm", "offline engine"]):
        subprocess.run(["git", *cmd], check=True, cwd=repo)
    monkeypatch.setattr(m, "ROOT", repo)
    monkeypatch.setattr(persist, "generate_population", population)

    class Offline(MindV3LLMMind):
        def decide(self, req):
            return self._ask(req)

        def _complete(self, req, body):
            reply = Script().decide(req)
            reply.sampling.update(temperature=body["temperature"], top_p=body["top_p"])
            return reply, {}

    mind = Offline("", "offline", static_prefix=False)
    src = tmp_path / "one"
    world = persist.start(str(src), 1, 25, mind, "id", script(), days=3, **live.core_v2_stakes())
    start = len(world.sim.events)
    world.advance(2 * DAY)
    reset = len(world.sim.events)
    world.sim.mind = Offline("", "offline", static_prefix=False)
    world.advance(3 * DAY)
    world.finish()
    (src / "runner.jsonl").write_text("".join(json.dumps(dict(kind="open", n_events=i)) + "\n" for i in (start, reset)))
    src2 = tmp_path / "two"
    src2.mkdir()
    for file in ("events.jsonl", "runner.jsonl"):
        shutil.copy(src / file, src2)
    m.main(["dump", "trial", "--commit", "HEAD", str(src), str(src2)])
    m.main(["pack", "trial"])
    out = repo / "runs/memcmp/trial"
    stamp = m.verified(out)
    points = m.read(out / "points.json")
    assert Counter(x["kind"] for x in points.values()) == {"answer": 30, "turn": 10}
    assert "SEAL " + stamp in capsys.readouterr().out
    prompts = m.read(out / "one/prompts.json")
    keys = [f"{s}/{r['event']}" for s in ("one", "two") for r in prompts if r["kind"] == "answer"]
    assert list(points)[:30] == sorted(keys, key=m.digest)[:30]
    v3, native = (m.read(out / f"{arm}.json") for arm in m.ARMS)
    assert all("[HERE AND NOW]" in b["messages"][0]["content"] for b in v3.values())
    assert any("# Episodic recall" in b["messages"][0]["content"] for b in native.values())
    for p in points:
        assert v3[p].pop("messages") != native[p].pop("messages")
        assert v3[p] == native[p]
    observed = []

    def fake(req, timeout):
        observed.append(json.loads(req.data))
        assert req.get_header("Authorization") == "Bearer private-test"
        body = dict(choices=[dict(message=dict(content=f"reply {len(observed)}"))], usage=dict(cost="0.0001"))
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setenv("OPENROUTER_API_KEY", "private-test")
    monkeypatch.setattr(m.urllib.request, "urlopen", fake)
    monkeypatch.setattr(ablate, "prices", lambda grid: {next(iter(v3.values()))["model"]: (0.0000001, 0.000001)})
    with pytest.raises(ValueError, match="wrong seal"):
        m.main(["ask", "trial", "--seal", "wrong"])
    assert observed == []
    m.main(["ask", "trial", "--seal", stamp])
    assert len(observed) == 80
    with pytest.raises(ValueError, match="repeat"):
        m.main(["ask", "trial", "--seal", stamp])
    m.main(["sheet", "trial"])
    sheet = m.read(out / "sheet.json")
    key = m.read(out / "key.json")
    assert len(sheet) == 40 and {k["A"] for k in key.values()} == set(m.ARMS)
    assert all(row["now"].startswith("# Now (") and "v3" not in row and "native" not in row for row in sheet)
    assert any(row["ledger"] for row in sheet)
    for row in sheet:
        row.update(better="same", contradicts_A=False, contradicts_B=False)
    (out / "sheet.json").write_text(json.dumps(sheet))
    m.main(["score", "trial"])
    output = capsys.readouterr().out
    assert '"switch_allowed": true' in output and "private-test" not in output
    assert "private-test" not in (out / "replies.jsonl").read_text()
    (out / "native.json").write_text("{}")
    with pytest.raises(ValueError, match="differ from SEAL"):
        m.verified(out)


def test_fidelity_and_cap_fail_closed(tmp_path, monkeypatch):
    events = [type("E", (), dict(tick=1, mind={"raw_output": "{}"}))()]
    rows = [dict(kind="plan", agent=0, event=0, filed=1, prompt="test", prompt_hash=prompt_hash("test"),
                 sampling={"mind_v3": {}}, view={})]
    with pytest.raises(ValueError, match="fidelity below 95%"):
        m.v3_bodies(events, rows, [0], {"ASIIMOV_LLM_MODEL": "local", "ASIIMOV_LLM_BODY": "{}"})
    monkeypatch.setattr(m, "verified", lambda out: "approved")
    monkeypatch.setenv("OPENROUTER_API_KEY", "private-test")
    monkeypatch.setattr(ablate, "prices", lambda grid: {"local": (1, 1)})
    monkeypatch.setattr(m.urllib.request, "urlopen", lambda *a, **k: pytest.fail("over budget"))
    bodies = {str(i): {"max_tokens": 200, "model": "local"} for i in range(40)}
    for name in ("points", *m.ARMS):
        m.save(tmp_path / f"{name}.json", bodies)
    with pytest.raises(ValueError, match="0.30"):
        m.ask(tmp_path, "approved")


def test_exact_sign_test_and_ledger_veto():
    assert [m.threshold(n) for n in (0, 4, 5, 10, 40)] == [1, 5, 5, 9, 26]
    key = {i: {"A": "native", "B": "v3"} for i in range(7)}
    rows = [dict(point=i, better="B" if i < 5 else "same", contradicts_A=False, contradicts_B=False) for i in key]
    result = m.score(rows, key)
    assert result["n"] == 5 and result["mind_v3_clearly_wins"] and not result["switch_allowed"]
    rows[0]["better"] = "A"
    assert m.score(rows, key)["switch_allowed"]
    rows[0]["contradicts_A"] = True
    assert not m.score(rows, key)["switch_allowed"]
    rows[0]["contradicts_B"] = True
    assert m.score(rows, key)["switch_allowed"]
