"""Engine 138 launcher contract, captured before moving the world flags out of live.py."""
import argparse
import hashlib
import importlib.util
import json
from dataclasses import FrozenInstanceError, fields
from pathlib import Path

import pytest
from hypothesis import given, strategies as st

from asiimov import live, persist, run, world
from asiimov.goods import stake as goods_stake
from asiimov.minds import StubMind
from asiimov.sim import ENGINE_VERSION, TALK_DEFAULTS
from asiimov.things import DEFAULTS as THING_DEFAULTS
from asiimov.world import PRESETS, WorldSpec

SANDBOX = {"things": True, "hold": True, "typed": True, "consent": "private", "relay": True, "relay_voice": True,
           "relay_come": True, "relay_hearsay": True, "contracts": True, "contracts_propose": True,
           "contracts_vows": True, "contracts_between": True, "meet_work": True, "contracts_plans": True,
           "contracts_plans_mine": True, "goods": True, "goods_stall": True, "goods_purse": True,
           "hold_free": True, "hold_stride": 12, "typed_answers": True, "typed_hands": True, "typed_buy": True}
CORE_V2 = {**SANDBOX, "goods_work": True, "goods_wear": True, "goods_split": True, "goods_side": True,
           "living": True, "living_triggers": "wants", "living_aim_on": True,
           "living_persistence": True, "living_plan_steps": True, "living_proactive": True,
           "contracts_cause": True, "memory_today": True, "talk_acts": True,
           "interpret": True, "twoway": True, "sayback": True, "talk_declare": True}
CHOICES = {"consent": ["nature", "mind", "private"], "think": [1, 2],
           "living_triggers": ["self", "clock", "both", "wants"], "contracts_work": ["hirer", "for"]}
DEFAULTS = {f.name: f.default for f in fields(WorldSpec) if f.name not in ("seed", "agents", "order")}


def test_presets_and_live_exports():
    assert {name: spec.flags() for name, spec in PRESETS.items()} == {"sandbox": SANDBOX, "core-v2": CORE_V2}
    assert live.SANDBOX == SANDBOX and live.CORE_V2 == CORE_V2 and live.STRIDE == 12
    for name in ("SANDBOX", "CORE_V2", "STRIDE", "THING_DEFAULTS", "talk_params", "world_options",
                 "core_v2_stakes", "apply_sandbox"):
        assert getattr(live, name) is getattr(world, name)
    assert WorldSpec(seed=8, agents=10, order="shuffle").flags() == {}
    with pytest.raises(TypeError):
        WorldSpec.from_flags({"unknown": True})
    with pytest.raises(FrozenInstanceError):
        PRESETS["sandbox"].hold = False


@pytest.mark.parametrize("launcher,agents", [(live, 25), (run, 100)])
def test_world_arguments(launcher, agents):
    shared = argparse.ArgumentParser(add_help=False)
    world.add_flags(shared)
    defaults = {**DEFAULTS, "sandbox": False, "core_v2": False}
    assert len(DEFAULTS) == 52 and vars(shared.parse_args([])) == defaults  # Engine 157: civic, standing, market,
    # aim_trade; Engine 158: hearth, contracts_work
    parser = launcher.parser()
    actions = {a.dest: a for a in parser._actions}
    for name, default in defaults.items():
        action = actions[name]
        assert action.option_strings == ["--" + name.replace("_", "-")]
        assert action.default == default and action.choices == CHOICES.get(name)
    assert WorldSpec.from_args(parser.parse_args([])) == WorldSpec(agents=agents)
    args = parser.parse_args("--core-v2 --hold-stride 5 --memory-records --talk-declare --living-who 3".split())
    spec = WorldSpec.from_args(args)
    assert spec.flags() == {**CORE_V2, "memory_records": True, "talk_declare": True, "living_who": 3}
    assert spec.problems() == []
    assert spec.start_kwargs()["talk"]["declare"] == spec.start_kwargs()["memory_records"] == 1


@pytest.mark.parametrize("flags,message", [
    ("--sandbox --consent mind", "--sandbox sets --consent private; drop --consent mind"),
    ("--core-v2 --consent nature", "--core-v2 sets --consent private; drop --consent nature"),
    ("--core-v2 --living-triggers both", "--core-v2 requires --living-triggers wants"),
])
def test_preset_conflicts(flags, message):
    with pytest.raises(SystemExit) as exc:
        WorldSpec.from_args(live.parser().parse_args(flags.split()))
    assert str(exc.value) == message


# Engine 138 oracle. Keep these two functions independent of the production translation.
def talk_params(consent: str | None, typed: bool, think: int = 0, answers: bool = False,
                hands: bool = False, buy: bool = False, interpret: bool = False, twoway: bool = False,
                acts: bool = False, sayback: bool = False, declare: bool = False) -> dict | None:
    """A new world's talk parameters as genesis records them: only what was asked for, so a world started with
    neither flag has none and is a default world (its log is engine 35's but for the engine field). A held world
    (consent private, or typed) also states where "They look hungry" starts (text-1, ruling (b))."""
    talk = {**({"consent": consent} if consent and consent != "nature" else {}), **({"typed": 1} if typed else {})}
    if typed or consent == "private":
        talk["hungry_at"] = TALK_DEFAULTS["hungry_at"]
    if think:  # think-1: only when asked for, as the others
        talk["think"] = think
    for key, on in (("answers", answers), ("hands", hands), ("buy", buy), ("interpret", interpret),
                    ("twoway", twoway), ("acts", acts), ("sayback", sayback), ("declare", declare)):
        if on:
            talk[key] = 1
    return talk or None


def world_options(flags: dict) -> dict:
    """Translate live flags to the inputs shared by LiveRunner and persist.start."""
    get = flags.get
    living = None
    if get("living"):
        living = {"who": get("living_who", 0), "triggers": get("living_triggers", "wants")}
        living.update({k: True for k in ("aim_on", "persistence", "plan_steps", "proactive", "aim_trade")
                       if get("living_" + k)})
    return dict(talk=talk_params(get("consent"), get("typed"), get("think", 0), get("typed_answers"),
                                 get("typed_hands"), get("typed_buy"), get("interpret"), get("twoway"),
                                 acts=get("talk_acts"), sayback=get("sayback"), declare=get("talk_declare")),
                things=json.loads(json.dumps(THING_DEFAULTS)) if get("things") else None, hold=get("hold"),
                relay=get("relay"), voice=get("relay_voice"), contracts=get("contracts"), come=get("relay_come"),
                propose=get("contracts_propose"), vows=get("contracts_vows"), meet=get("meet_work"),
                hearsay=get("relay_hearsay"), between=get("contracts_between"), plans=get("contracts_plans"),
                plans_mine=get("contracts_plans_mine"), plans_bring=get("contracts_plans_bring", False),
                goods=goods_stake(get("goods_stall"), get("goods_purse"), get("goods_choose", False),
                                  get("goods_work", False), get("goods_wear", False), get("goods_split", False),
                                  get("goods_side", False)) if get("goods") else None,
                free=get("hold_free"), stride=get("hold_stride", 0), living=living,
                cause=get("contracts_cause"), memory_days=get("memory_days", False), memory_today=get("memory_today"),
                memory_records=get("memory_records", False),
                # Engine 157's keys, written out here as the plan states them (§3), not read from the engine
                civic={"float": 60, "granary": {"days": 1, "kin": 1, "alms": 1}, "watch": 1, "gift": 1}
                if get("civic") else None,
                standing={"kept_heard": 25, "vouch_credit": 125, "aid_need": 600} if get("standing") else None,
                market={"commission": 2} if get("market_commission") else None,
                # Engine 158's keys, as the blueprint states them (Wave F 01 §1.2; F-B's `work` route)
                hearth={"at": 108, "chest_buy": 1, "shelf": {"wood": 9, "remedy": 3}, "lead_days": 2,
                        "cold_home_pm": 2, "winter_pm": 0, "healer_stipend": 0} if get("hearth") else None,
                work=get("contracts_work"))


@given(st.fixed_dictionaries({}, optional={
    **{k: st.just(True) for k, v in DEFAULTS.items() if v is False},
    **{k: st.sampled_from(v) for k, v in CHOICES.items()},
    "living_who": st.integers(1, 25), "hold_stride": st.integers(1, 50),
}))
def test_start_kwargs_match_the_old_launcher(flags):
    if flags.get("goods_split"):  # split_items reads the wear table
        flags = {**flags, "goods_wear": True}
    spec = WorldSpec.from_flags(flags)
    assert spec.start_kwargs() == world_options(flags)
    assert WorldSpec.from_flags(spec.flags()) == spec


@pytest.mark.parametrize("flags,message", [
    ("--typed --consent mind", "--typed goes with consent private or nature: with mind, the call that reads the words would choose"),
    ("--typed-answers", "--typed-answers and --typed-hands go with --typed: they read typed lines"),
    ("--typed-hands", "--typed-answers and --typed-hands go with --typed: they read typed lines"),
    ("--think 1", "--think goes with --consent private: only the private decision thinks"),
    ("--typed-buy", "--typed-buy goes with --typed: it reads typed lines"),
    ("--interpret", "--interpret goes with --typed: it reads typed lines"),
    ("--sayback", "--sayback needs --twoway and --typed-answers"),
    ("--twoway", "--twoway goes with --interpret and --contracts: it books what the reading reads"),
    ("--talk-declare", "--talk-declare needs --talk-acts and --sayback"),
    ("--talk-acts", "--talk-acts goes with --consent private: only the private decision decides from an act"),
    ("--hold-free", "--hold-free goes with --hold: it is a part of that stake"),
    ("--hold-stride 1", "--hold-stride goes with --hold: it is a part of that stake"),
    ("--hold --hold-stride -1", "--hold-stride is a number of tiles a real second, 1 or more"),
    ("--relay-voice", "--relay-voice goes with --relay: it is a part of that stake"),
    ("--relay-come", "--relay-come goes with --relay: it is a part of that stake"),
    ("--relay-hearsay", "--relay-hearsay goes with --relay: it is a part of that stake"),
    ("--contracts-propose", "--contracts-propose goes with --contracts: it is a part of that stake"),
    ("--contracts-vows", "--contracts-vows goes with --contracts-propose and --relay-come"),
    ("--contracts-between", "--contracts-between goes with --contracts-propose"),
    ("--contracts-plans", "--contracts-plans goes with --contracts-vows"),
    ("--contracts-plans-mine", "--contracts-plans-mine goes with --contracts-plans"),
    ("--contracts-plans-bring", "--contracts-plans-bring goes with --contracts-plans"),
    ("--contracts-cause", "--contracts-cause goes with --contracts: it is a part of that stake"),
    *((f"--goods-{part}", f"--goods-{part} goes with --goods: it is a part of that stake")
      for part in ("stall", "purse", "choose", "work", "wear", "split", "side")),
    ("--goods --goods-wear", "--goods-wear goes with --goods-work: tools are made of what the sources give"),
    ("--goods --goods-split", "--goods-split goes with --goods-wear: each trade's tool is one that wears"),
    ("--goods --goods-side", "--goods-side goes with --goods-work and --goods-stall: side work is at sources, for what the stall is short of"),
    ("--living-persistence", "--living-persistence requires --living --living-triggers wants"),
    ("--living --living-triggers clock --living-plan-steps", "--living-plan-steps requires --living --living-triggers wants"),
    ("--living-proactive", "--living-proactive requires --living --living-triggers wants"),
    ("--living-aim-trade", "--living-aim-trade requires --living --living-triggers wants --living-aim-on"),
    ("--living --living-aim-trade", "--living-aim-trade requires --living --living-triggers wants --living-aim-on"),
    ("--memory-records --mind-memory fastweight", "--memory-records replaces --mind-memory: use --mind-memory off"),
    ("--hearth", "--hearth goes with --civic and --goods --goods-stall: the chest buys its shelf off the goods stall"),
    ("--core-v2 --hearth", "--hearth goes with --civic and --goods --goods-stall: the chest buys its shelf off the "
                           "goods stall"),
    ("--contracts-work hirer", "--contracts-work goes with --contracts and --goods-work --goods-side: the work is at a "
                               "source, and a hand that is not a farmer's works its units by the side rule"),
    ("--sandbox --contracts-work for", "--contracts-work goes with --contracts and --goods-work --goods-side: the work "
                                       "is at a source, and a hand that is not a farmer's works its units by the side "
                                       "rule"),
])
def test_dependencies(flags, message):
    args = live.parser().parse_args(flags.split())
    spec = WorldSpec.from_args(args)
    assert spec.problems(mind_memory=args.mind_memory)[0] == message


def test_ordered_refusals_before_creating_a_world(tmp_path):
    flags = ["--sayback", "--twoway", "--hold-free"]
    messages = ["--sayback needs --twoway and --typed-answers",
                "--twoway goes with --interpret and --contracts: it books what the reading reads",
                "--hold-free goes with --hold: it is a part of that stake"]
    assert WorldSpec.from_args(run.parser().parse_args(flags)).problems() == messages
    out = tmp_path / "world"
    for launcher in (run, live):
        with pytest.raises(SystemExit) as exc:
            launcher.main(["--out", str(out), *flags])
        assert str(exc.value) == messages[0] and not out.exists()


def test_reopen_messages(tmp_path):
    out = str(tmp_path)
    persist.start(out, 1, 8, StubMind()).finish()
    reopened = persist.resume(out, StubMind())
    sim = reopened.sim
    reopened.log.close()
    assert WorldSpec().reopen_problems(sim, out) == []
    for flag in ("contracts", "goods", "things", "hold", "living", "hold-free", "relay", "relay-voice",
                 "relay-come", "contracts-propose", "relay-hearsay", "meet-work", "contracts-vows",
                 "contracts-plans", "contracts-plans-mine", "contracts-plans-bring", "contracts-cause",
                 "memory-days", "memory-today", "memory-records", "contracts-between", "typed", "typed-answers",
                 "typed-hands", "typed-buy", "interpret", "sayback", "twoway", "talk-declare", "talk-acts",
                 "civic", "standing", "market-commission", "living-aim-trade",  # Engine 157's keys
                 "hearth"):  # Engine 158's

        spec = WorldSpec.from_flags({flag.replace("-", "_"): True})
        assert spec.reopen_problems(sim, out) == [f"{out} was started without --{flag}; it applies to a new world"]
    for part in ("stall", "purse", "choose", "work", "wear", "split", "side"):
        spec = WorldSpec.from_flags({"goods_" + part: True})
        assert spec.reopen_problems(sim, out) == [
            f"{out} was started without --goods --goods-{part}; they apply to a new world"]
    for flag in ("persistence", "plan-steps", "proactive"):
        spec = WorldSpec.from_flags({"living_" + flag.replace("-", "_"): True})
        assert spec.reopen_problems(sim, out) == [f"{out} was started without --living-{flag}"]
    assert WorldSpec(living_aim_on=True).reopen_problems(sim, out) == [
        f"{out} was started without --living --living-triggers wants --living-aim-on; it applies to a new world"]
    assert WorldSpec(hold_stride=7).reopen_problems(sim, out) == [
        f"{out} was started without --hold-stride 7; it applies to a new world"]
    for route in ("hirer", "for"):  # Engine 158 (F-B): the contracts key `work`, as the world was started with it
        assert WorldSpec(contracts_work=route).reopen_problems(sim, out) == [
            f"{out} was started without --contracts-work {route}; it applies to a new world"]
    assert WorldSpec(consent="private").reopen_problems(sim, out) == [
        f"{out} was started with consent 'nature'; --consent applies to a new world"]
    for name, spec in PRESETS.items():
        assert spec.reopen_problems(sim, out, "--" + name)[0] == (
            f"{out} was started without --contracts; it applies to a new world; "
            f"--{name} sets it, so reopen this world without --{name}")


@pytest.mark.parametrize("launcher,flags,digest", [
    (live, "", "e67465d47840f6cf31d54a685fa5ba1d1d65f249d247baed2a3e8faae303f6a5"),
    (live, "--sandbox", "d2b4c5d203aea962b9eb430999bec9c9e2ce12cfce29412ff95b76dc80677696"),
    (live, "--core-v2", "568438a5594221af05f7c5418338abbdf9b6ae25332fb11defd3f0fb58275325"),
    (live, "--sandbox --goods-choose --goods-work --goods-wear --goods-split --goods-side --interpret --twoway",
     "30a3b3e0a7ebec9a1120c08a1372c9e45c9493749343e5f00e30a2b73cd6b7bc"),
    (run, "--core-v2 --living-who 3", "db22c2110508742b5d0307c78896aadb676582869ea8e6762fe62b29952f5af9"),
    (run, "--living", "0c6fa3b2b3c1e9e4658e1fbfa2f5762b868527a1d627790d758393b0d75e6bb9"),
    (run, "--goods --goods-stall", "96005e6c3a45a9d8a69cc5a29a616c103c5ba3ffcec75d8773e5436098c182e4"),
])
def test_genesis_as_engine_138(launcher, flags, digest, tmp_path, monkeypatch):
    async def capture(runner, *args, **kwargs):
        assert runner.sim.state["tick"] == 0

    monkeypatch.setattr(live, "serve", capture)
    launcher.main(["--out", str(tmp_path), *flags.split(), *(["--days", "1"] if launcher is run else [])])
    with (tmp_path / "events.jsonl").open("rb") as log:
        genesis = log.readline().removesuffix(b"\n")
    assert json.loads(genesis)["data"]["engine"] == ENGINE_VERSION
    genesis = genesis.replace(f'"engine":"{ENGINE_VERSION}"'.encode(), b'"engine":"138"', 1)
    assert hashlib.sha256(genesis).hexdigest() == digest


def test_runner_rejects_unknown_stakes_on_start_and_reopen(tmp_path):
    out = str(tmp_path)
    with pytest.raises(TypeError, match="typo"):
        live.LiveRunner(out, StubMind(), typo=True)
    live.LiveRunner(out, StubMind()).close()
    with pytest.raises(TypeError, match="typo"):
        live.LiveRunner(out, StubMind(), typo=True)


def test_records_and_declarations_survive_reopen(tmp_path, monkeypatch):
    async def capture(runner, *args, **kwargs):
        assert runner.sim.state["stakes"]["memory"]["records"] == 1
        assert runner.sim._talk_params()["declare"] == 1

    monkeypatch.setattr(live, "serve", capture)
    flags = ["--out", str(tmp_path), "--core-v2", "--talk-declare", "--memory-records"]
    live.main(flags)
    live.main(flags)
    live.main(["--out", str(tmp_path)])
    with pytest.raises(SystemExit, match="--memory-records replaces --mind-memory"):
        live.main(["--out", str(tmp_path), "--mind-memory", "v3"])


def test_batch_goods_overrides_are_local_to_the_run(tmp_path):
    run.main(["--out", str(tmp_path), "--agents", "8", "--days", "1", "--sandbox",
              "--goods-coin-pct", "50", "--goods-price", "wood=3,tools=7"])
    goods = persist.config(str(tmp_path))["goods"]
    assert goods["coin_pct"] == 50 and goods["items"]["wood"]["price"] == 3 and goods["items"]["tools"]["price"] == 7
    assert PRESETS["sandbox"].start_kwargs()["goods"] == goods_stake(True, True)


def test_check1_v5_has_flag_strips_ansi_and_fails_loud(monkeypatch):
    play_dir = Path(__file__).resolve().parent.parent / "docs/handoff/check1-kit/research/economy1/play"
    scripts = sorted(play_dir.glob("check-sandbox-*-v5.py"))
    assert len(scripts) == 9
    for path in scripts:
        spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        def colored_help(_argv):
            print("  \x1b[1;32m--out\x1b[0m OUT\n  \x1b[1;32m--goods-split\x1b[0m\n  \x1b[1;32m--contracts-plans-bring\x1b[0m\n")
            raise SystemExit(0)

        monkeypatch.setattr(live, "main", colored_help)
        mod.has_flag.cache_clear()
        assert mod.has_flag("--goods-split") and mod.has_flag("--contracts-plans-bring")
        assert not mod.has_flag("--not-a-flag")

        def empty_help(_argv):
            print("")
            raise SystemExit(0)

        monkeypatch.setattr(live, "main", empty_help)
        mod.has_flag.cache_clear()
        with pytest.raises(SystemExit, match="has_flag: could not read asiimov.live --help"):
            mod.has_flag("--goods-split")
