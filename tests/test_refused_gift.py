"""The refused gift (Steering 2026-12-11 04:52Z, plan/living-main-steering.md; evidence plan/living-turns-off-path-design.md
section 4): a typed "Here, take 1 food" that the `hands` reading reads as a gift made now, from a body with none to give,
was answered from the private decision's food-ask lines ("if they are asking you for food, you promise them 1 food by
dusk today"), and 4 of 8 such answers opened a promise from the listener to the would-be giver. A line read as a gift
now gets no food-ask decision; its answer's tail says, in the ledger's words, what came of the gift. The 32 refused
gifts of the living speed run's seed-17 worlds are replayed by research/typed-acts/refused-gift/replay_cases.py."""
import pytest

from asiimov.sim_typed import gift_said
from test_relay import of
from test_typed_acts import GIFT, Reads, line, mine, pair

ASK_WORDS = ("if they are asking you for food", "you won't give them food", "you promise them")


def answer(mind, t):
    (req,) = [r for r in mind.reqs if r.kind == "answer" and r.agent_id == t["id"]][-1:]
    return req


@pytest.mark.parametrize("good, have, said", [("food", 0, "had none"), ("coin", 1, "had only 1")])
def test_a_refused_gift_is_answered_with_what_happened_and_no_food_ask(good, have, said):
    mind = Reads(hands={**GIFT, "hands": good, "count": "2"})
    sim, me, t, check = pair(mind=mind)
    me["inv"][good] = have
    n = len(sim.events)
    evs = line(check, t, f"Here, take 2 {good}")
    assert check.step([]) == []
    (m,) = of(evs, "mind_hands")
    assert [e.data["why"] for e in mine(evs, me)] == [f"no {good} to give"] and me["inv"][good] == have
    req = answer(mind, t)
    assert f"{me['name']} offered you 2 {good} but {said} to hand over. Nothing changed hands." in req.prompt
    assert not [w for w in ASK_WORDS if w in req.prompt]
    assert req.view["typed"] == {"gift": m.id} and "gives" not in req.view
    assert not [e for e in sim.events[n:] if e.kind == "contract"]


def test_a_gift_that_moved_says_so_and_gets_no_food_ask():
    mind = Reads(hands=GIFT)
    sim, me, t, check = pair(mind=mind)
    evs = line(check, t, "Here, take 1 food")
    assert check.step([]) == []
    assert [e.data["why"] for e in mine(evs, me)] == ["gave"]
    req = answer(mind, t)
    assert f"{me['name']} handed you 1 food just now." in req.prompt and "Nothing changed hands" not in req.prompt
    assert not [w for w in ASK_WORDS if w in req.prompt]


def test_a_line_not_read_as_a_gift_keeps_its_answer():
    """Only a gift made now changes the tail: an ask for food, as before, gets its private decision."""
    mind = Reads(hands={"act": "asks for", "owed": "no", "hands": "food", "count": "1"})
    sim, me, t, check = pair(mind=mind)
    line(check, t, "Could you spare some food?")
    assert check.step([]) == []
    req = answer(mind, t)
    assert "gift" not in (req.view.get("typed") or {}) and "Nothing changed hands" not in req.prompt


def test_the_words_of_each_outcome():
    base = {"hands": "food", "count": "1", "n": 1, "have": 0, "tapped": False, "ok": False, "why": "no food to give"}
    assert gift_said("Bane", base) == " Bane offered you 1 food but had none to hand over. Nothing changed hands."
    assert gift_said("Bane", {**base, "count": "all", "n": 0}) == \
        " Bane offered you all their food but had none to hand over. Nothing changed hands."
    assert gift_said("Bane", {**base, "ok": True, "why": "gave"}) == " Bane handed you 1 food just now."
    assert gift_said("Bane", {**base, "why": "target asleep"}) == " Bane offered you 1 food. Nothing changed hands."
    assert gift_said("Bane", {**base, "tapped": True, "why": None}) == " Bane has just handed you food."
