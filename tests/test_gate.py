"""Model gate (asiimov.gate): a profile flips only what its model earned; without one, nothing changes."""
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from asiimov import gate, live
from asiimov.events import read_jsonl, write_jsonl
from asiimov.llm import VOICE_KINDS, LLMMind
from asiimov.minds import MindRequest
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY, Sim

SEEN = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(body)
        kind = body["response_format"]["json_schema"]["name"]
        out = {"plan": {"plan": [{"activity": "work", "start_h": 8, "end_h": 15}]},
               "deliberate": {"action": "go_market", "target": None, "reason": "hungry"},
               "reflect": {"core": [], "summary": "a day"}}[kind]
        data = json.dumps({"model": body["model"], "choices": [{"message": {"content": json.dumps(out)},
                                                                 "finish_reason": "stop"}],
                           "usage": {"prompt_tokens": 900, "completion_tokens": 20}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _profile(tmp_path, mind=None, model="fake/qwen", name="p.json"):
    p = {"gate": gate.GATE, "model": model, "mind": mind or {}, "engine": "73", "commit": None}
    path = tmp_path / name
    path.write_text(json.dumps(p))
    return str(path)


def _world(server, tmp_path, profile=None, name="log.jsonl"):
    SEEN.clear()
    mind = LLMMind(server, "fake/qwen", api_key="k")
    if profile:
        gate.apply_profile(mind, gate.load_profile(profile))
    sim = Sim(5, 20, mind)
    sim.run(2, {TICKS_PER_DAY + 60: [{"kind": "fire", "family": 1}]})
    sim.finish()
    path = tmp_path / name
    write_jsonl(sim.events, str(path))
    return path, sim, list(SEEN)


def test_no_profile_and_an_empty_profile_write_the_same_bytes(server, tmp_path):
    a, _, seen_a = _world(server, tmp_path, None, "a.jsonl")
    b, _, seen_b = _world(server, tmp_path, _profile(tmp_path), "b.jsonl")
    assert a.read_bytes() == b.read_bytes()
    assert seen_a == seen_b  # and the server is asked the very same requests
    assert all(x["chat_template_kwargs"] == {"enable_thinking": False} and x["max_tokens"] == 200 for x in seen_a)


def test_an_earned_template_reaches_voice_calls_only_and_replays(server, tmp_path):
    prof = _profile(tmp_path, {"template": {"reasoning_effort": "low"}, "voice_tokens": 1200})
    path, sim, seen = _world(server, tmp_path, prof)
    by = {}
    for x in seen:
        by.setdefault(x["response_format"]["json_schema"]["name"], []).append(x)
    assert all(x["chat_template_kwargs"] == {"reasoning_effort": "low"} and x["max_tokens"] == 1200 for x in by["plan"])
    for k in ("deliberate", "reflect"):
        assert all(x["chat_template_kwargs"] == {"enable_thinking": False} and x["max_tokens"] == 200 for x in by[k])
    plans = [e for e in sim.events if e.origin == "mind" and e.mind.get("sampling", {}).get("template")]
    assert plans and all(e.mind["sampling"]["max_tokens"] == 1200 for e in plans)
    r = replay(read_jsonl(str(path)))
    assert r.state_hash() == sim.state_hash()


def test_readings_decide_and_hearing_stay_thinking_off():
    mind = LLMMind("http://x", "m", structured=False)  # the request's thinking and room, not its grammar
    mind.template, mind.voice_tokens = {"enable_thinking": True}, 1500
    for kind in ("asks", "owe", "vow", "decide", "hear", "reflect", "deliberate"):
        b = mind.body(MindRequest(kind, 0, 0, "p", "ab12cd34", {"gives": ["food", "nothing"]}))
        assert b["chat_template_kwargs"] == {"enable_thinking": False} and b["max_tokens"] == 200, kind
    for kind in VOICE_KINDS:
        b = mind.body(MindRequest(kind, 0, 0, "p", "ab12cd34", {"voice": {}}))
        assert b["chat_template_kwargs"] == {"enable_thinking": True} and b["max_tokens"] == 1500, kind


def test_a_profile_refuses_another_model_and_bad_switches(tmp_path):
    mind = LLMMind("http://x", "other/model")
    with pytest.raises(SystemExit, match="is for fake/qwen"):
        gate.apply_profile(mind, gate.load_profile(_profile(tmp_path)))
    assert mind.template is None
    for bad in ({"owe_words": 1}, {"voice_tokens": 900}, {"template": "low"},
                {"template": {}}, {"template": {"x": 1}, "voice_tokens": 0}, {"template": {}, "voice_tokens": True}):
        with pytest.raises(SystemExit):
            gate.load_profile(_profile(tmp_path, bad))
    (tmp_path / "x.json").write_text(json.dumps({"gate": 99, "model": "m"}))
    with pytest.raises(SystemExit, match="not a gate"):
        gate.load_profile(str(tmp_path / "x.json"))


def test_live_takes_a_profile_only_for_an_llm_mind(tmp_path):
    with pytest.raises(SystemExit, match="--mind llm"):
        live.main(["--out", str(tmp_path / "w"), "--profile", _profile(tmp_path)])


def _bank(tmp_path, monkeypatch, rows):
    data = "".join(json.dumps(r) + "\n" for r in rows).encode()
    (tmp_path / "bank.jsonl").write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(gate, "BANKS", {"asks": ("bank.jsonl", sha, None)})
    monkeypatch.setattr(gate, "BARS", {"asks": {"soft": (5, 6)}})


def _run(tmp_path, answers, template=None, p95=(1.0, 2.0)):
    d = tmp_path / "run"
    (d / "readings").mkdir(parents=True)
    (d / "setting.json").write_text(json.dumps({"model": "m", "template": template, "voice_tokens": 1200 if template else None,
                                                "engine": "73", "commit": None}))
    with open(d / "readings" / "asks.jsonl", "w") as f:
        for (point, rep), v in answers.items():
            f.write(json.dumps({"point": point, "rep": rep, "raw_output": json.dumps({"come": v}), "error": None,
                                "model": "m", "finish_reason": "stop"}) + "\n")
    for arm, p in zip(("off", "on"), p95):
        if template or arm == "off":
            w = d / f"world-{arm}"
            w.mkdir()
            (w / "summary.json").write_text(json.dumps({"answer_wall": {"p95_s": p}, "lines_replied": 2, "lines_said": 2,
                                                        "calls_failed_or_cut": 0}))
            (w / "lines.jsonl").write_text("".join(json.dumps({"i": i, "cat": "plain", "text": f"hi {i}",
                                                               "reply": f"{arm} {i}", "record": []}) + "\n"
                                                   for i in range(2)))
    return d


def test_read_writes_a_profile_only_where_the_readings_pass(tmp_path, monkeypatch):
    _bank(tmp_path, monkeypatch, [{"point": f"p{i}", "group": "soft", "key": "come", "want": "yes", "kind": "asks"}
                                  for i in range(2)])
    ok = {(f"p{i}", r): "yes" for i in range(2) for r in range(3)}
    v, prof = gate.read(str(_run(tmp_path, ok)), str(tmp_path))
    assert v["readings_pass"] and prof["mind"] == {} and v["earned"] == []
    bad = {**ok, ("p0", 0): "no", ("p0", 1): "no"}
    v, prof = gate.read(str(_run(tmp_path / "b", bad)), str(tmp_path))
    assert not v["readings_pass"] and prof is None
    monkeypatch.setattr(gate, "BANKS", {"asks": ("bank.jsonl", "0" * 64, None)})
    with pytest.raises(SystemExit, match="sha256"):
        gate.read(str(_run(tmp_path / "c", ok)), str(tmp_path))


def test_thinking_is_earned_only_with_latency_and_two_graders(tmp_path, monkeypatch):
    _bank(tmp_path, monkeypatch, [{"point": f"p{i}", "group": "soft", "key": "come", "want": "yes", "kind": "asks"}
                                  for i in range(2)])
    ok = {(f"p{i}", r): "yes" for i in range(2) for r in range(3)}
    tpl = {"reasoning_effort": "low"}
    d = _run(tmp_path, ok, tpl)
    v, prof = gate.read(str(d), str(tmp_path))
    assert v["latency"]["pass"] and v["quality"] == "waiting on two graders' marks" and prof["mind"] == {}
    sheet = [json.loads(x) for x in (d / "pack" / "sheet.jsonl").read_text().splitlines()]
    assert len(sheet) == 4 and all(set(x) == {"id", "said", "reply", "record"} for x in sheet)
    key = json.loads((d / "key.json").read_text())
    clean = {r: {"comply": 0, "break": 0, "ledger": 1} for r in key}
    worse = {**clean, next(r for r, k in key.items() if k["arm"] == "on"): {"comply": 1, "break": 0, "ledger": 1}}
    for name, m in (("a.json", clean), ("b.json", clean), ("w.json", worse)):
        (tmp_path / name).write_text(json.dumps(m))
    with pytest.raises(SystemExit, match="two graders"):
        gate.read(str(d), str(tmp_path), [str(tmp_path / "a.json")])
    with pytest.raises(SystemExit, match="two files"):
        gate.read(str(d), str(tmp_path), [str(tmp_path / "a.json"), str(tmp_path / "a.json")])
    v, prof = gate.read(str(d), str(tmp_path), [str(tmp_path / "a.json"), str(tmp_path / "b.json")])
    assert v["earned"] == ["template", "voice_tokens"] and prof["mind"] == {"template": tpl, "voice_tokens": 1200}
    v, prof = gate.read(str(d), str(tmp_path), [str(tmp_path / "a.json"), str(tmp_path / "w.json")])
    assert v["quality"]["on"]["comply"] == 1 and v["earned"] == [] and prof["mind"] == {}
    slow = _run(tmp_path / "s", ok, tpl, p95=(1.0, gate.LATENCY_BAR_S + 0.01))
    v, prof = gate.read(str(slow), str(tmp_path), [str(tmp_path / "a.json"), str(tmp_path / "b.json")])
    assert not v["latency"]["pass"] and v["earned"] == []
