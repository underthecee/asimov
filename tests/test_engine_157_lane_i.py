"""Engine 157 lane I: the fixes to the merged E2A and E2B lanes that no lane's own test file holds.

- R0 gate B1 (contracts.KEPT_WEIGHT): a loan repaid in full writes its two notes at DEED_WEIGHT, as the loan's are, so
  the lender's next morning still has the loan and its repayment in "# Earlier" instead of losing the repayment to talk.
- E2B review B3 (Claims._claim_key): a gift to the chest that several villagers see is the origin of one first-hand
  claim for each of them. A run resumed from a snapshot taken before or after the gift writes the same bytes as the
  run that never stopped.
- Wave D G6/G8 (inhabitant.progress): at the plaza under the key `civic`, `chest` holds the granary, the float and what
  the chest took in and spent the day before (`last_day`), and that day's account is the chest's own change. Nothing
  of the chest is under `civic`, the calendar.
- Wave D G9 (the live runner's view cache): a view read with the cache equals a view read by a full scan of the log.
- Wave D G2 (inhabitant.SEEN): another villager's reply shows whether it took the line as a promise (`held`), never
  the guard the engine read it with.
- E2B review B2 (LiveRunner): the gateway offers and takes the E2B acts' own args (`for`, `count`, `what`) and
  refuses them on any other act.
"""
import pytest

from asiimov import contracts, inhabitant, memory, persist
from asiimov.contracts import COUNT_MAX, DEED_WEIGHT
from asiimov.inhabitant import SEEN, progress, scrub, view
from asiimov.live import LiveRunner
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import TICKS_PER_DAY
from asiimov.world import core_v2_stakes
from keyed_ledger import keyed_world
from test_between import village

SEED, AGENTS, BODY = 31, 25, 3  # body 3 is at the plaza by 08:30 on day 1, with nine villagers awake around it


# ------------------------------------------------------------------ R0 B1: a repayment weighs as its loan did
def _earlier(agent, state) -> list[str]:
    """The lines of `agent`'s "# Earlier" in a prompt assembled now."""
    prompt, _ = memory.assemble_prompt(agent, state, "deliberate", "")
    return prompt.split("# Earlier\n", 1)[1].split("\n#", 1)[0].split("\n")


@pytest.mark.parametrize("weighed", [True, False], ids=["157", "seam-off"])
def test_a_repaid_loans_lender_keeps_the_loan_and_the_repayment_overnight(monkeypatch, weighed):
    monkeypatch.setattr(contracts, "KEPT_WEIGHT", weighed)
    sim = village()
    sim.run_until(TICKS_PER_DAY + 48)  # 08:00 the morning after the loans were repaid
    ev, lost = sim.events, 0
    repaid = [k for k in ev if k.kind == "kept" and k.tick < TICKS_PER_DAY and k.data["clause"] == 1
              and ev[k.data["contract"]].kind == "contract" and ev[k.data["contract"]].data.get("between") is not None
              and ev[ev[k.data["contract"]].data["between"]].data.get("rule") == "lend"]
    assert len(repaid) >= 2
    for k in repaid:
        lender, borrower, coin = sim.state["agents"][k.data["to"]], sim.state["agents"][k.actor], k.data["gives"]["coin"]
        loan, = [x for x in lender["episodes"] if " lent " in f" {x['text']}"
                 and x["text"].endswith(f" to {borrower['name']}; they owe me {coin} coin by noon on Day 1")]
        back, = [x for x in lender["episodes"]
                 if x["text"].endswith(f"{borrower['name']} handed me the {coin} coin they owed me")]
        paid, = [x for x in borrower["episodes"] if x["text"].endswith(f"handed {lender['name']} the {coin} coin I owed")]
        shown = _earlier(lender, sim.state)
        if weighed:
            assert loan["importance"] == back["importance"] == paid["importance"] == DEED_WEIGHT
            assert f"- {loan['text']}" in shown and f"- {back['text']}" in shown, (lender["id"], shown)
        else:  # 156: the repayment was a plain note, and the day's talk could push it out
            assert loan["importance"] == DEED_WEIGHT > back["importance"]
            lost += f"- {back['text']}" not in shown
    assert weighed or lost  # (seed 3: lender 31's repayment gives way to the evening's talk)


# ------------------------------------------------------------------ E2B B3: a gift many saw resumes bit for bit
def _start(path, sched=None):
    return persist.start(str(path), SEED, AGENTS, StubMind(), "id", days=3, player=sched,
                         **core_v2_stakes(living_who=3, civic=True))


def test_a_gift_to_the_chest_that_many_saw_resumes_byte_identically(tmp_path):
    full = _start(tmp_path / "full")
    full.advance(48)
    sim = full.sim
    me = sim.state["agents"][BODY]

    def adv(acts):
        t = sim.state["tick"]
        full.player[t] = acts
        full.advance(t + 1)

    adv([{"kind": "possess", "agent": BODY}])
    while not (me["place"] == "plaza" and me["route"] is None):
        adv([{"kind": "act", "action": "go_to", "place": "plaza"}] if me["route"] is None else [])
    given = sim.state["tick"]
    adv([{"kind": "act", "action": "give_chest", "count": 1}])
    gift, = [e for e in sim.events if e.kind == "chest_gift"]
    holders = [w["id"] for w in sim.state["agents"]
               if any(c["k"] == "gave_chest" and c["origin"] == gift.id for c in w.get("claims", []))]
    assert len(holders) >= 2, holders  # one origin, a first-hand claim for each who saw it: what B3's cache broke
    end = given + 40
    full.advance(end)
    sched = {k: list(v) for k, v in full.player.items()}
    full.finish()
    ref = (tmp_path / "full" / "events.jsonl").read_bytes()
    assert any(gift.id in e.parents for e in sim.events[gift.id + 1:])
    for cut in (given - 1, given + 1, given + 5):  # a snapshot before the gift, and two after it (fresh caches)
        split = _start(tmp_path / f"s{cut}", sched)
        split.advance(cut)
        split._snapshot()
        split.log.close()
        resumed = persist.resume(str(tmp_path / f"s{cut}"), StubMind())
        resumed.advance(end)
        resumed.finish()
        assert (tmp_path / f"s{cut}" / "events.jsonl").read_bytes() == ref, cut
        assert resumed.sim.state_hash() == sim.state_hash()


# ------------------------------------------------------------------ Wave D G6/G8: the chest at the plaza
def test_the_chest_at_the_plaza_holds_the_granary_the_float_and_the_last_days_account(tmp_path):
    sim = keyed_world(tmp_path, SEED, AGENTS, civic=True)
    me, chest_at, cache, read, gave = sim.state["agents"][BODY], {}, {}, 0, False
    while sim.state["tick"] < 2 * TICKS_PER_DAY + 30:
        t = sim.state["tick"]
        chest_at[t] = sim.state["chest"]
        acts = []
        if t == 48:
            acts = [{"kind": "possess", "agent": BODY}]
        elif t > 48 and not gave and me["route"] is None:  # the player walks the body to the plaza and gives 2 coin
            acts = [{"kind": "act", "action": "give_chest", "count": 2} if me["place"] == "plaza"
                    else {"kind": "act", "action": "go_to", "place": "plaza"}]
        for a in sim.state["agents"]:
            if a["place"] != "plaza" or a.get("route") is not None:
                continue
            p = progress(sim, a["id"], cache)
            assert p == progress(sim, a["id"])  # G9: the cache's answer is the full scan's
            c = p["chest"]
            assert c["granary"] == {"food": sim.state["store"]["food"], "target": sim._granary_target()}
            assert c["float"] == sim.state["stakes"]["civic"]["float"] and c["coin"] == sim.state["chest"]
            assert ("last_day" in c) == (t >= TICKS_PER_DAY)
            assert not {"coin", "chest", "granary"} & set(p["civic"])  # G8: the calendar holds nothing of the chest
            read += 1
        if t % 36 == 0 and me["place"] == "plaza" and me["route"] is None:
            v = view(sim, BODY)
            assert v["chest"] == progress(sim, BODY)["chest"] and set(v) <= set(inhabitant.VIEW_KEYS)
        n0 = len(sim.events)
        sim.step(acts)
        gave = gave or any(e.kind == "chest_gift" for e in sim.events[n0:])
    assert read > 100
    gifts = [e for e in sim.events if e.kind == "chest_gift"]
    assert gifts and gifts[0].tick < TICKS_PER_DAY
    for day in (0, 1):  # the day's account is all the chest's coin did that day: its change from midnight to midnight
        d = inhabitant._last_day(sim, day)
        assert d["day"] == day and d == inhabitant._last_day(sim, day, cache)
        moved = d["tithed"] + d["gifts"]["coin"] - d["watch"] - d["granary"]["coin"] - d["alms"]["coin"] - d["upkeep"]
        assert chest_at[(day + 1) * TICKS_PER_DAY] - chest_at[day * TICKS_PER_DAY] == moved, d
        assert d["watch"] > 0 and d["granary"]["food"] > 0  # the watch is paid and the granary filled each day
    assert inhabitant._last_day(sim, 0)["gifts"]["coin"] == 2 and inhabitant._last_day(sim, 1)["tithed"] > 0


# ------------------------------------------------------------------ Wave D G9: the view's cache
def test_the_view_cache_reads_what_a_full_scan_of_the_log_reads(tmp_path):
    """Three days of a core-v2 stub world, every body's progression read every tick with one cache, against a read
    of the whole log; then the same cache on a replayed world (another log) reads it again from its start."""
    sim = keyed_world(tmp_path, 1, AGENTS)
    cache = {}
    while sim.state["tick"] < 3 * TICKS_PER_DAY:
        sim.step()
        for aid in range(AGENTS):
            assert progress(sim, aid, cache) == progress(sim, aid), (sim.state["tick"], aid)
        if sim.state["tick"] % 72 == 0:
            for aid in range(AGENTS):
                assert view(sim, aid, cache) == view(sim, aid)
    standing = [progress(sim, aid)["standing"] for aid in range(AGENTS)]
    assert sum(s["kept"] for s in standing) >= 8 and sum(s["broken"] for s in standing) >= 1  # (not a quiet world)
    assert all(cache[aid][0] is sim.events and cache[aid][1] == len(sim.events) for aid in range(AGENTS))
    sim.finish()
    twin = replay(sim.events)
    assert twin.events is not sim.events
    for aid in range(AGENTS):
        assert progress(twin, aid, cache) == progress(twin, aid) == progress(sim, aid)
        assert cache[aid][0] is twin.events


# ------------------------------------------------------------------ Wave D G2: a reply's `held`, never its guard
def test_another_villagers_reply_shows_whether_it_was_held_never_its_guard():
    assert "held" in SEEN["reply"] and "guard" not in SEEN["reply"]
    reply = {"id": 9, "tick": 4, "kind": "reply", "origin": "mind", "actor": 1, "parents": [8],
             "data": {"with": 0, "says": "I'd like to, but I can't promise it.", "answer": "no", "held": "unheld",
                      "guard": "accept"}}
    assert scrub(reply, 0)["data"] == {"with": 0, "says": "I'd like to, but I can't promise it.", "answer": "no",
                                       "held": "unheld"}
    held = {**reply, "data": {k: v for k, v in reply["data"].items() if k not in ("held", "guard")}}
    assert "held" not in scrub(held, 0)["data"]


# ------------------------------------------------------------------ E2B B2: the gateway takes the E2B args
def test_the_gateway_offers_and_takes_the_e2b_acts_own_args(tmp_path):
    r = LiveRunner(str(tmp_path / "w"), StubMind(), SEED, AGENTS, **core_v2_stakes(civic=True))
    act = r.verbs()["act"]
    assert (act["for"], act["count"], act["what"]) == ([0, AGENTS - 1], [1, COUNT_MAX], ["coin", "food"])
    assert {"sell_food", "give_chest", "work_at"} <= set(act["action"])
    if "later" in act:  # contracts.LATER_GOODS: what a promised part of an offer may count, the engine's own list
        assert act["later"]["give"] == act["later"]["want"] == list(r.sim._later_counts())
    assert r.submit({"type": "intent", "id": "p0", "verb": "possess", "args": {"agent": BODY},
                     "seen_tick": r.sim.state["tick"]}) is None
    r.step()

    def check(args):
        return r._check({"verb": "act", "args": args, "seen_tick": r.sim.state["tick"]}, "god")

    assert check({"action": "work_at", "source": 0, "for": 5}) == (
        {"kind": "act", "action": "work_at", "source": 0, "for": 5}, None)
    assert check({"action": "sell_food", "count": 2}) == ({"kind": "act", "action": "sell_food", "count": 2}, None)
    assert check({"action": "sell_food"}) == ({"kind": "act", "action": "sell_food"}, None)
    assert check({"action": "give_chest", "count": 3, "what": "food"}) == (
        {"kind": "act", "action": "give_chest", "count": 3, "what": "food"}, None)
    for args in ({"action": "work_at", "source": 0, "for": BODY},      # the body held works for itself
                 {"action": "work_at", "source": 0, "for": AGENTS}, {"action": "work_at", "source": 0, "for": "5"},
                 {"action": "work_at", "source": 0, "for": True}, {"action": "rest", "for": 5},
                 {"action": "sell_food", "count": 0}, {"action": "sell_food", "count": COUNT_MAX + 1},
                 {"action": "sell_food", "count": 2.0}, {"action": "buy_food", "count": 1},
                 {"action": "give_chest", "what": "wood"}, {"action": "sell_food", "what": "coin"},
                 {"action": "give_chest", "what": None, "count": 1, "extra": 1}):
        assert check(args) == (None, "bad_args"), args
    r.close()
