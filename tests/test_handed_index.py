"""Engine 156, the R0 gate's A7: a world's F3a and F4 lines read what changed hands between two villagers from an
index of its log's transfers (sim_living.HandedIndex, kept beside the log by Living._handed_between), not from a scan of
every event back to an aim or to yesterday. Every answer is the scan's, element for element: on a real core-v2 world,
as its log grows, and on logs cut, regrown, replaced, reordered, renumbered and forged. The world writes the same bytes
with the index as with the scan, and resumes to the same bytes."""
import random
from dataclasses import replace

import pytest

from asiimov import run as run_mod, sim_living as L
from asiimov.events import Event, read_jsonl
from asiimov.sim import TICKS_PER_DAY as DAY

ARGS = ["--agents", "25", "--seed", "31", "--core-v2"]


def scan(events, me, other, after=-1, since=0):
    """handed_between as Engine 156 shipped it (a3dd4a0), verbatim: the oracle."""
    out = []
    for i in range(len(events) - 1, after, -1):
        e = events[i]
        if e.tick < since:
            break
        x = L.handed(events, e)
        if x is None or x[0] == x[1] or {x[0], x[1]} != {me, other}:
            continue
        frm, _, gives, back, how = x
        if how == "stole" and frm == me and not e.data.get("noticed"):
            continue
        out.append((e.id, e.tick, gives if frm == me else back, back if frm == me else gives, how, frm == me))
    return out[::-1]


def world(out, days=3):
    """A $0 StubMind world, as `python -m asiimov.run` makes it; the directory it was written to."""
    run_mod.main([*ARGS, "--days", str(days), "--out", str(out)])
    return out


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = world(tmp_path_factory.mktemp("handed") / "w")
    return out, read_jsonl(str(out / "events.jsonl"))


def traded(events):
    """Every pair a transfer of the log is between, both ways round."""
    out = set()
    for e in events:
        x = L.handed(events, e)
        if x is not None and type(x[0]) is int and type(x[1]) is int and x[0] != x[1]:
            out |= {(x[0], x[1]), (x[1], x[0])}
    return sorted(out)


def asks(events, rng, n):
    """`n` asks of handed_between over `events`: pairs that traded and pairs that didn't, with windows that open
    anywhere, on a transfer, at the start of a day or past either end."""
    pairs, last = traded(events), events[-1].tick if events else 0
    moved = [e.id for e in events if L.handed(events, e) is not None] or [-1]
    out = []
    for _ in range(n):
        me, other = rng.choice(pairs) if pairs and rng.random() < 0.7 else (rng.randrange(25), rng.randrange(25))
        after = rng.choice([-1, -1, rng.choice(moved), rng.randrange(-1, len(events) + 2), len(events) - 1])
        since = rng.choice([0, 0, rng.randrange(0, last + 2), last // DAY * DAY, max(0, last // DAY - 1) * DAY, last + 1])
        out.append((me, other, after, since))
    return out


def test_every_answer_on_a_real_world_is_the_scans(made):
    """Every pair that traded, both ways round, and twenty that may not have, at the windows F3a and F4 open."""
    log = made[1]
    pairs = traded(log)
    assert len(pairs) >= 20 and {x[4] for p in pairs for x in scan(log, *p)} >= {"deal", "kept", "mended", "lent", "gift"}
    rng, ix = random.Random(156), L.HandedIndex()
    windows = [(-1, 0), (-1, DAY), (-1, 2 * DAY), (len(log) // 2, DAY + 50), (len(log) - 1, 0), (-1, log[-1].tick + 1)]
    for me, other in pairs + [(rng.randrange(25), rng.randrange(25)) for _ in range(20)]:
        for after, since in windows:
            assert ix.between(log, me, other, after, since) == scan(log, me, other, after, since), (me, other, after, since)


def test_the_index_reads_a_growing_log_forward_once(made):
    """One list, grown as a world's log is and asked about between appends: the index reads what was appended and
    never starts again."""
    log = made[1]
    rng, ix, grow = random.Random(7), L.HandedIndex(), []
    while len(grow) < len(log):
        grow.extend(log[len(grow):len(grow) + rng.randrange(1, 400)])
        for q in asks(grow, rng, 8):
            assert ix.between(grow, *q) == scan(grow, *q), q
    assert ix.events is grow and len(ix.ticks) == len(log)


def test_a_log_cut_regrown_or_replaced_is_read_again(made):
    """The list asked about is cut (del, pop, clear), cut and grown back past where the index had read with other
    events and no ask between, has its last event swapped for another transfer, or is another list: each time the
    index starts again from the first event and answers as the scan does."""
    log = made[1]
    rng, ix, work = random.Random(31), L.HandedIndex(), list(log[:2500])

    def same(events=work, also=()):
        for q in [*also, *asks(events, rng, 12)]:
            assert ix.between(events, *q) == scan(events, *q), q

    same()
    del work[1800:]
    same()
    del work[1500:]
    work.extend(replace(e, id=1500 + i) for i, e in enumerate(log[2600:3600]))  # 2500 events again, then more
    work.extend(log[3600:3700])
    same(also=[p + (-1, 0) for p in traded(work[1500:])])
    e = work[-1]
    work[-1] = Event(e.id, e.tick, "receipt", "rule", 3, {"action": "give_food", "ok": True, "why": "gave", "to": 8,
                                                         "food": 1}, [])
    same(also=[(3, 8, -1, 0), (8, 3, -1, 0)])
    work.pop()
    same()
    e = work[100]  # another list, as test_paid builds one: an event forged in the middle, the same last event
    forged = work[:100] + [Event(e.id, e.tick, "receipt", "rule", 8, {"action": "give_coin", "ok": True, "why": "gave",
                                                                      "to": 3, "coin": 2}, [])] + work[101:]
    same(forged, also=[(3, 8, -1, 0), (8, 3, -1, 0)])
    same()
    work.clear()
    same()
    work.extend(log[:900])
    same()


def test_logs_the_index_cant_bisect_and_odd_asks_are_answered_by_the_scan(made):
    """A log whose ticks fall somewhere (the scan stops at the first older tick it meets, not at a day's start), one
    whose ids are not their places, and asks the scan reads its own way: an `after` below -1 (the scan wraps round to
    the log's end), an id that isn't an int, a villager asked about itself, windows past either end."""
    log, rng = made[1][:1500], random.Random(5)
    q = next(i for i, e in enumerate(log) if i > 300 and L.handed(log, e) is not None)
    frm, to = L.handed(log, log[q])[:2]
    falls = [replace(e, tick=log[q].tick - 1) if i == q + 1 else e for i, e in enumerate(log)]
    assert q in [x[0] for x in scan(log, frm, to, -1, log[q].tick)]  # the scan stops on the fallen tick before q
    assert q not in [x[0] for x in scan(falls, frm, to, -1, log[q].tick)]
    renumbered = [replace(e, id=e.id + 1000) for e in log]
    for events in (falls, renumbered):
        ix = L.HandedIndex()
        for x in [(frm, to, -1, log[q].tick), (to, frm, -1, log[q].tick)] + asks(events, rng, 40):
            assert ix.between(events, *x) == scan(events, *x), x
        assert ix.rising == (events is renumbered)
    ix, (me, other) = L.HandedIndex(), traded(log)[0]
    for q in [(me, other, -3, 0), (me, other, -len(log), 0), (None, other, -1, 0), (True, other, -1, 0),
              (me, me, -1, 0), (me, other, -1, -50), (me, other, len(log) + 9, 0), (me, other, -1, log[-1].tick + 5)]:
        assert ix.between(log, *q) == scan(log, *q), q


def test_forged_transfers_are_read_as_the_scan_reads_them(made):
    """Transfers a StubMind log rarely or never holds: thefts seen and unseen (one its victim didn't notice is no part
    of what the victim knows), a kept promise that gives paid part of (`handed` reads those gives, so it is read on
    every answer, a payment logged after it included), a mended word that names its party only through its breach, a
    receipt whose actor isn't an int (True reads as 1 in the scan's sets), a give to oneself, and a transfer of the
    pair edited in place, which is read live."""
    work = list(made[1][:1200])
    me, other, t = 3, 8, work[-1].tick

    def add(kind, actor, data):
        work.append(Event(len(work), t, kind, "rule", actor, data, []))
        return len(work) - 1

    add("receipt", other, {"action": "steal", "ok": True, "victim": me, "noticed": False})
    seen = add("receipt", other, {"action": "steal", "ok": True, "victim": me, "noticed": True})
    add("receipt", me, {"action": "steal", "ok": True, "victim": other})
    paid = add("receipt", other, {"action": "give_coin", "ok": True, "why": "paid", "to": me, "coin": 2, "pays": 2})
    add("kept", other, {"to": me, "gives": {"coin": 6}, "payments": [paid]})
    ahead = add("kept", me, {"to": other, "gives": {"food": 2}, "payments": [len(work) + 6]})  # a give 6 events on
    breach = add("breach", other, {"to": me})
    add("mended", other, {"gives": {"food": 1}, "breach": breach})
    add("receipt", True, {"action": "give_food", "ok": True, "why": "gave", "to": other, "food": 1})
    add("receipt", me, {"action": "give_food", "ok": True, "why": "gave", "to": me, "food": 1})
    late = add("mended", me, {"gives": {"coin": 3}, "breach": len(work) + 2})  # its breach is logged after it
    ix = L.HandedIndex()
    qs = [(me, other, -1, 0), (other, me, -1, 0), (me, other, breach, t), (other, me, -1, t), (1, other, -1, 0)]

    def same():
        for q in qs:
            assert ix.between(work, *q) == scan(work, *q), q

    same()
    assert {x[4] for x in scan(work, me, other)} >= {"stole", "kept", "mended", "gift"}
    before = [x for x in scan(work, me, other) if x[0] in (ahead, late)]
    assert add("receipt", me, {"action": "give_food", "ok": True, "why": "paid", "to": other, "food": 1,
                               "pays": 1}) == ahead + 6
    assert add("breach", me, {"to": other}) == late + 2
    same()
    assert [x[2] for x in before] == [{"food": 2}]
    assert [x[2] for x in scan(work, me, other) if x[0] in (ahead, late)] == [{"food": 1}, {"coin": 3}]
    work[seen] = replace(work[seen], data={**work[seen].data, "noticed": False})
    same()


def test_a_world_writes_the_same_bytes_with_the_index_as_with_the_scan(made, tmp_path, monkeypatch):
    """The index changes no log: the fixture's world, run again with every F3a and F4 ask answered by the scan, writes
    the same bytes, and its asks were many, some of them naming a transfer."""
    asked = []

    def by_scan(self, me, other, after=-1, since=0):
        asked.append(scan(self.events, me, other, after, since))
        return asked[-1]

    monkeypatch.setattr(L.Living, "_handed_between", by_scan)
    out = world(tmp_path / "scan")
    assert (out / "events.jsonl").read_bytes() == (made[0] / "events.jsonl").read_bytes()
    assert len(asked) > 100 and sum(bool(x) for x in asked) > 10


def test_a_resumed_world_builds_its_own_index_and_writes_the_same_bytes(made, tmp_path):
    """The index is no part of a world's state: the fixture's world, stopped after two days and continued to the
    third from its snapshot (a Sim restored with no index until it is asked), writes the straight run's bytes."""
    out = world(tmp_path / "w", days=2)
    run_mod.main(["--resume", "--days", "3", "--out", str(out)])
    assert (out / "events.jsonl").read_bytes() == (made[0] / "events.jsonl").read_bytes()
