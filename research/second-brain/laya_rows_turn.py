"""Rows for Laya's fine-tune from the living harness's `turn` calls: two questions a row, will it speak, and which action.
Usage: python laya_rows_turn.py TIER1_DIR OUT_DIR  (train-turn.jsonl = seed 17, eval-turn.jsonl = seed 18)"""
import json, sys, glob, gzip, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from laya_rows import DESC, section

DESC = {**DESC, "wait": "carry on as you are", "seek": "go find a person to speak with"}
SPEAK = {"type": "choice", "instructions": "Does this villager say something to someone here now?",
         "criteria": {"talk": "says something to a person here", "quiet": "says nothing"}}

def words(s, n):
    w = s.split()
    return " ".join(w[:n])

def state_of(prompt):
    now = prompt[prompt.find("# Now (turn)\n") + 13:]
    now = now[:now.find("\nYour action happens now")] if "\nYour action happens now" in now else now
    body = prompt[prompt.find("\n\n# ") + 2:]
    lines = body.split("\n")
    soul = next((l for l in lines if l.startswith("You are ")), "")
    def sec(head, last=None, n=80):
        s = section(prompt, head)
        if not s: return ""
        ls = [l.lstrip("- ") for l in s.split("\n") if l.strip()]
        if last: ls = ls[-last:]
        return head + ": " + words("; ".join(ls), n)
    parts = [now, sec("What I am waiting for", n=60), sec("How I feel", n=70), sec("My intentions", n=40),
             sec("Today", last=6, n=70), sec("What I've been told", last=3, n=50), sec("Today's plan", n=40),
             sec("Myself (in my own words; I may be wrong)", n=60), (lines[1] if len(lines) > 1 else "") + " " + soul]
    return "\n".join(p for p in parts if p.strip())

if __name__ == "__main__":
    root, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    sets = {"train-turn": [], "eval-turn": []}
    for d in sorted(glob.glob(root + "/*/")):
        fn = d + "calls.jsonl.gz"; run = d.rstrip("/").split("/")[-1]
        if not os.path.exists(fn) or run.split("-")[-1] not in ("s17", "s18"): continue
        for l in gzip.open(fn, "rt"):
            r = json.loads(l)
            if r["kind"] != "turn": continue
            try: o = json.loads(r["raw_output"]) if isinstance(r["raw_output"], str) else r["raw_output"]
            except Exception: continue
            offer = r["view"]["life"].get("offer", [])
            if not isinstance(o, dict) or o.get("action") not in offer: continue
            extra = bool((o.get("note") or "").strip()) or (o.get("wait_for") not in (None, "", "nothing"))
            sets["eval-turn" if run.endswith("-s18") else "train-turn"].append(
                {"id": [run, r["tick"], r["agent"]], "state": state_of(r["prompt"]), "extra": extra,
                 "questions": {"speak": SPEAK, "act": {"type": "choice", "instructions": "What does this villager do now?",
                                                       "criteria": {a: DESC.get(a, a) for a in offer}}},
                 "expected": {"speak": "talk" if (o.get("say") or "").strip() else "quiet", "act": o["action"]}})
    for name, rows in sets.items():
        with open(f"{out}/{name}.jsonl", "w") as f:
            for row in rows: f.write(json.dumps(row) + "\n")
    w = sorted(len(r["state"].split()) for rows in sets.values() for r in rows)
    print(json.dumps({k: len(v) for k, v in sets.items()} | {"state_words_p50": w[len(w) // 2], "p95": w[int(len(w) * .95)], "max": w[-1]}))
