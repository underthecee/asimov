"""living-4: ask a served model the engine's own `promise` reading and its `condition` veto (asiimov.sim_typed, through
LLMMind, so the body, grammar and temperature are the engine's) on a file of rows, and score them by Steering's bars
for read 2 (plan/living-4-design.md, "Steering on read 1 (2026-12-11T02:38Z)"). Read 1's harness and bars are at
commit 091dcf3. A failed call or a reply that isn't the form opens nothing, as the engine reads it; a veto that isn't
a clear "no" stops the clause.

Rows: one JSON object a line, {id, group, player, villager, line, truth}; truth is {gives, count, by} for a line that
gives the player's word, else "none". dev.jsonl (the reading's author's own lines, never scored against the bars) has
the same form.

Each ask of a row sends the promise reading and the veto together (the engine's second round, alongside each other),
so the round's wall time is the slower of the two; the result also reports the promise reading's time alone.

Scored apart (L63): a row whose line repeats a line of an --apart file (dev.jsonl, the rows-spec pages' quoted
examples, the read-1 rows, the prompts' own quoted examples) is kept out of the bars, and its group keeps its allowed
misses on the smaller count. Repeat agreement: a row agrees where every ask gives the engine the same take.

    python research/typed-promise/promise_read.py OUT.json --rows ROWS.jsonl --repeat 2 --apart ... \
        --url https://openrouter.ai/api --model qwen/qwen3-32b --key-env OPENROUTER_API_KEY \
        --body '{"reasoning": {"enabled": false}, "provider": {"only": ["deepinfra"], "allow_fallbacks": false}}'
"""
import argparse
import json
import os
import pathlib
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from asiimov.contracts import PLAN_PLACES, plan_where  # noqa: E402
from asiimov.llm import LLMMind, prompt_hash  # noqa: E402
from asiimov.minds import MindRequest  # noqa: E402
from asiimov.sim_typed import condition_prompt, condition_read, promise_prompt, promise_read  # noqa: E402

PROMISE = ("food", "coin", "visit")  # each: at least 27 of 30 read as a promise, what, count and when right
OTHERS = ("deal", "conditional", "vague", "laterday", "repayment", "offer", "ask", "now", "past", "time", "goods",
          "others")  # each: a clause opens on at most 1 of 30
LEAST, MOST_FALSE, MOST_FALSE_ALL, AGREE = 27, 1, 5, 0.95


def right(row, got) -> bool:
    t = row["truth"]
    if t == "none" or t.get("by") == "a later day":
        return got is None
    return got is not None and {k: got[k] for k in ("what", "count", "when")} == \
        {"what": t["gives"], "count": int(t["count"]), "when": t["by"]}


def quoted(path: str) -> set:
    """The lines an --apart file holds: a .jsonl's `line`s, else every double-quoted phrase in the text."""
    if path.endswith(".jsonl"):
        return {json.loads(x)["line"] for x in open(path) if x.strip()}
    return set(re.findall(r'"([^"\n]{3,200})"', open(path).read()))


def norm(line: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", line.lower()).split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--rows", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--key-env", default=None)
    ap.add_argument("--body", type=json.loads, default=None)
    ap.add_argument("--repeat", type=int, default=2, help="asks of each row (the first is scored; do all agree?)")
    ap.add_argument("--apart", nargs="*", default=[], help="files whose lines a row may repeat: scored apart (L63)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    mind = LLMMind(args.url, args.model, api_key=os.environ[args.key_env] if args.key_env else None, retries=2)
    mind.live = True  # a failed call is a recorded "nothing", not a crash
    if args.body:
        mind.server = args.body
    rows = [json.loads(x) for x in open(args.rows) if x.strip()]
    seen = {norm(x) for f in args.apart for x in quoted(f)}
    seen |= {norm(x) for x in re.findall(r'"([^"\n]{3,200})"', promise_prompt("A", "B", "x", ["here"])
                                         + condition_prompt("A", "B", "x"))}
    seen.discard("")
    pair = ThreadPoolExecutor(2 * args.workers)

    def call(kind, p, view):
        t = time.monotonic()
        r = mind.decide(MindRequest(kind, 0, 0, p, prompt_hash(p), view))
        try:
            parsed = json.loads(r.raw_output)
        except (TypeError, ValueError):
            parsed = None
        return r, parsed, time.monotonic() - t

    def ask(row):
        where = plan_where(row["villager"], PLAN_PLACES)
        pp = promise_prompt(row["player"], row["villager"], row["line"], where)
        cp = condition_prompt(row["player"], row["villager"], row["line"])
        outs = []
        for _ in range(args.repeat):
            fp = pair.submit(call, "promise", pp, {"promise": {"where": where}})
            fc = pair.submit(call, "condition", cp, {})
            (rp, op, tp), (rc, oc, tc) = fp.result(), fc.result()
            read, veto = promise_read(op, where), condition_read(oc)
            outs.append({"raw": rp.raw_output, "finish": rp.finish_reason, "read": read, "veto_raw": rc.raw_output,
                         "veto": veto, "got": None if veto else read, "wall_promise": round(tp, 3),
                         "wall_round": round(max(tp, tc), 3)})
        return {**row, "got": outs[0]["got"], "right": right(row, outs[0]["got"]),
                "agree": all(o["got"] == outs[0]["got"] for o in outs), "asks": outs,
                **({"apart": True} if norm(row["line"]) in seen else {})}

    with ThreadPoolExecutor(args.workers) as ex:
        everything = list(ex.map(ask, rows))
    done = [r for r in everything if not r.get("apart")]
    groups = sorted({r["group"] for r in done})
    counts = {g: [sum(r["right"] for r in done if r["group"] == g), sum(r["group"] == g for r in done)] for g in groups}
    false_all = sum(r["got"] is not None for r in done if r["group"] in OTHERS)
    agree = sum(r["agree"] for r in done) / max(1, len(done))
    bars = {**{g: LEAST for g in PROMISE}, **{g: 30 - MOST_FALSE for g in OTHERS}}
    # a group short of its 30 (rows scored apart) keeps its allowed misses (L63)
    passed = set(bars) <= set(counts) and all(counts[g][0] >= bars[g] - (30 - counts[g][1]) for g in bars) \
        and false_all <= MOST_FALSE_ALL and agree >= AGREE
    walls = sorted(o["wall_round"] for r in everything for o in r["asks"])
    alone = sorted(o["wall_promise"] for r in everything for o in r["asks"])
    pct = lambda xs, q: xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None  # noqa: E731
    vetoed = sum(o["read"] is not None and o["veto"] for r in done for o in r["asks"][:1])
    misses = [{k: r[k] for k in ("id", "group", "line", "truth", "got")} for r in done if not r["right"]]
    out = {"model": args.model, "rows": args.rows, "counts": counts, "false_promises": false_all, "agree": agree,
           "agree_raw": sum(all(o["raw"] == r["asks"][0]["raw"] for o in r["asks"]) for r in done) / max(1, len(done)),
           "apart": [r["id"] for r in everything if r.get("apart")], "vetoed_reads": vetoed,
           "errors": sum(o["finish"] == "error" for r in done for o in r["asks"]), "passed": passed,
           "calls_per_line": 2, "round_wall_p50_p95": [pct(walls, .5), pct(walls, .95)],
           "promise_alone_wall_p50_p95": [pct(alone, .5), pct(alone, .95)],
           "stats": mind.stats(), "misses": misses, "done": everything}
    json.dump(out, open(args.out, "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "done"}, indent=1))


if __name__ == "__main__":
    main()
