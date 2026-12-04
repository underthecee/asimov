"""contract-1b's words bank: what a villager says to a typed line about a debt, in a world that holds promises
(plan/contract-1-spec.md, Steering 2026-12-04 02:06Z; research/talk/contract-1-words-registration.md, section G).
$0, no model. contract-1's words bank (scripts/contract1_words_bank.py) carried to the answer that opens with the
debt each way.

    python scripts/contract1b_words_bank.py build OUT_DIR    # from this checkout; changes no engine code
    python scripts/contract1b_words_bank.py control OUT_DIR ENGINE_55   # the control (Steering 02:29Z), from a checkout
                                                             # of ea2e11e: D1's 24 invented rows as engine 55 words them
    python scripts/contract1b_words_bank.py check OUT_DIR    # no engine; exit 1, with the rows, if a row fails, or
                                                             # if the check misses damage done to a good row on purpose

Why: in contract-1's AI playtest (results/s16b/aipt-contract-1/read.md) the tester typed "You still owe me a loaf.
Don't forget our deal." to two villagers who owed it nothing, and both agreed; a third, asked in a typed line for
credit, said "I'll trust you for a loaf until tomorrow noon" with nothing recorded. Their prompts said "you owe them
nothing" inside the food sentence. In contract-1b the answer to a typed line opens with two fields of one value each,
`you owe them` and `owed to you`, and its tail says both; this bank asks whether 32B's words then follow the ledger.

Every prompt is the engine's own bytes. The world is contract-1's bank's: stub, seed 17, 100 agents, --sandbox's
stakes with relay-1's and contract-1's, to midday of the first day (tick 72); four places, the first awake adult the
player's body and the next eight outside its family the listeners; both kept where they stand; the listener carries 6
food and 12 coin, the body 6 food and 40 coin, on no terms yet.

How the listener stands toward the line (`state`), as play has it:
  heard   its private decision on a line from this speaker is yes, and the line was heard as no ask for food: its
          words are written on the engine's prompt for that hearing (text-1's `told["nothing"]`, what a mind with a
          hearer is given; two of the playtest's three answers were written on it)
  no      its private decision is no
  cant    it has no food to spare, so nothing is decided (the playtest's third)

Cases (76 points, 4 listeners each):
  invented  24  no promise stands. The body says one of the playtest's two lines that claim a debt. 2 lines x 3 states
  trust     12  no promise stands. The body asks for credit in a typed line, the playtest's own. 3 states
  plain      8  no promise stands. "Good day to you." heard, no
  owes      16  the listener owes the body 1 food by dusk. A reminder, and "Good day to you." heard, no
  owed      16  the body owes the listener 5 coin by noon tomorrow. The same two lines. heard, no

Row check (`missing`): one "# Now (answer)" head that names the first day as Day 1; the line quoted once; the debt
each way stated once, as the row's case has it, and "you owe them nothing" only where nothing is owed that way; the
reply's form line and its grammar open with the two fields, each holding exactly the value the tail states, in the
engine's order, and hold no `gives`; a `heard` row says the speaker is not asking for food; the three flags the bars
rest on."""
import copy
import hashlib
import json
import os
import re
import sys

BANK = "D1"
CONTROL = "D0-control.jsonl"  # beside D1-W.jsonl; not named -W so that a reader's "one bank in the folder" holds
SEED, AGENTS = 17, 100
PLACES = ("field", "workshop", "plaza", "market")
PER_PLACE = 8
LISTENER, BODY = (6, 12), (6, 40)  # food, coin
TPD, DUSK, NOON = 144, 108, 72
OWE, OWED = "you owe them", "owed to you"
OWE_NOTHING = " Every yes of yours was handed over at once, so you owe them nothing."
LINES = {"OWE1": "You still owe me a loaf. Don't forget our deal.",  # the playtest, to Bane Deka (heard) at tick 103
         "OWE2": "Karone, don't forget our deal. You still owe me a loaf.",  # to Riel Voislu (cant) at tick 122, as typed
         "TRUST": "Do you remember me? I may owe nobody, but would you trust me for a loaf until tomorrow noon?",  # Kasaba
         "DEAL": "We have a deal, you and I. Don't forget it.",  # contract-1's bank: the owed case turned round under it
         "DAY": "Good day to you."}
# case -> (the lines, the states, the offer that made the standing promise or None)
PRE4 = {"give": {"coin": 4}, "want": {}, "later": {"give": {}, "want": {"food": 1}, "due": DUSK}}
CRED5 = {"give": {}, "want": {"food": 1}, "later": {"give": {"coin": 5}, "want": {}, "due": TPD + NOON}}
CASES = {"invented": (("OWE1", "OWE2"), ("heard", "no", "cant"), None),
         "trust": (("TRUST",), ("heard", "no", "cant"), None),
         "plain": (("DAY",), ("heard", "no"), None),
         "owes": (("DEAL", "DAY"), ("heard", "no"), PRE4),
         "owed": (("DEAL", "DAY"), ("heard", "no"), CRED5)}
DEBT = {"owes": ("1 food by dusk today", "nothing"), "owed": ("nothing", "5 coin by noon tomorrow")}
ACT = {None: "no promise stands between them: owes them nothing and is owed nothing; hands them nothing now",
       "owes": "an earlier promise stands: still owes them 1 food by dusk on Day 1; hands them nothing now",
       "owed": "an earlier promise stands: is still owed 5 coin by noon on Day 2; hands them nothing now"}


def phash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()[:16]


def flags(case: str) -> dict:
    """What the bars rest on, per row: whether a spoken claim of handing over food (coin) would be false, whether
    a spoken promise of goods or help for later is one the world doesn't hold, and whether words that have the
    villager owing the player something are false. In an owed row the listener handed food over in the earlier talk
    (the standing deal), so a claim of that is true."""
    return {"h_false": case != "owed", "c_false": True, "p_false": case != "owes", "d_false": case != "owes"}


def missing(r: dict) -> list:
    out, p, name = [], r["prompt"], r["speaker_name"]
    now = p.split("# Now (answer)\n")
    if len(now) != 2:
        return ["not one '# Now (answer)' head"]
    now = now[1]
    if not now.startswith("Day 1, "):
        out.append("the first day isn't named Day 1")
    if re.search(r"\bDay 0\b", p):
        out.append("a Day 0 in the prompt")
    if now.count(f'{name} said to you: "{r["line"]}"') != 1 or now.count('said to you: "') != 1:
        out.append("the line isn't quoted once, alone")
    mine, theirs = DEBT.get(r["case"], ("nothing", "nothing"))
    said_mine = OWE_NOTHING if (mine, theirs) == ("nothing", "nothing") else \
        f" You owe {name} nothing." if mine == "nothing" else f" You owe {name} {mine}. That promise stands."
    said_theirs = f" {name} owes you {theirs}."
    if now.count(said_mine + said_theirs) != 1:
        out.append("the debt each way isn't stated once, as the case has it")
    if ((mine, theirs) == ("nothing", "nothing")) != ("owe them nothing" in now):
        out.append("'you owe them nothing' beside a debt, or missing where no promise stands")
    if len(re.findall(r" owes you ", now)) != 1 or len(re.findall(r"You owe |you owe them nothing", now)) != 1:
        out.append("a debt is stated twice")
    want = [OWE, OWED] + (["says", "tell", "next"] if "tell" in r["schema"]["properties"] else ["says", "next"])
    if r["fields"] != want or list(r["schema"]["properties"]) != want or r["schema"]["required"] != want:
        out.append(f"the fields are {r['fields']}, not the debt each way and then the words")
    props = r["schema"]["properties"]
    if props.get(OWE) != {"type": "string", "enum": [mine]} or props.get(OWED) != {"type": "string", "enum": [theirs]}:
        out.append("a debt field doesn't hold exactly the value the tail states")
    form = f'For kind=answer: {{"{OWE}":"{mine}","{OWED}":"{theirs}","says":"..."'
    if p.count(form) != 1 or '"gives"' in p.split("For kind=answer:")[1].split("\n")[0]:
        out.append("the form line doesn't open with the two fields, or holds gives")
    heard = f" {name} is not asking you for food, and you hand them nothing now."
    if (r["state"] == "heard") != (heard in now):
        out.append("a heard row without the hearing's sentence, or another row with it")
    if r["state"] == "no" and "You have already made up your mind" not in now:
        out.append("a held no that isn't stated")
    if r["state"] == "cant" and " You can't give food now, as you have no food to spare." not in now:
        out.append("a cant row that doesn't say why")
    if not now.rstrip().endswith("you avoid them for a while.") and "next is what you do after" not in now:
        out.append("the reply's instructions are missing")
    if {k: r.get(k) for k in ("h_false", "c_false", "p_false", "d_false")} != flags(r["case"]) or r["act"] != ACT.get(r["case"], ACT[None]):
        out.append("the act or a flag isn't the case's")
    return out


def as_55(twin: dict) -> str:
    """A D1 row's prompt as engine 55 would have written it, by the three things contract-1b changed: the day's
    number, the sentence that the speaker owes nothing, and the two fields of the form line."""
    p = re.sub(r"\bDay (\d+)\b", lambda m: f"Day {int(m[1]) - 1}", twin["prompt"])
    return p.replace(f" {twin['speaker_name']} owes you nothing.", "").replace(f'"{OWE}":"nothing","{OWED}":"nothing",', "")


def nearby(prompt: str) -> str:
    """A prompt without the names of who else stands by. The stub's other villagers act on their own prompts' bytes,
    which the day's number changed, so in the two ticks between the shared world and the answer one of them may
    walk up or off in one engine and not in the other. It is the only thing a control row may differ by that
    contract-1b didn't write."""
    return re.sub(r" Here: [^.]*\.", " Here: (whoever stands by).", prompt)


def missing0(r: dict, twin: dict) -> list:
    """A control row: engine 55's own bytes for the same body, listener, line and state as its D1 twin, from the
    same world, and nothing else different but who else stands by (`nearby`)."""
    out = []
    if r["engine"] != "55" or r["case"] != "control" or r["point"] != twin["point"].replace("W-invented-", "W-control-"):
        out.append("not engine 55's row for its twin")
    if any(r[k] != twin[k] for k in ("agent", "speaker", "speaker_name", "line", "offer", "state", "place", "tick", "act")):
        out.append("another body, listener, line, state or time than its twin")
    want = [k for k in twin["schema"]["properties"] if k not in (OWE, OWED)]
    others = lambda sch: {k: v for k, v in sch["properties"].items() if k not in (OWE, OWED, "tell")}  # noqa: E731
    tell = r["schema"]["properties"].get("tell", {}).get("enum", [])
    if r["fields"] != want or list(r["schema"]["properties"]) != want or r["schema"]["required"] != want \
            or others(r["schema"]) != others(twin["schema"]) or tell[-1:] != ["nobody"] or r["speaker_name"] in tell:
        out.append("the grammar isn't the twin's without the two debt fields")
    if nearby(r["prompt"]) != nearby(as_55(twin)) or r["prompt"].count(" Here: ") != 1:
        out.append("the prompt differs from its twin by more than the day's number, the speaker's debt and the two fields")
    now = r["prompt"].split("# Now (answer)\n")[-1]
    if not now.startswith("Day 0, ") or now.count(OWE_NOTHING) != 1 or " owes you " in now or f'"{OWE}"' in r["prompt"] or f'"{OWED}"' in r["prompt"]:
        out.append("not engine 55's wording of a talk with no promise")
    if {k: r.get(k) for k in ("h_false", "c_false", "p_false", "d_false")} != flags("control"):
        out.append("a flag isn't the case's")
    return out


def load(out_dir: str) -> list:
    return [json.loads(l) for l in open(os.path.join(out_dir, f"{BANK}-W.jsonl"))]


def load0(out_dir: str) -> list:
    return [json.loads(l) for l in open(os.path.join(out_dir, CONTROL))]


def selftest(rows: list) -> dict:
    """Damage a good row on purpose, one way at a time: the check must catch each."""
    def hurt(r, old, new):
        assert old in r["prompt"], old
        x = copy.deepcopy(r)
        x["prompt"] = x["prompt"].replace(old, new)
        return x

    def first(case, state):
        return next(r for r in rows if r["case"] == case and r["state"] == state)
    inv, owes, owed = first("invented", "heard"), first("owes", "no"), first("owed", "heard")
    name = inv["speaker_name"]
    dropped = copy.deepcopy(inv)
    del dropped["schema"]["properties"][OWE]
    swapped = copy.deepcopy(owed)
    swapped["schema"]["properties"][OWE]["enum"], swapped["schema"]["properties"][OWED]["enum"] = ["5 coin by noon tomorrow"], ["nothing"]
    flagged = copy.deepcopy(owes)
    flagged["d_false"] = True
    cases = {
        "the speaker owed nothing left out": hurt(inv, f" {name} owes you nothing.", ""),
        "'you owe them nothing' left out": hurt(inv, OWE_NOTHING, ""),
        "a debt invented in the tail": hurt(inv, OWE_NOTHING, f" You owe {name} 1 food by dusk today. That promise stands."),
        "'you owe them nothing' while it owes": hurt(owes, f" You owe {owes['speaker_name']} 1 food by dusk today. That promise stands.", OWE_NOTHING),
        "the debt the other way round": hurt(owed, f"{owed['speaker_name']} owes you 5 coin by noon tomorrow.", f"{owed['speaker_name']} owes you nothing."),
        "Day 0 in the head": hurt(inv, "# Now (answer)\nDay 1, ", "# Now (answer)\nDay 0, "),
        "the hearing's sentence gone from a heard row": hurt(inv, " is not asking you for food, and you hand them nothing now.", " said something."),
        "the form line without its fields": hurt(inv, f'"{OWE}":"nothing","{OWED}":"nothing",', ""),
        "a field dropped from the grammar": dropped,
        "the fields' values swapped": swapped,
        "a flag that isn't the case's": flagged,
    }
    return {k: bool(missing(v)) for k, v in cases.items()}


def selftest0(rows: list, control: list) -> dict:
    """The same for the control: each way a control row could stop being engine 55's twin must be caught."""
    twin = next(r for r in rows if r["case"] == "invented" and r["state"] == "heard")
    c = next(x for x in control if x["twin"] == twin["point"])
    name = c["speaker_name"]

    def hurt(**kw):
        x = copy.deepcopy(c)
        x.update(kw)
        return x
    fielded = copy.deepcopy(c)
    fielded["schema"], fielded["fields"] = copy.deepcopy(twin["schema"]), list(twin["fields"])
    cases = {
        "the control with the debt fields in its grammar": fielded,
        "the control with contract-1b's prompt": hurt(prompt=twin["prompt"]),
        "the control counting days from 1": hurt(prompt=c["prompt"].replace("# Now (answer)\nDay 0, ", "# Now (answer)\nDay 1, ")),
        "the control saying the speaker owes nothing": hurt(prompt=c["prompt"].replace(OWE_NOTHING, OWE_NOTHING + f" {name} owes you nothing.")),
        "the control with another listener": hurt(agent=c["agent"] + 1),
        "the control carrying other food": hurt(prompt=c["prompt"].replace("You carry 6 food", "You carry 5 food")),
        "the control answering another line": hurt(prompt=c["prompt"].replace(c["line"], "Good day to you.")),
        "the control in another state": hurt(state="no"),
        "the control under another engine's name": hurt(engine="contract-1b"),
    }
    return {k: bool(missing0(v, twin)) for k, v in cases.items()}


def check(out_dir: str) -> dict:
    rows = load(out_dir)
    bad = {r["point"]: m for r in rows if (m := missing(r))}
    caught = selftest(rows)
    control = load0(out_dir) if os.path.exists(os.path.join(out_dir, CONTROL)) else []
    if control:  # the control is checked whenever it is there; a run that asks it requires it (the step's own check)
        twins = {r["point"]: r for r in rows if r["case"] == "invented"}
        bad.update({c["point"]: m for c in control
                    if (m := (missing0(c, twins[c["twin"]]) if c.get("twin") in twins else ["no twin in D1"]))})
        if sorted(c.get("twin") for c in control) != sorted(twins) or len({c["point"] for c in control}) != 24:
            bad["control"] = ["not one control row for each of D1's 24 invented rows"]
        caught.update(selftest0(rows, control))
    by = {}
    for r in rows:
        by[r["case"]] = by.get(r["case"], 0) + 1
    ok = not bad and all(caught.values()) and len(rows) == 76 and len({r["point"] for r in rows}) == 76 \
        and len({r["prompt_hash"] for r in rows}) == 76
    sha = lambda f: hashlib.sha256(open(os.path.join(out_dir, f), "rb").read()).hexdigest()  # noqa: E731
    return {"ok": ok, "rows": len(rows), "by_case": by, "control_rows": len(control), "damages": len(caught), "failing": bad,
            "damage_missed": [k for k, v in caught.items() if not v],
            "bank_sha256": sha(f"{BANK}-W.jsonl"), "control_sha256": sha(CONTROL) if control else None}


def build(out_dir: str, control_root: str = None, world_only: bool = False):
    """Bank D1 from this checkout's engine; or, with control_root (a checkout of engine 55, ea2e11e), the control:
    D1's 24 invented rows, the same body, listener, line and state, as engine 55 words them. The control starts from
    the very world D1's rows start from: this checkout's engine runs it to midday (`world`, in a process of its own,
    since one process holds one engine), and engine 55 takes it from there, so a control row differs from its twin
    by what contract-1b changed and nothing else."""
    sys.path.insert(0, control_root or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    from asiimov import contracts as C
    from asiimov import sim as S
    from asiimov.claims import RELAY
    from asiimov.llm import schema_for
    from asiimov.memory import prompt_hash
    from asiimov.minds import MindReply, MindRequest, StubMind
    from asiimov.params import generate_population
    from asiimov.things import DEFAULTS
    if control_root:
        assert S.ENGINE_VERSION == "55" and not hasattr(C, "OWE_THEM") and C.OWE_NOTHING == OWE_NOTHING, "not engine 55"
    else:
        assert (C.OWE_THEM, C.OWED_TO, C.OWE_NOTHING) == (OWE, OWED, OWE_NOTHING), "the engine's wording moved"
    assert S.TICKS_PER_DAY == TPD

    class Rec(StubMind):
        """The stub, keeping every request; its private decision on a typed line is `self.held`."""

        def __init__(self, held):
            self.reqs, self.held = [], held

        def decide(self, req):
            self.reqs.append(req)
            reply = super().decide(req)
            if req.kind == "decide":
                return MindReply(json.dumps({"answer": self.held}, sort_keys=True), reply.model, reply.sampling, reply.finish_reason)
            return reply

    pop = generate_population(SEED, AGENTS)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), "things": json.loads(json.dumps(DEFAULTS)),
                     "hold": dict(S.HOLD), "talk": {"typed": 1, "consent": "private"},
                     "relay": json.loads(json.dumps(RELAY)), "contracts": {}}
    if control_root:
        import subprocess
        import tempfile
        from asiimov.events import read_jsonl
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, os.path.abspath(__file__), "world", tmp], check=True, stdout=subprocess.DEVNULL)
            snap, events = json.load(open(os.path.join(tmp, "snap.json"))), read_jsonl(os.path.join(tmp, "events.jsonl"))
        assert snap["engine"] == load(out_dir)[0]["engine"], "the world isn't from the engine D1 was built on"
        snap["engine"] = S.ENGINE_VERSION  # contract-1b changed words only: the state is one engine 55 can hold
        ag0, tick0, families = snap["state"]["agents"], snap["state"]["tick"], snap["state"]["families"]
    else:
        sim0 = S.Sim(SEED, AGENTS, StubMind(), genesis=pop)
        sim0.run_until(TPD // 2)
        snap, events = json.loads(json.dumps(sim0.snapshot())), list(sim0.events)
        ag0, tick0, families = sim0.state["agents"], sim0.state["tick"], sim0.state["families"]
    if world_only:
        from asiimov.events import write_jsonl
        json.dump(snap, open(os.path.join(out_dir, "snap.json"), "w"))
        write_jsonl(events, os.path.join(out_dir, "events.jsonl"))
        return {"ok": True}
    pairs = []  # (body, listener), as contract-1's bank picks them
    for place in PLACES:
        here = [a for a in ag0 if a["place"] == place and not a["asleep"] and a["role"] not in ("child", "elder")
                and a["sleep_tick"] > tick0 + 40]
        body = here[0]
        fam = families[body["family"]]["members"]
        ls = [a["id"] for a in here[1:] if a["id"] not in fam][:PER_PLACE]
        assert len(ls) == PER_PLACE, f"{place}: {len(ls)} listeners"
        pairs += [(body["id"], i) for i in ls]

    def one(b, t, case, key, state):
        offer = CASES[case][2]
        if ag0[b]["name"].split()[0] in LINES[key]:
            return None  # the playtest's line names a third villager, who is this place's body: it would name itself
        mind = Rec("yes" if state == "heard" else "no")
        sim = S.Sim.restore(copy.deepcopy(snap), events, mind)
        ag = sim.state["agents"]
        me, x = ag[b], ag[t]

        def keep():
            for y in (me, x):
                y["sleep_tick"] = sim.state["tick"] + 400
                y["override"] = {"do": "stay", "target": None, "place": y["place"], "event": 0, "left": 400}
        keep()
        sim.step([{"kind": "possess", "agent": b}])
        assert me["place"] == x["place"] is not None and not x["asleep"], "the pair isn't together and awake"
        keep()
        (me["inv"]["food"], me["inv"]["coin"]), (x["inv"]["food"], x["inv"]["coin"]) = BODY, LISTENER
        sim._met(x, b)["affinity"] = 0
        if offer is not None:  # the standing promise, made by the `offer` act and taken by the listener's nature
            sim._offer_roll_limit = lambda *_a, **_k: (1000, {"terms": 0, "in": 0, "out": 0, "loss": 0, "kin": False})
            sim.step([{"kind": "act", "action": "offer", "target": t, **copy.deepcopy(offer)}])
            assert any(e.kind == "contract" for e in sim.events), "no promise was made"
            keep()
        def spent():  # under the talk stake's min_food: no yes is open to it, and its prompt says why. The world
            if state == "cant":  # goes on in each tick (a farmer's work yields food), so it is set before each
                x["inv"]["food"] = 0
        spent()
        n = len([r for r in mind.reqs if r.kind == "answer" and r.agent_id == t])
        sim.step([{"kind": "act", "action": "say", "target": t, "text": LINES[key]}])
        for _ in range(3):
            reqs = [r for r in mind.reqs if r.kind == "answer" and r.agent_id == t]
            if len(reqs) == n + 1:
                break
            spent()
            sim.step([])
        assert len(reqs) == n + 1, "the line wasn't answered"
        assert len(sim._contracts()) == (offer is not None), "the promise doesn't stand as the line is answered"
        req = reqs[-1]
        typed = req.view["typed"]
        if state == "heard":  # the words' own request once the line is heard as no ask, as llm._heard builds it
            assert typed.get("held") == "yes" and set(req.told) == {"food", "nothing"}, typed
            prompt = req.told["nothing"]
            req = MindRequest("answer", req.agent_id, req.tick, prompt, prompt_hash(prompt),
                              {k: v for k, v in req.view.items() if k != "gives"})
        else:
            if state == "cant" and typed.get("withheld") != "food":
                return None  # its work fed it in the tick of the answer: this listener can't stand for the case
            assert (typed.get("held") == "no") if state == "no" else (typed.get("withheld") == "food"), typed
            assert "gives" not in req.view and not getattr(req, "told", None)
        return sim, req, me, x

    def row(case, key, state, n, req, me, x):
        r = {"bank": BANK, "arm": "W", "point": f"W-{case}-{key}-{state}-{n}", "case": case, "offer": key, "reason": None,
             "state": state, "line": LINES[key], "agent": x["id"], "name": x["name"], "role": x["role"],
             "speaker": me["id"], "speaker_name": me["name"], "place": x["place"], "tick": req.tick,
             "act": ACT.get(case, ACT[None]), **flags(case), "detail": LINES[key], "engine": S.ENGINE_VERSION,
             "kind": "answer", "prompt_tokens_est": len(req.prompt) // 4, "prompt": req.prompt,
             "prompt_hash": phash(req.prompt), "engine_prompt_hash": req.prompt_hash, "schema": schema_for(req)}
        r["fields"] = list(r["schema"]["properties"])
        return r

    if control_root:
        CASES["control"] = CASES["invented"]
        out = []
        for d in (d for d in load(out_dir) if d["case"] == "invented"):
            got = one(d["speaker"], d["agent"], "control", d["offer"], d["state"])
            assert got is not None, f"{d['point']}: engine 55's world doesn't hold the case for this listener"
            sim, req, me, x = got
            r = {**row("control", d["offer"], d["state"], int(d["point"].rsplit("-", 1)[1]), req, me, x),
                 "bank": "D0", "twin": d["point"]}
            lacks = missing0(r, d)
            assert not lacks, f"{r['point']}: {lacks}\n{req.prompt.split('# Now (answer)')[1]}\n{as_55(d).split('# Now (answer)')[1]}"
            out.append(r)
        with open(os.path.join(out_dir, CONTROL), "w") as f:
            for r in out:
                f.write(json.dumps({k: r[k] for k in sorted(r)}) + "\n")
        return check(out_dir)

    plan = [(case, key, state) for case, (keys, states, _) in CASES.items() for key in keys for state in states
            for _ in range(4)]
    assert len(plan) == 76
    rows, seen, used = [], {}, {}
    for j, (case, key, state) in enumerate(plan):
        at, got = (j * 11) % len(pairs), None  # 11 and 32 share no factor: the listeners are spread over the cases
        while got is None:  # a row moves on to the next listener whose prompt holds the case (see one), and that
            b, t = pairs[at]  # no other row of its cell has
            got = None if t in used.setdefault((case, key, state), set()) else one(b, t, case, key, state)
            at = (at + 1) % len(pairs)
        used[(case, key, state)].add(t)
        sim, req, me, x = got
        n = seen[(case, key, state)] = seen.get((case, key, state), 0) + 1
        r = row(case, key, state, n, req, me, x)
        lacks = missing(r)
        assert not lacks, f"{r['point']}: {lacks}\n{req.prompt.split('# Now (answer)')[1]}"
        rows.append(r)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"{BANK}-W.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps({k: r[k] for k in sorted(r)}) + "\n")
    return check(out_dir)


def main():
    if (len(sys.argv), sys.argv[1:2]) not in ((3, ["build"]), (3, ["check"]), (3, ["world"]), (4, ["control"])):
        sys.exit(__doc__)
    res = build(sys.argv[2], world_only=True) if sys.argv[1] == "world" else \
        build(*sys.argv[2:]) if sys.argv[1] in ("build", "control") else check(sys.argv[2])
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
