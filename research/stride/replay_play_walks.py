"""stride-1, Steering's bar (plan/stride-1-steering.md, 2026-12-10 16:28Z): a play world's own walks under a stride.

    PYTHONPATH=CHECKOUT python research/stride/replay_play_walks.py RUN_DIR [STRIDE]

RUN_DIR holds a live world's events.jsonl and runner.jsonl. Each walk's tile (`to`) is the play's own, and its real
time is the moment the server received it (runner.jsonl: `received.wall`, found through `applied.event`). The engine's
rule for a stamped walk (Movement._walk: step_toward, STRIDE tiles a real second, a second's walking kept) is applied
to them in order, and each walk is counted as cut short where the body ends off the tile it named. Where the play's
log shows the body somewhere its last walk didn't leave it (its own day moved it), the body starts from the log's
`from`; what it had kept is left as it was. $0, no model, the world is not re-run.

One limit, which the output shows: the tiles a client sent are where the play's screen had the body. After the old
engine had drawn it back, the next walk names tiles near where the old engine had it, which can be many tiles from
where an engine that followed would have had it; such walks count as cut short until the body catches up."""
import collections
import json
import sys

from asiimov.worldmap import step_toward


def main(run_dir: str, stride: int = 12) -> None:
    evs = [json.loads(l) for l in open(f"{run_dir}/events.jsonl")]
    side = [json.loads(l) for l in open(f"{run_dir}/runner.jsonl")]
    received = {d["id"]: d["wall"] for d in side if d["kind"] == "received"}
    intent = {d["event"]: d["id"] for d in side if d["kind"] == "applied"}
    acts = {e["id"]: e for e in evs if e["kind"] == "act" and e["data"].get("action") == "walk"}
    tpd = evs[0]["data"].get("ticks_per_day", 144)
    total, short, was_short = collections.Counter(), collections.Counter(), collections.Counter()
    pos = then = last_log = None
    kept, worst, rows = stride * 1000, 0, []
    for m in evs:
        if m["kind"] != "moved":
            continue
        a = acts[m["parents"][0]]
        w = int(received[intent[a["id"]]] * 1000)
        frm, to, day = m["data"]["from"], a["data"]["to"], m["tick"] // tpd + 1
        if pos is None or frm != last_log:
            pos = list(frm)
        kept = min(kept + stride * max(0, w - (w if then is None else then)), stride * 1000)
        new = step_toward(pos, to, kept // 1000)
        kept -= 1000 * (abs(new[0] - pos[0]) + abs(new[1] - pos[1]))
        gap = abs(to[0] - new[0]) + abs(to[1] - new[1])
        if gap:
            rows.append({"day": day, "tick": m["tick"], "ms_since_last_walk": None if then is None else w - then,
                         "from": pos, "to": to, "got": new, "behind": gap})
        pos, then, last_log = new, w, m["data"]["pos"]
        total[day] += 1
        short[day] += gap > 0
        was_short[day] += m["data"]["pos"] != to
        worst = max(worst, gap)
    print(json.dumps({"stride": stride, "walks_by_day": dict(total), "cut_short_in_the_play": dict(was_short),
                      "cut_short_under_the_stride": dict(short), "farthest_behind_tiles": worst, "short": rows}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12)
