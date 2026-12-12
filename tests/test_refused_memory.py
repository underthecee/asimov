"""Refused-gift memory (Steering 2026-12-12 00:23Z, plan/three-cores-steering.md; sizing in
research/ledger-core/failed-give/README.md): a typed gift the engine refused moved nothing, but its receiver kept only
the words ("Bane said to me: 'Here, take 1 food'"), and paid run 2's receivers told 12 of 59 such lines on as gifts
that happened, to the player and through the village. From the refusal on, the receiver's note says what came of the
words, with the receipt's own reason, and the `said` claim the line made carries it at every hop, hearsay included."""
import json

import pytest

from asiimov.claims import HEARSAY, RELAY, line as claim_line, refused_x, said, yours
from asiimov.invariants import Checker, typed_violations
from asiimov.params import generate_population
from asiimov.sim import TICKS_PER_DAY, WORKPLACE, Sim
from asiimov.sim_typed import refused_note
import test_contracts as C
from test_relay import chat, credulous, held, of
from test_talk1 import hold
from test_typed_acts import BOTH, GIFT, Reads, line, mine

NONE = "but didn't have the 1 food to hand over, so nothing changed hands"


def pair(mind, hearsay=False, seed=5, n=40):
    """test_typed_acts.pair with relay's stake (and its hearsay part): the body and a villager of another family at
    its place, both kept there, each with 6 food and 40 coin. Returns (sim, body, villager, Checker)."""
    pop = generate_population(seed, n)
    relay = {**json.loads(json.dumps(RELAY)), **({"hearsay": json.loads(json.dumps(HEARSAY))} if hearsay else {})}
    pop["stakes"] = {**C.stakes(), "hold": {"on": 1, "free": 1},
                     "talk": {"consent": "private", "typed": 1, **BOTH}, "relay": relay}
    sim = Sim(seed, n, mind, genesis=pop)
    sim.run_until(TICKS_PER_DAY // 2)
    me = next(a for a in sim.state["agents"] if not a["asleep"] and a["place"] is not None
              and a["sleep_tick"] > sim.state["tick"] + 40 and a["role"] in WORKPLACE)
    sim.step([{"kind": "possess", "agent": me["id"]}])
    fam = sim.state["families"][me["family"]]["members"]
    t = next(o for o in sim.state["agents"] if o["id"] not in fam and o["place"] == me["place"] and not o["asleep"]
             and o["role"] in WORKPLACE)
    hold(sim, t["id"])
    me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    for x in (me, t):
        x["inv"]["food"], x["inv"]["coin"] = 6, 40
    C.force(sim, True)
    return sim, me, t, Checker(sim)


def refused(good="food", count="1", have=0, hearsay=False):
    """The body, holding `have` of `good`, types a gift of `count` of it to the villager, and is refused."""
    sim, me, t, check = pair(Reads(hands={**GIFT, "hands": good, "count": count}), hearsay)
    me["inv"][good] = have
    text = f"Here, take {'all my' if count == 'all' else count} {good}"
    evs = line(check, t, text)
    assert check.step([]) == []
    (s,) = of(evs, "said")
    assert [e.data["why"] for e in mine(evs, me)] == [f"no {good} to give"] and me["inv"][good] == have
    return sim, me, t, check, s


@pytest.mark.parametrize("good, count, have, note, x", [
    ("food", "1", 0, "{} offered me 1 food but didn't have it to hand over. Nothing changed hands.", NONE),
    ("coin", "2", 1, "{} offered me 2 coin but didn't have it to hand over. Nothing changed hands.",
     "but didn't have the 2 coin to hand over, so nothing changed hands"),
    ("food", "all", 0, "{} offered me all their food but had none to hand over. Nothing changed hands.",
     "but had no food to hand over, so nothing changed hands")])
def test_a_refused_gift_leaves_its_receiver_the_reason_and_its_claim_the_outcome(good, count, have, note, x):
    sim, me, t, check, s = refused(good, count, have)
    names = {a["id"]: a["name"] for a in sim.state["agents"]}
    assert any(r.endswith(" " + note.format(me["name"])) for r in t["recent"])
    (c,) = [c for c in held(t, "said") if c["origin"] == s.id]
    assert c["x"] == x and c["what"] == f"{me['name']} said to me"
    assert claim_line(c, names, TICKS_PER_DAY).endswith(f'"{s.data["text"]}", {x}')
    assert yours(c, me["name"]) == f'{me["name"]} said to you: "{s.data["text"]}", {x}'


def test_a_gift_that_moved_leaves_no_refusal_behind():
    sim, me, t, check = pair(Reads(hands=GIFT))
    evs = line(check, t, "Here, take 1 food")
    assert check.step([]) == []
    (s,) = of(evs, "said")
    assert [e.data["why"] for e in mine(evs, me)] == ["gave"]
    (c,) = [c for c in held(t, "said") if c["origin"] == s.id]
    assert c["x"] == "" and said(c) == f'{me["name"]} said to me: "Here, take 1 food"'
    assert not [r for r in t["recent"] if "Nothing changed hands" in r]


def test_the_outcome_travels_with_the_claim_at_every_hop_and_into_hearsay():
    sim, me, t, check, s = refused(hearsay=True)
    names = {a["id"]: a["name"] for a in sim.state["agents"]}
    chain, y = [t], t
    for hop in (1, 2, 3):
        x = next(o for o in sim.state["agents"] if o not in chain and o is not me and not o["asleep"]
                 and o["role"] in WORKPLACE)
        credulous(sim, x, me)
        y["claims"] = [c for c in y["claims"] if c["origin"] == s.id]  # a test's shortcut: only this claim to pass
        chat(sim, y, x)
        (c,) = [c for c in held(x, "said") if c["origin"] == s.id]
        assert (c["hops"], c["x"], bool(c.get("hearsay"))) == (hop, NONE, hop == 3)
        assert said(c).endswith(", " + NONE) and claim_line(c, names, TICKS_PER_DAY).endswith(", " + NONE)
        told = [r for r in x["recent"] if " told me" in r or "heard people say" in r]
        assert told and told[-1].endswith(", " + NONE)
        chain.append(x)
        y = x
    assert typed_violations(sim) == []  # every holder's copy says it (chat's talks move traits, so no Checker)


def test_the_checker_holds_a_said_claim_to_what_its_line_came_to():
    sim, me, t, check, s = refused()
    (c,) = [c for c in held(t, "said") if c["origin"] == s.id]
    c["x"] = ""
    assert [v for v in check.step([]) if "holds a claim of line" in v]
    c["x"] = NONE
    assert check.step([]) == []
    sim2, me2, t2, check2 = pair(Reads(hands=GIFT))
    evs = line(check2, t2, "Here, take 1 food")
    (s2,) = of(evs, "said")
    (c2,) = [c for c in held(t2, "said") if c["origin"] == s2.id]
    c2["x"] = NONE
    assert [v for v in check2.step([]) if "holds a claim of line" in v]


def test_the_words_of_each_reason():
    assert refused_note("Bane", "no food to give", "food", "1") == \
        "Bane offered me 1 food but didn't have it to hand over. Nothing changed hands."
    assert refused_note("Bane", "no coin to give", "coin", "all") == \
        "Bane offered me all their coin but had none to hand over. Nothing changed hands."
    assert refused_note("Bane", "target not here", "food", "2") == \
        "Bane offered me 2 food, but I had left before it was handed over. Nothing changed hands."
    assert refused_note("Bane", "target asleep", "coin", "1") == \
        "Bane offered me 1 coin, but I had fallen asleep before it was handed over. Nothing changed hands."
    assert refused_x("no food to give", "food", "3") == "but didn't have the 3 food to hand over, so nothing changed hands"
    assert refused_x("no coin to give", "coin", "all") == "but had no coin to hand over, so nothing changed hands"
    assert refused_x("target not here", "food", "1") == refused_x("target asleep", "coin", "2") == "but nothing changed hands"
