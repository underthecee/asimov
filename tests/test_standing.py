"""Engine 157 K2 (--standing; plan/aorangi-progression-and-refinement.md §3, 02-engine-157-blueprint.md §2.1, §2.5).

A kept word heard of is believed (`kept:`, worded as a heard broken word is) and warms its hearer; never beside a
broken word from the same person, whichever way that broken word arrives. A lender that holds it, and neither that they
broke a word nor paid late, vouches for them: more credit (_credit) and better odds on a plea (_between_limit), and the
plea or decision says so (`vouch`). Food or a remedy given to someone hungry or sick moves their trust in the giver,
once a giver a day (`life` why "aided"). Off by default: a world without the key is the world it was.
"""
import pytest

from asiimov import persist
from asiimov.contracts import DEFAULTS, HEARD_KEPT
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import STANDING, TICKS_PER_DAY
from asiimov.sim_deals import OFFER_KEEP_FOOD, OFFER_MIN_AFFINITY
from asiimov.sim_living import MOOD_BY, TRUST_BY_WHY, trust_step
from keyed_ledger import KeyLedger, keyed_world, resumed_matches
from test_relay import chat, credulous, held

CAST = (0, 1, 7, 17, 18, 23)  # a keeper, the one it keeps its word to, and four who hear of it down the line
MORNING = 60  # 10:00 on day 0: the cast awake and about
DUSK = 108


@pytest.fixture
def village(tmp_path):
    """Seed 31's 25 villagers under standing at 10:00 on day 0, and the cast: six working adults of six households,
    awake, none yet holding a word kept, broken or made good by any other."""
    sim = keyed_world(tmp_path, standing=True)
    sim.run_until(MORNING)
    cast = [sim.state["agents"][i] for i in CAST]
    assert len({a["family"] for a in cast}) == 6 and not any(a["asleep"] for a in cast)
    assert not any(k.startswith(("kept:", "broke:", "late:")) for a in cast for k in a["beliefs"])
    return sim, cast


def promise(sim, o, w, due=DUSK):
    """`o` promises `w` 1 coin by `due`: contract-1's record, as a yes to an offer opens it. Returns the record."""
    o["inv"]["coin"] = max(o["inv"]["coin"], 5)
    later = {"give": {"coin": 1}, "want": {}, "due": due}
    sim._contract_open(o, w, {"gives": {}, "gets": {}, "words": ({}, {}), "later": later}, [], 0)
    return sim.state["contracts"]["open"][-1]


def keep(sim, o, w):
    """`o` keeps a word to `w` (contract-1's own path: the coin moves in a `kept`). Returns the kept event."""
    return sim.events[sim._perform(promise(sim, o, w), 0, [])]


def breach(sim, o, w):
    """`o` breaks a word to `w` (contract-1's own path: a `breach`, first-hand to `w`). Returns the breach event."""
    return sim.events[sim._breach(promise(sim, o, w), 0)]


def tells(sim, y, x, about):
    """`y` tells `x`, who has met `about` and takes up what it hears, one claim in a chat. Returns the talk."""
    credulous(sim, x, about)
    (t,) = [e for e in chat(sim, y, x) if e.data.get("claims")]
    return t


def kept_held(x, o):
    return x["beliefs"].get(f"kept:{o['id']}"), x["belief_causes"].get(f"kept:{o['id']}")


# ------------------------------------------------------------------ a kept word, heard of
def test_a_kept_word_heard_of_is_believed_and_warms_the_hearer_down_the_line(village):
    sim, (o, w, x, z, v, u) = village
    k = keep(sim, o, w)
    assert [c["origin"] for c in held(w, "kept")] == [k.id] and kept_held(w, o) == (None, None)  # first-hand: no belief
    want = {x["id"]: f"to {w['name']} (heard from {w['name']})", z["id"]: f"to someone (heard from {x['name']})",
            v["id"]: "to someone (people say)", u["id"]: "to someone (people say)"}  # hop 3 on is hearsay (relay-4)
    teller = w
    for hearer in (x, z, v, u):
        credulous(sim, hearer, o)
        before = sim._rel(hearer, o["id"])["affinity"]
        t = tells(sim, teller, hearer, o)
        assert kept_held(hearer, o) == (f"{o['name']} kept their word {want[hearer['id']]}", t.id)
        rel = sim._rel(hearer, o["id"])
        assert (rel["affinity"], rel["cause"]) == (before + STANDING["kept_heard"], t.id)
        teller = hearer
    assert HEARD_KEPT == "{name} kept their word to {to} ({heard})"


def test_a_keeper_is_heard_of_once(village):
    sim, (o, w, x, *_) = village
    keep(sim, o, w)
    t = tells(sim, w, x, o)
    aff = sim._rel(x, o["id"])["affinity"]
    keep(sim, o, w)  # a second word kept, and heard of
    tells(sim, w, x, o)
    assert kept_held(x, o)[1] == t.id and sim._rel(x, o["id"])["affinity"] == aff


def test_the_keeper_never_hears_of_itself_and_only_a_kept_event_counts(village):
    sim, (o, w, x, z, *_) = village
    keep(sim, o, w)
    t = tells(sim, w, x, o)
    (c,) = [c for c in held(x, "kept") if c["by"] == o["id"]]
    aff = sim._rel(o, o["id"])["affinity"] if str(o["id"]) in o["relationships"] else None
    sim._heard_kept(o, dict(c), t.id)
    assert kept_held(o, o) == (None, None) and (o["relationships"].get(str(o["id"]), {}).get("affinity")) == aff
    con = next(e for e in reversed(sim.events) if e.kind == "contract")  # a claim whose origin is no kept event
    before = sim._rel(z, o["id"])["affinity"]
    sim._heard_kept(z, dict(c, origin=con.id), t.id)
    assert kept_held(z, o) == (None, None) and sim._rel(z, o["id"])["affinity"] == before


def test_one_it_was_kept_to_hears_of_it_as_to_me(village):
    """Its own first-hand claim gone (a full holder drops the lowest), the news can come back to it."""
    sim, (o, w, x, z, *_) = village
    keep(sim, o, w)
    tells(sim, w, x, o)
    (c,) = [c for c in held(x, "kept") if c["by"] == o["id"]]
    sim._heard_kept(w, dict(c, hops=2, **{"from": z["id"]}), 0)
    assert kept_held(w, o) == (f"{o['name']} kept their word to me (heard from {z['name']})", 0)


def test_a_kept_word_warms_no_further_than_the_most_a_hearer_feels(village):
    sim, (o, w, x, *_) = village
    keep(sim, o, w)
    sim._rel(x, o["id"])["affinity"] = 990
    tells(sim, w, x, o)
    assert sim._rel(x, o["id"])["affinity"] == 1000


def test_one_who_holds_a_broken_word_hears_no_kept_one(village):
    sim, (o, w, x, z, *_) = village
    breach(sim, o, x)  # first-hand
    assert x["beliefs"][f"broke:{o['id']}"] == f"{o['name']} broke their word to me"
    keep(sim, o, w)
    aff = sim._rel(x, o["id"])["affinity"]
    tells(sim, w, x, o)
    assert kept_held(x, o) == (None, None) and sim._rel(x, o["id"])["affinity"] == aff


def test_no_kept_word_is_heard_of_without_standing(tmp_path):
    sim = keyed_world(tmp_path)
    sim.run_until(MORNING)
    o, w, x = (sim.state["agents"][i] for i in CAST[:3])
    keep(sim, o, w)
    credulous(sim, x, o)
    aff = sim._rel(x, o["id"])["affinity"]
    tells(sim, w, x, o)
    assert [c["by"] for c in held(x, "kept")] == [o["id"]]  # the news travels as before
    assert kept_held(x, o) == (None, None) and sim._rel(x, o["id"])["affinity"] == aff
    assert not sim._vouched(x, o["id"])


# ------------------------------------------------------------------ never beside a broken word
def test_a_broken_word_heard_of_ends_a_kept_one(village):
    sim, (o, w, x, z, *_) = village
    keep(sim, o, w)
    tells(sim, w, x, o)
    assert kept_held(x, o)[0] is not None
    breach(sim, o, z)
    t = tells(sim, z, x, o)
    assert x["beliefs"][f"broke:{o['id']}"].endswith(f"(heard from {z['name']})")
    assert x["belief_causes"][f"broke:{o['id']}"] == t.id and kept_held(x, o) == (None, None)


def test_a_broken_word_suffered_ends_a_kept_one(village):
    sim, (o, w, x, *_) = village
    keep(sim, o, w)
    tells(sim, w, x, o)
    b = breach(sim, o, x)
    assert x["belief_causes"][f"broke:{o['id']}"] == b.id and kept_held(x, o) == (None, None)


def test_a_mend_that_leaves_another_broken_word_standing_ends_a_kept_one(village):
    """Wherever `broke:` is written, `kept:` goes (§2.1): here the mend restates it on the breach still standing. The
    kept word is set by hand, as no path leaves both standing for this to clear."""
    sim, (o, w, x, *_) = village
    b1, b2 = breach(sim, o, x), breach(sim, o, x)
    x["beliefs"][f"kept:{o['id']}"], x["belief_causes"][f"kept:{o['id']}"] = "kept, by hand", 0
    sim._mend(o, x, b1.id, None)
    assert x["belief_causes"][f"broke:{o['id']}"] == b2.id and kept_held(x, o) == (None, None)
    assert f"late:{o['id']}" in x["beliefs"]


# ------------------------------------------------------------------ vouching
def test_a_lender_vouches_for_one_it_has_heard_kept_its_word(village):
    sim, (o, w, x, *_) = village
    base, vouch = DEFAULTS["credit_base"], STANDING["vouch_credit"]
    keep(sim, o, w)
    tells(sim, w, x, o)
    assert sim._vouched(x, o["id"])
    for aff in (0, 25, 300, 1000):
        sim._rel(x, o["id"])["affinity"] = aff
        credit = min(100, max(10, base + aff // 10))
        assert sim._credit(x, o) == min(100, credit * vouch // 100)  # capped at 100
        limit = min(1000, max(0, DEFAULTS["between_base"] + x["traits"]["agreeableness"] // 2 + aff // 4))
        assert sim._between_limit(x, o) == min(1000, limit * vouch // 100)  # and at 1000
    for mark in ("late", "broke"):  # neither paid late nor broke one: those halve it, as before
        x["beliefs"][f"{mark}:{o['id']}"] = "marked"
        aff = sim._rel(x, o["id"])["affinity"] = 25
        assert not sim._vouched(x, o["id"])
        assert sim._credit(x, o) == (base + aff // 10) * DEFAULTS["heard_credit"] // 100
        del x["beliefs"][f"{mark}:{o['id']}"]


def test_an_offer_on_credit_from_one_vouched_for_says_so(village):
    sim, (o, w, x, z, *_) = village
    keep(sim, o, w)
    tells(sim, w, x, o)
    later = {"give": {"coin": 3}, "want": {}, "due": DUSK}
    _, basis = sim._offer_roll_limit(x, o, {}, {"food": 1}, later)
    assert basis["vouch"] == 1 and basis["credit"] == sim._credit(x, o)
    _, plain = sim._offer_roll_limit(z, o, {}, {"food": 1}, later)  # one that hasn't heard
    assert "vouch" not in plain and plain["credit"] == sim._credit(z, o)
    assert "vouch" not in sim._offer_roll_limit(x, o, {}, {"food": 1})[1]  # no promise in it: no credit weighed


def test_a_plea_to_one_that_vouches_says_so(village):
    sim, (o, w, x, z, *_) = village
    keep(sim, o, w)
    tells(sim, w, x, o)
    for y in (x, z):
        credulous(sim, y, o)
        o["inv"]["food"], y["inv"]["food"] = 0, OFFER_KEEP_FOOD + 3  # short of food; enough to lend
        sim._rel(y, o["id"])["affinity"] = max(OFFER_MIN_AFFINITY, sim._rel(y, o["id"])["affinity"])
        sim.state["contracts"].get("asked", {}).pop(str(o["id"]), None)  # (one plea a day: this is a second asker)
        n = len(sim.events)
        sim._between_ask(o, y, 0)
        (p,) = [e for e in sim.events[n:] if e.kind == "plea"]
        assert p.data["to"] == y["id"] and p.data["limit"] == sim._between_limit(y, o)
        assert p.data.get("vouch") == (1 if y is x else None)
        rec = sim.state["contracts"]
        rec["open"] = [r for r in rec["open"] if not ({c["by"] for c in r["clauses"]} >= {o["id"], y["id"]})]


# ------------------------------------------------------------------ aid
def aid_moves(sim, n):
    return [e for e in sim.events[n:] if e.kind == "life" and e.data.get("why") == "aided"]


def give_food(sim, a, b, hunger=700):
    """`a` hands `b` (hungry at `hunger`) a meal: give_food, as a chip or a reply's step hands it. Returns its aid moves
    and the receipt."""
    a["inv"]["food"] += 1
    b["needs"]["hunger"], n = hunger, len(sim.events)
    rid = sim._give(a, b, "give_food", 0)
    return aid_moves(sim, n), sim.events[rid]


def test_food_to_one_in_need_moves_its_trust_in_the_giver(village):
    sim, (o, w, x, *_) = village
    trust = w["life"]["trust"].get(str(o["id"]), 0)
    (m,), r = give_food(sim, o, w)
    assert (r.kind, r.data["action"], r.data["why"]) == ("receipt", "give_food", "gave")
    assert (m.origin, m.actor, m.parents) == ("rule", w["id"], [r.id])
    assert m.data == {"feel": "trust", "who": o["id"], "by": trust_step(w, 1), "why": "aided", "need": 700}
    assert w["life"]["trust"][str(o["id"])] == trust + trust_step(w, 1) and w["life"]["aided"] == {str(o["id"]): 0}
    assert "aided" not in TRUST_BY_WHY and "aided" not in MOOD_BY  # the gift's own occasion moves only the mood


def test_aid_is_for_need_once_a_giver_a_day(village):
    sim, (o, w, x, z, *_) = village
    assert give_food(sim, o, w, hunger=STANDING["aid_need"] - 1)[0] == []  # not in need
    assert len(give_food(sim, o, w, hunger=STANDING["aid_need"])[0]) == 1
    assert give_food(sim, o, w)[0] == []  # the same giver again today
    assert len(give_food(sim, x, w)[0]) == 1  # another giver
    assert w["life"]["aided"] == {str(o["id"]): 0, str(x["id"]): 0}
    sim.state["tick"] += TICKS_PER_DAY  # a day on: again, and only today's are kept
    assert len(give_food(sim, z, w)[0]) == 1 and w["life"]["aided"] == {str(z["id"]): 1}
    assert len(give_food(sim, o, w)[0]) == 1 and w["life"]["aided"] == {str(z["id"]): 1, str(o["id"]): 1}
    coin, n = o["inv"]["coin"], len(sim.events)
    sim._give(x, w, "give_coin", 0)  # coin is no aid
    assert aid_moves(sim, n) == [] and o["inv"]["coin"] == coin


def test_one_sick_is_in_need_whatever_its_hunger(village):
    sim, (o, w, *_) = village
    assert sim._make_sick(w, [])
    (m,), _ = give_food(sim, o, w, hunger=0)
    assert m.data["need"] == "ill"


def test_an_offer_of_food_or_a_remedy_to_one_in_need_is_aid(village):
    sim, (o, w, x, z, *_) = village
    for giver in (o, x):
        giver.update(place=w["place"], asleep=False, route=None)
    o["inv"]["food"] += 2
    w["needs"]["hunger"] = 800

    def offer(a, give):
        eid = sim._emit("act", "player", a["id"], {"action": "offer", "give": give, "want": {}}, [])
        n = len(sim.events)
        sim._do_offer(a, eid, "offer", w["id"])
        return aid_moves(sim, n), [e for e in sim.events[n:] if e.kind == "receipt"]

    (m,), (r,) = offer(o, {"food": 1})
    assert (r.data["action"], r.data["why"], m.parents, m.data["need"]) == ("offer", "gave", [r.id], 800)
    w["needs"]["hunger"] = 0
    assert sim._make_sick(w, [])
    x["inv"]["remedy"] = x["inv"].get("remedy", 0) + 1
    (m,), _ = offer(x, {"remedy": 1})
    assert m.data["need"] == "ill" and m.data["who"] == x["id"]
    z.update(place=w["place"], asleep=False, route=None)
    z["inv"]["coin"] += 5
    assert offer(z, {"coin": 2})[0] == []  # coin is no aid


def test_no_aid_where_feelings_arent_kept_or_without_standing(tmp_path):
    bare = persist.start(str(tmp_path / "bare"), 31, 25, StubMind(), standing=dict(STANDING))  # no living: no feelings
    bare.log.close()
    plain = keyed_world(tmp_path / "plain")
    for sim in (bare.sim, plain):
        sim.run_until(MORNING)
        o, w = (sim.state["agents"][i] for i in CAST[:2])
        assert give_food(sim, o, w)[0] == []
        assert "aided" not in w.get("life", {})


# ------------------------------------------------------------------ a week of it
def passed_to(sim, eid, hearer) -> tuple:
    """What event `eid` (a talk, or a tell's told) passed to `hearer`: (the id the teller held the claim under, the
    teller), or (None, None). A talk holds both sides' passes, as [hearer, claim id]; its teller is the other one."""
    e = sim.events[eid]
    if e.kind == "told":
        return (e.data["claim"], e.actor) if e.data["to"] == hearer else (None, None)
    cid = next((c for h, c in e.data.get("claims", []) if h == hearer), None)
    return (cid, e.data["with"] if hearer == e.actor else e.actor) if cid is not None else (None, None)


def started_at(sim, eid, hearer):
    """The event the claim `eid` passed to `hearer` started at, back through its passes teller by teller (a claim
    passed on is held under the id of the pass that brought it; a first-hand one under its origin's)."""
    cid, teller = passed_to(sim, eid, hearer)
    while cid is not None and sim.events[cid].kind in ("talk", "told"):
        cid, teller = passed_to(sim, cid, teller)
    return cid


def test_a_week_of_standing_holds_its_rules_every_tick(tmp_path):
    """Seed 31, 25 villagers, 7 days: no one ever holds a word kept beside one broken by the same person; every kept
    word believed was heard in a pass that traces back to a `kept` by that person; every vouched plea or decision
    had a lender that vouched; every aid move cites a gift to its villager, in need, once a giver a day; the ledgers
    hold; and the log replays."""
    sim = keyed_world(tmp_path, standing=True)
    led, seen, bad = KeyLedger(sim), set(), []
    for _ in range(7 * TICKS_PER_DAY):
        led.before()
        n = len(sim.events)
        sim.step([])
        bad += led.after()
        ag = sim.state["agents"]
        for e in sim.events[n:]:
            if e.kind in ("plea", "decided") and e.data.get("vouch"):
                lender, by = (ag[e.data["to"]], e.actor) if e.kind == "plea" else (ag[e.actor], e.data["with"])
                assert sim._vouched(lender, by), e
            elif e.kind == "life" and e.data.get("why") == "aided":
                r, who, day = sim.events[e.parents[0]], e.data["who"], e.tick // TICKS_PER_DAY
                assert len(e.parents) == 1 and r.kind == "receipt" and r.data["ok"] and r.data["why"] == "gave"
                assert r.data["action"] in ("give_food", "offer") and r.actor == who and r.data["to"] == e.actor
                assert e.data["need"] == "ill" or e.data["need"] >= STANDING["aid_need"]
                assert (e.actor, who, day) not in seen and e.data["feel"] == "trust"
                seen.add((e.actor, who, day))
        for a in ag:
            for key in a["beliefs"]:
                if key.startswith("kept:"):
                    assert "broke:" + key[5:] not in a["beliefs"], (a["id"], key)
    assert not bad, bad[:5]
    kept = [(a, int(k[5:]), a["belief_causes"][k]) for a in sim.state["agents"] for k in a["beliefs"]
            if k.startswith("kept:")]
    assert kept and seen
    for a, by, cause in kept:  # (the claim itself may be gone since: a full holder drops the lowest, R9)
        assert sim.events[cause].kind in ("talk", "told") and passed_to(sim, cause, a["id"])[0] is not None
        k = sim.events[started_at(sim, cause, a["id"])]
        assert (k.kind, k.actor) == ("kept", by) and by != a["id"]
        assert a["beliefs"][f"kept:{by}"].startswith(f"{sim.state['agents'][by]['name']} kept their word to ")
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()


def test_a_standing_world_resumes_bit_for_bit(tmp_path):
    """The crash lands on day 2, after a snapshot taken once someone was aided and words kept had been heard of."""
    sim = resumed_matches(tmp_path, 3 * TICKS_PER_DAY, 2 * TICKS_PER_DAY + 22, standing=True)
    aided = [e.tick for e in sim.events if e.kind == "life" and e.data.get("why") == "aided"]
    assert aided and aided[0] < 2 * TICKS_PER_DAY
    assert any(k.startswith("kept:") for a in sim.state["agents"] for k in a["beliefs"])
