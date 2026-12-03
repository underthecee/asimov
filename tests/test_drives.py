"""drives-1 (asiimov/drives.py), a side experiment on the loop world: the levels reach a mind only where the arm
shows them, the log replays, and the reader finds a planted slope and no other."""
import json
import re

from asiimov.drives import (BANDS, DRIVE_SEEDS, DRIVES, FEEL, FEEL_LINE, DriveSim, DriveStub, bare_soul, feel_line,
                            replay, run)
from asiimov.drivesread import read, villagers
from asiimov.drivevec import leak_texts
from asiimov.loop import LOOP_DEFAULTS
from asiimov.verbs import VERBS

LOOP = {**LOOP_DEFAULTS, "seeds": DRIVE_SEEDS}


def _prompts(arm):
    seen = {}

    class Spy(DriveStub):
        def decide(self, req):
            seen.setdefault(req.kind, req.prompt)
            return super().decide(req)
    sim = DriveSim(17, 25, Spy(), loop=LOOP, arm=arm)
    sim.run_until(60)
    return sim, seen


def test_only_a_shown_arm_shows_the_levels_and_no_text_names_an_act():
    for arm, shown in (("0", False), ("V", False), ("S", True), ("SV", True)):
        sim, seen = _prompts(arm)
        assert all((FEEL_LINE in seen[k]) == shown for k in ("turn", "plan")), arm
        for a in sim.state["agents"]:
            assert a["soul"] == bare_soul(a) and "You are" not in a["soul"] and "tend to act" not in a["soul"]
    w = sim.state["stakes"]["drives"]["weights"]
    for d in DRIVES:  # a third of the village in each band, whatever the drive
        counts = [sum(1 for v in w.values() if v[d] == b) for b in BANDS]
        assert max(counts) - min(counts) <= 1
    # the words the arm adds name no verb of the table and none of the acts the read measures
    acts = set(VERBS) | {"speak", "say", "tell", "talk", "ask", "seek", "visit", "work", "rest", "explore", "home",
                         "gossip", "news", "share", "go", "stay", "sleep", "eat", "give"}
    words = set(re.findall(r"[a-z_]+", feel_line({d: 0 for d in DRIVES}).lower())) | set(FEEL.values())
    assert not words & acts, words & acts
    texts = leak_texts()  # and the passages the vectors are read from (arms V and SV)
    assert len(texts) == 4 * 2 * 24
    words = set(re.findall(r"[a-z_]+", " ".join(texts).lower()))
    assert not words & acts, words & acts


def test_the_log_replays_and_the_reader_finds_the_planted_slope_only(tmp_path):
    runs = []
    for arm in ("0", "S"):
        for seed in (17, 18, 19):
            out = str(tmp_path / f"{arm}-{seed}")
            sim = run(out, DriveStub(), seed, 25, 3, LOOP, arm, log=lambda *_: None)
            if seed == 17:
                assert replay(out).state_hash() == sim.state_hash()
            runs.append(villagers(out))
    assert all(len(r["seeds"]) == 12 for r in runs)  # every piece of news found its listener
    res = read(runs, boot=400)
    got = {(p["drive"], p["behavior"]): p for p in res["S"]["pairs"]}
    assert got[("company", "talk")]["passes"] and got[("purpose", "work")]["passes"]  # the stub talks and works by level
    assert not got[("regard", "retell")]["passes"] and not res["S"]["gossip_emerges"]  # and was never told to retell
    assert res["S"]["arm_works"] and not res["0"]["arm_works"]
    assert not any(p["passes"] for p in res["0"]["pairs"])
    json.dumps(res)
