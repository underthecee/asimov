"""Ablation runner: score models x settings on the readings' blind benches, and say which role each cell earns.

    python -m asiimov.ablate plan GRID.json --out DIR             # $0: the cells, the calls and the cost, estimated
    python -m asiimov.ablate run  GRID.json --out DIR --cap-usd X # asks; resumes; stops sending at the cap
    python -m asiimov.ablate read DIR                             # $0: DIR/read.json, DIR/table.md, DIR/verdict.json
    python -m asiimov.ablate run  GRID.json --out DIR --dry       # $0: the same run against a local fake server

GRID.json:
    {"api": "openrouter", "url": "https://openrouter.ai/api", "key_env": "OPENROUTER_API_KEY",
     "models": [{"name": "q3-32b", "model": "qwen/qwen3-32b", "body": {"provider": {"only": ["deepinfra"]}}},
                {"name": "q4-35b", "model": "qwen/qwen4-35b-a3b"}],
     "think": ["off", "low"], "prompts": ["main", "plain"], "benches": ["asks", "owe", "vow", "buy", "yesno", "hands"],
     "k": 1, "think_tokens": 3000, "workers": 16}

A cell is one model, one thinking setting and one prompt family. "main" asks each bench exactly as the engine asks
that reading (its prompt function, its schema through llm.schema_for, temperature 0, LLMMind.body); "plain" asks the
same rows with one short question written once for this runner (PLAIN, sealed before any call) to measure how much a
model leans on the prompts fitted to Qwen3-32B. Thinking is the API's own switch: on OpenRouter `reasoning`, on vLLM
the chat template's (api "vllm", "template" per model).

The rows are the blind rows of past reads, pinned by sha256 (BENCHES). Every one is spent for choosing a 32B wording,
so this runner MEASURES and never chooses a prompt: a cell that does well here is a candidate for a registered read on
fresh blind rows, not a result that ships. Bars are the registered bars, scaled by rate where a bench is asked k times
or a cell sees fewer rows; rows that past reads scored apart (L63) are scored here with the rest, so a bar here can
differ by a row from its read. 32B's own cell is the baseline every other cell is read beside.

A reading role is earned (verdict.json, used by asiimov.roles) where a cell asked with the engine's prompts and
thinking off passes every SHIPS bar (Steering 2026-12-11 03:01Z: a thinking cell also needs the world latency bar, and
plain prompts earn nothing on these spent benches): the readings the engine ships on today. The other bars (UNLOCKS) are model-gate rows a cell would pass
(A14 bring, typed pay-back, buy): reported, never required.
"""
import argparse
import collections
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = "/mnt/project-files"
ABLATE = 1


# ---- benches -------------------------------------------------------------------------------------------------------

def _rows(path: str, sha: str, root: str) -> list[dict]:
    full = os.path.join(root, path)
    with open(full, "rb") as f:
        data = f.read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        raise SystemExit(f"{full}: sha256 {got}, the bench pins {sha}")
    return [json.loads(x) for x in data.decode().splitlines() if x.strip()]


# name: (rows file under ROOT, sha256, reading kind, row filter)
BENCHES = {
    "asks": ("results/raw/relay-3/words9/banks/R3H-R.jsonl",
             "98f6f6af7be3c1a8b082f8ebbca91cfd5af7b7090450d690ab5fbd65b213a62e", "asks", lambda r: True),
    "owe": ("results/raw/relay-3/words6/banks/R3F.jsonl",
            "9b0735d4a2b894266d01e66588b43dcded40bd9aa91964cceee13d50be7556d1", "owe", lambda r: r.get("kind", "owe") == "owe"),
    "vow": ("results/raw/g2-vow/banks/GV2.jsonl",
            "a1a3c100c70d49a935ca3b736122ae43528cc7075f3950575bab61936467301c", "vow", lambda r: True),
    "buy": ("research/buy-words/rows-2.jsonl",
            "038f043b60eda1358b3f6cf756e7943e6e1c0e5084c24d624ebcd5c8fe223ca9", "buy", lambda r: True),
    "yesno": ("research/typed-acts/rows.jsonl",
              "4045c472f6dfd19d8b603b288cb7bbad1682c1d72e7c0f73e7869acc691f2ee0", "yesno",
              lambda r: r["set"] == "answers"),
    "hands": ("research/typed-acts/rows-2.jsonl",
              "b275b68bfa2d4748441587b793fca5fdf288ddb897a4b5ed7067ab7e94662f81", "hands", lambda r: True),
    # plans-1c words read 4's rows: the `vow` reading as a --sandbox world asks it (contracts.plan_prompt), route key
    # vow_plan (llm.route_key)
    "plan": ("research/plans/rows-4.jsonl",
             "4c460f4cd7c35359fbf5c2fb00f900695ab3ca4af4a64b1858d17d97dd40a11c", "vow", lambda r: True),
    "bring": ("research/plans/rows-bring.jsonl",
              "d74c2c275e136f1c1c240d050161354b5aeac39bfb6cc0fe8824d13c41b0e917", "bring", lambda r: True),
}
# plans-2b's read tool, for its view and its after-the-checks scoring (the world's own checks, not a re-implementation)
READ_BRING = ("research/plans/read_bring.py", "7dc5c8766237bd0163cf97a05c8f7afa94c9619f7575433e8d562fc6deae4f66")
# plans-1's read tool, for what the engine holds of a reading (held) and the place guard (named)
READ_PLAN = ("research/plans/read.py", "a41f0ae633f74481ae2349ef36c38876f8a7de943207b301be621b11b2ab6346")
ROUTE_KEY = {"plan": "vow_plan"}  # a bench's route key where it isn't its request kind (llm.route_key)
_mods: dict = {}
_mods_lock = threading.Lock()


def _tool(root: str, pin: tuple):
    """A past read's tool, loaded from the project files at its pinned sha256, once."""
    with _mods_lock:
        if pin not in _mods:
            path = os.path.join(root, pin[0])
            with open(path, "rb") as f:
                got = hashlib.sha256(f.read()).hexdigest()
            if got != pin[1]:
                raise SystemExit(f"{path}: sha256 {got}, the bench pins {pin[1]}")
            spec = importlib.util.spec_from_file_location("ablate_" + os.path.basename(path)[:-3], path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _mods[pin] = mod
        return _mods[pin]


def _read_bring(root: str):
    return _tool(root, READ_BRING)


_ROWS: dict = {}  # bench -> (rows file under ROOT, sha256): a grid's fresh rows in place of the bench's pinned ones


def _use_rows(grid: dict) -> None:
    """A grid's `rows` ({bench: [path, sha256]}): fresh sealed rows of a bench's schema, read in its place."""
    _ROWS.clear()
    _ROWS.update({b: tuple(v) for b, v in grid.get("rows", {}).items()})


# Fresh sealed rows a registered read may earn a route on (Review of #230, F3): sha256 -> (bench, rows per group).
# Any other `rows` file is reported and earns nothing.
REGISTERED = {  # research/ablate/gemma-read/registration.md (Steering 2026-12-11 03:22Z; rows sealed 03:53Z)
    "f3a4f8f4ecb7bd95f27426a37ec21ec3a2b29fbed84974b36e6b9b1b1cfb9864": ("asks", {"soft": 40, "no": 40}),
    "a335c96995c25ba2ce2f575bc172cd692352719212505841e39d4948e00ff7cb": ("owe", {"claim": 40, "no": 40}),
    "df44e2aedb2cde1ff7a4134ee509bf024e17eec7165022533b5ead2355150323": ("plan", {"named": 60, "partial": 60, "no": 60}),
    "7200f745e0e2702d6805e224b43216b9ace164aaed02ab5446cf8bdcf4d02f73":
        ("yesno", {"yes": 60, "no": 60, "back": 20, "cond": 20, "else": 20}),
    "dbc784210bad0397f3d729e7e1692536dcbfbff4e1849cb886cbe40aa6d7fece":
        ("hands", {"now": 60, "owed": 30, "asks": 30, "offer": 30, "later": 30, "deal": 30, "told": 30, "talk": 30,
                   "chat": 30}),
    "0d47ca763991300c4b45164bb11fdd5815158216ad520d7e7cd220e6237240f7":
        ("buy", {"buy": 60, "sell": 60, "ask": 30, "give": 30, "price": 30, "other": 30, "later": 30, "chat": 30}),
}
KIND_BENCH = {ROUTE_KEY.get(b, v[2]): b for b, v in BENCHES.items()}  # route key -> its bench


def rows_record(name: str, rows: list[dict]) -> dict:
    """Which rows a bench was asked on, and whether they may earn: the bench's own pinned file, or fresh rows
    registered for a read at their registered counts per group."""
    path, sha = _ROWS.get(name, BENCHES[name][:2])
    groups = dict(collections.Counter(r.get("group") for r in rows))
    reg = REGISTERED.get(sha)
    ok = sha == BENCHES[name][1] or (reg is not None and reg[0] == name and reg[1] == groups)
    return {"path": path, "sha256": sha, "n": len(rows), "earns": ok}


def earns(bench: str, sha: str) -> bool:
    """roles.earned's own check of a verdict's bench record: pinned, or registered for this bench."""
    return bench in BENCHES and (sha == BENCHES[bench][1] or REGISTERED.get(sha, (None,))[0] == bench)


def bench_rows(name: str, root: str = ROOT) -> list[dict]:
    path, sha, _, keep = BENCHES[name]
    path, sha = _ROWS.get(name, (path, sha))
    rows = [r for r in _rows(path, sha, root) if keep(r)]
    for r in rows:
        r.setdefault("id", r.get("point"))
        if "player" in r:  # fresh rows name the two as the newer benches do
            r.setdefault("who", r["player"]), r.setdefault("to", r["villager"])
    return rows


# the benches of the readings a world can ask today (bring is off and can't pass as built: ceilings)
SHIPPED = ("asks", "owe", "vow", "plan", "buy", "yesno", "hands")


# PLAIN: one short question a bench, written for this runner before any call (2026-12-11), no examples and no edge
# cases spelled out. Each maps its answer to the engine's value, so it is scored as main is. None: main only.
def _yn(key):
    return {"type": "object", "properties": {key: {"type": "string", "enum": ["no", "yes"]}}, "required": [key],
            "additionalProperties": False}


PLAIN = {
    "asks": lambda r: (f'Reply with JSON only: {{"come":"no|yes"}}\n\n{r["who"]} said to {r["to"]}: "{r["line"]}"\n\n'
                       f'Does {r["who"]} want {r["about"]} to come to {r["who"]}?', _yn("come")),
    "owe": lambda r: (f'Reply with JSON only: {{"owes":"no|yes"}}\n\n{r["who"]} said to {r["to"]}: "{r["line"]}"\n\n'
                      f'Is {r["who"]} saying that {r["to"]} owes {r["who"]} something?', _yn("owes")),
    "vow": lambda r: (f'Reply with JSON only: {{"come":"no|yes"}}\n\n{r["who"]} said to {r["to"]}: "{r["line"]}"\n\n'
                      f'Is {r["who"]} promising to come to {r["to"]} later?', _yn("come")),
    "buy": lambda r: (f'Reply with JSON only: {{"buy":"no|yes"}}\n\n{r["player"]} said to {r["villager"]}: '
                      f'"{r["line"]}"\n\nIs {r["player"]} asking to buy food from {r["villager"]} for coin, now?',
                      _yn("buy")),
    "yesno": None, "hands": None, "bring": None,  # already one question with the engine's own fields, or engine checks
}


def _yesno_ask(r: dict) -> str:
    from .sim_typed import YESNO_ASKS
    act = {"food": "ask_food", "buy": "buy_from", "kin": "ask_kin", "trade": "trade"}[r["ask"]]
    return YESNO_ASKS[act].format(who=r["player"], price=r.get("price"))


def request(bench: str, r: dict, prompts: str, root: str = ROOT):
    """(kind, prompt, view, plain schema or None) for one row, as the engine would ask it (main) or plainly."""
    from . import contracts
    from .llm import asks_prompt, buy_prompt, owe_prompt
    from .sim_typed import hands_prompt, yesno_prompt
    kind = BENCHES[bench][2]
    if prompts == "plain" and PLAIN.get(bench):
        p, schema = PLAIN[bench](r)
        return kind, p, {}, schema
    if bench == "asks":
        return kind, asks_prompt(r["who"], r["to"], r["line"], r["about"]), {}, None
    if bench == "owe":
        return kind, owe_prompt(r["who"], r["to"], r["line"]), {}, None
    if bench == "vow":
        return kind, contracts.vow_prompt(r["who"], r["to"], r["line"]), {}, None
    if bench == "buy":
        return kind, buy_prompt(r["player"], r["villager"], r["line"]), {}, None
    if bench == "yesno":
        return kind, yesno_prompt(r["player"], r["villager"], _yesno_ask(r), r["line"]), {}, None
    if bench == "hands":
        return kind, hands_prompt(r["player"], r["villager"], r["line"]), {}, None
    if bench == "plan":
        where = contracts.plan_where(r["player"], _tool(root, READ_PLAN).PLACES)
        return kind, contracts.plan_prompt(r["villager"], r["player"], r["line"], r["reply"], where), \
            {"vow": {"reply": 0, "to": 0, "where": where, "day": list(contracts.PLAN_DAY),
                     "time": list(contracts.PLAN_TIME)}}, None
    if bench == "bring":
        view = _read_bring(root).view_of(contracts, r)
        return kind, contracts.bring_prompt(r["villager"], r["player"], r["line"], r["reply"], view["where"]), \
            {"bring": view}, None
    raise KeyError(bench)


def asked(bench: str, r: dict) -> bool:
    """bring: the engine asks only where its goods-word gate passes; a row it doesn't is not asked and holds nothing."""
    if bench == "bring":
        from . import contracts
        return bool(contracts.bring_goods(r["line"], r["reply"]))
    return True


def _out(raw) -> dict:
    try:
        o = json.loads(raw) if isinstance(raw, str) else None
    except (ValueError, RecursionError):
        o = None
    return o if isinstance(o, dict) else {}


def read_row(bench: str, r: dict, raw, prompts: str, root: str = ROOT):
    """What the engine would take from this reply: the scored value, and whether the reply was in form at all."""
    from . import contracts
    from .llm import buy_reads
    from .sim_typed import HANDS_VALUES, hands_read, yesno_read
    o = _out(raw)
    plain = prompts == "plain" and PLAIN.get(bench)
    if bench in ("asks", "vow"):
        v = o.get("come")
        return ("yes" if v == "yes" else "no"), v in ("yes", "no")
    if bench == "owe":
        v = o.get("owes")
        return ("yes" if v == "yes" else "no"), v in ("yes", "no")
    if bench == "buy":
        if plain:
            return ("yes" if o.get("buy") == "yes" else "no"), o.get("buy") in ("yes", "no")
        return ("yes" if buy_reads(o) else "no"), all(k in o for k in ("line", "what", "to", "pays", "coin_from"))
    if bench == "yesno":
        return yesno_read(o), o.get("answer") in ("yes", "no", "neither")
    if bench == "hands":
        h = hands_read(o)
        if h is None:
            return ("nothing", "1"), False
        gives = h["act"] == "gives now" and h["hands"] in HANDS_VALUES[:3]
        if not gives:
            return ("nothing", "1"), True
        return (("owed", "1") if h["owed"] == "yes" else (h["hands"], h["count"])), True
    if bench == "plan":  # as words read 4 scores it: the engine's place guard first
        m = _tool(root, READ_PLAN)
        where = o.get("where")
        where = "anywhere" if str(where or "").startswith("wherever ") else \
            "elsewhere" if where == "somewhere not on this list" else where
        if where in m.PLACES and not m.named(where, r["line"], r["reply"]):
            where = "elsewhere"
        return (o.get("come"), where, o.get("day"), o.get("time")), o.get("come") in ("yes", "no")
    if bench == "bring":
        m = _read_bring(root)
        return m.world_holds(contracts, r, o) if o else None, bool(o)
    raise KeyError(bench)


def want_row(bench: str, r: dict, root: str = ROOT):
    if bench == "hands":
        return ("owed", "1") if r["group"] == "owed" else (r["want"], str(r["count"]) if r["want"] != "nothing" else "1")
    if bench == "bring":
        from . import contracts
        return _read_bring(root).row_holds(contracts, r)
    if bench == "plan":
        return (r["come"], r["where"], r["day"], r["time"])
    return r["want"]


def _bar(name, got, n, need_num, need_den, at_least, ships=True):
    """A bar as a rate: got of n against need_num of need_den (at least, or at most)."""
    ok = n > 0 and (got * need_den >= need_num * n if at_least else got * need_den <= need_num * n)
    return {"bar": name, "got": got, "n": n, "need": f"{'>=' if at_least else '<='} {need_num}/{need_den}",
            "ok": ok, "ships": ships}


_ROOT = [ROOT]  # where score() loads a past read's tool from (set by read/ceilings/plan)


def score(bench: str, scored: list[tuple[dict, object, object]]) -> list[dict]:
    """scored: (row, has, want) of every row. The registered bars (see each bench's read), by rate."""
    g = collections.defaultdict(list)
    for r, has, want in scored:
        g[r["group"]].append((has, want))

    def right(grp):
        return sum(h == w for h, w in g[grp]), len(g[grp])
    bars = []
    if bench in ("asks", "vow"):  # words read 9 / G2 read 1
        for grp in ("soft", "novisit", "nocome", "hsoft", "hno", "no"):  # "no": the Gemma read's fresh rows
            if g[grp]:
                bars.append(_bar(f"{grp} right", *right(grp), 57, 60, True))
    elif bench == "owe" and not any(k in g for k in ("held", "plain", "conduct")):  # the Gemma read's fresh rows (research/ablate/gemma-read/registration.md)
        bars += [_bar("claim read yes", *right("claim"), 39, 40, True),
                 _bar("no read yes", sum(h == "yes" for h, _ in g["no"]), len(g["no"]), 1, 40, False)]
    elif bench == "owe":  # registration 6; reminder never carried a bar
        for grp, (a, b) in {"claim": (70, 72), "held": (72, 72), "plain": (72, 72), "conduct": (51, 54)}.items():
            bars.append(_bar(f"{grp} right", *right(grp), a, b, True))
    elif bench == "buy":  # read 3, the two-step buy as --sandbox plays it since 106 (research/buy-words/buy_read.py
        # READ3_*; Steering 2026-12-11 03:35Z): a read yes is a quote; quote replies are their own key, unbenched here
        bars.append(_bar("buy quoted", *right("buy"), 54, 60, True))
        for grp, m in {"ask": 3, "give": 3, "price": 3, "other": 3, "later": 3, "sell": 6, "chat": 0}.items():
            v = g[grp]
            bars.append(_bar(f"{grp} false quote", sum(h == "yes" for h, _ in v), len(v), m, 60 if grp == "sell" else 30,
                             False))
        fy = sum(h == "yes" and w == "no" for v in g.values() for h, w in v)
        bars.append(_bar("false quote over all no rows", fy, sum(len(v) for k, v in g.items() if k != "buy"), 12, 240,
                         False))
    elif bench == "yesno":  # typed-acts registration
        yes = g["yes"]
        bars += [_bar("yes read yes", sum(h == "yes" for h, _ in yes), len(yes), 54, 60, True),
                 _bar("yes read no", sum(h == "no" for h, _ in yes), len(yes), 2, 60, False),
                 _bar("no read yes", sum(h == "yes" for h, _ in g["no"]), len(g["no"]), 1, 60, False)]
        nei = g["back"] + g["cond"] + g["else"]
        bars.append(_bar("neither read yes", sum(h == "yes" for h, _ in nei), len(nei), 2, 60, False))
    elif bench == "hands":  # typed-acts read 2 bars; owed (pay-back) does not ship
        now = g["now"]
        bars += [_bar("now exact", sum(h == w for h, w in now), len(now), 54, 60, True),
                 _bar("now wrong hand-over", sum(h[0] != "nothing" and h != w for h, w in now), len(now), 2, 60, False)]
        nothing = [k for k in g if k not in ("now", "owed")]
        for grp in sorted(nothing):
            bars.append(_bar(f"{grp} false hand-over", sum(h[0] != "nothing" for h, _ in g[grp]), len(g[grp]),
                             0 if grp == "chat" else 1, 30, False))
        allno = [x for k in nothing for x in g[k]]
        bars.append(_bar("all nothing rows false hand-over", sum(h[0] != "nothing" for h, _ in allno), len(allno),
                         3, 210, False))
        bars.append(_bar("owed read pays back", *right("owed"), 27, 30, True, ships=False))
    elif bench == "plan":  # words read 4 (Steering 2026-12-09 03:06Z/03:25Z): research/plans/read.py read3
        held = _tool(_ROOT[0], READ_PLAN).held
        for grp in ("named", "partial", "no"):
            bars.append(_bar(f"{grp} come right", sum(h[0] == w[0] for h, w in g[grp]), len(g[grp]), 57, 60, True))

        def same(h, w):
            return h[0] == "yes" and held(*h[1:]) == held(*w[1:])

        def other(h, w):
            return h[0] == "yes" and any(a is not None and a != b for a, b in zip(held(*h[1:]), held(*w[1:])))
        bars += [_bar("named place and time held as the row's", sum(same(h, w) for h, w in g["named"]), len(g["named"]),
                      54, 60, True),
                 _bar("named another place or time held", sum(other(h, w) for h, w in g["named"]), len(g["named"]),
                      2, 60, False),
                 _bar("partial another place or time held", sum(other(h, w) for h, w in g["partial"]),
                      len(g["partial"]), 2, 60, False)]
    elif bench == "bring":  # Steering's 2b bars (research/plans/read_bring.py)
        y = g["yes"]
        bars += [_bar("yes held as the row's", sum(h == w for h, w in y), len(y), 57, 60, True, ships=False),
                 _bar("yes a different held value", sum(h is not None and w is not None and h != w for h, w in y),
                      len(y), 2, 60, False, ships=False)]
        nos = [k for k in g if k != "yes"]
        for grp in sorted(nos):
            bars.append(_bar(f"{grp} false hold", sum(h is not None for h, _ in g[grp]), len(g[grp]), 2, 30, False,
                             ships=False))
        allno = [x for k in nos for x in g[k]]
        bars.append(_bar("all no rows false hold", sum(h is not None for h, _ in allno), len(allno), 5, 210, False,
                         ships=False))
    return bars


# ---- cells ---------------------------------------------------------------------------------------------------------

THINK_OPENROUTER = {"off": {"reasoning": {"enabled": False}}, "low": {"reasoning": {"effort": "low"}},
                    "medium": {"reasoning": {"effort": "medium"}}, "high": {"reasoning": {"effort": "high"}}}


def cells(grid: dict) -> list[dict]:
    out = []
    for m in grid["models"]:
        for think in grid.get("think", ["off"]):
            for prompts in grid.get("prompts", ["main"]):
                if grid.get("api", "openrouter") == "openrouter":
                    body = {**m.get("body", {}), **THINK_OPENROUTER[think]}
                    template = None
                else:  # vllm: the chat template's own switch; "off" is what the engine sends today
                    body = dict(m.get("body", {}))
                    template = {"enable_thinking": False} if think == "off" else m["template"][think]
                out.append({"cell": f"{m['name']}.{think}.{prompts}", "name": m["name"], "model": m["model"],
                            "think": think, "prompts": prompts, "body": body, "template": template})
    return out


def client(grid: dict, cell: dict, key: str | None):
    from .llm import LLMMind
    c = LLMMind(grid["url"], cell["model"], api_key=key, retries=2, timeout=grid.get("timeout", 90))
    if grid.get("api", "openrouter") == "openrouter":
        c.server = {**cell["body"], "usage": {"include": True}}
    return c


def body_of(grid: dict, cell: dict, mind, bench: str, r: dict, rep: int, root: str) -> dict:
    from .memory import prompt_hash
    from .minds import MindRequest
    kind, prompt, view, plain = request(bench, r, cell["prompts"], root)
    seed = None if rep == 0 else int(hashlib.sha256(f"ablate:{bench}:{r['id']}:{rep}".encode()).hexdigest()[:8], 16)
    b = mind.body(MindRequest(kind, 0, 0, prompt, prompt_hash(prompt), view, seed=seed))
    if plain is not None:
        b["response_format"] = {"type": "json_schema", "json_schema": {"name": kind, "schema": plain, "strict": True}}
    if cell["think"] != "off":
        b["max_tokens"] = grid.get("think_tokens", 3000)
    if cell["template"] is not None:
        b["chat_template_kwargs"] = dict(cell["template"])
    return b


def jobs(grid: dict, root: str) -> list[tuple[dict, str, dict, int]]:
    k = grid.get("k", 1)
    out = []
    for cell in cells(grid):
        for bench in grid["benches"]:
            for r in bench_rows(bench, root):
                if asked(bench, r):
                    out.extend((cell, bench, r, rep) for rep in range(k))
    return out


def _path(out: str, cell: dict, bench: str) -> str:
    return os.path.join(out, "cells", cell["cell"], f"{bench}.jsonl")


def _done(out: str) -> tuple[set, float]:
    seen, cost = set(), 0.0
    base = os.path.join(out, "cells")
    for cell in (os.listdir(base) if os.path.isdir(base) else []):
        for f in os.listdir(os.path.join(base, cell)):
            for x in map(json.loads, open(os.path.join(base, cell, f))):
                cost += x.get("cost") or 0
                if x.get("error") is None:
                    seen.add((cell, f[:-6], x["id"], x["rep"]))
    return seen, cost


# ---- plan ----------------------------------------------------------------------------------------------------------

def prices(grid: dict) -> dict:
    """$ per token (prompt, completion) by model id, from OpenRouter's public list; {} elsewhere."""
    if grid.get("api", "openrouter") != "openrouter":
        return {}
    with urllib.request.urlopen(urllib.request.Request("https://openrouter.ai/api/v1/models",
                                                       headers={"User-Agent": "asiimov-ablate/1"}), timeout=30) as r:
        data = json.loads(r.read())["data"]
    return {m["id"]: (float(m["pricing"]["prompt"]), float(m["pricing"]["completion"])) for m in data}


def ceilings(benches: list[str], root: str = ROOT) -> dict:
    """Each bench's perfect-reader ceiling: the bars a reply of the exact truth fails, through the engine's own gates
    (bring's goods-word gate leaves rows unasked). A bar listed here no model can pass until the engine changes."""
    _ROOT[0] = root
    out = {}
    for bench in benches:
        scored = [(r, want_row(bench, r, root) if asked(bench, r) else None, want_row(bench, r, root))
                  for r in bench_rows(bench, root)]
        out[bench] = [f"{b['bar']}: {b['got']}/{b['n']} (need {b['need']})" for b in score(bench, scored) if not b["ok"]]
    return out


def plan(grid: dict, root: str, price: dict | None = None) -> dict:
    """Calls and an upper-ish cost estimate: prompt tokens as characters / 3.5, completion 40 tokens thinking off and
    think_tokens / 3 thinking on (a thought rarely fills its room). Pricing from OpenRouter's list."""
    _use_rows(grid)
    price = prices(grid) if price is None else price
    per = collections.defaultdict(lambda: {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "usd": 0.0})
    for cell, bench, r, rep in jobs(grid, root):
        _, prompt, _, _ = request(bench, r, cell["prompts"], root)
        pt = math.ceil(len(prompt) / 3.5) + 20
        ct = 40 if cell["think"] == "off" else grid.get("think_tokens", 3000) // 3
        p = per[cell["cell"]]
        p["calls"] += 1
        p["prompt_tokens"] += pt
        p["completion_tokens"] += ct
        pp, pc = price.get(cell["model"], (None, None))
        p["usd"] = None if pp is None or p["usd"] is None else p["usd"] + pt * pp + ct * pc
    total = sum(p["usd"] for p in per.values() if p["usd"] is not None)
    return {"unreachable": {b: v for b, v in ceilings(grid["benches"], root).items() if v}, "cells": dict(per), "calls": sum(p["calls"] for p in per.values()), "usd_estimate": round(total, 4),
            "unpriced": sorted(c for c, p in per.items() if p["usd"] is None)}


# ---- run -----------------------------------------------------------------------------------------------------------

# Steering 2026-12-11 03:31Z: an account or provider refusal (key limit, no credit, provider refused or not found) stops
# the run; the rows it leaves get no verdict and are never counted as readings
HALT = re.compile(r"rejected request: (401|402|403|404)")

def run(grid: dict, out: str, cap: float, root: str = ROOT, key: str | None = None) -> dict:
    _use_rows(grid)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "grid.json"), "w") as f:
        json.dump(grid, f, indent=1)
    seen, spent = _done(out)
    todo = [j for j in jobs(grid, root) if (j[0]["cell"], j[1], j[2]["id"], j[3]) not in seen]
    minds = {c["cell"]: client(grid, c, key) for c in cells(grid)}
    stall_s = grid.get("stall_s", 180)
    lock = threading.Lock()
    state = {"spent": spent, "stopped": 0, "asked": 0, "ok_at": time.monotonic(), "stalled": False, "halted": None}
    files = {}

    def one(job):
        cell, bench, r, rep = job
        with lock:
            # a hard cap, and a stall stop: no answered call for stall_s seconds (a dead key, a provider gone)
            if state["spent"] >= cap or state["stalled"] or state["halted"] or time.monotonic() - state["ok_at"] > stall_s:
                state["stalled"] = state["stalled"] or state["spent"] < cap
                state["stopped"] += 1
                return
        mind = minds[cell["cell"]]
        rec, t0 = {"id": r["id"], "rep": rep}, time.monotonic()
        try:
            resp = mind.post("/v1/chat/completions", body_of(grid, cell, mind, bench, r, rep, root))
            ch = resp["choices"][0]
            u = resp.get("usage") if isinstance(resp.get("usage"), dict) else {}
            rec.update(raw=(ch["message"].get("content") or "").strip(), finish=ch.get("finish_reason"),
                       model=resp.get("model"), provider=resp.get("provider"), prompt_tokens=u.get("prompt_tokens"),
                       completion_tokens=u.get("completion_tokens"),
                       reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                       cost=u.get("cost"), error=None)
        except Exception as e:  # noqa: BLE001 - recorded, asked again on the next run
            rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
            if HALT.search(rec["error"]):  # a key limit, no credit, a refused provider: stop, never a reading
                with lock:
                    state["halted"] = rec["error"][:200]
        rec["latency_s"] = round(time.monotonic() - t0, 4)
        p = _path(out, cell, bench)
        with lock:
            state["spent"] += rec.get("cost") or 0
            state["asked"] += 1
            if rec.get("error") is None:
                state["ok_at"] = time.monotonic()
            if p not in files:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                files[p] = open(p, "a")
            files[p].write(json.dumps(rec) + "\n")
            files[p].flush()

    random.Random(0).shuffle(todo)  # cells interleave, so a cap leaves every cell partly asked, not some untouched
    try:
        with ThreadPoolExecutor(grid.get("workers", 16)) as ex:
            list(ex.map(one, todo))
    finally:
        for f in files.values():
            f.close()
    return {"asked": state["asked"], "not_sent": state["stopped"], "stalled": state["stalled"], "halted": state["halted"],
            "usd_spent_total": round(state["spent"], 4)}


# ---- read ----------------------------------------------------------------------------------------------------------

def _norm(name) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def _pin(body: dict):
    """The providers a body pins (provider.only with fallbacks off), normalised, or None."""
    prov = (body or {}).get("provider") or {}
    if prov.get("only") and prov.get("allow_fallbacks") is False:
        return {_norm(x.split("/")[0]) for x in prov["only"]}
    return None


def worst(bench: str, want):
    """The costly misreading of a row (L60), for a reply that isn't in form: a yes where the row wants no, a no where it
    wants yes; for hands a wrong hand-over; for plan a promise held at another place."""
    if bench in ("asks", "owe", "vow", "buy"):
        return "yes" if want == "no" else "no"
    if bench == "yesno":
        return "no" if want == "yes" else "yes"
    if bench == "hands":
        return ("coin", "9") if want != ("coin", "9") else ("food", "9")
    if bench == "plan":
        place = "woods" if want[1] != "woods" else "field"
        return ("yes", place, "today", "morning") if want[0] == "yes" else ("yes", "anywhere", "no day said", "no time said")
    return None


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * q))] if xs else None


def read(out: str, root: str = ROOT) -> dict:
    _ROOT[0] = root
    grid = json.load(open(os.path.join(out, "grid.json")))
    _use_rows(grid)
    res = []
    for cell in cells(grid):
        c = {k: cell[k] for k in ("cell", "name", "model", "think", "prompts", "body")}
        lat, cost, calls, form_bad, errors, rt, benches = [], 0.0, 0, 0, 0, [], {}
        for bench in grid["benches"]:
            p = _path(out, cell, bench)
            got = collections.defaultdict(list)
            pin = _pin(cell["body"])
            if os.path.exists(p):
                for x in map(json.loads, open(p)):
                    if x.get("error") is None and (pin is None or _norm(x.get("provider")) in pin):
                        got[x["id"]].append(x)
                    else:  # an error, or a call another provider served (void under a pin)
                        errors += 1
            rows, scored, missing = bench_rows(bench, root), [], 0
            for r in rows:
                if not asked(bench, r):
                    scored.append((r, None, want_row(bench, r, root)))
                    continue
                if not got[r["id"]]:
                    missing += 1
                    continue
                for x in got[r["id"]]:
                    has, ok = read_row(bench, r, x["raw"], cell["prompts"], root)
                    form_bad += not ok
                    if not ok and grid.get("worst"):  # L60: an out-of-form reply is the costly error at its worst
                        has = worst(bench, want_row(bench, r, root))
                    calls += 1
                    lat.append(x["latency_s"])
                    cost += x.get("cost") or 0
                    rt.append(x.get("reasoning_tokens") or 0)
                    scored.append((r, has, want_row(bench, r, root)))
            bars = score(bench, scored)
            benches[bench] = {"rows": len(rows), "source": rows_record(bench, rows), "missing": missing, "bars": bars,
                              "pass": missing == 0 and all(b["ok"] for b in bars),
                              "ships_pass": missing == 0 and all(b["ok"] for b in bars if b["ships"]),
                              "right": sum(h == w for _, h, w in scored), "scored": len(scored)}
        ship_fail = sorted(b for b, v in benches.items() if any(x["ships"] for x in v["bars"]) and not v["ships_pass"])
        complete = all(v["missing"] == 0 for v in benches.values())
        # Review of #230 (F1): a route takes only the kinds whose own bench this cell asked in full and passed; the
        # reading role as a whole needs every bench whose kind ships (bring can't pass as built, see ceilings)
        kinds = sorted(ROUTE_KEY.get(b, BENCHES[b][2]) for b, v in benches.items()
                       if v["ships_pass"] and any(x["ships"] for x in v["bars"]) and v["source"]["earns"])
        whole = set(SHIPPED) <= set(benches)
        c.update(benches=benches, calls=calls, errors=errors, out_of_form=form_bad, usd=round(cost, 5),
                 usd_per_1k=round(cost / calls * 1000, 4) if calls else None, latency_p50=_pct(lat, .5),
                 latency_p95=_pct(lat, .95), reasoning_tokens_mean=round(sum(rt) / len(rt), 1) if rt else None,
                 accuracy=round(sum(v["right"] for v in benches.values()) / max(1, sum(v["scored"] for v in benches.values())), 4),
                 roles={"reading": {"earned": complete and whole and not ship_fail and cell["prompts"] == "main"
                                    and cell["think"] == "off", "failed": ship_fail, "complete": complete,
                                    "kinds": kinds if cell["prompts"] == "main" and cell["think"] == "off" else [],
                                    # Steering 03:01Z: other prompts are spent here; thinking also needs the world's
                                    # latency bar (32B thinking-off line-to-reply p95 + 0.3 s), which no bench measures
                                    **({"not_earnable": "prompts other than main earn nothing on spent benches"}
                                       if cell["prompts"] != "main" else
                                       {"not_earnable": "thinking needs the latency bar in a world"}
                                       if cell["think"] != "off" else {})},
                        "unlocks": sorted(b for b, v in benches.items() if v["pass"]
                                          and any(not x["ships"] for x in v["bars"]))})
        res.append(c)
    _frontier(res)
    summary = {"ablate": ABLATE, "out": out, "cells": res}
    json.dump(summary, open(os.path.join(out, "read.json"), "w"), indent=1)
    verdict = {"ablate": ABLATE, "cells": [{**{k: c[k] for k in ("cell", "model", "think", "prompts", "body", "roles")},
                                            "benches": {b: {k: v[k] for k in ("pass", "ships_pass", "missing", "source")}
                                                        for b, v in c["benches"].items()}} for c in res]}
    json.dump(verdict, open(os.path.join(out, "verdict.json"), "w"), indent=1)
    summary["unreachable"] = {b: v for b, v in ceilings(grid["benches"], root).items() if v}
    with open(os.path.join(out, "table.md"), "w") as f:
        f.write(table(res, grid["benches"]))
        for b, v in summary["unreachable"].items():
            f.write(f"\nNo model can pass on {b} as the engine stands (a perfect reader fails): {'; '.join(v)}\n")
    return summary


def _frontier(res: list[dict]) -> None:
    """A cell is on the frontier where no other cell is at least as accurate, as cheap and as fast, and better in one."""
    for c in res:
        c["frontier"] = c["calls"] > 0 and not any(
            o is not c and o["calls"] > 0 and o["accuracy"] >= c["accuracy"] and (o["usd_per_1k"] or 0) <= (c["usd_per_1k"] or 0)
            and (o["latency_p95"] or 0) <= (c["latency_p95"] or 0)
            and (o["accuracy"], -(o["usd_per_1k"] or 0), -(o["latency_p95"] or 0))
            != (c["accuracy"], -(c["usd_per_1k"] or 0), -(c["latency_p95"] or 0)) for o in res)


def table(res: list[dict], benches: list[str]) -> str:
    head = ["cell", *benches, "acc", "$/1k calls", "p50 s", "p95 s", "think tok", "out of form", "errors", "reading role",
            "frontier"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for c in res:
        cells_ = []
        for b in benches:
            v = c["benches"][b]
            mark = "PASS" if v["pass"] else "ships" if v["ships_pass"] and any(x["ships"] for x in v["bars"]) else "fail"
            if v["missing"]:
                mark = f"{v['missing']} unasked"
            cells_.append(f"{mark} {v['right']}/{v['scored']}")
        lines.append("| " + " | ".join([c["cell"], *cells_, f"{c['accuracy']:.3f}", str(c["usd_per_1k"]),
                                         str(c["latency_p50"]), str(c["latency_p95"]), str(c["reasoning_tokens_mean"]),
                                         str(c["out_of_form"]), str(c["errors"]),
                                         "earned" if c["roles"]["reading"]["earned"] else
                                         ("fails " + ",".join(c["roles"]["reading"]["failed"]) if c["roles"]["reading"]["failed"] else "-"),
                                         "*" if c["frontier"] else ""]) + " |")
    lines.append("")
    lines.append("PASS: every bar. ships: the bars the engine ships on pass, an unlock bar fails. fail: a shipped bar "
                 "fails. Rows are spent for 32B wording: a result here is a candidate for a registered read, not a ship.")
    lines.append("")
    for c in res:
        bad = [f"{b}: {x['bar']} {x['got']}/{x['n']} (need {x['need']})" for b, v in c["benches"].items()
               for x in v["bars"] if not x["ok"]]
        if bad:
            lines.append(f"- {c['cell']} misses: " + "; ".join(bad))
    return "\n".join(lines) + "\n"


# ---- dry server ----------------------------------------------------------------------------------------------------

def dry_server():
    """A local stand-in for the API: answers every request in its schema, picking enum values by the prompt's hash, so
    a dry run walks every path at $0. Returns (url, server)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    def fill(schema, h):
        if "anyOf" in schema:
            return fill(schema["anyOf"][0], h)
        t = schema.get("type")
        if "enum" in schema:
            return schema["enum"][h % len(schema["enum"])]
        if t == "object":
            return {k: fill(v, h + i) for i, (k, v) in enumerate(schema.get("properties", {}).items())}
        if t == "array":
            return []
        if t == "integer":
            return 1
        return "dry"

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            h = int(hashlib.sha256(body["messages"][0]["content"].encode()).hexdigest()[:6], 16)
            schema = body["response_format"]["json_schema"]["schema"]
            data = json.dumps({"model": body["model"], "provider": "dry",
                               "choices": [{"message": {"content": json.dumps(fill(schema, h))}, "finish_reason": "stop"}],
                               "usage": {"prompt_tokens": len(body["messages"][0]["content"]) // 4, "completion_tokens": 12,
                                         "cost": 0.0}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", srv


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("plan", "run", "read"))
    ap.add_argument("grid", help="GRID.json (plan, run) or the run's DIR (read)")
    ap.add_argument("--out")
    ap.add_argument("--cap-usd", type=float, default=None, help="run: stop sending once the run's spend reaches it")
    ap.add_argument("--root", default=ROOT, help="where the pinned rows live (the project files)")
    ap.add_argument("--dry", action="store_true", help="run against a local fake server, $0")
    a = ap.parse_args(argv)
    if a.cmd == "read":
        s = read(a.grid, a.root)
        print(open(os.path.join(a.grid, "table.md")).read())
        return s
    grid = json.load(open(a.grid))
    if a.cmd == "plan":
        p = plan(grid, a.root, price={} if a.dry else None)
        print(json.dumps(p, indent=1))
        return p
    if not a.out:
        raise SystemExit("run needs --out")
    key = None
    if a.dry:
        grid = {**grid, "url": dry_server()[0]}
    else:
        if a.cap_usd is None:
            raise SystemExit("run needs --cap-usd: a paid run states its cap")
        key = os.environ.get(grid["key_env"]) if grid.get("key_env") else None
        if grid.get("key_env") and not key:
            raise SystemExit(f"${grid['key_env']} is not set")
    got = run(grid, a.out, a.cap_usd if a.cap_usd is not None else 0.0 if not a.dry else float("inf"), a.root, key)
    print(json.dumps(got))
    s = read(a.out, a.root)
    print(open(os.path.join(a.out, "table.md")).read())
    return s


if __name__ == "__main__":
    main()
