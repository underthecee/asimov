"""--sandbox (Steering 2026-12-02): the play session's world flags as one preset, so a play world can't be started
with one left off. It sets --things --hold --typed --consent private and, since joon's play kept the relay bet
(2026-12-04), --relay --relay-voice; since the engine 81 real-minds after-measure passed line 7 (Steering 2026-12-08
17:04Z, plan/realness-checks.md), the exact set those worlds ran with: --relay-come --relay-hearsay --contracts
--contracts-propose --contracts-vows --contracts-between --meet-work; since joon's go of 2026-12-10 06:17Z and the
real-minds speed run on that set (results/raw/economy-1/real-minds/), economy-1's goods with the goods stall and the
household's purse: --goods --goods-stall --goods-purse. A reopen keeps the usual refusals."""
import json

import pytest

from asiimov import goods, live
from asiimov.claims import RELAY, VOICE

BUILD_1 = ["--things", "--hold", "--typed", "--consent", "private"]  # the preset as it was until relay joined it
BUILD_2 = BUILD_1 + ["--relay", "--relay-voice"]  # ... and until 2026-12-08
MEASURED = ["--relay-come", "--relay-hearsay", "--contracts", "--contracts-propose", "--contracts-vows",
            "--contracts-between", "--meet-work"]  # what joined on 2026-12-08
PLANS = ["--contracts-plans"]  # what joined with engine 85 (plans-1c), on words read 4 (Steering 2026-12-09 05:13Z)
MINE = ["--contracts-plans-mine"]  # what joined with engine 86 (plans-2a), on joon's card (2026-12-09 07:23Z)
GOODS = ["--goods", "--goods-stall", "--goods-purse"]  # what joined after engine 94, on joon's go (2026-12-10 06:17Z)
FREE = ["--hold-free"]  # what joined with engine 97 (free-body), on joon's word (2026-12-10 13:48Z)
STRIDE = ["--hold-stride", "12"]  # what joined with stride-1, on joon's word (2026-12-10 16:23Z; Steering 16:28Z)
TYPED = ["--typed-answers", "--typed-hands"]  # what joined after engine 100 (typed-acts), on joon's card (2026-12-11 00:48Z)
BUY = ["--typed-buy"]  # what joined with the two-step buy, on joon's card (2026-12-11)

# The stakes of the engine 81 real-minds world (results/raw/realness-81/s17/world/events.jsonl, line 1,
# data.population.stakes; seed 17, 100 villagers, Qwen3-32B), copied key for key: the preset is that set.
S17_STAKES = {
    "alms": {"per_day": 3}, "contracts": {"between": 1, "propose": 1, "vows": 1}, "hold": {"on": 1},
    "meet": {"work": 1}, "neighbor": {"catch_visit_pm": 20, "min_affinity": 50, "recent_days": 2},
    "pay": {"pull_pct": 60},
    "relay": {"a_day": 3, "come": {"base": 250}, "hearsay": {"hops": 7, "unmet": ["stole", "rob_tried", "broke"]},
              "keep": 12, "open": 6, "quote": [120, 60, 30], "step_ticks": 18, "voice": {"a_day": 3}},
    "sick": {"cases": [], "catch_home_pm": 20, "catch_talk_pm": 5, "catch_work_pm": 3, "chance_pm": 300, "days": 3},
    "talk": {"consent": "private", "hungry_at": 550, "typed": 1},
    "things": {"carry": 4, "grows": {"berries": 6, "flower": 4}},
    "tithe": {"free": 10, "rate_pct": 15, "reserve": 400},
    "trade": {"gain_pct": 3, "needs": {"crafter": ["farmer"], "farmer": ["crafter"], "guard": ["farmer"],
                                       "healer": ["crafter"], "trader": ["crafter"]},
              "price": 1, "slow_pct": 50, "step_ticks": 18},
    "year": {"prices": [3, 4, 5, 6], "yields": [4, 4, 4, 4, 5, 0, 0]},
}


def started(monkeypatch, out, argv):
    seen = {}

    async def serve(runner, *a, **k):
        seen["genesis"] = runner.sim.events[0].to_json()  # the world's first record: population, stakes, talk
        seen["stakes"] = runner.sim.state.get("stakes", {})
        seen["talk"] = runner.sim._talk_params()  # main closes the runner after serve returns

    monkeypatch.setattr(live, "serve", serve)
    live.main(["--out", str(out), "--no-warm-up", "--agents", "8"] + argv)
    return seen


def test_the_preset_starts_a_world_with_things_hold_typed_private_consent_and_relay_with_its_voice(monkeypatch, tmp_path):
    seen = started(monkeypatch, tmp_path / "w", ["--sandbox"])
    assert "things" in seen["stakes"] and "hold" in seen["stakes"]
    assert seen["talk"]["consent"] == "private" and seen["talk"]["typed"]
    assert {k: v for k, v in seen["stakes"]["relay"].items() if k not in ("come", "hearsay")} == {**RELAY, "voice": VOICE}


def test_the_preset_is_the_set_the_engine_81_worlds_were_measured_on(monkeypatch, tmp_path):
    """Steering 2026-12-08 17:04Z: a stub --sandbox world's genesis stakes equal realness-81 s17's, key for key.
    Nothing unmeasured is in it and nothing measured is left out."""
    seen = started(monkeypatch, tmp_path / "s17", ["--sandbox", "--seed", "17", "--agents", "100"])
    # ... and, from engine 85, plans; from 86, the player's half of a meeting
    # ... and, after engine 94, goods with the goods stall and the household's purse (economy-1)
    # ... and, from engine 97, the hold's free body; from stride-1, its real-time stride
    # ... and, after engine 100, a typed yes or no and a typed gift (typed-acts); and the two-step buy
    want = {**S17_STAKES, "contracts": {**S17_STAKES["contracts"], "plans": 1, "plans_mine": 1},
            "goods": goods.stake(True, True), "hold": {"on": 1, "free": 1, "stride": 12},
            "talk": {**S17_STAKES["talk"], "answers": 1, "hands": 1, "buy": 1}}
    assert json.loads(seen["genesis"])["data"]["population"]["stakes"] == want
    assert started(monkeypatch, tmp_path / "w", ["--sandbox"])["stakes"] == want  # whatever the seed and size


def test_the_preset_is_its_flags_written_out(monkeypatch, tmp_path):
    """Steering 10:36Z: the genesis a --sandbox world records is byte for byte the one its flags set by hand
    record, so the preset can't drift from what it stands for."""
    a = started(monkeypatch, tmp_path / "a", ["--sandbox"])
    b = started(monkeypatch, tmp_path / "b", BUILD_2 + MEASURED + PLANS + MINE + GOODS + FREE + STRIDE + TYPED + BUY)
    g = json.loads(a["genesis"])
    assert g["kind"] == "genesis" and {"things", "hold", "talk", "relay"} <= set(g["data"]["population"]["stakes"]), g["data"].keys()
    assert a == b
    assert a == started(monkeypatch, tmp_path / "c", ["--sandbox", "--relay", "--relay-voice"])  # naming them again is no harm


def test_the_start_line_says_whether_the_world_relays(monkeypatch, tmp_path, capsys):
    started(monkeypatch, tmp_path / "a", ["--sandbox"])
    assert ("consent private, typed, typed answers, typed gifts, typed buys, relay with voice and come and hearsay, contracts with propose and vows "
            "and between and plans and my half, talk at work, ws://") in capsys.readouterr().err
    started(monkeypatch, tmp_path / "b2", BUILD_2)
    assert "consent private, typed, relay with voice, ws://" in capsys.readouterr().err
    started(monkeypatch, tmp_path / "b", BUILD_1 + ["--relay"])
    assert "consent private, typed, relay, ws://" in capsys.readouterr().err
    started(monkeypatch, tmp_path / "c", BUILD_1)
    assert "consent private, typed, ws://" in capsys.readouterr().err


def test_a_world_started_without_the_preset_is_what_its_own_flags_say(monkeypatch, tmp_path):
    """Relay joined the preset in the launcher alone: no engine default moved. Build 1's flags by hand still start a
    world with no relay stake, and a world with no flags has none of the preset's stakes."""
    b1 = started(monkeypatch, tmp_path / "b1", BUILD_1)
    assert {"things", "hold"} <= set(b1["stakes"]) and "relay" not in b1["stakes"]
    plain = started(monkeypatch, tmp_path / "plain", [])
    assert not {"things", "hold", "relay"} & set(plain["stakes"]) and not plain["talk"]["typed"]


def test_the_preset_refuses_another_consent_and_a_world_started_without_it(monkeypatch, tmp_path):
    with pytest.raises(SystemExit, match="--sandbox sets --consent private"):
        started(monkeypatch, tmp_path / "c", ["--sandbox", "--consent", "nature"])
    started(monkeypatch, tmp_path / "plain", [])
    with pytest.raises(SystemExit, match="started without"):
        started(monkeypatch, tmp_path / "plain", ["--sandbox"])


def test_a_build_1_world_reopens_as_itself_and_the_preset_says_how(monkeypatch, tmp_path):
    """A world started under the preset as it was has no relay stake, and a stake applies to a new world only. The
    preset refuses it and says to reopen without --sandbox; reopened so, it is the world it was."""
    first = started(monkeypatch, tmp_path / "old", BUILD_1)
    with pytest.raises(SystemExit, match=r"started without --[a-z-]+; it applies to a new world; --sandbox sets it, so "
                                         "reopen this world without --sandbox"):  # the first it lacks
        started(monkeypatch, tmp_path / "old", ["--sandbox"])
    again = started(monkeypatch, tmp_path / "old", [])
    assert again == first and "relay" not in again["stakes"]
    assert again == started(monkeypatch, tmp_path / "old", BUILD_1)


def test_a_world_started_under_the_last_preset_reopens_as_itself_and_the_preset_says_how(monkeypatch, tmp_path):
    """Old sandbox worlds reopen without --sandbox (Steering 2026-12-08 17:04Z), as apply_sandbox rules: a world
    started under the preset as it was until 2026-12-08 holds no promises, and the preset says how to reopen it."""
    first = started(monkeypatch, tmp_path / "old", BUILD_2)
    with pytest.raises(SystemExit, match="started without --contracts; it applies to a new world; --sandbox sets it, "
                                         "so reopen this world without --sandbox"):
        started(monkeypatch, tmp_path / "old", ["--sandbox"])
    again = started(monkeypatch, tmp_path / "old", [])
    assert again == first and "contracts" not in again["stakes"] and "meet" not in again["stakes"]


def test_a_world_started_under_the_preset_of_engine_94_reopens_as_itself_and_the_preset_says_how(monkeypatch, tmp_path):
    """Goods joined the preset in the launcher alone. A play world started before that has no goods, and a stake
    applies to a new world only: the preset refuses it and says to reopen without --sandbox; so reopened, it is the
    world it was."""
    last = BUILD_2 + MEASURED + PLANS + MINE
    first = started(monkeypatch, tmp_path / "old", last)
    assert "goods" not in first["stakes"]
    with pytest.raises(SystemExit, match="started without --goods; it applies to a new world; --sandbox sets it, "
                                         "so reopen this world without --sandbox"):
        started(monkeypatch, tmp_path / "old", ["--sandbox"])
    again = started(monkeypatch, tmp_path / "old", [])
    assert again == first and again == started(monkeypatch, tmp_path / "old", last)
    new = started(monkeypatch, tmp_path / "new", ["--sandbox"])
    assert new["stakes"]["goods"] == goods.stake(True, True)
    assert new == started(monkeypatch, tmp_path / "new", ["--sandbox"])  # and a new one reopens under the preset


def test_a_world_started_before_the_free_body_reopens_as_itself_and_the_flag_needs_hold(monkeypatch, tmp_path):
    """free-body (engine 97): a play world started under the preset as it was through engine 96 has an hour and a
    bedtime for the held body, and keeps them: the preset refuses it and says how to reopen it."""
    first = started(monkeypatch, tmp_path / "old", BUILD_2 + MEASURED + PLANS + MINE + GOODS)
    assert first["stakes"]["hold"] == {"on": 1}
    with pytest.raises(SystemExit, match="started without --hold-free; it applies to a new world; --sandbox sets it, "
                                         "so reopen this world without --sandbox"):
        started(monkeypatch, tmp_path / "old", ["--sandbox"])
    assert started(monkeypatch, tmp_path / "old", []) == first
    with pytest.raises(SystemExit, match="--hold-free goes with --hold"):
        started(monkeypatch, tmp_path / "new", ["--hold-free"])


def test_a_world_started_before_the_stride_reopens_as_itself_and_the_flag_needs_hold(monkeypatch, tmp_path):
    """stride-1: a play world started under the preset as it was at engine 97 bounds a walk by the tick's time, and
    keeps that: the preset refuses it and says how to reopen it."""
    first = started(monkeypatch, tmp_path / "old", BUILD_2 + MEASURED + PLANS + MINE + GOODS + FREE)
    assert first["stakes"]["hold"] == {"on": 1, "free": 1}
    with pytest.raises(SystemExit, match="started without --hold-stride 12; it applies to a new world; --sandbox sets it, "
                                         "so reopen this world without --sandbox"):
        started(monkeypatch, tmp_path / "old", ["--sandbox"])
    assert started(monkeypatch, tmp_path / "old", []) == first
    with pytest.raises(SystemExit, match="--hold-stride goes with --hold"):
        started(monkeypatch, tmp_path / "new", ["--hold-stride", "12"])
    with pytest.raises(SystemExit, match="1 or more"):
        started(monkeypatch, tmp_path / "new", ["--hold", "--hold-stride", "-3"])


def test_a_world_started_before_typed_answers_and_gifts_reopens_as_itself(monkeypatch, tmp_path):
    """typed-acts joined the preset on joon's card (2026-12-11 00:48Z): a play world started under the preset as it
    was at engine 102 reads no typed yes or gift, and keeps that: the preset refuses it and says how to reopen it."""
    last = BUILD_2 + MEASURED + PLANS + MINE + GOODS + FREE + STRIDE
    first = started(monkeypatch, tmp_path / "old", last)
    assert not first["talk"].get("answers") and not first["talk"].get("hands")
    with pytest.raises(SystemExit, match="started without --typed-answers; it applies to a new world; --sandbox sets it, "
                                         "so reopen this world without --sandbox"):
        started(monkeypatch, tmp_path / "old", ["--sandbox"])
    assert started(monkeypatch, tmp_path / "old", []) == first


def test_a_world_started_before_the_two_step_buy_reopens_as_itself(monkeypatch, tmp_path):
    """the two-step buy joined the preset on joon's card (2026-12-11): a play world started under the preset as it
    was at engine 105 hears a buy line as an ask, and keeps that: the preset refuses it and says how to reopen it."""
    last = BUILD_2 + MEASURED + PLANS + MINE + GOODS + FREE + STRIDE + TYPED
    first = started(monkeypatch, tmp_path / "old", last)
    assert not first["talk"].get("buy")
    with pytest.raises(SystemExit, match="started without --typed-buy; it applies to a new world; --sandbox sets it, "
                                         "so reopen this world without --sandbox"):
        started(monkeypatch, tmp_path / "old", ["--sandbox"])
    assert started(monkeypatch, tmp_path / "old", []) == first
