"""A7. Immutable facts derived on each read, never stored in state, events or mind views.
Contracts resolves breach events. Renderers branch on typed fields and use terms only for wording.
"""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping


def freeze(x):
    """Snapshot nested JSON values without retaining mutable references to the ledger."""
    if isinstance(x, dict):
        return MappingProxyType({k: freeze(v) for k, v in x.items()})
    if isinstance(x, (list, tuple)):
        return tuple(freeze(v) for v in x)
    return x


@dataclass(frozen=True)
class Clause:
    contract: int
    index: int
    by: int
    to: int
    kind: str
    what: Mapping[str, int]
    due: int
    carried: bool
    timed: bool
    at: int | None
    place: str | None
    tw: str | None
    terms: Mapping[str, object]


@dataclass(frozen=True)
class Breach:
    event: int
    by: int
    to: int
    contract: int
    index: int
    kind: str
    goods: bool
    owed: Mapping[str, int]
    promised: Mapping[str, int]
    left: Mapping[str, int]
    paid: bool
    terms: Mapping[str, object]


@dataclass(frozen=True)
class Unheld:
    event: int
    by: int
    to: int
    why: str
    tick: int


@dataclass(frozen=True)
class Ask:
    event: int | None
    asker: int
    action: str
    until: int | None
    what: str | None
    price: int | None
    paid: int
    gives: Mapping[str, int] | None = None
    gets: Mapping[str, int] | None = None


@dataclass(frozen=True)
class Drawn:
    agent: int
    asker: int
    drawn: str
    event: int


@dataclass(frozen=True)
class Between:
    a: int
    b: int
    tick: int
    contracts: bool
    body: int | None
    clauses: tuple[Clause, ...]
    breaches: tuple[Breach, ...]
    unheld: tuple[Unheld, ...]
    asks: tuple[Ask, ...]
    drawn: tuple[Drawn, ...]
    comes: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class OwnWord:
    agent: int
    tick: int
    contracts: bool
    clauses: tuple[Clause, ...]
    breaches: tuple[Breach, ...]


def _clause(contract, index, c):
    terms = freeze(c)
    return Clause(contract, index, c["by"], c["to"], c["kind"], terms.get("what") or freeze({}),
                  c["due"], bool(c.get("owed")), "at" in c, c.get("at"), c.get("place"), c.get("tw"), terms)


def _ask(q):
    return Ask(q.get("event"), q["asker"], q["action"], q.get("until"), q.get("what"), q.get("price"), q.get("paid", 0),
               freeze(q["gives"]) if q.get("gives") is not None else None,
               freeze(q["gets"]) if q.get("gets") is not None else None)


def between(state: Mapping, breaches: tuple[Breach, ...], a: int, b: int) -> Between:
    """Keep storage order for interpretation. Only breaches are chronological and owed() sorts by due time."""
    ledger, player = state.get("contracts", {}), state.get("player") or {}
    pair = {a, b}
    clauses = tuple(_clause(r["id"], i, c) for r in ledger.get("open", ()) if set(r["parties"]) == pair
                    for i, c in enumerate(r["clauses"]) if c["state"] == "open")
    broken = tuple(sorted((r for r in breaches if {r.by, r.to} == pair), key=lambda r: r.event))
    unheld = tuple(Unheld(u["event"], u["by"], u["to"], u["why"], u["tick"])
                   for u in ledger.get("unheld", ()) if {u["by"], u["to"]} == pair)
    asks = tuple(_ask(q) for q in player.get("asks", ()) if q["asker"] in pair)
    drawn = tuple(Drawn(agent, asker, d["drawn"], d["event"]) for agent, asker in ((a, b), (b, a))
                  for d in state["agents"][agent].get("drawn", ()) if d["to"] == asker)
    comes = tuple((agent, other) for agent, other in ((a, b), (b, a))
                  for c in state["agents"][agent].get("comes", ()) if c["to"] == other and "end" not in c)
    return Between(a, b, state["tick"], (state.get("stakes") or {}).get("contracts") is not None,
                   player.get("agent"), clauses, broken, unheld, asks, drawn, comes)


def own_word(state: Mapping, breaches: tuple[Breach, ...], agent: int) -> OwnWord:
    clauses = tuple(_clause(r["id"], i, c) for r in state.get("contracts", {}).get("open", ())
                    for i, c in enumerate(r["clauses"]) if c["state"] == "open" and c["by"] == agent)
    broken = tuple(sorted((r for r in breaches if r.by == agent), key=lambda r: r.event))
    return OwnWord(agent, state["tick"], (state.get("stakes") or {}).get("contracts") is not None, clauses, broken)


def _due_order(c: Clause):
    return c.due, c.contract, c.index


def owed(f: Between, by: int, to: int) -> tuple[Clause, ...]:
    return tuple(sorted((c for c in f.clauses if c.by == by and c.to == to), key=_due_order))


def goods_owed(f: Between, by: int, to: int) -> tuple[Clause, ...]:
    return tuple(c for c in owed(f, by, to) if c.kind != "come")


def comes_owed(f: Between, by: int, to: int) -> tuple[Clause, ...]:
    return tuple(c for c in owed(f, by, to) if c.kind == "come")


def owed_all(w: OwnWord) -> tuple[Clause, ...]:
    return tuple(sorted(w.clauses, key=_due_order))


def broken(f: Between, by: int, to: int) -> tuple[Breach, ...]:
    return tuple(r for r in f.breaches if r.by == by and r.to == to)


def wronged(f: Between, t: int, by: int) -> bool:
    return bool(broken(f, by, t))


def unheld_within(f: Between, by: int, to: int, window: int) -> tuple[Unheld, ...]:
    return tuple(u for u in f.unheld if u.by == by and u.to == to and f.tick - u.tick <= window)


def asks_by(f: Between, asker: int) -> tuple[Ask, ...]:
    return tuple(q for q in f.asks if q.asker == asker)


def drawn_for(f: Between, agent: int, asker: int) -> Drawn | None:
    return next((d for d in f.drawn if d.agent == agent and d.asker == asker), None)
