"""Engine 156: social memory truth (plan 05 §5.1: F1, F3a, F4, F5, F6) and the view-only progression reads (plan 01
§4.7, §5.4, §6.3; plan 03 §3.2). Each line builder present and absent, its cap and its seam back to 155, and a real
play where one reaches it: Play (test_engine_155_promises' seeded core-v2 world), `played` (test_wants: a wanting
villager beside the player's body), the crowded market (test_prompt_contract) and relay-2b's scene."""
from collections import defaultdict

import pytest

from asiimov import sim as S, sim_economy as SE, sim_living as SL, sim_voice as SV
from asiimov.inhabitant import SIGNS_SHOWN, VIEW_KEYS, progress, view, welcome_world
from asiimov.memory import situation_budget
from asiimov.minds import StubMind
from asiimov.sim import TICKS_PER_DAY
from asiimov.sim_living import clock_words, handed_words
from test_engine_155_promises import Play
from test_engine_156_refinement import Play156, chip_settled
from test_goods_side import world as goods_world
from test_living import Turns, stepped
from test_relay2b import fly, held, scene, told
from test_twoway import of
from test_wants import played


# ---------------------------------------------------------------------------------------------------------------------
# F1 a deed's note weighs as a deed at bedtime
# ---------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("weights", [True, False])
def test_f1_a_sale_files_at_bedtime_as_a_deed(tmp_path, monkeypatch, weights):
    """Vonene's sale (plan 05 §2.1, miss A): "sold 1 hoe to Oror Isrine for 5 coin" matched no key and filed at 1 beside
    talk at 3, so Day 2's "# Earlier" had lost it. The player buys a hoe of the crafter beside it; its sale note
    carries DEED_WEIGHT, and bedtime files it so (155: 1)."""
    monkeypatch.setattr(S, "NOTE_WEIGHTS", weights)
    p = Play(tmp_path, 11, 0)
    receipt, = [e for e in of(p.step(action="buy_good", good="hoe"), "receipt") if e.data["action"] == "buy_good"]
    assert receipt.data["ok"] and receipt.data["goods"] == {"hoe": 1}
    note = f"sold 1 hoe to {p.a['name']} for {receipt.data['coin']} coin"
    i = next(k for k, x in enumerate(p.t["recent"]) if x.endswith(note))
    if weights:
        assert p.t["recent_weights"][i] == S.DEED_WEIGHT and len(p.t["recent_weights"]) <= len(p.t["recent"])
    else:
        assert "recent_weights" not in p.t
    while not p.t["asleep"]:
        p.step()
    ep, = [x for x in p.t["episodes"] if x["text"].endswith(note)]
    assert ep["importance"] == (S.DEED_WEIGHT if weights else 1) and "recent_weights" not in p.t
    if weights:  # in the eight "# Earlier" shows, by weight then recency (memory.assemble_prompt)
        assert ep in sorted(p.t["episodes"], key=lambda e: (-e["importance"], -e["tick"]))[:8]
    p.verify()


def test_f1_weights_are_written_only_beside_a_weighed_note(tmp_path):
    p = Play(tmp_path, 11, 0)
    before = list(p.t["recent"])
    p.sim._note(p.t["id"], "watched the sky")
    assert "recent_weights" not in p.t  # no deed yet: 155's state
    p.sim._note_weighed(p.t["id"], "lent 1 food to someone", S.DEED_WEIGHT)
    p.sim._note(p.t["id"], "talked a while")
    assert p.t["recent_weights"] == [0] * (len(before) + 1) + [S.DEED_WEIGHT]
    assert len(p.t["recent"]) == len(before) + 3


# ---------------------------------------------------------------------------------------------------------------------
# F3a an aim says what changed hands since it was set; F4 a turn says what changed hands today
# ---------------------------------------------------------------------------------------------------------------------

def _aim_scene(since=True, monkeypatch=None):
    """test_wants' gift turn: the player's body gives the villager beside it 1 food; its turn sets an aim about the body
    ("sell them a hoe", Vonene's); then the body hands it coin; the aim wakes its turn. Returns (sim, me, t, the turns'
    requests by name, the aim's `life` event, the coin's receipt)."""
    said = {}

    def turn(req):
        lf = req.view["life"]
        if lf["why"] == "want" and lf.get("kind") == "gift" and "set" not in said:
            said["set"] = req
            return {"say_to": lf["who_name"], "say": "Thank you.", "action": "talk", "aim_who": lf["who_name"],
                    "aim": "sell them a hoe"}
        if lf["why"] == "aim":
            said.setdefault("aim", req)
            return {"aim_who": lf["who_name"], "aim": "done"}
        return {}
    sim, me, t = played(mind=Turns(turn))
    t["cognition"]["deliberation_threshold"] = 0

    def stay():  # (test_wants' shortcut: the give ended the body's stay)
        me["override"] = {"do": "stay", "target": None, "place": me["place"], "event": 0, "left": 400}
    new = stepped(sim, [{"kind": "act", "action": "give_food", "target": t["id"]}])
    stay()
    new += stepped(sim, n=2)
    aim = next(e for e in new if e.kind == "life" and "aim" in e.data)
    new = stepped(sim, [{"kind": "act", "action": "give_coin", "target": t["id"]}])
    stay()
    coin, = [e for e in new if e.kind == "receipt" and e.actor == me["id"] and e.data["why"] == "gave"]
    stepped(sim, n=sim.state["stakes"]["living"]["press"] + 2)
    return sim, me, t, said, aim, coin


def test_f3a_the_aim_and_its_trigger_say_what_changed_hands_since(monkeypatch):
    sim, me, t, said, aim, coin = _aim_scene()
    shown = said["aim"].prompt
    set_at = f"(set today at {clock_words(aim.tick)})"
    since = f"; since then: they gave you {coin.data['coin']} coin (today at {clock_words(coin.tick)})"
    assert f"- {me['name']}: sell them a hoe {set_at}{since}\n" in shown  # the aims block
    assert f"Why it is your turn: about {me['name']}, you meant to: sell them a hoe {set_at}{since}, and" in shown
    # the food before the aim is no part of "since then": it is what the aim was set on
    assert "since then: they gave you 1 food" not in shown


def test_f3a_and_f4_seams_give_155s_turns(monkeypatch):
    monkeypatch.setattr(SL, "AIM_SINCE", False)
    monkeypatch.setattr(SL, "BETWEEN_SAID", False)
    sim, me, t, said, aim, coin = _aim_scene()
    assert "since then" not in said["aim"].prompt and "between you:" not in said["aim"].prompt
    assert "between you:" not in said["set"].prompt


def test_f4_a_turn_says_what_changed_hands_today_before_the_ledgers_own_line():
    sim, me, t, said, aim, coin = _aim_scene()
    first = said["set"].prompt  # the gift's turn: the food it was given
    food = next(e for e in sim.events if e.kind == "receipt" and e.actor == me["id"] and e.data["action"] == "give_food"
                and e.data["why"] == "gave")
    assert (f"\nToday between you: they gave you 1 food ({clock_words(food.tick)}); nothing else changed hands."
            f" Open promises between you and {me['name']}: none.\n") in first  # W7: the ledger's line as it was
    later = said["aim"].prompt
    assert (f"\nToday between you: they gave you 1 food ({clock_words(food.tick)}); they gave you {coin.data['coin']}"
            f" coin ({clock_words(coin.tick)}); nothing else changed hands. Open promises between you and") in later


def test_f4_an_answer_says_what_changed_hands_beside_the_line_it_answers(tmp_path, monkeypatch):
    """Rodelu (plan 05 §2.2) thanked Rode for covering a field nobody covered. The answer's facts say what the ledger
    holds between the two, after the line said (W6) and before the ledger's own words, which stay as they were (W7)."""
    p = Play156(tmp_path, 11, 0)
    con = p.promise("food", 1)
    word = chip_settled(p.step(action="give_food"), con, "give_food")
    line = "Thank you for the food, and for covering my field."
    events = p.step(action="say", text=line)
    for _ in range(3):
        events += p.step()
    ans = [r for r in p.sim.mind.requests if r.kind == "answer" and r.agent_id == 0][-1]
    between = f" Today between you: they handed you 1 food as promised ({clock_words(word.tick)}); nothing else changed hands."
    assert f'said to you: "{line}"' in ans.prompt and between + " You answer" in ans.prompt
    assert ans.prompt.index(f'said to you: "{line}"') < ans.prompt.index(between)
    p.verify()
    monkeypatch.setattr(SL, "BETWEEN_SAID", False)
    assert p.sim._between_said(p.t, p.a) == ""


def test_f4_nothing_between_says_nothing_and_a_quiet_day_says_yesterday(tmp_path):
    p = Play(tmp_path, 11, 0)
    assert p.sim._between_said(p.t, p.a) == ""  # nothing yet: no sentence at all (W3)
    p.give(wood=1)
    gift, = [e for e in p.sim.events if e.kind == "deal" and e.actor == 11][-1:]
    assert p.sim._between_said(p.t, p.a) == \
        f"Today between you: they gave you 1 wood ({clock_words(gift.tick)}); nothing else changed hands."
    assert p.sim._between_said(p.a, p.t) == \
        f"Today between you: you gave them 1 wood ({clock_words(gift.tick)}); nothing else changed hands."
    while p.sim.state["tick"] < (gift.tick // TICKS_PER_DAY + 1) * TICKS_PER_DAY:
        p.step()
    assert p.sim._between_said(p.t, p.a).startswith("Yesterday between you: they gave you 1 wood")
    p.verify()


def test_f4_and_f3a_name_two_transfers_then_how_many_more():
    one = lambda i, h: (i, 10 * i, {}, {"food": 1}, h, False)  # noqa: E731
    assert handed_words((1, 10, {"hoe": 1}, {"coin": 5}, "deal", True)) == "you sold them 1 hoe for 5 coin"
    assert handed_words((1, 10, {"coin": 5}, {"hoe": 1}, "deal", True)) == "you bought 1 hoe from them for 5 coin"
    assert handed_words((1, 10, {"wood": 2}, {"food": 1}, "deal", True)) == "you traded them 2 wood for 1 food"
    assert handed_words(one(1, "kept")) == "they handed you 1 food as promised"
    assert handed_words((1, 10, {"food": 1}, {}, "mended", True)) == "you handed them 1 food you owed them"
    assert handed_words(one(1, "lent")) == "they lent you 1 food" and handed_words(one(1, "gift")) == "they gave you 1 food"

    class Quiet:
        thing = staticmethod(lambda i: None)
    said = SL.Living._handed_list(Quiet(), [one(i, "gift") for i in range(1, 5)], lambda t: f"t{t}", "H: ")
    assert said == "H: they gave you 1 food (t30); they gave you 1 food (t40), and 2 more"


# ---------------------------------------------------------------------------------------------------------------------
# F5 who makes the village's goods, the chest's midnight share, and the "Here:" room they keep
# ---------------------------------------------------------------------------------------------------------------------

def test_f5_makers_names_two_of_each_trade_you_first_then_by_affinity(tmp_path):
    p = Play(tmp_path, 11, 0)
    sim, a = p.sim, p.a
    line = sim._makers_line(a)
    roles = sorted({row["maker"] for row in sim.state["stakes"]["goods"]["items"].values()})
    assert line.startswith(" Makers: ") and line.endswith(".")
    for role in roles:
        who = [b for b in sim.state["agents"] if b["role"] == role]
        part = line.split(f"{role}s (", 1)[1].split(")", 1)[0]
        names = part.split(" and ")[0].split(", ")
        assert len(names) <= SE.MAKERS_SHOWN
        if len(who) > SE.MAKERS_SHOWN:
            assert part.endswith(f" and {len(who) - SE.MAKERS_SHOWN} more")
        if a["role"] == role:
            assert names[0] == "you"
    other = max((b for b in sim.state["agents"] if b["role"] == a["role"] and b["id"] != a["id"]), key=lambda b: b["id"])
    sim._rel(a, other["id"])["affinity"] = 900  # (a test's shortcut) the one it feels most for comes next
    assert f"{a['role']}s (you, {other['name']}" in sim._makers_line(a)


def test_f5_the_tithe_sentence_is_said_to_whoever_pays_it(tmp_path, monkeypatch):
    p = Play(tmp_path, 11, 0)
    sim, t = p.sim, p.sim.state["stakes"]["tithe"]
    said = f" At midnight the village chest takes {t['rate_pct']} in 100 of the coin you hold over {t['free']}."
    adult = p.a
    assert sim._economy(adult).endswith(sim._makers_line(adult) + said + sim._season_said(adult))  # (157's F8a after)
    plain = S.Sim(3, 20, StubMind())  # a village with children and elders, whom the tithe passes over
    young = next(b for b in plain.state["agents"] if b["role"] in ("child", "elder"))
    grown = next(b for b in plain.state["agents"] if b["role"] not in ("child", "elder"))
    assert said not in plain._economy(young) and plain._economy(grown).endswith(said + plain._season_said(grown))
    monkeypatch.setattr(SE, "MAKERS_LINE", False)
    assert "Makers:" not in sim._economy(adult) and said not in sim._economy(adult) and sim._makers_said(adult) == ""


def _crowd(makers: bool, monkeypatch, goods=True):
    """test_prompt_contract's crowded market: everyone at the market at 10:00, in a goods world (Makers and the tithe)
    or the plain one (the tithe alone)."""
    monkeypatch.setattr(SE, "MAKERS_LINE", makers)
    sim = goods_world(1, 120) if goods else S.Sim(1, 120, StubMind())
    sim.state["tick"] = 60
    for o in sim.state["agents"]:
        o["place"] = "market"
    occ = defaultdict(list)
    for o in sim.state["agents"]:
        occ[o["place"]].append(o["id"])
    a = next(o for o in sim.state["agents"] if o["role"] == "crafter") if goods else sim.state["agents"][40]
    a["sleep_tick"] = 130
    out = {}
    for kind in ("deliberate", "plan", "reflect"):
        sim.pending.clear()
        sim._request(a, kind, sim._view(a, occ), [], lambda *x: None)
        req = sim.pending[a["id"]][0]
        out[kind] = (req.prompt.split(f"# Now ({kind})\n", 1)[1], [p["id"] for p in req.view["present"]])
    return sim, a, out


@pytest.mark.parametrize("goods", [True, False])
def test_f5_a_crowded_market_keeps_the_same_names_with_the_makers_line(monkeypatch, goods):
    """plan 05 §5.4 point 2: the Makers line and the tithe sentence add their length back to the "Here:" room, as
    concerns do, so "# Now" grows by their size and the people listed are the ones listed without them (the bound
    test_prompt_contract's crowd holds 155 to, past it by their size alone)."""
    sim, a, off = _crowd(False, monkeypatch, goods)
    sim, a, on = _crowd(True, monkeypatch, goods)
    extra = len(sim._makers_said(a))
    assert extra and ("Makers:" in on["plan"][0]) is goods
    for kind in ("deliberate", "plan", "reflect"):
        now, shown = on[kind]
        assert shown == off[kind][1] and "others." in now  # the same people, and the cut said
        assert now.startswith("Day 1, 10:00.") and sim._makers_said(a) in now
        assert len(now) - len(off[kind][0]) == extra
        if not goods:  # (a goods world's prices line is over the budget too, as in test_engine_149)
            # (Engine 157's F8a: and the season's sentence, given its room the same way)
            assert len(now) + len(f"# Now ({kind})\n") <= situation_budget(kind) * 4 + extra + len(sim._season_said(a))


@pytest.mark.parametrize("said", [True, False])
def test_f5_a_living_turns_head_names_its_twelve_and_says_whom_it_leaves_out(monkeypatch, said):
    """plan 05 §5.4 point 2's audit of `_life_head`: it has no room of its own to fit (it names the first HERE_SHOWN
    people here whatever `_economy` says after it, and life_prompt never clips a turn's "# Now"), so the Makers line and
    the tithe sentence leave it as it was; past HERE_SHOWN it says how many it leaves out, where 155 stopped unsaid."""
    monkeypatch.setattr(SL, "HERE_SAID", said)
    sim = goods_world(1, 40)
    agents = sim.state["agents"]
    sim.state["tick"] = 60
    for o in agents:
        o["place"] = "market"
    a = next(o for o in agents if o["role"] == "crafter")
    view = sim._view(a, {"market": [o["id"] for o in agents]})
    head = sim._life_head(a, view)
    here = head.split("\nHere with you: ", 1)[1].split("\n", 1)[0]
    shown = [p for p in view["present"] if f"{agents[p['id']]['name']} ({p['role']}" in here]
    assert len(view["present"]) == 39 and shown == view["present"][:SL.HERE_SHOWN]
    assert here.endswith(f" and {39 - SL.HERE_SHOWN} others." if said else ").")
    assert sim._makers_said(a) and sim._makers_said(a) not in head
    monkeypatch.setattr(SE, "MAKERS_LINE", False)
    assert sim._life_head(a, view) == head  # (the head reads none of `_economy`)
    view["present"] = view["present"][:SL.HERE_SHOWN + 1]
    assert sim._life_head(a, view).split("\n")[1].endswith(" and 1 other." if said else ").")


# ---------------------------------------------------------------------------------------------------------------------
# F6 a listener told what it heard before says from whom and when
# ---------------------------------------------------------------------------------------------------------------------

def test_f6_heard_again_reads_the_claim_held_or_the_first_line_said():
    c = {"id": 40, "hops": 1, "tick": TICKS_PER_DAY + 105}  # 17:30 on day 1's next day
    now = TICKS_PER_DAY + 111
    assert SV.heard_again(c, 41, "Isba Deis", now) == " You heard this already, from Isba Deis at 17:30."
    assert SV.heard_again(c, 40, "Isba Deis", now) == ""  # this telling is the one it holds
    assert SV.heard_again({**c, "hops": 0}, 41, "Isba Deis", now) == ""  # its own sight, not hearing
    assert SV.heard_when(c["tick"], now + TICKS_PER_DAY) == "yesterday"
    assert SV.heard_when(c["tick"], now + 3 * TICKS_PER_DAY).startswith("on ")


def test_f6_rikas_second_telling_says_who_told_it_first(monkeypatch):
    """plan 05 §2.4: Isba told Rika claim 684 a second time, and Rika answered with a source the log never held. Here
    `t` tells `x` of `a`'s gift, and `x` answers; the claim leaves `x` (a test's shortcut: news of more weight took its
    place) and `t` tells it again. The second turn says whom `x` heard it from first, and when."""
    sim, a, t, x, mind, talk = scene()
    fly(sim)
    fly(sim)
    (q1,) = mind.of("heard")
    assert "You heard this already" not in q1.prompt
    first = next(e for e in sim.events if e.kind == "voiced" and e.data["to"] == x["id"] and e.data["turn"] == "pass")
    origin = held(x)[0]["origin"]
    x["claims"] = [c for c in x["claims"] if c["origin"] != origin]
    told(sim, t, x, a)
    fly(sim)
    fly(sim)
    q2 = mind.of("heard")[-1]
    again = f" You heard this already, from {t['name']} {SV.heard_when(first.tick, q2.tick)}."
    assert q2 is not q1 and f"{again} You know {a['name']}." in q2.prompt
    monkeypatch.setattr(SV, "HEARD_AGAIN", False)
    assert SV.heard_before(sim.events, x["id"], origin, len(sim.events)) is None


# ---------------------------------------------------------------------------------------------------------------------
# view-only progression reads: welcome.world.year and .tithe; view tithe, civic, household, standing
# ---------------------------------------------------------------------------------------------------------------------

def test_the_welcome_states_the_year_and_the_tithe_as_their_rules_read_them(tmp_path):
    p = Play(tmp_path, 11, 0)
    st = p.sim.state["stakes"]
    w = welcome_world(p.sim, 11)
    assert w["year"] == {"yields": st["year"]["yields"], "prices": st["year"]["prices"]}
    assert w["tithe"] == {"rate_pct": st["tithe"]["rate_pct"], "free": st["tithe"]["free"]}  # no reserve


def test_the_view_reads_the_chest_the_calendar_the_household_and_the_standing(tmp_path):
    p = Play(tmp_path, 11, 0)
    sim, a = p.sim, p.a
    v = view(sim, 11)
    assert {"tithe", "civic", "household", "standing"} <= set(v) <= set(VIEW_KEYS)
    st, tick = sim.state, sim.state["tick"]
    t, y = st["stakes"]["tithe"], st["stakes"]["year"]
    assert v["tithe"] == {"at": (tick // TICKS_PER_DAY + 1) * TICKS_PER_DAY,
                          "coin": max(0, a["inv"]["coin"] - t["free"]) * t["rate_pct"] // 100}
    n, day = len(y["yields"]), tick // TICKS_PER_DAY
    assert v["civic"]["day_of_year"] == day % n + 1 and "chest" not in v["civic"]
    assert "chest" not in v  # body 11 stands at the workshop, away from the plaza
    assert v["civic"]["year_days"] == n and v["civic"]["winter"] is (y["yields"][day % n] == 0)
    assert v["civic"]["harvest_day"] is (y["yields"][day % n] > 0 and y["yields"][(day + 1) % n] == 0)
    k = v["civic"]["days_to_winter"]
    assert y["yields"][(day + k) % n] == 0 and all(y["yields"][(day + j) % n] > 0 for j in range(k))
    members = st["families"][a["family"]]["members"]
    assert v["household"] == {"food": sum(st["agents"][m]["inv"]["food"] for m in members),
                              "winter_need": 3 * y["yields"].count(0) * len(members), "sick": []}
    assert v["standing"] == {"kept": 0, "broken": 0, "mended": 0, "signs": []}
    # En route to the plaza carries no chest; standing at the plaza carries coin (and tithe_last after midnight).
    saved_place, saved_route = a["place"], a["route"]
    a["place"], a["route"] = "plaza", {"from": list(sim.map["places"]["workshop"]["anchor"]),
                                       "to": "plaza", "depart": tick, "arrive": tick + 2}
    assert "chest" not in view(sim, 11)
    a["route"] = None
    plaza_v = view(sim, 11)
    assert "chest" in plaza_v and plaza_v["chest"] == {"coin": st["chest"]} and "chest" not in plaza_v["civic"]
    a["place"], a["route"] = saved_place, saved_route
    # Midnight boundary: a view at tick X is built before tick X runs, so tithe_last sums only already-passed midnights.
    sim.run_until(TICKS_PER_DAY)
    a["place"], a["route"] = "plaza", None
    at_mid1 = view(sim, 11)
    assert at_mid1["tithe"]["at"] == TICKS_PER_DAY and at_mid1["chest"] == {"coin": st["chest"]}
    a["place"], a["route"] = saved_place, saved_route
    sim.run_until(TICKS_PER_DAY + 1)
    a["place"], a["route"] = "plaza", None
    want_tithed_144 = sum(e.data["coin"] for e in sim.events if e.tick == TICKS_PER_DAY and e.kind == "tithe")
    assert view(sim, 11)["chest"] == {"coin": st["chest"], "tithe_last": want_tithed_144}
    a["place"], a["route"] = saved_place, saved_route
    sim.run_until(2 * TICKS_PER_DAY)
    a["place"], a["route"] = "plaza", None
    at_mid2 = view(sim, 11)
    assert at_mid2["tithe"]["at"] == 2 * TICKS_PER_DAY
    assert at_mid2["chest"] == {"coin": st["chest"], "tithe_last": want_tithed_144}
    a["place"], a["route"] = saved_place, saved_route
    sim.run_until(2 * TICKS_PER_DAY + 1)
    a["place"], a["route"] = "plaza", None
    want_tithed_288 = sum(e.data["coin"] for e in sim.events if e.tick == 2 * TICKS_PER_DAY and e.kind == "tithe")
    assert view(sim, 11)["chest"] == {"coin": st["chest"], "tithe_last": want_tithed_288}
    a["place"], a["route"] = saved_place, saved_route
    plain = S.Sim(3, 20, StubMind())  # the rule passes over a child or an elder, whatever it carries
    young = next(b for b in plain.state["agents"] if b["role"] in ("child", "elder"))
    young["inv"]["coin"] = 50  # (a test's shortcut: the view reads it as it stands)
    assert progress(plain, young["id"])["tithe"]["coin"] == 0


def test_standing_counts_only_the_bodys_own_words_and_gives(tmp_path):
    p = Play156(tmp_path, 11, 0)
    con = p.promise("food", 1)
    word = chip_settled(p.step(action="give_food"), con, "give_food")
    p.step(action="give_coin")
    s = view(p.sim, 11)["standing"]
    assert (s["kept"], s["broken"], s["mended"]) == (1, 0, 0)
    fam = p.t["family"]
    kinds = [(x["kind"], x["word"], x["with"], x["family"]) for x in s["signs"]]
    assert kinds == [("kept", "well", 0, fam), ("give_coin", "well", 0, fam)] and s["signs"][0]["event"] == word.id
    for x in s["signs"]:  # each from an event the body took part in
        e = p.sim.events[x["event"]]
        assert e.actor == 11 or e.data.get("to") == 11
    others = view(p.sim, 0)["standing"]  # and the other side's is its own: the gift it was handed
    assert [x["kind"] for x in others["signs"]] == ["give_coin"] and others["kept"] == 0
    p.verify()


def test_the_view_is_never_in_the_log_or_the_state(tmp_path):
    p = Play156(tmp_path, 11, 0)
    con = p.promise("food", 1)
    p.step(action="give_food")
    h, n = p.sim.state_hash(), len(p.sim.events)
    for aid in range(len(p.sim.state["agents"])):
        view(p.sim, aid)
    assert p.sim.state_hash() == h and len(p.sim.events) == n
    assert SIGNS_SHOWN == 8
    p.verify()  # and the log replays, with no view built
