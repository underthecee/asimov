"""The choices left to a villager after the private decision, and their live limits."""
from dataclasses import dataclass

from .facts import Between

ACTIONS = ("none", "come")
REFUSALS = ("off_menu", "count", "short", "decided_no", "standing", "owed", "tell", "apart")
SLOTS = ("day", "hour", "where")


@dataclass(frozen=True)
class Ctx:
    kind: str | None
    asked: int
    food: int
    min_food: int
    max_food: int
    decided: str | None
    standing: bool
    owed_come: bool
    tell: bool
    apart: bool
    where: tuple[str, ...]
    settle: str | None = None


def standing(f: Between, villager: int, body: int) -> bool:
    return (any(d.agent == villager and d.asker == body for d in f.drawn)
            or (villager, body) in f.comes or bool(f.clauses)
            or any(b.by == villager and b.to == body for b in f.breaches))


def menu(ctx: Ctx) -> dict:
    if ctx.apart or ctx.decided == "no":
        return {}
    if ctx.decided == "yes" and ctx.kind in ("give_now", "give_later"):
        k = ctx.asked if ctx.kind == "give_later" else min(ctx.asked, ctx.food - ctx.min_food + 1, ctx.max_food)
        return {"count": k} if k >= 2 else {}
    if ctx.kind == "come" and ctx.decided is None and not ctx.standing and not ctx.owed_come:
        return {"actions": ACTIONS, "where": list(ctx.where)}
    if ctx.kind is None and ctx.settle and ctx.decided is None:
        return {"settle": ctx.settle}
    return {}


def validate(out: dict | None, menu: dict, live: Ctx) -> tuple[str, object]:
    """Check the filed offer first, then current facts. A visit still needs world slot resolution."""
    out = out or {}
    visit = "action" in out or any(k in out for k in SLOTS)
    if "settle" in out:
        if visit or "count" in out or "settle" not in menu or out["settle"] not in ("no", "yes"):
            return "refuse", "off_menu"
        if out["settle"] == "no":
            return "default", None
        if live.apart:
            return "refuse", "apart"
        if not live.settle:
            return "refuse", "short"
        return "book", "settle"
    if "count" in out:
        if visit or "count" not in menu or live.kind not in ("give_now", "give_later") or live.decided != "yes":
            return "refuse", "off_menu"
        k = out["count"]
        if type(k) is not int or not 1 <= k <= min(menu["count"], live.asked):
            return "refuse", "count"
        if live.kind == "give_now":
            if k > live.max_food:
                return "refuse", "count"
            if live.food - live.min_food + 1 < k:
                return "refuse", "short"
            if live.apart:
                return "refuse", "apart"
        return "book", k
    if not visit:
        return "default", None
    if "actions" not in menu or live.kind != "come" or out.get("action", "none") not in menu["actions"]:
        return "refuse", "off_menu"
    if out.get("action") != "come" or not all(k in out for k in SLOTS):
        return "default", None
    if live.decided == "no":
        return "refuse", "decided_no"
    if live.decided is not None:
        return "refuse", "off_menu"
    if live.standing:
        return "refuse", "standing"
    if live.owed_come:
        return "refuse", "owed"
    if live.tell:
        return "refuse", "tell"
    if live.apart:
        return "refuse", "apart"
    if out["where"] not in menu["where"]:
        return "refuse", "slot:place"
    return "book", {k: out[k] for k in SLOTS}
