"""choose-1 (joon 2026-12-10; Steering plan/choose-1-steering.md): where the goods rule would send a villager to buy,
its mind chooses the act, filed for the tick's commit round; the engine checks and settles it, and anything it can't
read leaves the errand to the rule. Behind the goods stake's `choose` key."""
import json
import time

from asiimov import goods as G
from asiimov.events import Event
from asiimov.invariants import goods_log_violations
from asiimov.minds import MindReply, StubMind
from asiimov.params import generate_population
from asiimov.replay import replay
from asiimov.sim import DEFAULT_STAKES, TICKS_PER_DAY, Sim
from tests.test_goods import checked, saved


def stakes(price=3, coin_pct=15):
    cfg = G.stake(stall=True, purse=True, choose=True)
    cfg["coin_pct"] = coin_pct
    for g in ("wood", "tools"):
        cfg["items"][g]["price"] = price
    return {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": cfg}


def world(mind=None, seed=1, agents=30, workers=1, **kw):
    return Sim(seed, agents, mind or StubMind(), workers=workers,
               genesis={**generate_population(seed, agents), "stakes": stakes(**kw)})


class Picks(StubMind):
    """Answers every choose call with `act` aimed at the first person its list allows; the rest as the stub."""

    def __init__(self, act, raw=None, slow=False):
        self.act, self.raw, self.slow = act, raw, slow

    def decide(self, req):
        if req.kind != "choose":
            return super().decide(req)
        if self.slow:  # late answers: the call returns long after the others of its round
            time.sleep(0.002 * (req.agent_id % 5))
        if self.raw is not None:
            return MindReply(self.raw, "picks", {"temperature": 0}, "stop")
        c = req.view["choose"]
        who = {"ask_kin": c["kin"], "ask_kin_food": c["fed"]}.get(self.act, c["makers"])
        act = self.act if self.act in c["acts"] and who else "stall" if "stall" in c["acts"] else "go_without"
        out = {"thought": "t", "act": act, "who": who[0] if act == self.act else "nobody", "says": "Hello."}
        return MindReply(json.dumps(out), "picks", {"temperature": 0}, "stop")


def receipts(sim, *actions):
    return [e for e in sim.events if e.kind == "receipt" and e.data["action"] in actions]


def test_a_world_without_choose_asks_no_choose_call():
    sim = Sim(1, 30, StubMind(), genesis={**generate_population(1, 30),
                                          "stakes": {**json.loads(json.dumps(DEFAULT_STAKES)), "goods": G.stake(True, True)}})
    sim.run(2)
    assert not any(e.kind == "mind_choose" for e in sim.events)


def test_a_choose_world_runs_clean_and_replays_from_the_saved_log():
    sim = world()
    assert checked(sim, 4 * TICKS_PER_DAY) == []
    sim.finish()
    acts = {e.data["pick"].get("act") for e in sim.events if e.kind == "mind_choose"}
    assert {"haggle", "barter", "ask_kin", "buy"} <= acts, acts
    assert goods_log_violations(sim.events) == []
    assert replay(saved(sim.events)).state_hash() == sim.state_hash()


def test_late_answers_replay_identically():
    """The call goes through _commit's second round: answers that come back late, from many workers, give the same
    log as one worker, and the saved log replays it."""
    a, b = world(Picks("haggle")), world(Picks("haggle", slow=True), workers=8)
    for s in (a, b):
        s.run(2)
        s.finish()
    assert [e.to_json() for e in a.events] == [e.to_json() for e in b.events]
    assert any(e.kind == "mind_choose" for e in b.events)
    assert replay(saved(b.events)).state_hash() == b.state_hash()


def test_a_haggle_never_settles_under_one_coin():
    sim = world(Picks("haggle"), price=1, coin_pct=100)
    assert checked(sim, 3 * TICKS_PER_DAY) == []
    bought = [e for e in receipts(sim, "haggle") if e.data["ok"]]
    assert bought and all(e.data["coin"] == 1 for e in bought)


def test_the_checker_rederives_chosen_receipts():
    sim = world(Picks("haggle"))
    sim.run(3)
    log = saved(sim.events)
    assert goods_log_violations(log) == []
    h = next(e for e in log if e.kind == "receipt" and e.data["action"] == "haggle" and e.data["ok"])
    forged = [Event(**{**json.loads(e.to_json()), "data": {**e.data, "coin": 0}}) if e.id == h.id else e for e in log]
    assert any(f"event {h.id}" in v for v in goods_log_violations(forged))
    no = next(e for e in log if e.kind == "receipt" and e.data["action"] == "haggle" and not e.data["ok"]
              and "roll" in e.data)
    forged = [Event(**{**json.loads(e.to_json()), "data": {**e.data, "roll": 0, "limit": 500}}) if e.id == no.id
              else e for e in log]
    assert any(f"event {no.id}" in v for v in goods_log_violations(forged))


def test_a_gift_of_a_good_from_outside_the_family_is_caught():
    sim = world(Picks("ask_kin"))
    sim.run(3)
    log = saved(sim.events)
    g = next(e for e in log if e.kind == "receipt" and e.data["action"] == "kin_good" and e.data["ok"])
    fam = log[0].data["population"]["agents"][g.actor]["family"]
    stranger = next(a["id"] for a in log[0].data["population"]["agents"] if a["family"] != fam)
    forged = [Event(**{**json.loads(e.to_json()), "data": {**e.data, "to": stranger}}) if e.id == g.id else e
              for e in log]
    assert any(f"event {g.id}" in v for v in goods_log_violations(forged))


def test_an_unread_choice_leaves_the_errand_to_the_rule():
    sim = world(Picks("buy", raw="not json"))
    assert checked(sim, 2 * TICKS_PER_DAY) == []
    ch = [e for e in sim.events if e.kind == "mind_choose"]
    assert ch and all(e.data["why"] == "no act read" and e.data["pick"] == {} for e in ch)
    assert any(e.data["ok"] for e in receipts(sim, "trade", "stall_buy"))  # the rule's own runs go on


def test_ask_kin_food_is_the_villagers_own_ask_kin_once_a_day_and_never_a_second():
    sim = world(Picks("ask_kin_food"))
    assert checked(sim, 4 * TICKS_PER_DAY) == []
    picks = [e for e in sim.events if e.kind == "mind_choose" and e.data["pick"].get("act") == "ask_kin_food"]
    assert picks
    per_day = {}
    for e in picks:
        k = (e.actor, e.tick // TICKS_PER_DAY)
        per_day[k] = per_day.get(k, 0) + 1
    assert max(per_day.values()) == 1
    asked = ("kin gave food", "kin refused", "kin has nothing to spare")
    chosen = [r for r in receipts(sim, "ask_kin") if sim.events[r.parents[0]].data.get("act") == "ask_kin_food"]
    assert chosen
    for r in chosen:  # a chosen ask is made only on a day its asker hasn't asked its family for food by any path
        if r.data["why"] in asked:
            day0 = r.tick // TICKS_PER_DAY * TICKS_PER_DAY
            assert not any(x.actor == r.actor and day0 <= x.tick and x.id < r.id and x.data["why"] in asked
                           for x in receipts(sim, "ask_kin"))
    assert receipts(sim, "ask_kin") and not receipts(sim, "kin_food")  # one rule for an ask of kin for food


def test_an_ask_of_kin_the_player_took_on_the_way_ends_unanswered():
    """Review F1 at 44d9a42: a villager walks to kin on a chosen ask; the player takes the kin's body. The body's
    hands and word are the player's: the ask ends "busy", nothing moves, no roll, and never the rule's sale of
    the kin's own good (seed 1: a guard or a child, who make nothing; seed 2: a crafter, who makes the tools)."""
    for act in ("ask_kin", "ask_kin_food"):
        for seed in (1, 2):
            sim = world(Picks(act), seed=seed)
            ag = sim.state["agents"]
            for _ in range(4000):
                runs = [a for a in ag if (a["override"] or {}).get("how") == act
                        and not ag[a["override"]["target"]]["asleep"]]
                if runs:
                    break
                sim.step([])
            a = runs[0]
            o, b = a["override"], ag[a["override"]["target"]]
            inv = {0: dict(a["inv"])}
            n = len(sim.events)
            sim.step([{"kind": "possess", "agent": b["id"]}])
            for _ in range(80):
                if a["override"] is None or a["override"].get("event") != o["event"]:
                    break
                sim.step([])
            ends = [e.data for e in sim.events[n:] if e.kind == "receipt" and e.actor == a["id"]]
            assert ends and ends[0] == {"action": "kin_good", "ok": False, "why": "busy", "to": b["id"]}, (act, seed, ends)
            assert not any(e.kind == "ask" for e in sim.events[n:]), (act, seed)
            assert all(a["inv"][g] == inv[0][g] for g in ("wood", "tools", "remedy")), (act, seed)  # b may work
            assert goods_log_violations(sim.events) == [], (act, seed)
