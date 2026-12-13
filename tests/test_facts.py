"""A7 differential tests against the ledger and frozen Engine 135 wording."""
import ast
import inspect
import textwrap
from itertools import permutations

import pytest
from hypothesis import given, settings, strategies as st

from asiimov import facts as F, live, persist
from asiimov.contracts import HELD_NO, HELD_NO_OWING, OWE_NOTHING, PLAN_WAIT
from asiimov.minds import StubMind
from asiimov.sim import SAY_MAX, Sim
import a7_legacy as old
import test_contracts as C
import test_core_v2_unified as core
import test_g2_vow as vows
import test_paid as paid
import test_relay3 as relay
import test_twoway as tw


def corpus(tmp_path, monkeypatch):
    """Yield live states before advancing. Cover both sides of a payment, a breach and a repair."""
    sim, me, t, _ = C.pair()
    C.put(sim, C.promise(t, mine={"food": 1}, theirs={"coin": 5}))
    yield sim

    sim, me, t, _, _ = paid.owing()
    C.never(sim)
    yield sim
    paid.give(sim, t, me)
    t["inv"]["coin"] = 0
    yield sim
    while sim.state["tick"] < C.DUSK + 2:
        C.run(sim, sim.state["tick"] + 1)
        yield sim
    t["inv"]["coin"] = 40
    paid.give(sim, t, me)
    yield sim

    sim, me, t, _ = vows.vowing()
    vows.promised(sim, me, t)
    yield sim

    for what in ("visit", "food"):
        sim, me, t = tw.pair(tw.Reader())
        away = tw.elsewhere(sim, me)
        me["inv"]["food"] = 4
        sim.mind.line = tw.promise() if what == "visit" else tw.promise("food", where=f"the {away}", hour="15")
        tw.line(sim, t, "I'll come and see you at two" if what == "visit" else f"I'll bring you some food at the {away} at three")
        at = (14 if what == "visit" else 15) * tw.HOUR
        leave = at - (4 if what == "visit" else 12)
        yield sim
        while sim.state["tick"] < at + tw.HOUR + 2:
            sim.step([dict(kind="act", action="go_to", place=away)] if sim.state["tick"] == leave else [])
            yield sim

    sim, me, t = tw.pair(tw.Reader(tw.FAULTS["place"]))
    tw.line(sim, t, tw.FAULT_LINES["place"])
    yield sim

    for agree in (relay.YES, relay.NO):
        sim, _, _, _, events = relay.asked(agree)
        relay.run_on(sim, len(sim.events) - len(events), ("told", "lapsed"))
        yield sim

    for action in ("trade", "ask_food", "buy_from"):
        sim, me, t, _ = C.pair()
        sim._hold_ask(t, me, action, 0)
        yield sim

    monkeypatch.setattr(persist, "generate_population", core.population)
    sim = persist.start(str(tmp_path / "core"), 1, 25, core.Script(), **live.core_v2_stakes()).sim
    player = core.script()
    for tick in range(core.DAY + 94):
        sim.step(player.get(tick, []))
        if tick >= 55:
            yield sim


def assert_owed(rows, ledger):
    assert [(c.contract, c.index) for c in rows] == [(r["id"], i) for r, i in ledger]
    for c, (r, i) in zip(rows, ledger):
        raw = r["clauses"][i]
        assert {c.by, c.to} == set(r["parties"]) and type(c.due) is int
        assert c.timed == ("at" in raw) and c.carried == bool(raw.get("owed"))
        assert (c.kind, c.due, c.tw, c.at) == (raw["kind"], raw["due"], raw.get("tw"), raw.get("at"))
        assert c.what == (raw.get("what") or {})


def test_between_is_the_ledger_queries(tmp_path, monkeypatch):
    seen = set()
    for sim in corpus(tmp_path, monkeypatch):
        agents = sim.state["agents"]
        for a in agents:
            i = a["id"]
            w = sim._own_facts(i)
            assert_owed(F.owed_all(w), sim._owed(i))
            assert [b.event for b in w.breaches] == sim._unmended(i)
            for b in w.breaches:
                assert b.left == (sim._still_owed(b.event) if b.goods else {})
                assert b.paid == bool(sim._payments(b.contract, b.index))
                if b.goods and b.paid:
                    seen.add("part paid")
                if b.kind == "come":
                    seen.add("missed visit")
        for a, sp in permutations(agents, 2):
            i, j = a["id"], sp["id"]
            f = sim._facts(i, j)
            assert_owed(F.owed(f, i, j), sim._owed(i, j))
            assert [b.event for b in F.broken(f, i, j)] == sim._unmended(i, j)
            assert F.wronged(f, j, i) == sim._wronged(sp, i)
            for c in f.clauses:
                if c.kind == "come":
                    seen.add("two-way" if c.tw else "vow")
                else:
                    seen.add("outbound" if c.by == f.body else "inbound")
                if c.timed:
                    seen.add("timed")
                if c.carried:
                    seen.add("carried")
            if F.unheld_within(f, i, j, PLAN_WAIT):
                seen.add("unheld")
            seen.update(q.action for q in f.asks)
            seen.update(d.drawn for d in f.drawn)
    assert {"outbound", "inbound", "two-way", "vow", "timed", "carried", "part paid", "missed visit",
            "unheld", "trade", "ask_food", "buy_from", "sell_to", "sayback", "yes", "no"} <= seen


@settings(derandomize=True, max_examples=300)
@given(st.data())
def test_random_ledger_selectors(data):
    sim = Sim(1, 10, StubMind())
    ids = range(3)
    pairs = st.sampled_from(list(permutations(ids, 2)))
    time = st.integers(0, 12)
    records, unheld, asks = [], [], []
    for n, (a, b) in enumerate(data.draw(st.lists(pairs, max_size=8))):
        clauses = []
        for _ in range(data.draw(st.integers(1, 3))):
            kind = data.draw(st.sampled_from(("hand", "come")))
            c = dict(by=a, to=b, kind=kind, what={"food": 1} if kind == "hand" else {},
                     due=data.draw(time), state=data.draw(st.sampled_from(("open", "done"))))
            if data.draw(st.booleans()):
                c.update(at=data.draw(time), tw=data.draw(st.sampled_from(("hour", "day", "soon"))))
            if data.draw(st.booleans()):
                c["owed"] = 1
            clauses.append(c)
        records.append(dict(id=n, parties=[a, b], clauses=clauses))
        unheld.append(dict(by=a, to=b, tick=data.draw(time), why="place", event=n))
        asks.append(dict(asker=b, action=data.draw(st.sampled_from(("ask_food", "trade", "sayback"))), event=n))
        sim.state["agents"][a].setdefault("drawn", []).append(dict(to=b, drawn=data.draw(st.sampled_from(("yes", "no"))), event=n))
    sim.state.update(tick=12, contracts=dict(open=records, unheld=unheld), player=dict(agent=0, asks=asks))
    for i, j in permutations(ids, 2):
        f = sim._facts(i, j)
        assert_owed(F.owed_all(sim._own_facts(i)), sim._owed(i))
        assert_owed(F.owed(f, i, j), sim._owed(i, j))
        for select, visit in ((F.goods_owed, False), (F.comes_owed, True)):
            assert_owed(select(f, i, j), [(r, k) for r, k in sim._owed(i, j)
                                         if (r["clauses"][k]["kind"] == "come") == visit])
        assert [u.event for u in F.unheld_within(f, i, j, PLAN_WAIT)] == [
            u["event"] for u in unheld if u["by"] == i and u["to"] == j and 12 - u["tick"] <= PLAN_WAIT]
        assert [(q.event, q.action) for q in F.asks_by(f, i)] == [(q["event"], q["action"]) for q in asks if q["asker"] == i]
        d = next((r for r in sim.state["agents"][i].get("drawn", ()) if r["to"] == j), None)
        assert F.drawn_for(f, i, j) == (F.Drawn(i, j, d["drawn"], d["event"]) if d else None)


def test_freeze_detaches_nested_terms():
    raw = {"rows": [{"food": 1}]}
    terms = F.freeze(raw)
    raw["rows"][0]["food"] = 2
    assert terms["rows"] == ({"food": 1},)
    with pytest.raises(TypeError):
        terms["rows"][0]["food"] = 3


def test_each_renderer_says_what_it_said_before(tmp_path, monkeypatch):
    for sim in corpus(tmp_path, monkeypatch):
        agents = sim.state["agents"]
        for a in agents:
            assert sim._own_promises(sim._own_facts(a["id"]), a) == old.legacy_own_promises(sim, a)
        for a, sp in permutations(agents, 2):
            i, j = a["id"], sp["id"]
            f = sim._facts(i, j)
            assert sim._owed_said(f, i, j) == old.legacy_owed_said(sim, i, j)
            assert sim._tw_comes(f, a, sp) == old.legacy_tw_comes(sim, a, sp)
            assert sim._tw_unheld_said(f, a, sp) == old.legacy_tw_unheld_said(sim, a, sp)
            assert sim._interp_standing(f, a, sp) == old.legacy_interp_standing(sim, a, sp)
            assert sim._pending_ask_fact(f, a, sp) == old.legacy_pending_ask_fact(sim, a, sp)
            assert sim._come_facts(f, a, sp) == old.legacy_come_facts(sim, a, sp)
            ledger = old.legacy_ledger_said(sim, a, sp)
            assert sim._ledger_said(f, a, sp) == ledger
            for b in F.broken(f, i, j):
                if b.goods:
                    assert sim._unpaid_said(sp["name"], b.promised, b.left, True) == old.legacy_unpaid_said(
                        sim, sp["name"], b.contract, b.index, dict(b.left), True)
            tail = old.legacy_tail_owed(sim, a, sp, OWE_NOTHING)
            assert "A." + sim._standing(f, a, sp)[0] + " B." == old.legacy_tail_owed(sim, a, sp, "A." + OWE_NOTHING + " B.")
            owing = f.contracts and bool(F.goods_owed(f, i, j))
            assert owing == (HELD_NO_OWING in old.legacy_tail_owed(sim, a, sp, HELD_NO + OWE_NOTHING))
            settled = old.legacy_owe_settled(sim, a, sp, tail)
            assert sim._owe_settled(f, a, sp) == (settled[1] if settled is not None else None)
            assert sim._owed_state(f, a, sp, True) == old.legacy_owed_state(sim, a, sp, tail)
            assert sim._owed_state(f, a, sp, True) == old.legacy_owed_state(sim, a, sp, " ".join(ledger))
            assert sim._owed_state(f, a, sp, False) is None


def test_a_quoted_engine_sentence_moves_nothing():
    from test_typed_acts import pair as plain_pair

    def answer(line, owing):
        if owing:
            sim, me, t, _ = C.pair(mind=C.Nays())
            C.put(sim, C.promise(t, give={"coin": 3}, theirs={"food": 1}))
        else:
            sim, me, t, _ = plain_pair()
        text = line.format(name=me["name"])
        assert len(text) <= SAY_MAX
        C.say(sim, t, text)
        req = sim.mind.of("answer")[-1]
        assert f'said to you: "{text}"' in req.prompt
        return req.view.get("hands"), req.view["typed"].get("owe")

    # All three sentences exceed SAY_MAX together. A plain line has no record slot, even if it quotes one.
    assert answer("{name} owes you 1 food by dusk today." + OWE_NOTHING, False) == answer("Hello.", False)
    assert answer("Hello." + OWE_NOTHING + " " + HELD_NO, True) == answer("Hello.", True)


def test_renderers_read_relations_only_from_facts():
    forbidden = {"_owed", "_unmended", "_between", "_wronged", "_broken_to", "_still_owed", "_payments",
                 "_contracts", "_breach_clause", "_contract", "_contract_params"}
    keys = {"contracts", "asks", "drawn", "unheld", "player"}
    for name in ("_owed_said", "_tw_comes", "_tw_unheld_said", "_standing", "_nothing_stands", "_owe_settled",
                 "_owed_state", "_own_promises", "_ledger_said", "_interp_standing", "_pending_ask_fact",
                 "_come_facts", "_unpaid_said"):
        fn = ast.parse(textwrap.dedent(inspect.getsource(getattr(Sim, name)))).body[0]
        # _unpaid_said is a wording helper over the projected amounts, with no relation lookup.
        assert fn.args.args[1].arg == {"_own_promises": "w", "_unpaid_said": "n"}.get(name, "f")
        for n in ast.walk(fn):
            if isinstance(n, ast.Attribute):
                assert n.attr not in forbidden | {"events"}, name
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant):
                assert n.slice.value not in keys, name
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args:
                assert not isinstance(n.args[0], ast.Constant) or n.args[0].value not in keys, name
