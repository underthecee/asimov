import json

import pytest

from asiimov import authorship as au
from asiimov import scorecard as sc
from asiimov.minds import MindReply, NoisyMind, ReplayDivergence, StubMind
from asiimov.sim import Sim

PROTO = {"seed": 1, "agents": 30, "days": 2, "fire": "3@1"}


def world(mind, days=2, agents=30):
    sim = Sim(seed=1, n_agents=agents, mind=mind)
    sim.run(days, {200: [{"kind": "fire", "family": 2}]})
    sim.finish()
    return sim


class AllDayMind(StubMind):
    """Plans one activity for the whole day; deliberates like the stub."""

    def __init__(self, activity):
        self.activity = activity

    def decide(self, req):
        if req.kind != "plan":
            return super().decide(req)
        out = {"plan": [{"activity": self.activity, "start_h": 0, "end_h": 24}]}
        return MindReply(json.dumps(out), self.model, {})


def test_every_waking_tick_gets_one_author_and_the_log_replays_exactly():
    sim = world(NoisyMind())
    au_sim = au.replay_authorship(sim.events)
    assert au_sim.state_hash() == sim.state_hash()
    # Independent count: the world's own per-tick tally of awake agents.
    awake = sum(n for c in sim.metrics["activity"].values() for n in c.values())
    assert len(au_sim.records) == awake
    assert len({(t, a) for t, a, *_ in au_sim.records}) == awake
    assert all(r[2] in au.AUTHORS for r in au_sim.records)
    # A deliberated override is go_market, which the habit layer never picks.
    assert all(act == "shop" for _, _, author, act, _ in au_sim.records if author == "deliberate")


@pytest.mark.parametrize("arm", sc.ARMS + sc.RESPONSE_ARMS)
def test_every_scorecard_arm_log_replays(arm):
    events = sc.run_arm(arm, StubMind(), PROTO)
    assert au.replay_authorship(events, arm).records


def test_a_tampered_log_is_refused():
    events = world(StubMind(), days=1).events
    i = next(i for i, e in enumerate(events) if e.kind == "mind_plan")
    events[i].mind = {**events[i].mind, "raw_output": json.dumps({"plan": []})}
    with pytest.raises(ReplayDivergence):
        au.replay_authorship(events)


def test_label_only_differences_are_divergent_but_never_effective():
    """Planted truth: "rest" and "home" differ only in name, so whole-day rest and whole-day home plans
    make the same world and the same habit picks. Divergence tells them apart; effective share can't."""
    rep = {act: au.summarize(au.replay_authorship(world(AllDayMind(act)).events)) for act in ("home", "rest")}
    assert rep["home"]["effective_mind_share"] == rep["rest"]["effective_mind_share"]
    assert rep["rest"]["divergent_mind_share"]["mean"] > rep["home"]["divergent_mind_share"]["mean"]
    assert rep["home"]["author_share"]["habit"] == 0  # a 0-24 plan covers every non-override tick


def test_no_plan_means_the_code_authors_the_day():
    rep = au.summarize(au.replay_authorship(world(AllDayMind("none-such")).events))  # every block dropped
    assert rep["author_share"]["plan"] == 0
    assert rep["divergence_rate"]["plan"] is None
    assert rep["test7"]["median"] == 0 and not rep["test7"]["pass"]


# ------------------------------------------------------------------ core-v2 logs (the E156 R0 gate's A1)
@pytest.mark.parametrize("preset", [[], ["--core-v2"]], ids=["default", "core-v2"])
def test_asiimov_run_logs_replay_with_one_author_a_waking_tick(preset, tmp_path, monkeypatch):
    """`python -m asiimov.authorship` on a default and on a core-v2 log from `python -m asiimov.run` ($0, StubMind).
    Core-v2's Sim._act holds a villager where it stands while its own living turn lands, and the instrument, which
    didn't model the hold, raised "authorship disagrees with _act" on every core-v2 log (seed 31 x 25: agent 14 at
    tick 78, its plan's work block over at 13:00, its turn landing that tick). A held tick is the rules': forced."""
    import sys
    from asiimov import run as run_mod
    from asiimov.probe import read_log
    log = tmp_path / "w" / "events.jsonl"
    run_mod.main(["--agents", "25", "--days", "2", "--seed", "31", *preset, "--out", str(log.parent)])
    monkeypatch.setattr(sys, "argv", ["authorship", "--log", str(log), "--out", str(tmp_path / "au")])
    au.main()
    events = read_log(str(log))
    rep = json.load(open(tmp_path / "au" / "authorship.json"))
    assert rep["replayed_events"] == len(events) and rep["agents"] == 25
    sim = au.replay_authorship(events)
    assert sim.state_hash() == events[-1].data["hash"]
    awake = sum(n for c in sim.metrics["activity"].values() for n in c.values())
    assert len(sim.records) == awake == len({(t, a) for t, a, *_ in sim.records}) == rep["waking_ticks"]
    if preset:
        assert {(t, a): author for t, a, author, *_ in sim.records}[(78, 14)] == "forced"
        turn, = [e for e in events if e.kind == "mind_turn" and e.actor == 14 and e.tick == 78]
        home, = [e for e in events if e.kind == "activity" and e.actor == 14 and e.tick == 79]
        assert home.data["activity"] == "home"  # the habit's pick, a tick late


def test_a_plan_steps_turn_landing_as_its_intent_ends_is_a_held_tick():
    """A wanting villager's person step (plan_steps): its intent ends at tick 83, and at 84 its turn lands while its
    plan says shop, so _act keeps it resting at home for the tick. The instrument raised there too."""
    from test_plansteps_and_reconnect import encounter
    sim, check = encounter("give_food")
    for _ in range(30):
        assert check.step([]) == []
    sim.finish()
    au_sim = au.replay_authorship(sim.events)
    assert au_sim.state_hash() == sim.state_hash()
    held = {(t, a): (author, act) for t, a, author, act, _ in au_sim.records}
    assert held[(84, 0)] == ("forced", "rest") and held[(85, 0)] == ("plan", "shop")


def test_a_villager_waiting_for_a_seeker_is_a_held_tick():
    """The one hold that writes an event: a villager a seeker's reserved step lands on waits where it is for the
    seeker's turn (`step_wait`, test_plansteps_and_reconnect's pair), so the instrument reads it from the events the
    tick adds. Every such wait is a forced tick."""
    from asiimov.params import generate_population
    from asiimov.sim import DEFAULT_STAKES
    from asiimov.sim_living import living_stake
    pop = generate_population(1, 16)
    for a in pop["agents"]:
        a["start"].update(coin=40, food=40)
        a["cognition"]["deliberation_threshold"] = 800
        a["rhythm"].update(chronotype_min=0, jitter_max_min=0)
    by_fam = {}
    for a in pop["agents"]:
        by_fam.setdefault(a["family"], a["id"])
    a0, a1, a2 = [by_fam[f] for f in sorted(by_fam)[:3]]
    pop["stakes"] = {**DEFAULT_STAKES, "living": dict(living_stake(pop, 1, [a0, a1, a2], "wants", plan_steps=True),
                                                      max_turns=20)}

    def reply(**fields):
        return MindReply(json.dumps(fields), "script", {}, "stop")

    class PairMind(StubMind):
        def decide(self, req):
            if req.kind == "plan":
                return reply(plan=[dict(activity="socialize", start_h=0, end_h=11), dict(activity="home", start_h=11,
                                                                                         end_h=24)]
                             if req.agent_id == a1 else [dict(activity="socialize", start_h=0, end_h=24)])
            if req.kind == "deliberate" and req.view["occasion"]["why"] == "fire":
                seek = {a2: a0, a0: a1}.get(req.agent_id)
                return reply(action="wait", **({"goal": "check in", "then": [dict(do="seek", target=seek)]}
                                               if seek is not None else {}))
            if req.kind == "turn" and req.view["life"]["why"] == "step":
                name = req.view["life"]["who_name"]
                return reply(action="proceed", target=name, say_to=name, say="How are you?")
            return super().decide(req)

    sim = Sim(1, 16, PairMind(), genesis=pop)
    fires = {63: [{"kind": "fire", "family": pop["agents"][a2]["family"]}],
             64: [{"kind": "fire", "family": pop["agents"][a0]["family"]}]}
    for tick in range(200):
        sim.step(fires.get(tick, []))
    sim.finish()
    waits = [(e.tick, e.actor) for e in sim.events if e.kind == "step_wait"]
    au_sim = au.replay_authorship(sim.events)
    assert au_sim.state_hash() == sim.state_hash()
    authors = {(t, a): author for t, a, author, *_ in au_sim.records}
    assert waits and all(authors[w] == "forced" for w in waits)
