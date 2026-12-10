"""buy-words: ask a served model the engine's own `buy` reading (asiimov.llm.buy_prompt, through LLMMind, so the body,
grammar and temperature are the engine's) on a file of lines, and count. One call a line; a failed call or a reply
that isn't the form counts as "no", as the engine reads it.

Two inputs:
  lines.json   the dev pass, never scored: {class: [line, ...]}, class "buy" wants yes and every other wants no. The
               reading's author wrote them before any was asked; some are joon's own typed lines of 2026-12-10
               (results/raw/living/play-joon-1).
  rows.jsonl   the blind read (research/buy-words/registration.md in the project files): one row a line,
               {id, group, player, villager, line, want}, scored against Steering's bars (plan/buy-words-steering.md).

    python research/buy-words/buy_read.py OUT.json --lines research/buy-words/lines.json \
        --url https://openrouter.ai/api --model qwen/qwen3-32b --key-env OPENROUTER_API_KEY \
        --body '{"reasoning": {"enabled": false}, "provider": {"only": ["deepinfra"], "allow_fallbacks": false}}'
"""
import argparse
import json
import os
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from asiimov.llm import LLMMind, buy_prompt, prompt_hash  # noqa: E402
from asiimov.minds import MindRequest  # noqa: E402
from asiimov.sim import BUY_KEY  # noqa: E402

WHO, TO = "Kaluan Vota", "Roel Deka"
# Steering 2026-12-10 16:35Z: the least right of a group's rows
BARS = {"buy": 54, "ask": 29, "give": 29, "sell": 29, "price": 29, "other": 29, "later": 29, "chat": 30}
FALSE_YES_MAX = 3  # over every row that wants no


def load(path: str) -> list[dict]:
    if path.endswith(".jsonl"):
        return [json.loads(l) for l in open(path) if l.strip()]
    bank = json.load(open(path))
    return [{"id": f"{c}-{i + 1:02d}", "group": c, "player": WHO, "villager": TO, "line": line,
             "want": "yes" if c == "buy" else "no"} for c, lines in bank.items() for i, line in enumerate(lines)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--lines", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--key-env", default=None)
    ap.add_argument("--body", type=json.loads, default=None)
    ap.add_argument("--apart", default=None, help="a lines.json whose lines, where a row repeats one, are scored apart (L63)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    mind = LLMMind(args.url, args.model, api_key=os.environ[args.key_env] if args.key_env else None, retries=2)
    mind.live = True  # a failed call is a recorded "no", not a crash
    if args.body:
        mind.server = args.body
    rows = load(args.lines)
    seen = {l.strip().lower() for ls in json.load(open(args.apart)).values() for l in ls} if args.apart else set()

    def ask(row):
        p = buy_prompt(row["player"], row["villager"], row["line"])
        r = mind.decide(MindRequest("buy", 0, 0, p, prompt_hash(p), {}))
        try:
            got = json.loads(r.raw_output).get(BUY_KEY)
        except (ValueError, AttributeError):
            got = None
        return {**row, "read": "yes" if got == "yes" else "no", "raw": r.raw_output, "finish": r.finish_reason,
                **({"apart": True} if row["line"].strip().lower() in seen else {})}

    with ThreadPoolExecutor(args.workers) as ex:
        done = list(ex.map(ask, rows))
    scored = [r for r in done if not r.get("apart")]
    groups = sorted({r["group"] for r in scored}, key=lambda g: list(BARS).index(g) if g in BARS else 99)
    counts = {g: [sum(r["read"] == r["want"] for r in scored if r["group"] == g), sum(r["group"] == g for r in scored)]
              for g in groups}
    false_yes = sum(r["read"] == "yes" and r["want"] == "no" for r in scored)
    blind = args.lines.endswith(".jsonl")
    passed = None
    if blind:  # a group short of its rows (some scored apart) keeps its allowed misses (L63)
        full = {"buy": 60}
        passed = all(counts[g][0] >= BARS[g] - (full.get(g, 30) - counts[g][1]) for g in BARS if g in counts) \
            and set(BARS) <= set(counts) and false_yes <= FALSE_YES_MAX
    misses = [{k: r[k] for k in ("id", "group", "line", "want", "read", "finish")} for r in scored if r["read"] != r["want"]]
    out = {"model": args.model, "lines": args.lines, "counts": counts, "false_yes": false_yes,
           "errors": sum(r["finish"] == "error" for r in done), "apart": sum(bool(r.get("apart")) for r in done),
           **({"passed": passed} if blind else {}), "stats": mind.stats(), "misses": misses, "rows": done}
    json.dump(out, open(args.out, "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()
