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
from asiimov.llm import LLMMind, buy_prompt, buy_reads, prompt_hash  # noqa: E402
from asiimov.minds import MindRequest  # noqa: E402
from asiimov.sim_typed import quote_prompt, yesno_read  # noqa: E402

WHO, TO = "Kaluan Vota", "Roel Deka"
# Steering 2026-12-10 16:35Z: the least right of a group's rows
BARS = {"buy": 54, "ask": 29, "give": 29, "sell": 29, "price": 29, "other": 29, "later": 29, "chat": 30}
FULL = {"buy": 60}  # a group's rows where it isn't 30
FALSE_YES_MAX = 3  # over every row that wants no
# read 2 (Steering 2026-12-11 00:01Z, plan/buy-words-steering.md "The blind read missed"): sell doubles to 60 rows,
# false yes at most 2 of them; the rest as read 1
READ2 = ({**BARS, "sell": 58}, {**FULL, "sell": 60})
# read 3, the two-step buy (Steering 2026-12-11 00:18Z and 00:38Z; registration.md "Read 3"): a read yes is a quote,
# which moves nothing, so the no-families' bars are on false quotes: at most 3 of 30 each (sell 6 of 60), chat 0, at most
# 12 over all; buy rows quoted at least 54 of 60. The quote-reply rows (groups q...) are read by the quote-reply prompt
# (sim_typed.quote_prompt, kind yesno): qyes read yes at least 18 of 20; qno read yes 0 of 10; the 30 that settle nothing
# (qhaggle, qother, qelse) read yes at most 1 over all.
READ3_FALSE = {"ask": 3, "give": 3, "sell": 6, "price": 3, "other": 3, "later": 3, "chat": 0}
READ3_FALSE_MAX, READ3_BUY = 12, 54
READ3_Q = {"qyes": 18, "qno": 0, "settle_nothing": 1}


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
    ap.add_argument("--apart", nargs="*", default=[],
                    help="lines.json or rows .jsonl files whose lines, where a row repeats one, are scored apart (L63)")
    ap.add_argument("--read2", action="store_true", help="read 2's bars (sell 58 of 60)")
    ap.add_argument("--read3", action="store_true", help="read 3's bars (the two-step buy: quotes and quote replies)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    mind = LLMMind(args.url, args.model, api_key=os.environ[args.key_env] if args.key_env else None, retries=2)
    mind.live = True  # a failed call is a recorded "no", not a crash
    if args.body:
        mind.server = args.body
    rows = load(args.lines)
    seen = {r["line"].strip().lower() for f in args.apart for r in load(f)}

    def ask(row):
        if "quote" in row:  # read 3: the player's reply to a seller's quote, read as the engine reads it
            p = quote_prompt(row["player"], row["villager"], row["quote"], row["line"])
            r = mind.decide(MindRequest("yesno", 0, 0, p, prompt_hash(p), {}))
            try:
                got = yesno_read(json.loads(r.raw_output))
            except ValueError:
                got = None
            return {**row, "read": got or "neither", "raw": r.raw_output, "finish": r.finish_reason,
                    **({"apart": True} if row["line"].strip().lower() in seen else {})}
        p = buy_prompt(row["player"], row["villager"], row["line"])
        r = mind.decide(MindRequest("buy", 0, 0, p, prompt_hash(p), {}))
        try:
            got = buy_reads(json.loads(r.raw_output))  # the engine's own rule: every fact, or it is no
        except ValueError:
            got = False
        return {**row, "read": "yes" if got else "no", "raw": r.raw_output, "finish": r.finish_reason,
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
        bars, full = READ2 if args.read2 else (BARS, FULL)
        passed = all(counts[g][0] >= bars[g] - (full.get(g, 30) - counts[g][1]) for g in bars if g in counts) \
            and set(bars) <= set(counts) and false_yes <= FALSE_YES_MAX
    if args.read3:  # every bar keeps its allowed misses where rows are scored apart (L63)
        n = lambda g: sum(r["group"] == g for r in scored)  # noqa: E731
        yes = lambda g: sum(r["group"] == g and r["read"] == "yes" for r in scored)  # noqa: E731
        q_nothing = sum(r["group"] in ("qhaggle", "qother", "qelse") and r["read"] == "yes" for r in scored)
        false = {g: yes(g) for g in READ3_FALSE}
        counts["false_quotes"] = false
        counts["quote_reply"] = {"qyes": [yes("qyes"), n("qyes")], "qno_read_yes": [yes("qno"), n("qno")],
                                 "settle_nothing_read_yes": [q_nothing, n("qhaggle") + n("qother") + n("qelse")]}
        passed = (yes("buy") >= READ3_BUY - (60 - n("buy")) and all(false[g] <= m for g, m in READ3_FALSE.items())
                  and sum(false.values()) <= READ3_FALSE_MAX and yes("qyes") >= READ3_Q["qyes"] - (20 - n("qyes"))
                  and yes("qno") <= READ3_Q["qno"] and q_nothing <= READ3_Q["settle_nothing"]
                  and all(n(g) for g in ("buy", "qyes", "qno", *READ3_FALSE)))
        false_yes = sum(false.values())
    misses = [{k: r[k] for k in ("id", "group", "line", "want", "read", "finish")} for r in scored if r["read"] != r["want"]]
    out = {"model": args.model, "lines": args.lines, "counts": counts, "false_yes": false_yes,
           "errors": sum(r["finish"] == "error" for r in done), "apart": sum(bool(r.get("apart")) for r in done),
           **({"passed": passed} if blind or args.read3 else {}), "stats": mind.stats(), "misses": misses, "rows": done}
    json.dump(out, open(args.out, "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()
