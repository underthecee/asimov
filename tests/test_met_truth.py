"""met-truth (realness check 1, plan/realness-checks.md; Steering 2026-12-08 00:57Z): what a villager's prompt says of
whom it has met, and of what it owes, agrees with the record.

The check (results/raw/realness/c1-ledger/read.md) read every engine-written line of 48 four-day worlds against the
log and found three kinds that didn't agree: "whom I've never met" of someone met face to face (an ask met with
nothing to spare, and a theft seen, left the asker or the thief no record of the meeting), "You know X." of someone
only heard of (a record that hearsay made counted as a meeting), and "you owe them nothing" beside the listener's own
broken word. Met in person is now its own set: family, and the records a contact stamped (Sim._met). The gates keep
reading every record (Claims._has_met: whom a claim may pass to, whom an answer may tell)."""
import re

from asiimov import contracts, memory
from asiimov import sim as S
from asiimov.contracts import OWE_NOTHING
from asiimov.minds import StubMind
from asiimov.sim import Sim
from test_ask_food import share_world
from test_contracts import DUSK, never, promise, put, run
from test_contracts import pair as promise_pair
from test_intents import awake, deliberate_now
from test_relay import held, of, others, say
from test_relay import pair as relay_pair
from test_relay2b import fly, scene
from test_talk1 import hold
from test_text1 import Mind, ready, typed


def face(sim, a, b):
    """Whether each of the two has met the other face to face, by its own record."""
    return b["id"] in sim._met_in_person(a) and a["id"] in sim._met_in_person(b)


def strangers(sim, a, b):
    return str(b["id"]) not in a["relationships"] and str(a["id"]) not in b["relationships"]


# ------------------------------------------------------------------ A(a): a face-to-face contact is a meeting
def test_an_ask_met_with_nothing_to_spare_is_a_meeting_on_both_sides():
    sim, a, b = share_world(True)
    assert strangers(sim, a, b) and not face(sim, a, b)
    b["inv"]["food"] = 1
    deliberate_now(sim, a, {"action": "ask_food", "target": b["id"]})
    r = [e for e in sim.events if e.kind == "receipt"][-1]
    assert not r.data["ok"] and r.data["why"] == "nothing to spare" and "roll" not in r.data
    tick = sim.state["tick"]
    assert a["relationships"][str(b["id"])] == b["relationships"][str(a["id"])] == {"affinity": 0, "note": "",
                                                                                    "last": tick}
    assert face(sim, a, b)


def test_a_thief_seen_at_it_has_met_its_victim_and_one_unseen_has_not():
    for noticed in (True, False):
        sim, a, b = share_world(True)
        draws = iter([(0, 0), (1, 0 if noticed else 999)])  # the theft works; it is seen, or not
        sim.rng.draw = lambda stream, lo, hi: next(draws)
        deliberate_now(sim, a, {"action": "steal", "target": b["id"]})
        r = [e for e in sim.events if e.kind == "receipt"][-1]
        assert r.data["action"] == "steal" and r.data["success"] and r.data["noticed"] == noticed
        assert face(sim, a, b) == noticed
        if not noticed:  # nobody saw anybody: neither holds a record of the other
            assert strangers(sim, a, b)


def test_a_snub_is_a_meeting_on_both_sides():
    sim = Sim(1, 12, StubMind())
    fam = sim.state["families"][sim.state["agents"][0]["family"]]["members"]
    a, b = awake(sim, [0, next(i for i in range(12) if i not in fam)], place="plaza")
    for x in (a, b):
        x.update(activity="socialize", plan=[{"activity": "socialize", "start_h": 0, "end_h": 24}])
    sim._rel(b, a["id"])["affinity"] = -500  # (a test's shortcut) what b has heard of a, never having met them
    assert b["id"] not in sim._met_in_person(a) and a["id"] in sim._has_met(b) and a["id"] not in sim._met_in_person(b)
    sim.rng.at = lambda stream, index, lo, hi: 0 if stream == f"talk:{a['id']}" else 999  # a speaks; b doesn't
    sim._talk_pairs()
    (snub,) = [e for e in sim.events if e.kind in ("snub", "talk")]
    assert snub.kind == "snub" and snub.actor == b["id"] and snub.data["with"] == a["id"]
    tick = sim.state["tick"]
    assert b["relationships"][str(a["id"])]["last"] == a["relationships"][str(b["id"])]["last"] == tick
    assert b["relationships"][str(a["id"])]["affinity"] == -500 and a["relationships"][str(b["id"])]["affinity"] == 0
    assert face(sim, a, b)


def test_a_record_hearsay_alone_made_is_someone_known_of_not_met():
    sim, a, b = share_world(True)
    sim._rel(a, b["id"])["affinity"] = -150  # as gossip of a thief makes it (Sim._talk_pairs)
    assert b["id"] in sim._has_met(a) and b["id"] not in sim._met_in_person(a)
    sim._met(a, b["id"])
    assert b["id"] in sim._met_in_person(a)
    kin = next(i for i in sim.state["families"][a["family"]]["members"] if i != a["id"])
    assert kin in sim._met_in_person(a) and str(kin) not in a["relationships"]  # family is met, record or not


def people(a, sim, named=False):
    return dict(memory._relationship_lines(a, sim.state, named))


def test_people_i_know_says_never_met_of_one_only_heard_of_and_of_no_one_met():
    """Review of #173: the section listed hearsay's records as people one knows, beside "You have never met X"."""
    sim, a, b = share_world(True)
    kin = next(i for i in sim.state["families"][a["family"]]["members"] if i != a["id"])
    sim._rel(a, b["id"])["affinity"] = -150  # gossip of a thief (Sim._talk_pairs): a record, and no meeting
    sim._rel(a, kin)  # a record of one's family, with no meeting stamped in it
    lines = people(a, sim)
    assert lines[b["id"]] == f"- {b['name']} (#{b['id']}): affinity -150, never met"
    assert lines[kin].endswith("affinity 0")
    a["relationships"][str(b["id"])]["note"] = "stole from me"  # the tag goes before the note
    assert people(a, sim, named=True)[b["id"]] == f"- {b['name']}: affinity -150, never met, stole from me"
    sim._met(a, b["id"])
    assert people(a, sim)[b["id"]] == f"- {b['name']} (#{b['id']}): affinity -150, stole from me"


# ------------------------------------------------------------------ A(b), A(c): the words read whom one met in person
def test_an_answer_says_you_know_x_only_of_one_met_and_x_is_here_of_a_stranger_here():
    sim, me, t, mind = relay_pair()
    pool = [o for o in others(sim, me, t) if o["family"] not in (t["family"], me["family"]) and not o["asleep"]
            and str(o["id"]) not in t["relationships"]]
    met, heard, here = pool[0], pool[1], next(o for o in pool[2:] if o["place"] != t["place"])
    sim._met(t, met["id"])
    sim._rel(t, heard["id"])["affinity"] = -150  # only heard of: a record with no meeting in it
    here["place"], here["route"] = t["place"], None  # a stranger standing here, and staying
    hold(sim, here["id"])
    for x, fact in ((met, f" You know {met['name']}."), (here, f" {here['name']} is here."), (heard, "")):
        n = len(mind.reqs)
        say(sim, t, f"Please tell {x['name']} I said hi.")
        (req,) = [r for r in mind.reqs[n:] if r.kind == "answer" and r.agent_id == t["id"]]
        assert x["id"] in req.view["tell_ids"]  # the gate is as it was: one known of may be told
        now = req.prompt.split("# Now (answer)")[1]
        tail = now.split('I said hi."', 1)[1]
        assert (fact in tail) and f" You know {x['name']}." not in tail.replace(fact, "")
        if x is here:
            assert re.search(rf"Here: (?:.*, )?{re.escape(here['name'])} \(", now)  # and the list shows them
        if x is heard:
            assert x["name"] not in tail.split(f" You answer {me['name']} now.")[0]  # no fact at all of one only heard of


def test_a_villager_told_of_someone_it_only_heard_of_notes_that_it_never_met_them():
    sim, me, t, mind = relay_pair()
    x = next(o for o in others(sim, me, t) if o["family"] not in (t["family"], me["family"]) and not o["asleep"])
    say(sim, t, "Lovely weather today.")
    c = [c for c in held(t) if c["by"] == me["id"]][-1]
    x["relationships"].pop(str(me["id"]), None)
    sim._rel(x, me["id"])["affinity"] = -150  # (a test's shortcut) x only heard of the body: a record, no meeting
    eid = sim.events[-1].id
    sim._pass(t, x, c, eid)
    assert f"{t['name']} told me about {me['name']}, whom I've never met: " in x["recent"][-1]
    sim._met(x, me["id"])  # once they have met, the note says nothing of it
    x["claims"] = []
    sim._pass(t, x, c, eid)
    assert x["recent"][-1].split(" ", 1)[1].startswith(f"{t['name']} told me: ")


def test_a_listener_who_only_heard_of_the_one_it_is_about_is_told_it_never_met_them():
    sim, a, t, x, mind, _ = scene()
    x["relationships"][str(a["id"])].pop("last")  # (a test's shortcut) a record hearsay made: no meeting in it
    fly(sim)
    fly(sim)
    (q,) = mind.of("heard")
    assert f" What you now know of it: {a['name']} gave {t['name']} 1 food. You have never met {a['name']}." in q.prompt


# ------------------------------------------------------------------ B: no "owe nothing" beside one's own broken word
def test_no_owe_nothing_beside_the_listeners_own_broken_word_and_it_comes_back_when_made_good():
    sim, me, t, _ = promise_pair()
    never(sim)
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    run(sim, DUSK + 2, free=[t])
    assert sim._broken_to(me, t["id"]) is not None and not sim._owed(t["id"], me["id"])
    assert sim._tail_owed(t, me, "A." + OWE_NOTHING + " B.") == "A. B."  # t broke its word to the body
    # the body broke none; record-lines (82, c): t's own broken word stands, so no "no promise stands between you",
    # only the side that owes nothing
    assert sim._tail_owed(me, t, "A." + OWE_NOTHING + " B.") == f"A. You owe {t['name']} nothing. B."
    breach = sim._broken_to(me, t["id"])
    for k, v in sim.events[breach].data["owed"].items():  # made good: own-promises-2 reads the record, so a
        t["inv"][k] += v  # `mended` citing the breach, not a belief moved by hand
    sim._mend(t, me, breach, None)
    assert breach is not None and sim._broken_to(me, t["id"]) is None and sim._tail_owed(t, me, "A." + OWE_NOTHING + " B.") == "A." + OWE_NOTHING + " B."


def test_no_one_owes_nothing_beside_their_own_broken_word_where_a_promise_is_open():
    sim, me, t, _ = promise_pair()
    put(sim, promise(t, give={"coin": 3}, theirs={"food": 1}))
    (c,) = [r for r in sim.state["contracts"]["open"]]
    tail = "A." + OWE_NOTHING + " B."
    opened = sim._tail_owed(me, t, tail)
    assert f" You owe {t['name']} nothing." in opened and f"{t['name']} owes you 1 food" in opened
    bid = sim._emit("breach", "rule", me["id"], {"contract": c["id"], "clause": 0, "to": t["id"]}, [])  # a shortcut:
    t["beliefs"][f"broke:{me['id']}"], t["belief_causes"][f"broke:{me['id']}"] = "x", bid  # the body broke one word
    said = sim._tail_owed(me, t, tail)
    assert f"You owe {t['name']} nothing." not in said and f"{t['name']} owes you 1 food" in said
    back = sim._tail_owed(t, me, tail)  # and from the villager's side: the body owes it, never "nothing"
    assert f"{me['name']} owes you nothing." not in back and f"You owe {me['name']} 1 food" in back


# ------------------------------------------------------------------ a stated tail's prompt keeps "and N others"
def test_a_stated_tails_prompt_in_a_crowd_still_says_how_many_others_are_here():
    mind = Mind(decide="yes", gives="food")
    sim, me, to, ag = ready(mind)
    crowd = [o["id"] for o in ag if o["id"] not in (me, to)]
    for i in crowd:  # (a test's shortcut) everyone else stands here too, and stays
        ag[i].update(place=ag[to]["place"], route=None, asleep=False)
    hold(sim, *crowd)
    typed(sim, to)
    [areq] = mind.of("answer", to)
    assert set(areq.told) == {"food", "nothing"}
    here = re.compile(r" Here: (.*?)\.(?= [A-Z])")
    assert re.search(r"and \d+ others$", here.search(areq.prompt).group(1))
    for g, p in areq.told.items():
        shown = here.search(p).group(1)
        assert re.search(r"and \d+ others$", shown), (g, shown)  # it had dropped the count of the rest


def test_the_fixture_for_earlier_engines_sets_all_of_it_aside(met_by_record):
    sim, a, b = share_world(True)
    b["inv"]["food"] = 1
    deliberate_now(sim, a, {"action": "ask_food", "target": b["id"]})
    assert strangers(sim, a, b) and not S.TOLD_HERE_ALL
    sim._rel(a, b["id"])["affinity"] = -150
    assert sim._met_in_person(a) == sim._has_met(a)
    assert "never met" not in people(a, sim)[b["id"]]
    assert contracts.OWE_NOTHING == OWE_NOTHING
