"""Admission to an agent's running step. Only Sim writes the step, in the writer's own event."""
from __future__ import annotations

from dataclasses import dataclass

FREE, DISCRETIONARY, ROUTINE, HOLD, BINDING, ABSOLUTE = 0, 1, 2, 3, 4, 5
REFUSE, TAKE, PREEMPT, DISPLACE, REPLACE = 0, 1, 2, 3, 4

# Kept equal to verbs by tests. Guard and kind are derived, never serialized.
ACTIVITIES = ("work", "socialize", "home", "rest", "explore", "shop")
PERSON_STEPS = ("seek", "avoid", "give_food", "give_coin", "ask_kin", "ask_food", "buy_from", "steal")
GIFTS = ("give_food", "give_coin")
PLAYER_STEPS = ("go", "roam", "work_at")
MARKS = ("contract", "vow", "mend", "relay", "owes", "asked", "talk", "good", "come", "stock")
BASE = ("do", "target", "left", "event")
RUNTIME = ("left", "arrived", "asked")
RULE_ORDER = ("_stock_for_winter", "_sick_ask", "_trade_due", "_tell_due", "_deliver_due", "_come_due", "_vow_due")


@dataclass(frozen=True)
class Kind:
    name: str
    origin: str
    need: str
    dos: tuple
    holders: tuple
    mark: str | None
    keys: tuple = ()
    opt: tuple = ()
    reach: int = FREE
    preempts: int = 0
    holds: int = 0
    refresh: int = 0
    displaced: str = "refile"
    strict: int = 1
    writers: tuple = ()  # module:function, checked against the live calls by lint
    legacy: str = ""


@dataclass(frozen=True)
class Grant:
    agent: int
    kind: str
    verdict: int
    was: int
    displaced: tuple[int, str] | None = None  # rule holder and kind, captured before the end hook


def guard_of(ov) -> int:
    if ov is None:
        return FREE
    if ov.get("do") in ACTIVITIES and not any(k in ov for k in MARKS):
        return DISCRETIONARY
    if "talk" in ov:
        return HOLD
    if ov.get("do") == "trade" or (ov.get("do") == "shop" and "good" in ov):
        return ROUTINE
    return BINDING


def admit(g: int, reach: int, preempts: int, holds: int) -> int:
    if g == FREE:
        return TAKE
    if g <= reach:
        if g == DISCRETIONARY and preempts == 1:
            return PREEMPT
        return DISPLACE
    if g == HOLD and holds == 1:
        return REPLACE
    return REFUSE


KINDS = (
    Kind("oneoff", "mind", "choice", ACTIVITIES + PERSON_STEPS, ("mind_deliberate", "mind_turn"), None,
         opt=("count",), reach=ABSOLUTE, strict=0, writers=("sim:_resolve", "sim_sickness:_sick_resolve")),
    Kind("act", "player", "choice", ACTIVITIES + PERSON_STEPS + PLAYER_STEPS, ("act",), None,
         reach=ABSOLUTE, strict=0, writers=("sim:_resolve",)),
    Kind("go_to", "player", "choice", ("go",), ("act",), None, keys=("place",),
         reach=ABSOLUTE, writers=("sim_movement:_go_to",)),
    Kind("roam", "player", "choice", ("roam",), ("act",), None,
         reach=ABSOLUTE, writers=("sim_movement:_walk",)),
    Kind("work_at", "player", "choice", ("work_at",), ("act",), None, keys=("source",), opt=("for",),
         reach=ABSOLUTE, writers=("sim_work:_do_work_at",)),
    Kind("hail", "rule", "talk", ("stay",), ("halt", "activity"), "talk", keys=("place",),
         writers=("sim_talk:_hail",)),
    Kind("listen", "rule", "talk", ("stay",), ("said", "spoke", "offered"), "talk", keys=("place",),
         refresh=1, writers=("sim_talk:_listen",)),
    Kind("answer", "mind", "talk", ("stay", "avoid"), ("mind_answer",), "talk", opt=("place",),
         holds=1, writers=("sim_talk:_answer_line",)),
    Kind("beside", "rule", "talk", ("stay",), ("came", "kept", "mended"), "talk", keys=("place",),
         writers=("sim_claims:_came", "contracts:_contracts_due", "contracts:_vow_reached")),
    Kind("tell", "rule", "promise", ("tell",), ("tell_due",), "relay",
         reach=DISCRETIONARY, preempts=1, writers=("sim_claims:_tell_due",)),
    Kind("come", "rule", "promise", ("seek",), ("come_due",), "come",
         reach=DISCRETIONARY, preempts=1, writers=("sim_claims:_come_due",)),
    Kind("deliver", "rule", "promise", ("deliver",), ("deliver_due",), "contract", keys=("clause",),
         reach=DISCRETIONARY, preempts=1, writers=("contracts:_deliver_due",)),
    Kind("fetch", "rule", "promise", ("shop",), ("fetch_due",), "owes", keys=("contract", "clause"),
         reach=DISCRETIONARY, preempts=1, writers=("contracts:_fetch",)),
    Kind("vow_walk", "rule", "promise", ("seek",), ("deliver_due",), "vow",
         reach=DISCRETIONARY, preempts=1, writers=("contracts:_vow_due", "contracts:_plan_go")),
    Kind("vow_go", "rule", "promise", ("go",), ("deliver_due",), "vow", keys=("place",), opt=("as",),
         reach=DISCRETIONARY, preempts=1, writers=("contracts:_plan_go",)),
    Kind("mend_walk", "rule", "promise", ("seek",), ("mend_due",), "mend", writers=("contracts:_vow_due",)),
    Kind("supply", "rule", "routine", ("trade",), ("trade_due",), None, keys=("need",),
         writers=("sim_economy:_goods_due", "sim_economy:_trade_due")),
    Kind("choose_trade", "rule", "routine", ("trade",), ("trade_due",), None, keys=("need",), opt=("how", "says"),
         writers=("sim_choose:_choose_due",)),
    Kind("choose_shop", "rule", "routine", ("shop",), ("trade_due",), "good",
         displaced="lost", writers=("sim_choose:_choose_due",)),
    Kind("stall_buy", "rule", "routine", ("shop",), ("receipt",), "good",
         displaced="lost", writers=("sim_economy:_goods_due",)),
    Kind("winter_stock", "rule", "survival", ("shop",), ("stock",), "stock",
         reach=DISCRETIONARY, preempts=1, writers=("sim_economy:_stock_for_winter",)),
    Kind("neighbor", "rule", "choice", ("seek", "avoid") + GIFTS, ("sick_news",), None,
         reach=ABSOLUTE, displaced="lost", writers=("sim_sickness:_neighbor_resolve",), legacy="B5"),
)
KIND = {k.name: k for k in KINDS}


def check(kind: str, step: dict) -> str | None:
    """Validate the writer's literal without rebuilding it or changing key order."""
    k = KIND.get(kind)
    if k is None:
        return "unknown kind"
    if step.get("do") not in k.dos:
        return f"unexpected do {step.get('do')!r}"
    required = BASE + k.keys + ((k.mark,) if k.mark else ())
    for key in required:
        if key not in step:
            return f"missing {key}"
    if k.strict:
        if step["do"] == "stay" and "place" not in step:
            return "missing place"
        if step["do"] == "go" and "arrived" not in step:
            return "missing arrived"
        allowed = required + k.opt + RUNTIME
        for key in step:
            if key not in allowed:
                return f"unexpected {key}"
    return None


def kind_of(ov, ev_kind, ev_origin) -> str | None:
    if ov is None:
        return None
    if (ev_kind, ev_origin) == ("genesis", "chance"):
        return "fixture"
    for k in KINDS:
        if k.origin != ev_origin or ev_kind not in k.holders or ov.get("do") not in k.dos:
            continue
        # The generic player step and the two trade writers share holders.
        if k.name == "act" and ov["do"] in PLAYER_STEPS:
            continue
        if check(k.name, ov) is None:
            return k.name
    return None


def problems(sites=None) -> tuple:
    """Registry checks. P7's function and call-site census lives in lint, outside the pure core."""
    bad = []
    if len(KIND) != len(KINDS) or any(KIND.get(k.name) != k for k in KINDS):
        bad.append(("registry", "duplicate or inconsistent kind"))
    for k in KINDS:
        rule = k.origin == "rule"
        for do in k.dos:
            guard = guard_of({"do": do, **({k.mark: 1} if k.mark else {})})
            if rule and guard == DISCRETIONARY:
                bad.append((k.name, "P1", do))
            if rule and do in ACTIVITIES and not k.mark:
                bad.append((k.name, "P2", do))
            if k.holds and guard != HOLD:
                bad.append((k.name, "P5", do))
        if k.need in ("survival", "promise") and k.displaced != "refile" and not k.legacy:
            bad.append((k.name, "P3"))
        if rule and k.reach > DISCRETIONARY and not k.legacy:
            bad.append((k.name, "P4"))
        if (k.preempts and k.reach < DISCRETIONARY) or (k.refresh and k.need != "talk"):
            bad.append((k.name, "P5"))
        fields = k.keys + k.opt + RUNTIME
        if len(set(fields)) != len(fields) or (k.mark is not None and k.mark not in MARKS):
            bad.append((k.name, "P6"))
        for writer in k.writers or ("",):
            if writer.count(":") != 1 or (sites is not None and (k.name, writer) not in sites):
                bad.append((k.name, "P7", writer))
    return tuple(bad)
