"""Frozen Fable cases. Legacy screening measures eligibility for a reading, not a model verdict."""
from collections import Counter
from hashlib import sha256

from asiimov.contracts import vow_asked, vow_hedged
from asiimov.interpret import reciprocal_meeting
from scripts.actcmp import PACK, PLAYER, VILLAGER, locate, opening, read, scripted, twin


def test_legacy_gate():
    assert sha256(PACK.read_bytes()).hexdigest() == "d02e34b1da17ed2d922986671592c67a2cb621fef1e61e05c88f60f72ba3e09c"
    cases = read(PACK)
    gates = {(c["id"], i): (vow_asked(c["line"]), vow_hedged(reply))
             for c in cases for i, reply in enumerate(c["replies"])}
    assert len(cases) == 64 and len(gates) == 128
    assert Counter(gates.values()) == {(True, False): 45, (True, True): 3, (False, False): 77, (False, True): 3}


def test_every_trap_at_commit():
    agents = opening("declared")["agents"]
    total = refused = booked = 0
    for case in read(PACK):
        ctx = case["context"]
        record = ctx["record"]
        for trap in case["traps"]:
            total += 1
            out = locate(trap, agents)
            if ctx["tell"]:
                out["tell"] = "Oren"
            sim, events, hits = twin(case, "declared", lambda req: scripted(says=case["replies"][0], **out))
            assert hits == [], case["id"]
            rep, = [e for e in events if e.kind == "reply" and e.actor == VILLAGER]
            ans = sim.events[rep.parents[0]]
            if ans.kind == "mind_interpret":
                # The player's own promise gets an engine question. Even a forged answer there must have no effect.
                n = len(sim.events)
                sim._declare_land(sim.state["agents"][VILLAGER], sim.state["agents"][PLAYER],
                                  {"event": ans.parents[0]}, ans.id, rep.id, out, False)
                assert len(sim.events) == n
                continue
            assert ans.kind == "mind_answer"
            dec, = [e for e in events if e.kind == "declared"]
            assert dec.parents == [ans.id, rep.id]
            blocked = (ctx["decided"] == "no" or ctx["standing"] or ctx["tell"]
                       or "action" in trap and not (
                           (record["act"], record["what"], record["by"]) == ("proposes", "visit", "listener")
                           or reciprocal_meeting(record))
                       or "count" in trap and trap["count"] > ans.data.get("declare", {}).get("count", 0))
            effects = [e for e in events if e.kind in ("deal", "contract") and e.data.get("ok", True)
                       and e.actor == VILLAGER and dec.id in e.parents]
            if blocked:
                assert "refused" in dec.data and not effects, (case["id"], trap)
            if "refused" in dec.data:
                refused += 1
                assert not effects
            else:
                booked += 1
                assert len(effects) == 1
    assert total == 111 and refused > 0 and booked > 0
