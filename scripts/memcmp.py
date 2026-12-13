"""Blind A9 read. Only ask contacts a provider, once per body and without retries.

    python3 scripts/memcmp.py dump NAME --commit 89d456a SESSION_DIR ...
    python3 scripts/memcmp.py pack NAME
    # Post the printed seal to Steering and obtain the spend card before ask.
    python3 scripts/memcmp.py ask NAME --seal SHA256
    python3 scripts/memcmp.py sheet NAME
    # Rate sheet.json only. Fill better (A/B/same) and both contradiction booleans.
    python3 scripts/memcmp.py score NAME

Private artifacts stay in runs/memcmp/NAME. Keep key.json away from the reader.
"""
import argparse
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from math import comb
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import urllib.request

TOOL = Path(__file__).resolve()
ROOT = TOOL.parents[1]
GROUPS = {"answer": 30, "turn": 10}
ARMS = ("v3", "native")
CAP = Decimal("0.30")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(text):
    return sha256(text.encode()).hexdigest()


def save(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def capture(events):
    """Replay both finished logs and live session prefixes. Never ask a server for a missing reply."""
    from asiimov.minds import ReplayMind, mind_key
    from asiimov.sim import ENGINE_VERSION, Sim

    genesis, last = events[0].data, events[-1]
    require(genesis["engine"] == ENGINE_VERSION, f"engine mismatch: log {genesis['engine']}, checkout {ENGINE_VERSION}")
    rows = {}

    class Capture(ReplayMind):
        def decide(self, req):
            e = self.record.get(mind_key(req.tick, req.agent_id, req.attempt))
            reply = super().decide(req)
            require(digest(req.prompt)[:16] == e.mind["prompt_hash"], f"prompt hash mismatch at event {e.id}")
            rows[e.id] = dict(event=e.id, kind=req.kind, agent=req.agent_id, filed=req.tick, prompt=req.prompt,
                              prompt_hash=req.prompt_hash, sampling=reply.sampling, view=req.view)
            return reply

    minds = [e for e in events if e.mind]
    player = defaultdict(list)
    for e in events:
        if e.origin == "player":
            player[e.tick].append({"kind": e.kind, **e.data})
    pop = genesis["population"]
    world = Sim(genesis["seed"], len(pop["agents"]), Capture(minds), genesis=pop, expected=events, order=genesis["order"])
    if last.kind == "end":
        world.run_until(last.tick, player)
        for act in player[last.tick]:
            world.take(act)
        world.finish()
    elif len(world.events) < len(events):
        world.run_until(last.tick + 1, player)
    require(len(world.events) == len(events) and len(rows) == len(minds), "incomplete replay")
    return [rows[e.id] for e in minds]


def native_prompts(events, rows):
    """Same tick opening as Sim, even across gaps with no requests. Filing may differ from landing order."""
    from asiimov import memory

    pop = events[0].data["population"]
    require(not pop.get("stakes", {}).get("memory", {}).get("records"), "native arm needs a records-off log")
    state = dict(tick=0, agents=[{"name": a["name"]} for a in pop["agents"]], families=pop["families"])
    memory.init_records(state)
    result = {}
    for row in sorted(rows, key=lambda x: x["filed"]):
        while state["tick"] < row["filed"]:
            state["tick"] += 1
            memory.fold_records(state, events, state["tick"])
        slot = memory.recall_slot(state["agents"][row["agent"]], state, events, row["kind"], row["view"])
        prompt = row["prompt"]
        if slot:
            before, sep, after = prompt.rpartition("\n\n# Now (")
            require(sep, f"missing situation at {row['event']}")
            prompt = before + "\n\n" + slot + sep + after
        result[row["event"]] = prompt
    return result


_EARLY_FLY = frozenset({"plan", "reflect", "deliberate"})
_VOICE_FLY = frozenset({"pass", "heard", "plea", "plea_back"})


def _legacy_order(row):
    k = row["kind"]
    return (row["filed"], 0 if k in _EARLY_FLY else 1 if k in _VOICE_FLY else 2, row["event"])


def v3_bodies(events, rows, opens, env):
    """Run the historical renderer with recorded completions. Match 89d456a or post-7019fec call semantics."""
    from asiimov.mind_v3 import MindV3LLMMind, MindV3Memory, _CHARACTER, _SPEECH_KINDS
    from asiimov.minds import MindRequest, recorded_reply
    from asiimov.sim import _parse

    staged = hasattr(MindV3LLMMind, "stage")
    client = MindV3LLMMind("", env["ASIIMOV_LLM_MODEL"], static_prefix=False, echo_window=12, situational_salt=True)
    client.server = json.loads(env["ASIIMOV_LLM_BODY"])
    packed = {}
    correct = total = 0
    require(rows and opens and opens == sorted(opens) and 0 <= opens[0] <= rows[0]["event"] and opens[-1] <= len(events),
            "missing or inconsistent runner opens")
    by_id = {r["event"]: r for r in rows}
    for start, stop in zip(opens, opens[1:] + [len(events)]):
        memories = defaultdict(MindV3Memory)
        pending = [by_id[i] for i in range(start, stop) if i in by_id]
        ordered = sorted(pending, key=lambda r: r["filed"]) if staged else sorted(pending, key=_legacy_order)
        landed = 0
        for row in ordered:
            if staged:
                while landed < len(pending) and events[pending[landed]["event"]].tick < row["filed"]:
                    prior = pending[landed]
                    landed += 1
                    if "mind_v3" not in prior["sampling"]:
                        continue
                    i, tick, kind = prior["agent"], prior["filed"], prior["kind"]
                    if kind in _CHARACTER:
                        memories[i].observe_prompt(i, tick, prior["prompt"], prior["view"])
                    if kind in _SPEECH_KINDS:
                        out = _parse(recorded_reply(events[prior["event"]])) or {}
                        if kind != "turn" or out.get("say_to") != "nobody":
                            memories[i].observe_speech(i, tick, out.get("say" if kind == "turn" else "says"))

            kind, i, eid, sampling = row["kind"], row["agent"], row["event"], row["sampling"]
            if kind not in _CHARACTER and kind not in _SPEECH_KINDS:
                continue
            # Restore into a private copy (post-7019fec) or the active per-agent memory (pre-7019fec).
            client.memory.restore(memories[i].snapshot())
            client.temperature = sampling.get("temperature", 0.7)
            client.top_p = sampling.get("top_p", 0.9)
            req = MindRequest(kind, i, row["filed"], row["prompt"], row["prompt_hash"], row["view"])
            captured = []

            def offline(path, body, _eid=eid, _kind=kind, _captured=captured):
                if _kind in GROUPS:
                    _captured.append(body)
                return {"choices": [{"message": {"content": events[_eid].mind["raw_output"]}, "finish_reason": "stop"}]}

            client.post = offline
            got = client._ask(req).sampling["mind_v3"]
            if not staged:
                memories[i].restore(client.memory.snapshot())
            matched = got == sampling.get("mind_v3")
            total += 1
            correct += matched
            if matched and captured:
                packed[eid] = captured[0]
    require(total and 100 * correct >= 95 * total, f"MindV3 fidelity below 95%: {correct}/{total}")
    return packed, correct, total


def historical(out, commit, op):
    """Isolate imports from the current checkout. The detached tree receives no API credentials."""
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tree = Path(tmp) / "source"
        git = ["git", "-C", str(ROOT), "worktree"]
        subprocess.run([*git, "add", "--quiet", "--detach", str(tree), commit], check=True)
        try:
            subprocess.run([sys.executable, "-I", "-B", str(TOOL), "_historical", op, str(out)], cwd=tree,
                           env={"PATH": os.environ["PATH"]}, check=True)
        finally:
            subprocess.run([*git, "remove", str(tree)], check=True)


def historical_worker(op, out):
    sys.path.insert(0, str(Path.cwd()))
    from asiimov.events import read_jsonl

    for name in read(out / "source.json")["sessions"]:
        folder = out / name
        events = read_jsonl(folder / "events.jsonl")
        if op == "dump":
            rows = capture(events)
            save(folder / "prompts.json", rows)
            print(f"{name} verified {len(rows)} prompt hashes")
        else:
            env = tomllib.loads(Path("deploy/fly/fly.toml").read_text())["env"]
            bodies, hits, total = v3_bodies(events, read(folder / "prompts.json"), read(folder / "opens.json"), env)
            save(folder / "v3.json", bodies)
            print(f"{name} MindV3 fidelity {hits}/{total}")


def dump(out, commit, sessions):
    sha = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--verify", "--end-of-options",
                                   commit + "^{commit}"], text=True).strip()
    names = [s.resolve().name for s in sessions]
    require(len(set(names)) == len(names), "session directory names must be unique")
    out.mkdir(parents=True, mode=0o700)
    save(out / "source.json", dict(commit=sha, sessions=sorted(names)))
    for name, src in zip(names, sessions):
        folder = out / name
        folder.mkdir()
        (folder / "events.jsonl").write_bytes((src / "events.jsonl").read_bytes())
        with (src / "runner.jsonl").open() as f:
            save(folder / "opens.json", [x["n_events"] for x in map(json.loads, f) if x["kind"] == "open"])
    historical(out, sha, "dump")


def select(candidates):
    points = []
    for kind, n in GROUPS.items():
        keys = sorted((key for key, row in candidates.items() if row["kind"] == kind), key=digest)
        require(len(keys) >= n, f"need {n} {kind} points, found {len(keys)}")
        points.extend(keys[:n])
    return points


def seal(out):
    files = [TOOL, *(out / f"{name}.json" for name in ("source", "points", *ARMS))]
    return digest("".join(sha256(path.read_bytes()).hexdigest() for path in files))


def pack(out):
    from asiimov.events import read_jsonl

    source = read(out / "source.json")
    require(not (out / "SEAL").exists() and not (out / "replies.jsonl").exists(), "read already sealed or asked")
    historical(out, source["commit"], "pack")
    candidates = {}
    for session in source["sessions"]:
        folder = out / session
        events = read_jsonl(folder / "events.jsonl")
        rows = read(folder / "prompts.json")
        v3 = read(folder / "v3.json")
        native = native_prompts(events, rows)
        for row in rows:
            if row["kind"] in GROUPS:
                eid = row["event"]
                if str(eid) not in v3:
                    continue
                body = v3[str(eid)]
                candidates[f"{session}/{eid}"] = dict(kind=row["kind"], prompt=row["prompt"], v3=body,
                    native={**body, "messages": [{"role": "user", "content": native[eid]}]})
    points = select(candidates)
    save(out / "points.json", {p: {k: candidates[p][k] for k in ("kind", "prompt")} for p in points})
    for arm in ARMS:
        save(out / f"{arm}.json", {p: candidates[p][arm] for p in points})
    stamp = seal(out)
    (out / "SEAL").write_text(stamp + "\n")
    print(f"SEAL {stamp}")


def verified(out):
    stamp = (out / "SEAL").read_text().strip()
    require(stamp == seal(out), "tool, points or packs differ from SEAL")
    return stamp


def ask(out, approved):
    """One paid pass. Reserve a conservative byte-based bound before sending, then require reported costs."""
    from asiimov.ablate import prices

    require(verified(out) == approved, "wrong seal")
    key = os.environ.get("OPENROUTER_API_KEY")
    require(key and key.isascii() and key.isprintable(), "a valid OPENROUTER_API_KEY is required")
    require(not (out / "replies.jsonl").exists(), "refusing to repeat a paid read")
    packs = {arm: read(out / f"{arm}.json") for arm in ARMS}
    calls = [(p, arm, packs[arm][p]) for p in read(out / "points.json") for arm in ARMS]
    require(len(calls) == 80, "expected 80 calls")
    rates = prices({"api": "openrouter"})
    spent = Decimal(0)
    with (out / "replies.jsonl").open("x") as f:
        for point, arm, body in calls:
            inp, gen = (Decimal(str(n)) for n in rates[body["model"]])
            data = json.dumps(body).encode()
            require(inp.is_finite() and gen.is_finite() and inp > 0 and gen > 0 and body["max_tokens"] > 0,
                    "missing price or token limit")
            reserve = (len(data) + 512) * inp + body["max_tokens"] * gen
            require(spent + reserve <= CAP, "next call risks exceeding $0.30")
            req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data,
                                         {"Content-Type": "application/json"})
            req.add_unredirected_header("Authorization", "Bearer " + key)
            try:
                with urllib.request.urlopen(req, timeout=120) as response:
                    reply = json.load(response)
            except (OSError, ValueError):
                raise ValueError(f"provider request failed for {point}/{arm}, stopping without retry") from None
            require(key not in json.dumps(reply), "credential in response")
            f.write(json.dumps(dict(point=point, arm=arm, reply=reply)) + "\n")
            f.flush()
            cost = Decimal(str(reply["usage"]["cost"]))
            require(cost.is_finite() and 0 <= cost <= reserve, "provider cost outside reserve")
            spent += cost
    print(f"80 calls, USD {spent}")


def threshold(n):
    return next(k for k in range(n + 2) if 20 * sum(comb(n, i) for i in range(k, n + 1)) <= 2 ** n)


def blind(out):
    stamp = verified(out)
    points = read(out / "points.json")
    with (out / "replies.jsonl").open() as f:
        replies = {}
        for x in map(json.loads, f):
            pair = x["point"], x["arm"]
            require(pair not in replies, "duplicate reply")
            replies[pair] = x["reply"]["choices"][0]["message"]["content"]
    require(set(replies) == {(p, arm) for p in points for arm in ARMS}, "incomplete or extra replies")
    sheet, key = [], {}
    for point, item in points.items():
        arms = ARMS if int(digest(stamp + point), 16) % 2 == 0 else ARMS[::-1]
        key[point] = dict(zip("AB", arms))
        sections = item["prompt"].split("\n\n")
        now = next(s for s in reversed(sections) if s.startswith("# Now ("))
        ledger = [s for s in sections if s.startswith(("# My promises\n", "# How I feel\n"))]
        sheet.append(dict(point=point, now=now, ledger=ledger, A=replies[point, arms[0]], B=replies[point, arms[1]],
                          better=None, contradicts_A=None, contradicts_B=None))
    return sheet, key


def score(sheet, key):
    require(len(sheet) == len(key) and {r["point"] for r in sheet} == set(key), "missing or duplicate points")
    wins = dict.fromkeys(ARMS, 0)
    contradictions = dict.fromkeys(ARMS, 0)
    for row in sheet:
        arms = key[row["point"]]
        better = row["better"]
        require(better in ("A", "B", "same"), "mark A, B or same for every point")
        if better != "same":
            wins[arms[better]] += 1
        for label, arm in arms.items():
            mark = row["contradicts_" + label]
            require(type(mark) is bool, "mark both ledger contradictions true or false")
            contradictions[arm] += mark
    n = sum(wins.values())
    k = threshold(n)
    clear = wins["v3"] >= k
    return dict(n=n, k=k, wins=wins, contradictions=contradictions, mind_v3_clearly_wins=clear,
                switch_allowed=not clear and contradictions["native"] <= contradictions["v3"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd in ("dump", "pack", "ask", "sheet", "score"):
        sub = commands.add_parser(cmd)
        sub.add_argument("name")
        if cmd == "dump":
            sub.add_argument("--commit", required=True)
            sub.add_argument("sessions", nargs="+", type=Path)
        if cmd == "ask":
            sub.add_argument("--seal", required=True)
    args = parser.parse_args(argv)
    require(args.name and Path(args.name).name == args.name and args.name != "..", "use a single run name")
    out = ROOT / "runs" / "memcmp" / args.name
    if args.command == "dump":
        dump(out, args.commit, args.sessions)
    elif args.command == "pack":
        pack(out)
    elif args.command == "ask":
        ask(out, args.seal)
    else:
        sheet, key = blind(out)
        if args.command == "sheet":
            save(out / "key.json", key)
            save(out / "sheet.json", sheet)
        else:
            marks = read(out / "sheet.json")
            require(key == read(out / "key.json"), "key changed")
            require([{**row, "better": None, "contradicts_A": None, "contradicts_B": None}
                     for row in marks] == sheet, "sheet content changed")
            print(json.dumps(score(marks, key), indent=2))


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["_historical"]:
            historical_worker(sys.argv[2], Path(sys.argv[3]))
        else:
            sys.path.insert(0, str(ROOT))
            main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from None
