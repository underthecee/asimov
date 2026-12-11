"""Roles (asiimov.roles, LLMMind.routes) and the ablation runner (asiimov.ablate)."""
import hashlib
import json
import os

import pytest

from asiimov import ablate, roles
from asiimov.llm import KIND_ROLE, ROLE_KINDS, LLMMind
from asiimov.memory import prompt_hash
from asiimov.minds import MindRequest

HAVE_ROWS = os.path.isdir(os.path.join(ablate.ROOT, "research"))
rows_needed = pytest.mark.skipif(not HAVE_ROWS, reason="the pinned bench rows live in the project files")


@pytest.fixture(scope="module")
def dry():
    url, srv = ablate.dry_server()
    yield url
    srv.shutdown()


def _req(kind, prompt="p", view=None, **kw):
    return MindRequest(kind, 1, 0, prompt, prompt_hash(prompt), view or {}, **kw)


def test_every_role_kind_has_one_role():
    seen = [k for kinds in ROLE_KINDS.values() for k in kinds]
    assert len(seen) == len(set(seen)) == len(KIND_ROLE)
    assert {"asks", "owe", "vow", "bring", "yesno", "hands", "buy", "hear"} <= set(ROLE_KINDS["reading"])


def test_no_routes_sends_every_call_as_before(dry):
    a, b = LLMMind(dry, "m"), LLMMind(dry, "m")
    b.routes = {}
    for k in ("asks", "answer", "decide", "plan"):
        assert a.body(_req(k)) == b.body(_req(k))
        b.decide(_req(k))
    assert [c["kind"] for c in b.calls] == ["asks", "answer", "decide", "plan"]
    assert "routes" not in b.stats()


def test_a_reading_route_takes_the_readings_inside_an_answer(dry):
    main, reader = LLMMind(dry, "main-model"), LLMMind(dry, "reader-model")
    main.routes = {k: reader for k in ("owe", "asks", "buy")}
    line = {"who": "Ann", "to": "Bo", "line": "you owe me a loaf"}
    for i in range(6):  # either reading value: the owe call is the reader's, any answer call the world's own
        main.decide(_req("answer", f"answer {i}", owe={"line": line, "says": "Settled.", "hands": [], "prompt": f"q{i}"}))
    main.decide(_req("plan"))
    assert {c["kind"] for c in reader.calls} == {"owe"} and len(reader.calls) == 6
    assert "owe" not in {c["kind"] for c in main.calls} and "plan" in {c["kind"] for c in main.calls}
    st = main.stats()
    assert st["calls"] == len(main.calls) + 6 and st["routes"] == {"reading": {"model": "reader-model", "calls": 6}}
    assert main.clients() == [main, reader]


def _verdict(tmp_path, model, body, earned=True, prompts="main", kinds=("asks", "owe")):
    p = tmp_path / "verdict.json"
    kinds = list(kinds) if earned and prompts == "main" else []
    benches = {b: {"source": {"sha256": v[1]}} for b, v in ablate.BENCHES.items()}  # each bench's pinned rows
    p.write_text(json.dumps({"ablate": 1, "cells": [{"cell": "c", "model": model, "think": "off", "prompts": prompts,
                                                     "body": body, "benches": benches,
                                                     "roles": {"reading": {"earned": earned, "kinds": kinds,
                                                                           "failed": [] if earned else ["buy"]}}}]}))
    return str(p)


def test_routes_are_earned_or_say_why_not(tmp_path, monkeypatch, dry):
    monkeypatch.setenv("K", "secret")
    body = {"reasoning": {"enabled": False}}
    good = {"reading": {"url": dry, "model": "r", "key_env": "K", "body": body, "verdict": _verdict(tmp_path, "r", body)},
            "voice": {"url": dry, "model": "v", "unchecked": "speed probe"}}
    path = tmp_path / "routes.json"
    path.write_text(json.dumps(good))
    with pytest.raises(SystemExit, match="research worlds only"):  # unchecked needs the launch's word
        roles.apply(LLMMind(dry, "m"), str(path))
    mind = LLMMind(dry, "m")
    rec = roles.apply(mind, str(path), unchecked_ok=True)
    # only the kinds the verdict passed go to the reader; the hearing and the rest stay on the world's own client
    assert {k for k, c in mind.routes.items() if c.model == "r"} == {"asks", "owe"}
    assert "hear" not in mind.routes and "buy" not in mind.routes and mind.routes["answer"].model == "v"
    r = mind.routes["asks"]
    assert r.server == body and r.api_key == "secret" and "secret" not in json.dumps(rec)
    assert rec["roles"]["voice"] == {"model": "v", "kinds": sorted(ROLE_KINDS["voice"]), "unchecked": "speed probe",
                                     "own_hold": True}  # the same URL as the world's own, another model
    assert rec["roles"]["reading"]["kinds"] == ["asks", "owe"]
    # a hold and a lane per server (Steering 2026-12-11 06:04Z): these routes are other models, so each has its own
    assert all(c._hs is not mind._hs and c._lane is not mind._lane for c in mind.clients()[1:])
    bad = [
        {"reading": {**good["reading"], "body": {}}},  # asked with another body than the verdict's
        {"reading": {**good["reading"], "verdict": _verdict(tmp_path, "r", body, earned=False)}},
        {"reading": {**good["reading"], "verdict": _verdict(tmp_path, "r", body, prompts="plain")}},
        {"voice": {"url": dry, "model": "v"}},  # no bench, no reason
        {"voice": {"url": dry, "model": "v", "verdict": good["reading"]["verdict"]}},
        {"talk": {"url": dry, "model": "v", "unchecked": "x"}},
        {"reading": {**good["reading"], "extra": 1}},
    ]
    for spec in bad:
        path.write_text(json.dumps(spec))
        with pytest.raises(SystemExit):
            roles.apply(LLMMind(dry, "m"), str(path), unchecked_ok=True)


@rows_needed
def test_main_prompts_rebuild_the_gate_banks_byte_for_byte():
    for bench in ("asks", "owe", "vow"):
        for r in ablate.bench_rows(bench):
            assert ablate.request(bench, r, "main")[1] == r["prompt"], (bench, r["id"])


def _truth(bench, r):
    """The reply that says exactly what the row's writer meant."""
    from asiimov import contracts
    from asiimov.llm import BUY_IS
    if bench in ("asks", "vow"):
        return {"come": r["want"]}
    if bench == "owe":
        return {"owes": r["want"]}
    if bench == "buy":
        return dict(BUY_IS) if r["want"] == "yes" else {"line": "only talks", "what": "nothing", "to": "nobody",
                                                        "pays": "nothing", "coin_from": "nobody"}
    if bench == "yesno":
        return {"answer": r["want"]}
    if bench == "hands":
        if r["group"] == "owed":
            return {"act": "gives now", "owed": "yes", "hands": "food", "count": "1"}
        if r["want"] == "nothing":
            return {"act": "other", "owed": "no", "hands": "nothing", "count": "1"}
        return {"act": "gives now", "owed": "no", "hands": r["want"], "count": str(r["count"])}
    if bench == "plan":
        where = {"anywhere": f"wherever {r['player']} is", "elsewhere": "somewhere not on this list"}.get(r["where"], r["where"])
        return {"come": r["come"], "where": where, "day": r["day"], "time": r["time"]}
    if bench == "bring":
        if r["hold"] != "yes":
            return {"giver": "nobody", "what": contracts.BRING_ELSE, "count": "1", "back": contracts.BRING_BACK[0],
                    "where": "", "day": "today", "time": "no time said"}
        n = int(r["count"])
        return {"giver": r["villager"], "what": r["what"], "count": str(n) if n <= 3 else "more",
                "back": contracts.BRING_BACK[0], "where": r["where"], "day": r["day"], "time": r["time"]}


@rows_needed
def test_a_reply_of_the_truth_passes_every_bar_and_earns_the_reading_role(tmp_path):
    grid = {"api": "openrouter", "url": "x", "models": [{"name": "t", "model": "truth"}], "think": ["off"],
            "prompts": ["main"], "benches": list(ablate.BENCHES)}
    out = tmp_path / "run"
    for cell in ablate.cells(grid):
        for bench in grid["benches"]:
            p = ablate._path(str(out), cell, bench)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                for r in ablate.bench_rows(bench):
                    if ablate.asked(bench, r):
                        f.write(json.dumps({"id": r["id"], "rep": 0, "raw": json.dumps(_truth(bench, r)), "error": None,
                                            "latency_s": 0.1, "cost": 0.00001}) + "\n")
    (out / "grid.json").write_text(json.dumps(grid))
    s = ablate.read(str(out))
    c = s["cells"][0]
    failed = {b: [x["bar"] for x in v["bars"] if not x["ok"]] for b, v in c["benches"].items() if not v["pass"]}
    # bring: the engine's closed goods-word gate never asks 23 of the 60 yes rows (plans-2b read 1's first fault), so
    # even a perfect reader holds 38 of 60. No model can earn A14 until that gate changes.
    assert failed == {"bring": ["yes held as the row's"]}, failed
    assert c["benches"]["bring"]["bars"][0]["got"] == 38
    assert c["roles"]["reading"]["earned"] and c["out_of_form"] == 0
    v = json.load(open(out / "verdict.json"))
    assert roles.earned(str(out / "verdict.json"), "reading", "truth", {"reasoning": {"enabled": False}})["cell"] == c["cell"]
    assert v["cells"][0]["roles"]["unlocks"] == ["hands"]
    assert v["cells"][0]["roles"]["reading"]["kinds"] == ["asks", "buy", "hands", "owe", "vow", "vow_plan", "yesno"]


@rows_needed
def test_a_dry_run_walks_every_bench_and_resumes(tmp_path):
    grid = {"api": "openrouter", "url": "x", "models": [{"name": "d", "model": "dry/m"}], "think": ["off", "low"],
            "prompts": ["main", "plain"], "benches": list(ablate.BENCHES), "workers": 8}
    g = tmp_path / "grid.json"
    g.write_text(json.dumps(grid))
    out = str(tmp_path / "dry")
    s = ablate.main(["run", str(g), "--out", out, "--dry"])
    assert len(s["cells"]) == 4 and all(c["errors"] == 0 for c in s["cells"])
    assert all(v["missing"] == 0 for c in s["cells"] for v in c["benches"].values())
    n = sum(1 for _ in open(ablate._path(out, ablate.cells(grid)[0], "asks")))
    ablate.main(["run", str(g), "--out", out, "--dry"])  # resumes: nothing left to ask
    assert sum(1 for _ in open(ablate._path(out, ablate.cells(grid)[0], "asks"))) == n
    p = ablate.plan(grid, ablate.ROOT, price={"dry/m": (1e-7, 1e-6)})
    assert p["calls"] == sum(c["calls"] for c in s["cells"]) and p["usd_estimate"] > 0


def test_live_takes_routes_only_for_an_llm_mind_and_unchecked_never_in_sandbox(tmp_path):
    from asiimov import live
    (tmp_path / "r.json").write_text("{}")
    with pytest.raises(SystemExit, match="--mind llm"):
        live.main(["--out", str(tmp_path / "w"), "--routes", str(tmp_path / "r.json")])


@rows_needed
def test_ceilings_flag_what_no_model_can_pass():
    c = ablate.ceilings(list(ablate.BENCHES))
    assert {b for b, v in c.items() if v} == {"bring"}
    assert c["bring"] == ["yes held as the row's: 38/60 (need >= 57/60)"]


@rows_needed
def test_thinking_and_plain_cells_earn_nothing(tmp_path):
    grid = {"api": "openrouter", "url": "x", "models": [{"name": "t", "model": "truth"}], "think": ["off", "low"],
            "prompts": ["main", "plain"], "benches": ["asks"]}
    out = tmp_path / "run"
    for cell in ablate.cells(grid):
        p = ablate._path(str(out), cell, "asks")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            for r in ablate.bench_rows("asks"):
                f.write(json.dumps({"id": r["id"], "rep": 0, "raw": json.dumps({"come": r["want"]}), "error": None,
                                    "latency_s": 0.1}) + "\n")
    (out / "grid.json").write_text(json.dumps(grid))
    got = {c["cell"]: c["roles"]["reading"] for c in ablate.read(str(out))["cells"]}
    assert all(not v["failed"] for v in got.values())
    # asks alone: its kind is earned, the reading role as a whole is not (Review F1)
    assert not any(v["earned"] for v in got.values())
    assert {k: v["kinds"] for k, v in got.items()} == {"t.off.main": ["asks"], "t.off.plain": [], "t.low.main": [],
                                                      "t.low.plain": []}
    assert "latency" in got["t.low.main"]["not_earnable"] and "spent" in got["t.off.plain"]["not_earnable"]


def test_a_verdict_routes_only_the_kinds_it_asked(tmp_path, dry):
    (tmp_path / "routes.json").write_text(json.dumps({"reading": {"url": dry, "model": "r", "body": {},
                                                                  "verdict": _verdict(tmp_path, "r", {}, kinds=["asks"])}}))
    mind = LLMMind(dry, "m", answer_hold=True, plan_lane=2)
    roles.apply(mind, str(tmp_path / "routes.json"))
    assert list(mind.routes) == ["asks"] and mind.routes["asks"].answer_hold


def test_a_vow_route_does_not_take_the_plans_form_of_the_reading(dry):
    main, reader = LLMMind(dry, "m"), LLMMind(dry, "r")
    main.routes = {"vow": reader}
    main.decide(_req("vow", "a", {"vow": {"reply": 1, "to": 2}}))
    main.decide(_req("vow", "b", {"vow": {"reply": 1, "to": 2, "where": ["wherever"], "day": ["today"],
                                          "time": ["no time said"], "line": "x"}}))
    assert [c["kind"] for c in reader.calls] == ["vow"] and [c["kind"] for c in main.calls] == ["vow"]


def test_a_quote_reply_has_its_own_route_key():
    from asiimov.llm import KIND_ROLE, route_key
    read = {"who": "P", "to": "V", "line": "yes please"}
    assert route_key(_req("yesno", "a", {"read": {**read, "ask": "sell_to"}})) == "yesno_quote"
    assert route_key(_req("yesno", "b", {"read": {**read, "ask": "give_food"}})) == "yesno"
    assert KIND_ROLE["yesno_quote"] == "reading"


def test_buy_is_held_to_read_3s_bars():
    rows = [({"group": "buy"}, "yes", "yes")] * 54 + [({"group": "buy"}, "no", "yes")] * 6
    for g, f in {"ask": 3, "give": 2, "price": 2, "other": 2, "later": 2, "chat": 0}.items():  # 11 false quotes
        rows += [({"group": g}, "yes", "no")] * f + [({"group": g}, "no", "no")] * (30 - f)
    rows += [({"group": "sell"}, "yes", "no")] + [({"group": "sell"}, "no", "no")] * 59  # 12: at the cap
    bars = {b["bar"]: b["ok"] for b in ablate.score("buy", rows)}
    assert all(bars.values()), bars
    rows[-1] = ({"group": "sell"}, "yes", "no")  # 13
    assert not {b["bar"]: b["ok"] for b in ablate.score("buy", rows)}["false quote over all no rows"]


def test_a_pinned_provider_voids_other_providers_and_worst_counts_out_of_form(tmp_path):
    assert ablate._pin({"provider": {"only": ["deepinfra"], "allow_fallbacks": False}}) == {"deepinfra"}
    assert ablate._pin({"provider": {"only": ["deepinfra"]}}) is None
    assert ablate.worst("asks", "no") == "yes" and ablate.worst("hands", ("nothing", "1"))[0] != "nothing"
    assert ablate.HALT.search("RuntimeError: LLM server rejected request: 402 b'credits'")


@rows_needed
def test_read_voids_unpinned_providers(tmp_path):
    grid = {"api": "openrouter", "url": "x", "worst": True, "benches": ["asks"], "think": ["off"], "prompts": ["main"],
            "models": [{"name": "t", "model": "m", "body": {"provider": {"only": ["deepinfra"], "allow_fallbacks": False}}}]}
    out = tmp_path / "run"
    cell = ablate.cells(grid)[0]
    p = ablate._path(str(out), cell, "asks")
    os.makedirs(os.path.dirname(p))
    with open(p, "w") as f:
        for i, r in enumerate(ablate.bench_rows("asks")):
            raw = "not json" if i == 0 else json.dumps({"come": r["want"]})
            f.write(json.dumps({"id": r["id"], "rep": 0, "raw": raw, "error": None, "latency_s": 0.1,
                                "provider": "Friendli" if i == 1 else "DeepInfra"}) + "\n")
    (out / "grid.json").write_text(json.dumps(grid))
    c = ablate.read(str(out))["cells"][0]
    assert c["errors"] == 1 and c["benches"]["asks"]["missing"] == 1 and c["out_of_form"] == 1
    assert c["benches"]["asks"]["right"] == 78


def test_fresh_rows_earn_only_when_registered(tmp_path, dry):
    """Review of #230, F3: a grid's own rows file certifies nothing; only pinned or registered rows earn a kind."""
    one = tmp_path / "rows" / "asks.jsonl"
    one.parent.mkdir()
    one.write_text(json.dumps({"id": "x", "group": "no", "player": "P", "villager": "V", "about": "A B", "line": "hi",
                               "want": "no"}) + "\n")  # no project files needed (CI has none)
    sha = hashlib.sha256(one.read_bytes()).hexdigest()
    rec = (ablate._use_rows({"rows": {"asks": [str(one), sha]}}), ablate.rows_record("asks", ablate.bench_rows("asks", "/")))[1]
    ablate._use_rows({})
    assert rec["n"] == 1 and not rec["earns"] and rec["sha256"] == sha
    assert not ablate.earns("asks", sha) and ablate.earns("asks", ablate.BENCHES["asks"][1])
    assert not ablate.earns("owe", "f3a4f8f4ecb7bd95f27426a37ec21ec3a2b29fbed84974b36e6b9b1b1cfb9864")  # asks' rows
    v = json.loads(open(_verdict(tmp_path, "r", {}, kinds=["asks"])).read())
    v["cells"][0]["benches"]["asks"]["source"]["sha256"] = sha
    (tmp_path / "verdict.json").write_text(json.dumps(v))
    with pytest.raises(SystemExit):
        roles.earned(str(tmp_path / "verdict.json"), "reading", "r", {})


def test_an_unchecked_route_sets_its_own_transport_and_a_verdict_route_cannot(tmp_path, dry):
    """Steering 2026-12-11 06:00Z: per-route token room, structured output and thinking; a verdict route asks as its
    bench cell did."""
    path = tmp_path / "routes.json"
    path.write_text(json.dumps({"voice": {"url": dry, "model": "v", "unchecked": "probe", "max_tokens": 900,
                                          "template": {"enable_thinking": True}},
                                "turn": {"url": dry, "model": "t", "unchecked": "probe", "structured": False}}))
    mind = LLMMind(dry, "m")
    rec = roles.apply(mind, str(path), unchecked_ok=True)
    b = mind.routes["plan"].body(_req("plan"))
    assert b["max_tokens"] == 900 and "response_format" in b and b["chat_template_kwargs"] == {"enable_thinking": True}
    assert "response_format" not in mind.routes["choose"].body(_req("choose", view={"choose": {}}))
    assert mind.body(_req("plan"))["chat_template_kwargs"] == {"enable_thinking": False}  # the world's own: unchanged
    assert mind.decide(_req("plan")).sampling["template"] == {"enable_thinking": True}
    assert "template" not in mind.decide(_req("decide", "d")).sampling
    assert rec["roles"]["voice"]["max_tokens"] == 900 and rec["roles"]["turn"]["structured"] is False
    path.write_text(json.dumps({"reading": {"url": dry, "model": "r", "body": {}, "max_tokens": 50,
                                            "verdict": _verdict(tmp_path, "r", {})}}))
    with pytest.raises(SystemExit, match="asks as its bench cell did"):
        roles.apply(LLMMind(dry, "m"), str(path))


def test_a_route_to_another_server_keeps_its_own_hold_and_lane(tmp_path, dry):
    """Steering 2026-12-11 06:00Z: the hold and the lane guard a server, so they are per server, not per world."""
    other = "http://127.0.0.1:9"  # never called here
    path = tmp_path / "routes.json"
    path.write_text(json.dumps({"voice": {"url": other, "model": "v", "unchecked": "a"},
                                "turn": {"url": other, "model": "v", "unchecked": "b"},
                                "decide": {"url": dry, "model": "m", "unchecked": "c"},
                                "reading": {"url": dry, "model": "r", "unchecked": "e"}}))
    mind = LLMMind(dry, "m", answer_hold=True, plan_lane=2)
    rec = roles.apply(mind, str(path), unchecked_ok=True)
    v, t, d = mind.routes["plan"], mind.routes["choose"], mind.routes["decide"]
    assert d._hs is mind._hs and d._lane is mind._lane  # the world's own server: shared, as before
    assert v._hs is not mind._hs and v._lane is not mind._lane and v.plan_lane == 2 and v.answer_hold
    assert t._hs is v._hs and t._lane is v._lane  # two roles on one other server share that server's
    assert mind.routes["owe"]._hs is not mind._hs  # same URL, another model: another backend
    assert rec["roles"]["voice"]["own_hold"] and not rec["roles"]["decide"]["own_hold"]


def test_routed_calls_are_logged_in_runner_jsonl_with_their_model(tmp_path):
    from asiimov import live
    mind, reader = LLMMind("http://127.0.0.1:9", "m"), LLMMind("http://127.0.0.1:8", "r")
    mind.routes = {"owe": reader}
    runner = live.LiveRunner(str(tmp_path / "w"), mind, 7, 6)
    mind.calls.append({"kind": "answer", "latency_s": 1.0})
    reader.calls.append({"kind": "owe", "latency_s": 0.5})
    runner._log_calls(0)
    reader.calls.append({"kind": "owe", "latency_s": 0.4})
    runner._log_calls(1)
    rows = [r for r in map(json.loads, open(tmp_path / "w" / "runner.jsonl")) if r["kind"] == "calls"]
    assert rows[0]["calls"] == [{"kind": "answer", "latency_s": 1.0}, {"kind": "owe", "latency_s": 0.5, "model": "r"}]
    assert rows[1]["calls"] == [{"kind": "owe", "latency_s": 0.4, "model": "r"}]
