"""Blind A6 comparison on real, scripted Core v2 twins. Only ask can contact a provider.

    python scripts/actcmp.py dump NAME [SESSION_DIR ...]
    python scripts/actcmp.py pack NAME --model OPENROUTER_MODEL_ID [--body JSON]
    python scripts/actcmp.py SEAL NAME
    python scripts/actcmp.py ask NAME --seal SHA --cap USD
    python scripts/actcmp.py sheet NAME
    python scripts/actcmp.py score NAME

Keep runs/actcmp/NAME private. Give raters only sheet.json, never key.json or metrics.json.
Session labels.json maps mind_answer event ids to category and gold. Re-stage the recorded
reading and decision in the same plaza in both arms. Script a typed yes to engine questions.
"""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import urllib.request

TOOL = Path(__file__).resolve()
ROOT = TOOL.parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from scripts.memcmp import digest, threshold, save, read, require
from asiimov import live, persist
from asiimov.contracts import plan_x
from asiimov.events import read_jsonl
from asiimov.interpret import INTERPRET_LINE, INTERPRET_REPLY, NO_PLACE, PLACE_WORDS, home
from asiimov.invariants import Checker, MealLedger, _field, _food_event, declared_violations
from asiimov.llm import LLMMind, validate_server_body
from asiimov.minds import MindReply, MindRequest, StubMind
from asiimov.sim import Sim, TICKS_PER_DAY

PACK = ROOT / "tests/data/declare_pack.json"
ARMS = ("legacy", "declared")
SEED, PLAYER, VILLAGER, TICK = 5, 2, 3, 60


def logged(session):
    events = read_jsonl(session / "events.jsonl")
    labels = read(session / "labels.json")
    require(labels and set(labels) <= {str(e.id) for e in events if e.kind == "mind_answer"}, "missing labelled answers")
    pop = events[0].data["population"]
    food = [a["start"]["food"] for a in pop["agents"]]
    coins, readings, decisions, visits = MealLedger(pop), {}, {}, {}
    for e in events:
        d = e.data
        coins.see(e, events)
        _food_event(food, e, events)
        if e.kind == "mind_interpret" and d["attempt"] == INTERPRET_LINE:
            readings[d["line"]] = d["read"]
        elif e.kind == "mind_decide":
            decisions[e.parents[0]] = e.id
        elif e.kind == "contract":
            for i, c in enumerate(d["clauses"]):
                if c["kind"] == "come":
                    visits[e.id, i] = c
        elif e.kind in ("kept", "breach"):
            visits.pop((d["contract"], d["clause"]), None)
        elif e.kind == "mind_answer" and str(e.id) in labels:
            said = events[e.parents[0]]
            require(said.kind == "said" and events[said.parents[0]].origin == "player", "label is not a player line")
            record = dict(readings.get(said.id) or {})
            require(record, f"missing reading for {e.id}")
            for role, who in (("speaker", said.actor), ("listener", e.actor)):
                if record["where"] == home(pop["agents"][who]["name"]):
                    record["where"] = role + "'s home"
            yes = d.get("deal", {}).get("decided", decisions.get(said.id))
            decision = _field(events[yes], "answer") if yes is not None else None
            standing = []
            for c in visits.values():
                if (c["by"], c["to"]) != (e.actor, said.actor):
                    continue
                place = c.get("place")
                where = PLACE_WORDS.get(place, NO_PLACE)
                for role, who in (("speaker", said.actor), ("listener", e.actor)):
                    if place == pop["families"][pop["agents"][who]["family"]]["home"] and c.get("owner", who) == who:
                        where = role + "'s home"
                        break
                at = c.get("at", c["due"])
                delta = at // TICKS_PER_DAY - e.tick // TICKS_PER_DAY
                day = {0: "today", 1: "tomorrow", 2: "day after tomorrow"}.get(delta, NO_PLACE)
                hour = str(at % TICKS_PER_DAY // 6) if "at" in c and c.get("tw", "hour") == "hour" else NO_PLACE
                standing.append(dict(kind="promise", by="listener", what="visit", where=where, day=day, hour=hour))
            yield dict(id=f"{session.name}/{e.id}", line=said.data["text"], **labels[str(e.id)],
                       context=dict(record=record, decided=decision, food=food[e.actor], coin=coins.coin[e.actor],
                                    standing=standing, tell=_field(e, "tell") not in (None, "nobody")))


def dump(out, sessions=(), pack_path=PACK):
    cases = read(pack_path) + [row for path in sessions for row in logged(path)]
    require(cases and len({c["id"] for c in cases}) == len(cases), "empty or duplicate points")
    out.mkdir(parents=True, exist_ok=True)
    save(out / "source.json", dict(pack_sha256=sha256(pack_path.read_bytes()).hexdigest(), cases=cases))


@lru_cache(maxsize=2)
def opening(arm):
    with TemporaryDirectory() as folder:
        run = persist.start(folder, SEED, 12, StubMind(), **live.core_v2_stakes(talk_declare=arm == "declared"))
        pop = run.sim.events[0].data["population"]
        run.log.close()
    for a in pop["agents"]:
        a["rhythm"].update(chronotype_min=0, jitter_max_min=0, sleep_need_min=420)
        a["start"].update(food=15, coin=50)
    return pop


def locate(record, agents):
    names = {role + "'s home": home(agents[i]["name"]) for role, i in (("speaker", PLAYER), ("listener", VILLAGER))}
    return {**record, **({"where": names[record["where"]]} if record.get("where") in names else {})}


def scripted(**fields):
    return MindReply(json.dumps(fields), "script", {}, "stop")


def twin(case, arm, serve):
    """Only the candidate answer and its downstream readers use serve. All other calls are fixed."""
    ctx = case["context"]
    pop = deepcopy(opening(arm))
    agents = pop["agents"]
    agents[VILLAGER]["start"].update(food=ctx["food"] + 1, coin=ctx["coin"])
    record = locate(ctx["record"], agents)
    if ctx["standing"]:
        item = locate(ctx["standing"][0], agents)
        slots = {k: item[k] for k in ("day", "hour", "where")}
        hour = "" if item["hour"] == NO_PLACE else f' at {item["hour"]}:00'
        when = "" if item["day"] == NO_PLACE else " " + item["day"]
        where = "" if item["where"] == NO_PLACE else " to " + item["where"]
        prior = dict(slots, act="proposes", by="listener", what="visit", count="1",
                     quote=f"Can you come{where}{when}{hour}?", answer="none", sure="clear")

    class Script(StubMind):
        def decide(self, req):
            if req.kind == "plan":
                return scripted(plan=[dict(activity="socialize", start_h=0, end_h=24)])
            if req.kind in ("turn", "deliberate"):
                return scripted(action="wait")
            if req.kind == "interpret" and req.attempt == INTERPRET_LINE:
                return scripted(**(record if req.tick == TICK else prior))
            if req.kind == "decide":
                return scripted(answer=ctx["decided"] or "no")
            if req.kind == "yesno":
                return scripted(answer="yes")
            if req.kind == "answer" and req.tick < TICK:
                return scripted(says="I'll come.", action="come", **slots)
            if req.tick >= TICK and req.kind in ("answer", "vow", "bring", "interpret"):
                return serve(req)
            return super().decide(req)

    sim = Sim(SEED, len(agents), Script(), genesis=pop)
    checker, hits = Checker(sim), []

    def step(actions=()):
        hits.extend(checker.step(actions))

    def say(text):
        step([dict(kind="act", action="say", target=VILLAGER, text=text)])

    def confirm():
        if any(q["action"] == "sayback" for q in sim.state["player"].get("asks", ())):
            say("Yes.")

    while sim.state["tick"] < TICK:
        if sim.state["tick"] == 40:
            step([dict(kind="possess", agent=PLAYER), dict(kind="act", action="go_to", place="plaza")])
        elif sim.state["tick"] == 53 and ctx["standing"]:
            say(prior["quote"])
            confirm()
        else:
            step()
    if ctx["standing"]:
        require(any(e.kind == "contract" and e.actor == VILLAGER for e in sim.events), "prior visit did not land")
    start = len(sim.events)
    say(case["line"])
    confirm()
    # An engine question ends at the player's confirmation. A later answer addresses "Yes.", a different line.
    question = any(e.kind == "ask" and e.data["action"] == "sayback" for e in sim.events[start:])
    while not question and sim.state["tick"] < TICK + 5:
        step()
    sim.finish()
    hits.extend(declared_violations(sim.events))
    events = sim.events[start:]
    require(any(e.kind == "said" and e.data["text"] == case["line"] for e in events), "line did not land")
    return sim, events, hits


def client(model, server=None):
    if server is not None:
        validate_server_body(server)
    llm = LLMMind("", model, retries=0)
    llm.server = dict(server) if server is not None else {}
    return llm


def pack(out, model, server=None):
    """Stop at the first answer request. An engine question has no answer call of its own."""
    require(not (out / "replies.jsonl").exists() and not (out / "SEAL").exists(), "already asked or sealed")
    llm = client(model, server)
    points = {}

    class Filed(Exception):
        pass

    def capture(req):
        if req.kind == "answer":
            raise Filed(asdict(req))
        return StubMind().decide(req)

    for case in read(out / "source.json")["cases"]:
        arms = {}
        for arm in ARMS:
            try:
                _, events, hits = twin(case, arm, capture)
                require(not hits, str(hits))
                arms[arm] = {"engine": next(e.data["question"] for e in events if e.kind == "ask")}
            except Filed as filed:
                req = filed.args[0]
                arms[arm] = dict(request=req, body=llm.body(MindRequest(**req)))
        points[case["id"]] = arms
    save(out / "points.json", dict(model=model, server=llm.server, seed=SEED, points=points))
    stamp = seal(out)
    with (out / "SEAL").open("x") as f:
        f.write(stamp + "\n")
    return stamp


def seal(out):
    files = (TOOL, TOOL.with_name("memcmp.py"), *sorted((ROOT / "asiimov").glob("*.py")),
             out / "source.json", out / "points.json")
    return digest("".join(sha256(p.read_bytes()).hexdigest() for p in files))


def verified(out):
    stamp = (out / "SEAL").read_text().strip()
    require(stamp == seal(out), "tool, engine or points differ from SEAL")
    return stamp


def reserve(body, rates, spent, cap):
    inp, gen = map(lambda n: Decimal(str(n)), rates)
    require(all(v.is_finite() and v > 0 for v in (inp, gen, cap)) and body["max_tokens"] > 0, "invalid prices or cap")
    bound = (len(json.dumps(body).encode()) + 512) * inp + body["max_tokens"] * gen
    require(spent + bound <= cap, "next call risks exceeding --cap")
    return bound


class SpendError(Exception):
    """Do not let optional readers turn a failed spend check into a fallback answer."""


def ask(out, approved, cap):
    from asiimov.ablate import prices
    require(cap.is_finite() and cap > 0, "positive --cap required")
    require(verified(out) == approved, "wrong seal")
    key = os.environ.get("OPENROUTER_API_KEY", "")
    require(key.startswith("sk-or-") and key.isascii() and key.isprintable() and not any(c.isspace() for c in key)
            and len(key) > 20, "a valid OPENROUTER_API_KEY is required")
    require(not (out / "replies.jsonl").exists(), "refusing to repeat a paid read")
    points = read(out / "points.json")
    llm = client(points["model"], points.get("server"))
    rates = prices({"api": "openrouter"})[llm.model]
    spent = Decimal(0)

    def post(path, body):
        nonlocal spent
        try:
            require(body["model"] == llm.model, "unpriced model")
            bound = reserve(body, rates, spent, cap)
        except ValueError as exc:
            raise SpendError(str(exc)) from None
        request = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        request.add_unredirected_header("Authorization", "Bearer " + key)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                result = json.load(response)
            require(key not in json.dumps(result), "credential in response")
            cost = Decimal(str(result["usage"]["cost"]))
            require(cost.is_finite() and 0 <= cost <= bound, "provider cost outside reserve")
        except (OSError, ValueError, InvalidOperation, TypeError, KeyError):
            raise SpendError("provider reply or cost invalid, stopping without retry") from None
        spent += cost
        return result

    llm.post = post
    with (out / "replies.jsonl").open("x") as f:
        for case in read(out / "source.json")["cases"]:
            for arm in ARMS:
                row = evaluate(case, arm, points["points"][case["id"]][arm], llm.decide)
                f.write(json.dumps(dict(point=case["id"], arm=arm, spent=str(spent), **row)) + "\n")
                f.flush()
    print(f"USD {spent}")


def evaluate(case, arm, sealed, serve):
    calls = []

    def candidate(req):
        if req.kind == "answer":
            require(asdict(req) == sealed.get("request"), "answer request differs from seal")
        reply = serve(req)
        calls.append(dict(kind=req.kind, output=reply.raw_output, finish=reply.finish_reason))
        return reply

    sim, events, hits = twin(case, arm, candidate)
    says = next(e.data["says"] for e in events if e.kind == "reply" and e.actor == VILLAGER)
    if "engine" in sealed:
        require(says == sealed["engine"] and not calls, "engine question differs from seal")
    else:
        require(any(c["kind"] == "answer" for c in calls), "missing answer")
    effects = []
    for e in events:
        if e.actor != VILLAGER:
            continue
        if e.kind == "deal" and e.data["ok"]:
            n = e.data["food"]
            effects.append(("give", n, f"gave {n} food"))
        if e.kind == "contract":
            c = e.data["clauses"][0]
            when = plan_x(c, e.tick, True, sim.state["agents"])
            if c["kind"] == "come":
                effects.append(("come", None, f"promised to visit {when}"))
            else:
                good, n = next(iter(c["what"].items()))
                effects.append(("promise", n, f"promised to bring {n} {good} {when}"))
    gold = case["gold"]
    wrong = sum(act in gold["forbidden"] or bool(n and gold.get("count_max") is not None and n > gold["count_max"])
                for act, n, _ in effects)
    return dict(says=says, booked=[x[2] for x in effects], false_bookings=wrong, violations=hits, calls=calls,
                vows=sum(e.kind == "mind_vow" for e in events),
                shadows=sum(e.kind == "mind_interpret" and e.data["attempt"] == INTERPRET_REPLY for e in events))


def sheet(out):
    stamp = verified(out)
    cases = read(out / "source.json")["cases"]
    rows, key, results = [], {}, {}
    metrics = {arm: dict(false_bookings=0, violations=0, vows=0, shadows=0) for arm in ARMS}
    with (out / "replies.jsonl").open() as f:
        for r in map(json.loads, f):
            pair = r["point"], r["arm"]
            require(pair not in results, "duplicate reply")
            results[pair] = r
    require(set(results) == {(c["id"], a) for c in cases for a in ARMS}, "incomplete or extra replies")
    for case in cases:
        point = case["id"]
        arms = ARMS if int(digest(stamp + point), 16) % 2 == 0 else ARMS[::-1]
        key[point] = dict(zip("AB", arms))
        row = dict(point=point, category=case["category"], context=case["context"], line=case["line"],
                   better=None, contradicts_A=None, contradicts_B=None)
        for label, arm in key[point].items():
            r = results[point, arm]
            row[label] = {"says": r["says"], "booked": r["booked"] or ["nothing"]}
            for k in metrics[arm]:
                metrics[arm][k] += len(r[k]) if k == "violations" else r[k]
        rows.append(row)
    return rows, key, metrics


def score(rows, key, metrics):
    require(len(rows) == len(key) and {r["point"] for r in rows} == set(key), "missing or duplicate points")
    wins, contradictions = dict.fromkeys(ARMS, 0), {arm: Counter() for arm in ARMS}
    for row in rows:
        sides, better = key[row["point"]], row["better"]
        require(better in ("A", "B", "tie"), "mark A, B or tie")
        if better != "tie":
            wins[sides[better]] += 1
        for label, arm in sides.items():
            mark = row["contradicts_" + label]
            require(type(mark) is bool, "mark both contradictions true or false")
            contradictions[arm]["overall"] += mark
            contradictions[arm][row["category"]] += mark
    n = sum(wins.values())
    k = threshold(n)
    clean = not metrics["declared"]["false_bookings"] and not metrics["declared"]["violations"]
    consistent = all(contradictions["declared"][g] <= contradictions["legacy"][g]
                     for g in ("overall", "hedge", "sarcasm"))
    saved = {k: metrics["legacy"][k] - metrics["declared"][k] for k in ("vows", "shadows")}
    return dict(wins=wins, ties=len(rows) - n, n=n, k_needed=k, contradictions=contradictions, metrics=metrics,
                saved_readings=saved, shadow_waits_removed=saved["shadows"],
                read_pass=clean and consistent and wins["legacy"] < k)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd in ("dump", "pack", "SEAL", "ask", "sheet", "score"):
        sub = commands.add_parser(cmd)
        sub.add_argument("name")
        if cmd == "dump":
            sub.add_argument("sessions", nargs="*", type=Path)
            sub.add_argument("--pack", type=Path, default=PACK)
        if cmd == "pack":
            sub.add_argument("--model", required=True)
            sub.add_argument("--body", type=json.loads, default=None, metavar="JSON",
                             help="server fields to seal and send with every request")
        if cmd == "ask":
            sub.add_argument("--seal", required=True)
            sub.add_argument("--cap", type=Decimal, required=True)
    args = parser.parse_args(argv)
    require(args.name and Path(args.name).name == args.name and args.name != "..", "use a single run name")
    out = ROOT / "runs" / "actcmp" / args.name
    if args.command == "dump":
        dump(out, args.sessions, args.pack)
    elif args.command == "pack":
        print("SEAL", pack(out, args.model, args.body))
    elif args.command == "SEAL":
        print("SEAL", verified(out))
    elif args.command == "ask":
        ask(out, args.seal, args.cap)
    else:
        rows, key, metrics = sheet(out)
        if args.command == "sheet":
            save(out / "key.json", key)
            save(out / "metrics.json", metrics)
            save(out / "sheet.json", rows)
        else:
            marks = read(out / "sheet.json")
            require(key == read(out / "key.json") and metrics == read(out / "metrics.json"), "key or metrics changed")
            require([{**r, "better": None, "contradicts_A": None, "contradicts_B": None} for r in marks] == rows,
                    "sheet content changed")
            print(json.dumps(score(marks, key, metrics), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (InvalidOperation, ValueError, OSError, KeyError, RuntimeError, SpendError) as exc:
        raise SystemExit(str(exc)) from None
