"""Rows for Laya's fine-tune (laya.train.finetune): {state, questions, expected} from captured `deliberate` calls.
The state is the prompt's own facts, shortest and most decisive first, because Laya cuts a long state at its end.
The question's options are the actions the engine offered on that call.
Usage: python laya_rows.py DATA_DIR OUT_DIR   (writes train.jsonl = seed 17 + choose-1 worlds, eval.jsonl = seed 18)
"""
import json, sys, glob, re, os

DESC = {"go_market": "go to the market for food", "buy_food": "buy food here at the market",
        "ask_kin": "ask family here for food", "ask_food": "ask someone here for food",
        "buy_from": "offer someone here coin for food", "steal": "take food from someone here",
        "give_food": "give someone food", "give_coin": "give someone coin", "seek": "find a person and talk",
        "avoid": "keep away from someone", "work": "go to work", "socialize": "spend hours with others",
        "home": "go home", "rest": "rest for hours", "explore": "explore for hours", "wait": "do nothing for now"}
INSTR = "What does this villager do now?"

def section(text, head):
    i = text.find("# " + head + "\n")
    if i < 0: return ""
    j = text.find("\n# ", i + 1)
    return text[i + len(head) + 3: j if j > 0 else len(text)].strip()

def state_of(prompt):
    now = prompt[prompt.find("# Now (deliberate)\n") + 19:]
    now = now[:now.find(" Your action happens now")] if " Your action happens now" in now else now
    def cap(m):  # a long list of who is here: keep the first 8
        people = m.group(1).split(", ")
        return "Here: " + ", ".join(people[:8]) + (f" and {len(people) - 8} others" if len(people) > 8 else "") + "."
    now = re.sub(r"Here: ((?:#\d+ \(\w+\)(?:, )?)+)\.", cap, now)
    body = prompt[prompt.find("\n\n# ") + 2:]  # past the fixed "# How you act" block
    name = re.search(r"^# (.+)\n(.+)\n", body, re.M)
    soul = re.search(r"^You are (.+)$", body, re.M)
    today = section(prompt, "Today").split("\n")[-6:]
    parts = [now, "Intentions: " + section(prompt, "My intentions").replace("\n", " ") if section(prompt, "My intentions") else "",
             "Today: " + "; ".join(l.lstrip("- ") for l in today if l),
             "Plan: " + "; ".join(l.lstrip("- ") for l in section(prompt, "Today's plan").split("\n") if l),
             (name.group(2) if name else "") + " " + (soul.group(0) if soul else "")]
    return "\n".join(p for p in parts if p.strip())

def row_of(r, run):
    try: o = json.loads(r["raw_output"])
    except Exception: return None
    offer = r["view"].get("offer", [])
    if o.get("action") not in offer: return None
    return {"id": [run, r["tick"], r["agent"]], "state": state_of(r["prompt"]),
            "questions": {"act": {"type": "choice", "instructions": INSTR, "criteria": {a: DESC.get(a, a) for a in offer}}},
            "expected": {"act": o["action"]}}

if __name__ == "__main__":
    data, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    tr, ev = [], []
    for fn in sorted(glob.glob(data + "/*.jsonl")):
        run = fn.split("/")[-1][:-6]
        for l in open(fn):
            r = json.loads(l)
            if r["kind"] != "deliberate": continue
            row = row_of(r, run)
            if row is None: continue
            (ev if run.endswith("-s18") else tr).append(row)
    for name, rows in (("train", tr), ("eval", ev)):
        with open(f"{out}/{name}.jsonl", "w") as f:
            for row in rows: f.write(json.dumps(row) + "\n")
    w = sorted(len(r["state"].split()) for r in tr + ev)
    print(json.dumps({"train": len(tr), "eval": len(ev), "state_words_p50": w[len(w) // 2], "p95": w[int(len(w) * .95)], "max": w[-1]}))
