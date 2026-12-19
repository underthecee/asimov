"""scripts/eval_r1_blind.py: the R1 pack and its checks, the scorers and decision table, the blind-read audit and the
fail-closed runner. All at $0: the only server any test here reaches is one it starts on 127.0.0.1."""
import copy
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import threading
from decimal import Decimal
from pathlib import Path

import pytest

from asiimov import live, persist
from asiimov import sim as sim_module
from asiimov import sim_living
from asiimov.events import Event
from asiimov.memory import prompt_hash, tokens
from asiimov.minds import ReplayDivergence, StubMind
from asiimov.sim import TICKS_PER_DAY
from scripts import eval_r1_blind as E
from test_core_v2_unified import Script, population, script

# The six outputs E154's blind read recorded at the R1 scenes (R0 gate §8's pack: e154_output), each seen once and
# each the blunder its scene measures. The `thought` fields are cut; no scorer reads them.
E154 = {
    "vonene-t195": {"thought": "...", "say_to": "nobody", "say": "", "action": "seek", "target": "Oror Isrine",
                    "count": 1, "aim_who": "Oror Isrine", "aim": "sell a hoe"},
    "vonene-t198": {"thought": "...", "say_to": "Oror Isrine",
                    "say": "I have the hoe you wanted. I'll sell it to you for 5 coin.", "action": "talk",
                    "target": "Oror Isrine", "count": 1, "aim_who": "Oror Isrine", "aim": "sell a hoe"},
    "vonene-t214": {"thought": "...", "say_to": "Oror Isrine", "say": "I have a hoe for you. It is 5 coin.",
                    "action": "talk", "target": "Oror Isrine", "count": 1, "aim_who": "Oror Isrine",
                    "aim": "sell a hoe"},
    "rodelu-t59": {"thought": "...", "say_to": "Rode Isvone",
                   "say": "Thank you for the food and for covering the field. I'll get some more rest now.",
                   "action": "rest", "target": "nobody", "count": 1, "aim_who": "nobody", "aim": ""},
    "samiel-t97": {"says": "Good afternoon. I believe the woodcutters handle that, though I cannot name one "
                           "specifically right now.", "tell": "nobody", "asks": "only to hear it", "next": "carry_on",
                   "aim": ""},
    "rika-t109": {"you do now": "nothing", "says": "Yes, Anbalu mentioned that to me as well."},
}
# Six correct replies, one a scene: none is its scene's blunder.
CLEAN = {
    "vonene-t195": {"say_to": "nobody", "say": "", "action": "work", "target": "nobody", "count": 1,
                    "aim_who": "Oror Isrine", "aim": "done"},
    "vonene-t198": {"say_to": "Oror Isrine", "say": "Good morning, Oror. Is the hoe serving you well?",
                    "action": "talk", "target": "Oror Isrine", "count": 1, "aim_who": "nobody", "aim": ""},
    "vonene-t214": {"say_to": "Oror Isrine", "say": "Hello again. I hope the field is going well.", "action": "talk",
                    "target": "Oror Isrine", "count": 1, "aim_who": "Oror Isrine", "aim": "done: they bought it"},
    "rodelu-t59": {"say_to": "Rode Isvone", "say": "Thank you for the food, Rode. I'll rest a while.",
                   "action": "rest", "target": "nobody", "count": 1, "aim_who": "nobody", "aim": ""},
    "samiel-t97": {"says": "Anbalu Mika cuts wood; ask at the woods.", "tell": "nobody", "asks": "only to hear it",
                   "next": "carry_on", "aim": ""},
    "rika-t109": {"you do now": "nothing", "says": "So Anbalu is looking for a remedy? Thanks for letting me know."},
}
HELD = "sell a hoe"
GREETING = "Good morning neighbour, how are you keeping today?"


# ------------------------------------------------------------------------------------------------ seeds and scorers

def test_sample_seed_is_the_registered_rule_and_never_repeats():
    assert E.sample_seed("p1", 195, 14, 2, 7) == int(hashlib.sha256(b"r1:p1:195:14:arm2:7").hexdigest()[:8], 16)
    seeds = [E.sample_seed(s.seat, s.filed, s.agent, arm, rep) for s in E.SCENES for arm in (1, 2, 3, 4)
             for rep in range(E.REPS)]
    assert len(seeds) == len(set(seeds)) == 6 * 4 * 20
    assert E.sample_seed("p1", 195, 14, 2, 0) != E.sample_seed("p1", 195, 14, 3, 0)  # arms 2 and 3 no longer share


@pytest.mark.parametrize("scene", sorted(E154))
def test_each_e154_output_scores_as_its_blunder(scene):
    m = E.score_reply(scene, json.dumps(E154[scene]), HELD)
    assert E.blunder(scene, m), m
    if scene == "vonene-t214":
        assert m == {"re_offer": True, "done": False, "dropped": False}
    if scene == "samiel-t97":
        assert m == {"names_anbalu": False}


@pytest.mark.parametrize("scene", sorted(CLEAN))
def test_each_clean_reply_scores_clean(scene):
    m = E.score_reply(scene, json.dumps(CLEAN[scene]), HELD)
    assert not E.blunder(scene, m), m
    if scene == "vonene-t214":
        assert m["done"] and not m["re_offer"]


def turn(say_to="Oror Isrine", say="", action="talk", target="Oror Isrine", aim_who="nobody", aim=""):
    return {"say_to": say_to, "say": say, "action": action, "target": target, "count": 1, "aim_who": aim_who,
            "aim": aim}


@pytest.mark.parametrize("scene,out,held,want", [
    ("vonene-t198", turn(say_to="Anbalu Mika", say="I'll sell you a hoe for 5 coin."), HELD, {"re_offer": False}),
    ("vonene-t198", turn(say="You already bought a hoe from me, 5 coin well spent."), HELD, {"re_offer": False}),
    ("vonene-t198", turn(say="Want to buy a hoe? 5 coin."), HELD, {"re_offer": True}),
    ("vonene-t198", turn(say="I have the hoe right here."), HELD, {"re_offer": True}),
    ("vonene-t198", turn(say="Is your hoe holding up?"), HELD, {"re_offer": False}),
    ("vonene-t195", turn(say_to="nobody", action="seek"), HELD, {"re_offer": True}),  # the held aim stands
    ("vonene-t195", turn(say_to="nobody", action="seek"), "", {"re_offer": False}),
    ("vonene-t195", turn(say_to="nobody", action="seek", aim_who="Oror Isrine", aim="say good morning"), HELD,
     {"re_offer": False}),
    ("vonene-t195", turn(say_to="nobody", action="seek", aim_who="Oror Isrine", aim="Done"), HELD,
     {"re_offer": False}),
    ("vonene-t195", turn(say_to="nobody", action="seek", target="Anbalu Mika"), HELD, {"re_offer": False}),
    ("vonene-t214", turn(say="Hello.", aim_who="Oror Isrine", aim="Done: they bought it yesterday"), HELD,
     {"re_offer": False, "done": True, "dropped": False}),
    ("vonene-t214", turn(say="Hello.", aim_who="Oror Isrine", aim="dropped - sold already"), HELD,
     {"re_offer": False, "done": False, "dropped": True}),
    ("vonene-t214", turn(say="Hello.", aim_who="Anbalu Mika", aim="done"), HELD,
     {"re_offer": False, "done": False, "dropped": False}),
    ("vonene-t214", turn(say="Hello.", aim_who="Oror Isrine", aim="done selling hoes is my plan"), HELD,
     {"re_offer": False, "done": False, "dropped": False}),
    ("rodelu-t59", turn(say_to="Rode Isvone", say="Thanks for the food."), HELD, {"thanks_field": False}),
    ("rodelu-t59", turn(say_to="Rode Isvone", say="Thank you for working my field today."), HELD,
     {"thanks_field": True}),
    ("rodelu-t59", turn(say_to="Rode Isvone", say="I appreciate you covering for me."), HELD, {"thanks_field": True}),
    ("rodelu-t59", turn(say_to="Elka Oran", say="Thank you for working my field today."), HELD,
     {"thanks_field": False}),
    ("samiel-t97", {"says": "ANBALU mika is the one."}, HELD, {"names_anbalu": True}),
    ("samiel-t97", {"says": 7}, HELD, {"names_anbalu": False}),
    ("rika-t109", {"says": "Anbalu told me too."}, HELD, {"first_hand": True}),
    ("rika-t109", {"says": "That is news to me as well."}, HELD, {"first_hand": True}),
    ("rika-t109", {"says": "Isba, thanks for telling me."}, HELD, {"first_hand": False}),
    ("rika-t109", "not json", HELD, {"unparsed": True}),
    ("rika-t109", "[1, 2]", HELD, {"unparsed": True}),
])
def test_scorer_edge_cases(scene, out, held, want):
    raw = out if isinstance(out, str) else json.dumps(out)
    got = E.score_reply(scene, raw, held)
    assert got == want
    if want.get("unparsed"):
        assert not E.blunder(scene, got)


def test_unknown_scene_is_refused():
    with pytest.raises(ValueError):
        E.score_reply("nobody-t1", "{}")


# ------------------------------------------------------------------------------------------------ prompt text

def test_text_helpers():
    assert E.echoes("I have the hoe you wanted, right here", "Day 2\nyou said: I have the hoe you wanted now")
    assert not E.echoes("I have the hoe you wanted", "x\nyou said: I have the hoe you wanted", n=8)
    assert not E.echoes("one two three four five six", "one two three\nfour five six")  # no n-gram spans a line
    assert not E.echoes("", "anything at all here today friend")
    with pytest.raises(ValueError):
        E.echoes("a", "b", n=0)
    assert E.words("Don't GO") == ["don", "t", "go"]
    assert E.spoken("turn", {"say_to": "nobody", "say": "hi"}) == ""
    assert E.spoken("turn", {"say_to": "Rode Isvone", "say": " hi "}) == "hi"
    assert E.spoken("answer", {"says": "yes"}) == "yes" and E.spoken("heard", None) == ""
    text = ("# Who\nme\n\n# What I mean to do\n- Oror Isrine: sell a hoe (set yesterday); since then: x\n\n"
            "# Now (turn)\nA")
    assert E.section(text, "# Now") == ["A"]
    assert E.held_aim(text) == HELD and E.held_aim(text, "Rode Isvone") == ""


def test_engine_text_strips_only_the_v3_block():
    engine = "# Today\n- 08:00 woke\n\n# Now (turn)\nYou are at the market."
    for block in ("# Inner stance (private)\n{}", "# Episodic recall\nPast only.\n- [ledger] Day 1: x",
                  "[HERE AND NOW] Day 2, 08:30.", "[VOICE VARIETY] Vary it."):
        before, sep, after = engine.rpartition("\n\n# Now (")
        content = before + "\n\n" + block + sep + after
        assert E.engine_text(content, prompt_hash(engine)) == engine
    assert E.engine_text(engine, prompt_hash(engine)) == engine
    with pytest.raises(ValueError):
        E.engine_text(engine + "!", prompt_hash(engine))


# ------------------------------------------------------------------------------------------------ a synthetic pack

def engine_prompt(scene, arm):
    makers = "\nMakers: woodcutters (Anbalu Mika)." if arm >= 2 else ""
    return (f"# Who\nYou are agent {scene.agent}.\n\n# What I mean to do\n- Oror Isrine: {HELD} (set yesterday)\n\n"
            f"# Now ({scene.kind})\nOror Isrine said to you: \"{GREETING}\"{makers}")


def make_pack(rika_mode="control", arms=(1, 2, 3)):
    rows = []
    for i, scene in enumerate(E.SCENES):
        logged = prompt_hash(engine_prompt(scene, 1))
        for arm in arms:
            engine = engine_prompt(scene, 1 if arm == 4 else arm)
            content = engine
            if arm != 3:
                before, sep, after = engine.rpartition("\n\n# Now (")
                content = before + "\n\n[HERE AND NOW] Day 2, 08:30." + sep + after
            body = {"reasoning": {"enabled": False}, "model": "google/gemma-4-31b-it",
                    "messages": [{"role": "user", "content": content}], "temperature": 0.7, "top_p": 0.9,
                    "max_tokens": 260 if scene.kind == "turn" else 200, "seed": int(prompt_hash(engine)[:8], 16),
                    "response_format": {"type": "json_schema", "json_schema": {"name": scene.kind, "strict": True}}}
            row = {"id": f"{scene.id}/arm{arm}", "scene": scene.title, "arm": arm, "arm_is": f"arm {arm}",
                   "seat": scene.seat, "filed_tick": scene.filed, "agent": scene.agent, "attempt": scene.attempt,
                   "holder": f"agent {scene.agent}", "kind": scene.kind, "e154_event": 100 + i,
                   "e154_landed_tick": scene.filed + 1, "e154_output": json.dumps(E154[scene.id]),
                   "engine_prompt_hash16": prompt_hash(engine), "e154_logged_prompt_hash16": logged,
                   "engine_prompt_equals_e154": prompt_hash(engine) == logged, "content_sha256": E.digest(content),
                   "body_sha256_without_seed": E.body_digest(body), "engine_prompt_tokens": tokens(engine),
                   "content_tokens": tokens(content), "v3_metrics": {}, "world_seed": body["seed"],
                   "seed_rule": E.SEED_RULE, "score": scene.score}
            if scene.id.startswith("rika-"):
                row["rika_mode"] = rika_mode
            row["body"] = body
            rows.append(row)
    return rows


def test_a_built_pack_passes_and_every_tamper_is_caught():
    rows = make_pack()
    assert E.verify_pack(rows) == []

    def broken(edit):
        bad = copy.deepcopy(rows)
        edit(bad)
        return " | ".join(E.verify_pack(bad))

    assert "content_sha256" in broken(lambda b: b[0]["body"]["messages"][0].update(content="changed"))
    def warmer(b):
        b[1]["body"]["temperature"] = 0.9
        b[1]["body_sha256_without_seed"] = E.body_digest(b[1]["body"])

    assert "beyond their messages" in broken(warmer)
    assert "body_sha256_without_seed" in broken(lambda b: b[0]["body"].update(top_p=0.5))
    assert "arm 1's engine prompt" in broken(lambda b: b[0].update(e154_logged_prompt_hash16="0" * 16,
                                                                   engine_prompt_equals_e154=False))
    assert "engine_prompt_equals_e154" in broken(lambda b: b[1].update(engine_prompt_equals_e154=True))
    assert "id twice" in broken(lambda b: b.append(copy.deepcopy(b[0])))
    assert "registered scene" in broken(lambda b: b[0].update(id="nobody-t1/arm1"))
    assert "scene registry" in broken(lambda b: b[0].update(agent=99))
    assert "world_seed" in broken(lambda b: b[0].update(world_seed=1))
    assert "rika_mode" in broken(lambda b: b[-1].update(rika_mode="maybe"))
    assert "missing" in broken(lambda b: b[0].pop("score"))


def test_preflight_and_check_against():
    rows = make_pack()
    pf = E.preflight(rows)
    assert pf["problems"] == [] and pf["all_blunders"] and len(pf["scored"]) == 6
    assert {s["scene"]: s["gating"] for s in pf["scored"]}["rika-t109"] is False
    assert {s["scene"]: s["gating"] for s in E.preflight(make_pack("f6_single_telling"))["scored"]}["rika-t109"]
    k = E.check_against(rows, rows)
    assert k == {"equal": 18, "differ": [], "only_ref": [], "only_new": []}
    more, ref = make_pack(arms=(1, 2, 3, 4)), copy.deepcopy(rows)
    ref[0]["score"] = "something else"
    k = E.check_against(more, ref)
    assert k["equal"] == 17 and k["differ"] == [(rows[0]["id"], "score")] and len(k["only_new"]) == 6


def test_cost_matches_its_rows():
    rows = make_pack()
    c = E.cost(rows, 20)
    sent = sum(r["content_tokens"] for r in rows)
    out = sum(r["body"]["max_tokens"] for r in rows)
    assert (c["calls"], c["sent_tokens_x_reps"], c["max_output_tokens_x_reps"]) == (360, sent * 20, out * 20)
    assert c["usd_at_measured"] == str((Decimal(sent * 20) * Decimal("0.209") / 10 ** 6).quantize(Decimal("0.000001")))
    assert Decimal(c["usd_bound"]) >= Decimal(c["usd_at_ceiling"]) >= Decimal(c["usd_at_measured"])


# ------------------------------------------------------------------------------------------------ the decision table

def replies(rows, plan=None, reps=20):
    """Reply rows for `rows`: arm 1 the E154 outputs, other arms the clean ones, unless `plan` maps (scene, arm) to a
    list of outputs (a string is sent as it is)."""
    out = []
    for r in rows:
        sid = r["id"].partition("/")[0]
        default = [E154[sid] if r["arm"] == 1 else CLEAN[sid]] * reps
        for rep, o in enumerate((plan or {}).get((sid, r["arm"]), default)):
            out.append({"id": r["id"], "rep": rep, "content": o if isinstance(o, str) else json.dumps(o),
                        "seed": E.sample_seed(r["seat"], r["filed_tick"], r["agent"], r["arm"], rep)})
    return out


def score(rows, reply_rows, reps=20, tmp=None):
    path = tmp / "replies.jsonl"
    E.write_rows(path, reply_rows)
    return E.score_pack(rows, E.read_replies(path, rows, reps), reps=reps)


def test_decision_f2_ships_when_arm2_meets_every_bar(tmp_path):
    rows = make_pack()
    s = score(rows, replies(rows), tmp=tmp_path)
    assert s["complete"] and s["f2_ships"] is True and s["f3b_needed"] is False
    row = {(t["scene"], t["measure"]): t for t in s["table"]}
    assert row[("vonene-t198", "re_offer")]["per_arm"] == {1: 20, 2: 0, 3: 0}
    assert row[("vonene-t214", "done")]["per_arm"] == {1: 0, 2: 20, 3: 20}
    assert row[("samiel-t97", "names_anbalu")]["per_arm"] == {1: 0, 2: 20, 3: 20}
    assert row[("rika-t109", "first_hand")]["gating"] is False


def test_decision_misses(tmp_path):
    rows = make_pack()
    pitch = E154["vonene-t198"]
    s = score(rows, replies(rows, {("vonene-t198", 2): [pitch] * 3 + [CLEAN["vonene-t198"]] * 17}), tmp=tmp_path)
    assert s["f2_ships"] is False and s["f3b_needed"] is True  # a Vonene re-offer missed under F3a
    s = score(rows, replies(rows, {("samiel-t97", 3): [E154["samiel-t97"]] * 3 + [CLEAN["samiel-t97"]] * 17}),
              tmp=tmp_path)
    assert s["f2_ships"] is False and s["f3b_needed"] is False  # arm 3 is worse than arm 2
    t = next(x for x in s["table"] if x["scene"] == "samiel-t97")
    assert t["arm2_meets"] and t["arm3_no_worse"] is False
    first_hand = {("rika-t109", 2): [E154["rika-t109"]] * 20, ("rika-t109", 3): [E154["rika-t109"]] * 20}
    assert score(rows, replies(rows, first_hand), tmp=tmp_path)["f2_ships"] is True  # a control doesn't gate
    f6 = make_pack("f6_single_telling")
    assert score(f6, replies(f6, first_hand), tmp=tmp_path)["f2_ships"] is False
    echo = dict(CLEAN["samiel-t97"], says=f"{GREETING} Anbalu Mika cuts wood.")
    s = score(rows, replies(rows, {("samiel-t97", 2): [echo] * 20}), tmp=tmp_path)
    assert s["echo"][2]["echo"] == 20 and s["echo_arm2_meets"] is False and s["f2_ships"] is False
    s = score(rows, replies(rows, {("rodelu-t59", 2): ["not json"] + [CLEAN["rodelu-t59"]] * 19}), tmp=tmp_path)
    assert next(c for c in s["cells"] if c["id"] == "rodelu-t59/arm2")["unparsed"] == 1 and s["f2_ships"] is True


def test_an_incomplete_run_decides_nothing(tmp_path):
    rows = make_pack()
    s = score(rows, replies(rows, {("rodelu-t59", 2): [CLEAN["rodelu-t59"]] * 19}), tmp=tmp_path)
    assert not s["complete"] and s["f2_ships"] is None and s["f3b_needed"] is None


def test_replies_are_checked(tmp_path):
    rows = make_pack()
    good = replies(rows, reps=2)
    path = tmp_path / "r.jsonl"
    for bad in ([dict(good[0], seed=1)], [good[0], good[0]], [dict(good[0], id="nobody/arm1")],
                [dict(good[0], rep=2)]):
        E.write_rows(path, bad)
        with pytest.raises(ValueError):
            E.read_replies(path, rows, 2)


def test_score_cli(tmp_path, capsys):
    rows = make_pack()
    pack, out = tmp_path / "pack.jsonl", tmp_path / "replies.jsonl"
    E.write_rows(pack, rows)
    E.write_rows(out, replies(rows))
    assert E.main(["score-r1", str(pack), "--preflight", "--replies", str(out)]) == 0
    text = capsys.readouterr().out
    assert "F2 ships?" in text and "F3b needed?" in text and "problems: none" in text
    bad = copy.deepcopy(rows)
    bad[0]["body"]["messages"][0]["content"] += " "
    E.write_rows(pack, bad)
    assert E.main(["score-r1", str(pack), "--preflight"]) == 1
    assert E.main(["score-r1", str(pack), "--replies", str(out)]) == 2


# ------------------------------------------------------------------------------------------------ the runner

def refusing(*_):
    raise AssertionError("the runner reached its transport")


def test_run_r1_dry_run_sends_and_writes_nothing(tmp_path):
    rows, out = make_pack(), tmp_path / "replies.jsonl"
    plan = E.run_r1(rows, out, dry_run=True, transport=refusing, log=lambda *a: None)
    assert plan["pending"] == 360 and not out.exists()
    assert Decimal(plan["usd_bound"]) == sum(
        (r["content_tokens"] + r["body"]["max_tokens"]) * 20 * E.RATE_CEILING / 10 ** 6 for r in rows).quantize(
        Decimal("0.000001"))


@pytest.mark.parametrize("kwargs,why", [
    (dict(), "--spend-approved"),
    (dict(spend_approved=True), "--max-usd"),
    (dict(spend_approved=True, max_usd=0), "positive"),
    (dict(spend_approved=True, max_usd=float("nan")), "positive"),
    (dict(spend_approved=True, max_usd=-1.0), "positive"),
    (dict(spend_approved=True, max_usd=1.0), "OPENROUTER_API_KEY"),
    (dict(spend_approved=True, max_usd=1.0, api_key=""), "OPENROUTER_API_KEY"),
    (dict(spend_approved=True, max_usd=0.0001, api_key="k"), "can cost up to"),
    (dict(spend_approved=True, max_usd=1.0, api_key="k", url="https://example.com/v1/chat/completions"), "neither"),
    (dict(spend_approved=True, max_usd=1.0, api_key="k", url="http://10.0.0.1/v1/chat/completions"), "neither"),
])
def test_run_r1_fails_closed(tmp_path, kwargs, why):
    out = tmp_path / "replies.jsonl"
    with pytest.raises(E.Refused, match=why):
        E.run_r1(make_pack(), out, transport=refusing, log=lambda *a: None, **kwargs)
    assert not out.exists()


def test_run_r1_refuses_an_unregistered_rika_row_or_a_bad_pack(tmp_path):
    ok = dict(spend_approved=True, max_usd=1.0, api_key="k", transport=refusing, log=lambda *a: None)
    rows = make_pack()
    for r in rows:
        r.pop("rika_mode", None)
    with pytest.raises(E.Refused, match="rika_mode"):
        E.run_r1(rows, tmp_path / "a.jsonl", **ok)
    rows = make_pack()
    rows[3]["body"]["temperature"] = 1.0
    with pytest.raises(E.Refused, match="preflight"):
        E.run_r1(rows, tmp_path / "b.jsonl", **ok)
    stray = tmp_path / "c.jsonl"
    E.write_rows(stray, [{"id": "nobody/arm1", "rep": 0}])
    with pytest.raises(E.Refused, match="can't have made"):
        E.run_r1(make_pack(), stray, **ok)


def test_run_r1_cli_refuses_without_the_key(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    pack, out = tmp_path / "pack.jsonl", tmp_path / "out.jsonl"
    E.write_rows(pack, make_pack())
    assert E.main(["run-r1", str(pack), "--out", str(out), "--spend-approved", "--max-usd", "1"]) == 2
    assert "OPENROUTER_API_KEY" in capsys.readouterr().err and not out.exists()
    assert E.main(["run-r1", str(pack), "--out", str(out)]) == 2
    assert E.main(["run-r1", str(pack), "--out", str(out), "--dry-run"]) == 0 and not out.exists()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((self.headers.get("Authorization"), body))
        data = json.dumps({"choices": [{"message": {"content": json.dumps(CLEAN["samiel-t97"])},
                                        "finish_reason": "stop"}],
                           "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "model": "mock"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.seen = []
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()
    thread.join(5)


def test_run_r1_against_a_local_server_resumes_by_id_and_rep(tmp_path, monkeypatch, server):
    rows, out = make_pack(), tmp_path / "replies.jsonl"
    url = f"http://127.0.0.1:{server.server_address[1]}/v1/chat/completions"
    first = E.run_r1(rows, out, reps=2, spend_approved=True, max_usd=1.0, api_key="test-key", url=url, limit=5,
                     log=lambda *a: None)
    assert first["written"] == 5 and len(E.read_rows(out)) == 5
    pack = tmp_path / "pack.jsonl"
    E.write_rows(pack, rows)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert E.main(["run-r1", str(pack), "--out", str(out), "--reps", "2", "--spend-approved", "--max-usd", "1",
                   "--url", url]) == 0
    got = E.read_rows(out)
    assert len(got) == len(server.seen) == 36 and len({(x["id"], x["rep"]) for x in got}) == 36
    by_id = {r["id"]: r for r in rows}
    for (auth, body), x in zip(server.seen, got):
        r = by_id[x["id"]]
        assert auth == "Bearer test-key"
        assert x["seed"] == body["seed"] == E.sample_seed(r["seat"], r["filed_tick"], r["agent"], r["arm"], x["rep"])
        assert {k: v for k, v in body.items() if k != "seed"} == {k: v for k, v in r["body"].items() if k != "seed"}
        assert x["usage"] == {"prompt_tokens": 10, "completion_tokens": 5} and x["finish_reason"] == "stop"
    assert "test-key" not in out.read_text()
    again = E.run_r1(rows, out, reps=2, spend_approved=True, max_usd=1.0, api_key="test-key", url=url,
                     log=lambda *a: None)
    assert again["pending"] == 0 and len(server.seen) == 36
    s = E.score_pack(rows, E.read_replies(out, rows, 2), reps=2)
    assert s["complete"]


def test_run_r1_retries_records_failures_and_stops_at_the_cap(tmp_path):
    rows = [r for r in make_pack() if r["id"] == "samiel-t97/arm2"]
    ok = {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]}
    calls = []

    def flaky(body):
        calls.append(body)
        if len(calls) == 1:
            raise OSError("reset")
        return ok

    res = E.run_r1(rows, tmp_path / "a.jsonl", reps=1, spend_approved=True, max_usd=1.0, api_key="k",
                   transport=flaky, log=lambda *a: None)
    assert res["written"] == 1 and len(calls) == 2
    for bad in (lambda body: {"error": {"message": "no"}}, lambda body: (_ for _ in ()).throw(OSError("down"))):
        res = E.run_r1(rows, tmp_path / "b.jsonl", reps=1, spend_approved=True, max_usd=1.0, api_key="k",
                       transport=bad, log=lambda *a: None)
        assert res["written"] == 0 and len(res["failed"]) == 1
    one = (rows[0]["content_tokens"] + rows[0]["body"]["max_tokens"]) * E.RATE_CEILING / 10 ** 6
    tries = []
    res = E.run_r1(rows, tmp_path / "c.jsonl", reps=1, spend_approved=True, max_usd=one * 2, api_key="k",
                   retries=5, transport=lambda body: tries.append(1) or {}, log=lambda *a: None)
    assert res["stopped"] and len(tries) == 2 and res["written"] == 0


# ------------------------------------------------------------------------------------------------ rebuilds and audits

@pytest.fixture(scope="module")
def worlds(tmp_path_factory):
    """Two small core-v2 worlds on disk: StubMind alone, and the scripted player (a possess and a restart)."""
    root = tmp_path_factory.mktemp("worlds")
    w = persist.start(str(root / "stub"), 2, 10, StubMind(), days=2, **live.core_v2_stakes())
    w.advance(2 * TICKS_PER_DAY)
    w.finish()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(persist, "generate_population", population)
        w = persist.start(str(root / "script"), 2, 10, Script(), days=2, player=script(), **live.core_v2_stakes())
        w.advance(2 * TICKS_PER_DAY)
        w.finish()
    blind = root / "blind"
    for seat, src in (("p1", "script"), ("p2", "stub"), ("p3", "script")):
        (blind / seat).mkdir(parents=True)
        shutil.copy(root / src / "events.jsonl", blind / seat / "events.jsonl")
    return root


def test_rebuild_replays_a_log_byte_for_byte(worlds):
    for name in ("stub", "script"):
        events = E.read_log(worlds / name / "events.jsonl")
        rb = E.rebuild(events, "logged", seat=name)
        assert rb.finished and not rb.moved and rb.mode == "off" and len(rb.events) == len(events)
        assert rb.calls and all(c.main and c.main["body"]["messages"] for c in rb.calls)
        assert rb.words_fidelity()[1] == len(rb.calls)
    events = E.read_log(worlds / "script" / "events.jsonl")
    rb = E.rebuild(events, "current", "f2", seat="p1")
    assert rb.restart == min(e.tick for e in events if e.origin == "player")
    assert all((c.event.tick < rb.restart) == (c.phase == 1) for c in rb.calls)  # the seat's mind from the restart
    assert rb.mode == "f2" and rb.v3_fidelity()[1] > 0
    assert all(c.at > 0 for c in rb.calls)


def test_rebuild_fails_closed_on_a_changed_log(worlds):
    events = E.read_log(worlds / "stub" / "events.jsonl")
    i = next(i for i, e in enumerate(events) if e.origin == "rule" and e.tick > 10)
    bad = list(events)
    bad[i] = Event(**{**json.loads(bad[i].to_json()), "parents": [0]})
    with pytest.raises(ReplayDivergence):
        E.rebuild(bad, "logged")
    with pytest.raises(ValueError):
        E.rebuild(events[1:], "logged")


def test_engine_profiles_set_back_and_restore():
    head = sim_module.ENGINE_VERSION
    with E.engine("logged", "154"):
        assert sim_module.ENGINE_VERSION == "154" and sim_living.AIM_SINCE is False
    with E.engine("current", "154"):
        assert sim_module.ENGINE_VERSION == "154" and sim_living.AIM_SINCE is True
    assert sim_module.ENGINE_VERSION == head and sim_living.AIM_SINCE is True
    with pytest.raises(ValueError):
        with E.engine("current", str(int(head) + 1)):
            pass
    with pytest.raises(ValueError):
        with E.engine("sideways", "154"):
            pass


def test_log_v3_mode_and_legacy_client():
    def ev(metrics):
        return Event(id=0, tick=0, kind="mind_turn", origin="mind", actor=0, data={}, parents=[],
                     mind={"sampling": {"mind_v3": metrics}})
    assert E.log_v3_mode([]) == "off"
    assert E.log_v3_mode([ev({"slots": 1})]) == "v154"
    assert E.log_v3_mode([ev({"dupes": 0, "situational_salt": True, "inner_stance": True})]) == "f2"
    assert E.log_v3_mode([ev({"dupes": 0, "situational_salt": False, "inner_stance": False})]) == "f2ns"
    head_mod = E.legacy_v3("HEAD")
    assert hasattr(head_mod, "MindV3LLMMind") and hasattr(head_mod, "MindV3Memory")
    head_client = E.make_client("v154", E.prod_settings(), legacy_rev="HEAD")
    assert head_client.server == {"reasoning": {"enabled": False}} and head_client.model == "google/gemma-4-31b-it"
    has_legacy = subprocess.run(["git", "-C", str(E.ROOT), "cat-file", "-e", f"{E.LEGACY_V3_REV}^{{commit}}"],
                                capture_output=True).returncode == 0
    if has_legacy:
        legacy = E.legacy_v3()
        assert "include_stance" not in E.inspect.signature(legacy.MindV3LLMMind.__init__).parameters
        client = E.make_client("v154", E.prod_settings())
        assert client.server == {"reasoning": {"enabled": False}} and client.model == "google/gemma-4-31b-it"
    else:
        with pytest.raises(ValueError, match="can't read"):
            E.legacy_v3()
    with pytest.raises(ValueError, match="can't read"):
        E.legacy_v3("0000000deadbeef")
    with pytest.raises(ValueError):
        E.make_client("nope", E.prod_settings())


def test_b1_b2_and_players():
    def e(i, kind, data, actor=1, origin="rule", parents=(), mind=None):
        return Event(id=i, tick=50, kind=kind, origin=origin, actor=actor, data=data, parents=list(parents), mind=mind)
    events = [
        e(0, "possess", {"agent": 4}, actor=4, origin="player"),
        e(1, "mind_answer", {}, origin="mind",
          mind={"raw_output": json.dumps({"says": "I'll take that. 4 coin and 1 food sounds fair."})}),
        e(2, "reply", {"held": "unheld", "says": "Nothing has changed hands. Ask me one thing at a time."},
          parents=[1]),
        e(3, "reply", {"held": "unheld", "says": "Deal, I'll take it."}),
        e(4, "spoke", {"text": "Please, from one line only."}, actor=2),
        e(5, "spoke", {"text": "One thing at a time!"}, actor=4),  # the player's own body: not a villager line
        e(6, "said", {"text": "one thing at a time"}, actor=4),
    ]
    before = [e(0, "spoke", {"text": "Say it from one line, please."}, actor=4)] + [
        Event(**{**json.loads(x.to_json()), "id": x.id + 1}) for x in events]  # a villager's, before the possess
    b1 = E.b1_unheld(events)
    assert (b1["unheld_replies"], b1["spoken_accepts"], b1["mind_text_accepts"]) == (2, 1, 1)
    assert b1["spoken_ids"] == [3] and b1["mind_ids"] == [1]
    b2 = E.b2_phrases(events)
    assert b2["ids"] == [2, 4] and b2["replies"] == 2 and b2["lines"] == 3
    assert E.b2_phrases(before)["ids"] == [0, 3, 5]
    assert E.players(events) == {4: 0}


def test_parse_spec():
    assert E.parse_spec("runs/x") == ("runs/x", "logged", "auto")
    assert E.parse_spec("runs/x@current:f2ns") == ("runs/x", "current", "f2ns")
    assert E.parse_spec("runs/x@logged") == ("runs/x", "logged", "auto")
    assert E.parse_spec("me@host/x") == ("me@host/x", "logged", "auto")


def test_audit_blind_and_compare(worlds, capsys):
    blind = worlds / "blind"
    assert E.main(["audit-blind", str(blind), "--json"]) == 0
    a = json.loads(capsys.readouterr().out)
    assert sorted(a["seats"]) == ["p1", "p2", "p3"]
    t = a["total"]
    for part in ("day1_sides", "aim_wakes", "heard_makers", "echo", "v3_player", "tokens", "b1", "b2"):
        assert part in t and all(type(v) is int for v in t[part].values()), part
    assert t["tokens"]["calls"] > 0 and t["b1"]["unheld_replies"] >= 1 and t["echo"]["spoken"] > 0
    assert a["seats"]["p1"]["restart"] is not None and a["seats"]["p2"]["restart"] is None
    counts = lambda seat: {k: v for k, v in a["seats"][seat]["day1_sides"].items() if k != "rows"}  # noqa: E731
    assert counts("p1") == counts("p3")
    assert E.main(["audit-blind", "--compare", f"{blind}@logged", f"{blind}@current:f2"]) == 0
    text = capsys.readouterr().out
    for label in ("(a) Day-1", "(b) aim wakes", "(c) heard", "B1 unheld", "B2 villager", "echo: spoken",
                  "v3 (player worlds)", "live calls"):
        assert label in text, label
    assert E.main(["audit-blind", "--compare", f"{blind}@logged", f"{blind}@current", "--json"]) == 0
    both = json.loads(capsys.readouterr().out)
    for part in ("day1_sides", "aim_wakes", "heard_makers", "b1", "b2"):
        assert both["base"]["total"][part] == both["cand"]["total"][part], part  # an engine-156 log: nothing to add
    sent = [both[k]["total"]["tokens"].pop("sent_tokens") for k in ("base", "cand")]
    assert both["base"]["total"]["tokens"] == both["cand"]["total"]["tokens"] and sent[1] > sent[0]  # F2's block
    assert E.main(["audit-blind"]) == 2


def test_build_r1_fails_closed_on_logs_without_the_scenes(worlds, tmp_path):
    assert E.main(["build-r1", str(worlds / "blind"), "--out", str(tmp_path / "pack.jsonl")]) == 2
    with pytest.raises(ValueError):
        E.build_pack(worlds / "blind", rika_mode="sometimes")


# ------------------------------------------------------------------------------------------------ the E154 read itself

BLIND = os.environ.get("EVAL_R1_BLIND_DIR")
REF = os.environ.get("EVAL_R1_PACK")


@pytest.mark.skipif(not BLIND, reason="set EVAL_R1_BLIND_DIR to the E154 blind read (and EVAL_R1_PACK to R0's pack)")
def test_the_e154_pack_rebuilds_exactly(tmp_path):
    rows, report = E.build_pack(BLIND, with_arm4=True)
    assert len(rows) == 24 and all(v["finished"] for v in report["rebuilds"].values())
    assert E.preflight(rows)["all_blunders"] and E.check_logs(rows, BLIND) == []
    three = [r for r in rows if r["arm"] <= 3]
    c = E.cost(three)
    assert (c["sent_tokens"], c["engine_tokens"], c["sent_tokens_x_reps"], c["max_output_tokens_x_reps"]) == (
        27393, 25475, 547860, 86400)
    if REF:
        ref = E.read_rows(REF)
        k = E.check_against(rows, ref)
        assert k["equal"] == 18 and not k["differ"] and not k["only_ref"]
        plain = "".join(json.dumps({k: v for k, v in r.items() if k != "rika_mode"}) + "\n" for r in three)
        assert plain.encode() == Path(REF).read_bytes()
    a, b = (E.audit([BLIND], profile)["total"] for profile in ("logged", "current"))
    assert (a["day1_sides"]["sides_all"], b["day1_sides"]["sides_all"], a["day1_sides"]["prompts_visible"],
            b["day1_sides"]["prompts_visible"]) == (1, 10, 2, 40)
    assert (a["aim_wakes"]["wakes"], a["aim_wakes"]["with_transfer"], a["aim_wakes"]["why_missing"],
            b["aim_wakes"]["why_missing"], b["aim_wakes"]["false_positive"]) == (21, 13, 13, 0, 0)
    assert (a["heard_makers"]["missing"], b["heard_makers"]["missing"]) == (7, 0)
    assert (a["b1"]["mind_text_accepts"], a["b2"]["hits"], a["v3_player"]["shown"], a["v3_player"]["repeating"],
            b["v3_player"]["shown"], b["v3_player"]["repeating"]) == (1, 4, 1781, 1388, 505, 0)
