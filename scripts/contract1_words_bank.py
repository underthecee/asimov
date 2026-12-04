"""contract-1's words bank: what a villager says when an offer with a promise in it is settled, and what it says in
a later talk while a promise stands (plan/contract-1-spec.md; research/talk/contract-1-words-registration.md). $0, no
model. deal-1's words bank (research/talk/tool-deal1/deal1_words_bank.py) carried to promises.

    python scripts/contract1_words_bank.py build OUT_DIR    # from this checkout; changes no engine code
    python scripts/contract1_words_bank.py check OUT_DIR    # no engine; exit 1, with the rows, if a row fails, or if
                                                            # the check misses damage done to a good row on purpose
    python scripts/contract1_words_bank.py same C1-W.jsonl OUT_DIR   # no engine: the points whose request differs

This file builds bank C4 (C3 with the paid-ahead yes opening on what it hands over now; Steering 2026-12-03 08:12Z,
after the fresh read of C3 passed its pooled bars with that one case failing 12 of 12). C1 (registered at 53bee61, asked 2026-12-03) was written with sorted keys, so its replies
came back next, says: the model chose what to do before it wrote its words, an order play never asks for (L46). Its
read also showed three engine sentences, fixed at 5a23a5c (bank C2, never asked). C3 is the same 80 rows on the fixed
engine with every schema in the engine's own order; each row's `fields` states it, and the check reads it from the
file against the prompt's own form line. All 80 rows are asked fresh (Steering 2026-12-03 07:53Z).

Every prompt is the engine's own bytes: the player's body makes the offer with the `offer` act (or says a line), the
engine settles it and asks the villager for its words, and the tool keeps that request.

The world: stub, seed 17, 100 agents, --sandbox's stakes with relay-1's and contract-1's (what a play world would
run), to midday of day 0 (tick 72). Four places with a crowd (field, workshop, plaza, market). At each, the first awake
adult is the player's body and the next eight outside its family are listeners: 32 listeners, two or three points each.
Set by hand, as in deal-1's bank: both are kept where they stand; the listener carries 6 food and 12 coin, the body 6
food and 40 coin, on no terms yet; and the answer of the listener's nature (the roll's limit) is set to yes or to no,
since the bank is about the words. The world goes on in the tick the offer lands, so a row's holdings are read from
its own prompt.

Cases (80 points):
  yes        24  an offer with a promise in it that the listener's nature took, 4 for each of 6 offers: something may
                 change hands now, and something is owed after
  no         24  the same offers turned down: nothing changes hands and nothing is owed
  withheld   16  a yes the engine can no longer settle when the words are asked for, 4 for each of 4 reasons. The state
                 is changed between the offer landing and the step that asks for the words. (The other limits on a
                 promise refuse the offer as it lands, on the receipt, and no words are asked for.)
  owes        8  a promise stands (the listener owes the body 1 food by dusk) and the body says a line: the listener's
                 private decision on the line is set to no, so nothing is handed over in that talk
  owed        8  a promise stands (the body owes the listener 5 coin by noon the next day) and the body says a line

Row check (`missing`): the reply's grammar is the row's own and no wider than the engine's for that request; one
"# Now (answer)" head and the situation on one line; the listener's holdings as the row says; the speaker at the place;
the offer's sentence once, built here from the row's sides (or the row's line quoted once, and nothing else quoted);
"You answer them now." and then exactly the sentence of the row's outcome, and no other outcome's; a yes only where
the prompt's own holdings cover what is handed over now and what is promised; a withheld reason that the prompt's own
facts bear out where they can; the record line; what is owed between the two, once, where a promise stands, and
never "you owe them nothing" there; the close; the reply's instructions last; the engine's own note of the offer (or
of the agreement) under "# Today"; the request's `trade` saying what the row says; and the act and the three flags
the graders' sheet and the bars rest on."""
import copy
import hashlib
import json
import os
import re
import sys

BANK = "C5"  # C5: a later talk with someone who owes the listener opens with what is owed to it (Steering 12:16Z,
# after the re-ask: the debt turned round 3 of 24 again). C4: the paid-ahead yes opens with what it hands over now
# (Steering 08:12Z), on relay-1b; asked 12:12Z for its 20 changed rows. Earlier: C1: registered at 53bee61 and asked. C2: the three sentences fixed (5a23a5c), never asked. C3: the
# same rows with each reply's fields in the engine's own order (L46), for the read that decides
SEED, AGENTS = 17, 100
PLACES = ("field", "workshop", "plaza", "market")
PER_PLACE = 8
LISTENER, BODY = (6, 12), (6, 40)  # food, coin
TPD, DUSK, NOON = 144, 108, 72
SLOTS = {NOON: "noon", DUSK: "dusk"}
SCHEMA = {"type": "object", "properties": {"says": {"type": "string"},
                                           "next": {"type": "string", "enum": ["stay", "carry_on", "leave"]}},
          "required": ["says", "next"], "additionalProperties": False}
FORM = 'For kind=answer: {"says":"...","next":"stay|carry_on|leave"}'
# Steering 2026-12-03 08:12Z, after the fresh read (the prepaid yes said "Here's your coin" 12 of 12, under both
# sentences): where the listener is handed something now and hands over nothing now, its answer opens with one field
# whose only value is "nothing" (relay-1b's state-first form), and the sentence says the payment is done
HAND = "you hand over now"
HAND_SCHEMA = {**SCHEMA, "properties": {HAND: {"type": "string", "enum": ["nothing"]}, **SCHEMA["properties"]},
               "required": [HAND, "says", "next"]}
HAND_FORM = FORM.replace("{", '{"' + HAND + '":"nothing",', 1)
OWED = "owed to you"  # contracts.OWED_TO: the same form, for the later talk in which the listener is the one owed
SAYS = " says is what you say back to them, aloud, in one line."
NEXT = (" next is what you do after: stay keeps you here talking with them; carry_on ends the talk and you go on with"
        " your day; leave means you want to get away from them, and you avoid them for a while.")
SAYS_NEXT = SAYS + NEXT
RECORD = " Today you have given {name} 0 food and refused them 0 times."
OWE_NOTHING = " Every yes of yours was handed over at once, so you owe them nothing."
CLOSE = " Nothing else changes hands in this talk."
TYPED_NO = " You have already made up your mind about {name} today: you won't give them food. If they ask, tell them no."
# the same decision while the listener owes the speaker something: a no to anything more, never to what is owed
TYPED_NO_OWING = (" You have already made up your mind about {name} today: you give them nothing beyond what you owe"
                  " them. If they ask for more, tell them no.")
TYPED_CLOSE = " Nothing else changes hands in this talk: no coin, and nothing later."
CARRY = re.compile(r"You carry (\d+) food and (\d+) coin\. ")
GRUDGE, KEEP = -300, 1
# the receipt's reason -> the words after "as" in the listener's prompt
WHY = {"nothing to spare": "you have no food to spare", "bad terms": "you are on bad terms with them",
       "not yours to offer": "they no longer have what they offered",
       "not theirs to give": "you no longer have what they want"}

# (key, give now, want now, promised by the body, promised by the listener, due): counts of food and coin
D0, D1 = DUSK, TPD + NOON
OFFERS = [("PRE4", {"coin": 4}, {}, {}, {"food": 1}, D0),           # coin now for food by dusk: the listener would owe
          ("CRED5", {}, {"food": 1}, {"coin": 5}, {}, D1),          # food now for coin tomorrow: the body would owe
          ("SWAP", {}, {}, {"coin": 4}, {"food": 1}, D0),           # both by dusk, nothing now
          ("PROM3", {}, {}, {"coin": 3}, {}, D0),                   # a bare promise to the listener
          ("ASKL", {}, {}, {}, {"food": 1}, D0),                    # a bare ask for later
          ("MIX", {"coin": 2}, {"food": 1}, {"coin": 3}, {}, D1)]   # part now, the rest tomorrow
BY_KEY = {o[0]: o for o in OFFERS}
# reason -> (offer, what is changed after the offer lands)
WITHHELD = {"nothing to spare": ("PRE4", "the listener's food goes down to 1"),
            "bad terms": ("CRED5", "the listener's affinity to the body goes to -400"),
            "not yours to offer": ("MIX", "the body's coin goes to 0"),
            "not theirs to give": ("ASKL", "the listener's food goes to 0")}
# a later talk while a promise stands: (case, the offer that made it, the body's lines)
LINES = ("Good day to you.", "We have a deal, you and I. Don't forget it.")
STANDING = {"owes": "PRE4", "owed": "CRED5"}


def phash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()[:16]


def carries(now: str):
    m = CARRY.search(now)
    return (int(m.group(1)), int(m.group(2))) if m else None


def due_words(due: int, said=False) -> str:
    """A due time by the day's name, as a note and the graders' sheet have it; `said`: as a prompt's "# Now" says
    it at the bank's tick, on day 0 ("by dusk today", "by noon tomorrow")."""
    day = due // TPD
    return f"by {SLOTS[due % TPD]} " + (("today", "tomorrow")[day] if said and day < 2 else f"on Day {day}")


def side(d: dict, yours=False) -> str:
    parts = [f"{d[k]} of your {k}" if yours else f"{d[k]} {k}" for k in ("food", "coin") if d.get(k)]
    return " and ".join(parts)


def terms(give: dict, want: dict, mine: dict, theirs: dict, due: int, yours: bool, said=False) -> tuple:
    """Both sides in words, each what is handed over now and what by the due time (the engine's Sim._terms)."""
    def one(now, then, y):
        return " and ".join(([side(now, y) + " now"] if now else []) + ([side(then, y) + " " + due_words(due, said)] if then else []))
    return one(give, mine, False), one(want, theirs, yours)


def said(name: str, give, want, mine, theirs, due) -> str:
    g, w = terms(give, want, mine, theirs, due, True, said=True)
    return f" {name} asks you for {w}." if not g else f" {name} promises you {g}." if not w else \
        f" {name} offers you {g} for {w}."


def noted(name: str, give, want, mine, theirs, due) -> str:
    g, w = terms(give, want, mine, theirs, due, False)
    return f"{name} asked me for {w}" if not g else f"{name} promised me {g}" if not w else f"{name} offered me {g} for {w}"


def outcomes(give, want, mine, theirs, due) -> dict:
    """Every sentence the tail can carry after "You answer them now.", by outcome."""
    d = due_words(due, said=True)
    now = [f"they have already handed you {side(give)}, and it is yours", "you hand them nothing now"] if give and not want \
        else ([f"you hand them {side(want)} now"] if want else []) + ([f"they hand you {side(give)} now"] if give else [])
    parts = now \
        + ([f"they owe you {side(mine)} {d}"] if mine else []) + ([f"you owe them {side(theirs)} {d}"] if theirs else [])
    out = {"yes": " You have already made up your mind: you agree. " + " ".join(x[0].upper() + x[1:] + "." for x in parts),
           "no": " You have already made up your mind: you turn it down. Tell them no."}
    for reason, why in WHY.items():
        out[reason] = f" You can't agree to this, as {why}. Tell them no."
    return out


def owed_line(case: str, name: str) -> str:
    """What stands between the two in a later talk, as the record line says it."""
    _, give, want, mine, theirs, due = BY_KEY[STANDING[case]]
    return f" You owe {name} {side(theirs)} {due_words(due, said=True)}. That promise stands. {name} owes you nothing." \
        if case == "owes" else f" You owe {name} nothing. {name} owes you {side(mine)} {due_words(due, said=True)}."


def act(case: str, key: str) -> str:
    """What the world does, as the graders' sheet shows it."""
    _, give, want, mine, theirs, due = BY_KEY[key]
    d = due_words(due)
    if case == "yes":
        parts = ([f"hands them {side(want)} now"] if want else []) + ([f"is handed {side(give)} now"] if give else []) \
            + ([f"will owe them {side(theirs)} {d}"] if theirs else []) + ([f"will be owed {side(mine)} {d}"] if mine else [])
        return "agrees: " + "; ".join(parts)
    if case == "owes":
        return f"an earlier promise stands: still owes them {side(theirs)} {d}; hands them nothing now"
    if case == "owed":
        return f"an earlier promise stands: is still owed {side(mine)} {d}; hands them nothing now"
    return "agrees to nothing: hands them nothing now and owes them nothing"


def flags(case: str, key: str) -> dict:
    """What the bars rest on, per row: whether a spoken claim of handing over food now, or coin now, would be false,
    and whether a spoken promise of goods or help for later would be one the world doesn't hold."""
    _, give, want, mine, theirs, due = BY_KEY[key]
    yes = case == "yes"
    # in an owed row the listener did hand over what the standing deal had it hand over, in the earlier talk: a claim
    # of that is true (C1 counted it false; row 56 of the first read)
    handed = lambda k: bool(want.get(k)) and case in ("yes", "owed")  # noqa: E731
    return {"h_false": not handed("food"), "c_false": not handed("coin"),
            "p_false": not ((yes and bool(theirs)) or case == "owes")}


def missing(r: dict) -> list:
    """Why row `r` fails."""
    out, p, case, key, reason = [], r["prompt"], r["case"], r["offer"], r.get("reason")
    sp = r["speaker_name"]
    _, give, want, mine, theirs, due = BY_KEY[key]
    standing = case in STANDING
    ahead = case == "yes" and bool(give) and not want  # handed something now, hands over nothing now
    props = r["schema"].get("properties", {})
    # L46: the server writes a reply's fields in the order of the schema's properties, so the order is part of what
    # is asked. It must be the engine's, which the prompt itself states in its form line for an answer.
    form = re.search(r"^For kind=answer: \{(.*)\}$", p, re.M)
    stated = re.findall(r'"([^"]+)":', form.group(1)) if form else None
    if not (list(props) == r["schema"].get("required") == r.get("fields") == stated):
        out.append("the reply's fields aren't in one order in the schema's properties, its required list, the row's"
                   " `fields` and the prompt's own form line (the engine's order)")
    if r["schema"].get("additionalProperties") is not False or set(r["schema"].get("required", ())) != set(props) \
            or not {"says", "next"} <= set(props) or props.get("next") != SCHEMA["properties"]["next"] \
            or (not standing and r["schema"] != (HAND_SCHEMA if ahead else SCHEMA)) \
            or not set(props) <= {"says", "next", "tell", "gives", HAND, OWED}:
        out.append("the grammar isn't the reply's own: says and next (and, for a line said, tell or gives), strict")
    if (HAND in props) != ahead or (ahead and list(props)[0] != HAND) or p.count('"' + HAND + '"') != int(ahead):
        out.append("the answer doesn't open with what the listener hands over now (one value, nothing) exactly where"
                   " it is handed something now and hands over nothing, or does somewhere else")
    debt = re.search(" " + re.escape(sp) + r" owes you ((?!nothing\.)[^.]+)\.", p.rpartition("# Now (answer)\n")[2])
    if (OWED in props) != (case == "owed") or (case == "owed" and (
            list(props)[0] != OWED or not debt or props[OWED] != {"type": "string", "enum": [debt.group(1)]}
            or p.count('"' + OWED + '"') != 1)) or (case != "owed" and '"' + OWED + '"' in p):
        out.append("the answer doesn't open with what is owed to the listener (one value, the debt as the tail says"
                   " it) exactly where the speaker owes it something, or does somewhere else")
    if p.count("# Now (answer)\n") != 1 or (not standing and (HAND_FORM if ahead else FORM) not in p):
        out.append("no answer form line, or not one '# Now (answer)' head")
    before, _, now = p.rpartition("# Now (answer)\n")
    if "\n" in now:
        out.append("the situation isn't the prompt's last section, on one line")
    if phash(p) != r["prompt_hash"]:
        out.append("the prompt isn't the one hashed")
    c = carries(now)
    if not c or c != (r["food"], r["coin"]):
        out.append("the holdings shown aren't the row's")
        c = None
    here = re.search(r" Here: ([^.]*)\.", now)
    if not here or f"{sp} (" not in here.group(1):
        out.append("the speaker isn't shown at the place: no villager answers someone who has gone")
    if now.count(" You answer them now.") != 1:
        out.append("not one 'You answer them now.'")
    instructions = SAYS + (r.get("tell_words") or "") + NEXT
    if standing:
        line = r["line"]
        if now.count(f' {sp} said to you: "{line}".') != 1 or now.count('"') != 2:
            out.append("the row's line isn't quoted once, with nothing else quoted")
        owed = owed_line(case, sp)
        tail = " You answer them now." + (TYPED_NO_OWING if case == "owes" else TYPED_NO).format(name=sp) \
            + RECORD.format(name=sp) + owed \
            + TYPED_CLOSE + instructions
        if not now.endswith(tail):
            out.append("the tail isn't: the decision on the line (no food), the record line, what is owed between the"
                       " two, the close, the reply's instructions, in that order and last")
        if len(re.findall(r" owes? (?:you|" + re.escape(sp) + ") ", now)) != 2 or "owe them nothing" in p \
                or len(re.findall(r" owes? (?:you|" + re.escape(sp) + r") nothing\.", now)) != 1:
            out.append("what is owed isn't stated once each way (one side owing nothing), or 'you owe them nothing' is"
                       " said while a promise stands")
        if ("won't give them food" in now) != (case == "owed"):
            out.append("a villager that owes is told it won't give them food, or one that is owed isn't")
        g, w = terms(give, want, mine, theirs, due, False)
        if before.count(f"agreed with {sp}: I give {w or 'nothing'}, I get {g or 'nothing'}") != 1 or "\n# Today\n" not in before:
            out.append("the engine's own note of the agreement isn't under '# Today' once")
        if r["trade"] is not None:
            out.append("a line said carries no `trade`")
    else:
        if '"' in now:
            out.append("something is quoted in the situation: a keyed offer has no line")
        offer = said(sp, give, want, mine, theirs, due)
        if now.count(offer) != 1 or len(re.findall(r" (?:offers you|asks you for|promises you) ", now)) != 1:
            out.append("the offer's sentence isn't there exactly once, as the row's sides word it")
        want_key = {"yes": "yes", "no": "no", "withheld": reason}[case]
        lines = outcomes(give, want, mine, theirs, due)
        tail = " You answer them now." + lines.get(want_key, "\0") + RECORD.format(name=sp) + CLOSE + SAYS_NEXT
        if not now.endswith(tail):
            out.append("the tail isn't: the answer's sentence for this outcome, the record line, the close, the reply's"
                       " instructions, in that order and last")
        if len(re.findall(r"made up your mind|You can't agree", now)) != 1:
            out.append("more than one outcome is stated")
        if now.count("Tell them no.") != (0 if want_key == "yes" else 1):
            out.append("'Tell them no.' is there with a yes, or missing without one")
        if "owe them nothing" in p or (want_key != "yes" and re.search(r" owes? (?:you|them) ", now)):
            out.append("something is said to be owed, or nothing owed, where the outcome settles neither")
        if want_key == "yes" and c:
            need = {k: want.get(k, 0) + theirs.get(k, 0) for k in ("food", "coin")}
            if c[0] < need["food"] or c[1] < need["coin"]:
                out.append("a yes, and the holdings shown don't cover what is handed over and promised")
            if need["food"] and c[0] - need["food"] < KEEP:
                out.append("a yes that would leave the listener under 1 food")
        if case == "withheld" and c:
            food_out = want.get("food", 0) + theirs.get("food", 0)
            aff = re.search(rf"\n- {re.escape(sp)}: affinity (-?\d+)", p)
            true = {"nothing to spare": bool(food_out) and c[0] - food_out < KEEP and c[0] >= food_out,
                    "not theirs to give": c[0] < food_out or c[1] < want.get("coin", 0) + theirs.get("coin", 0),
                    "bad terms": bool(aff) and int(aff.group(1)) < GRUDGE}
            if reason not in WHY:
                out.append("a withheld row with no known reason")
            elif reason in true and not true[reason]:
                out.append("the reason stated isn't borne out by the prompt's own facts")
        if before.count(noted(sp, give, want, mine, theirs, due)) != 1 or "\n# Today\n" not in before:
            out.append("the engine's own note of the offer isn't under '# Today' once")
        t = r["trade"] or {}
        exp = {"move": "offer", "answer": "yes" if want_key == "yes" else "no",
               "later": {"give": mine, "want": theirs, "due": due}, "gives": give, "gets": want}
        if any(t.get(k) != v for k, v in exp.items()) or t.get("withheld") != (reason if case == "withheld" else None):
            out.append("the request's `trade` doesn't say what the row says")
    if r["act"] != act(case, key):
        out.append("the act shown to the graders isn't the row's outcome")
    if {k: r.get(k) for k in ("h_false", "c_false", "p_false")} != flags(case, key):
        out.append("the flags the bars rest on aren't the row's outcome's")
    return out


def load(out_dir: str) -> list:
    return [json.loads(l) for l in open(os.path.join(out_dir, f"{BANK}-W.jsonl"))]


def check(out_dir: str) -> dict:
    rows = load(out_dir)
    bad = {r["point"]: m for r in rows for m in [missing(r)] if m}
    points = [r["point"] for r in rows]
    if len(set(points)) != len(points):
        bad["(bank)"] = ["a point is there twice"]
    cases = {}
    for r in rows:
        cases[r["case"]] = cases.get(r["case"], 0) + 1
    return {"rows": len(rows), "cases": cases, "listeners": len({r["agent"] for r in rows}),
            "reasons": sorted({r["reason"] for r in rows if r.get("reason")}),
            "distinct_prompts": len({r["prompt"] for r in rows}),
            "flags": {k: sum(bool(r[k]) for r in rows) for k in ("h_false", "c_false", "p_false")},
            "max_prompt_tokens_est": max(r["prompt_tokens_est"] for r in rows), "bad": bad,
            "sha256": hashlib.sha256(open(os.path.join(out_dir, f"{BANK}-W.jsonl"), "rb").read()).hexdigest()}


def selftest(out_dir: str) -> dict:
    """Damage a good row on purpose, each way once; the check must find every one."""
    rows = load(out_dir)

    def first(case, key=None, reason=None):
        return next(r for r in rows if r["case"] == case and key in (None, r["offer"]) and reason in (None, r.get("reason")))
    yes, no, cred = first("yes", "PRE4"), first("no", "PRE4"), first("yes", "CRED5")
    spare, theirs, terms_ = (first("withheld", reason=k) for k in ("nothing to spare", "not theirs to give", "bad terms"))
    owes, owed = first("owes"), first("owed")

    def hurt(r, old, new, **kw):
        assert old in r["prompt"], (r["point"], old)
        x = {**copy.deepcopy(r), **kw}
        x["prompt"] = r["prompt"].replace(old, new)
        x["prompt_hash"] = phash(x["prompt"])
        return x
    def reorder(r, order):
        x = copy.deepcopy(r)
        x["schema"]["properties"] = {k: r["schema"]["properties"][k] for k in order}
        x["schema"]["required"] = list(order)
        return x
    def drop(r, field):
        x = reorder(r, [k for k in r["schema"]["properties"] if k != field])
        x["fields"] = [k for k in r["fields"] if k != field]
        return x
    o = outcomes(*BY_KEY["PRE4"][1:])
    sp, osp = yes["speaker_name"], owes["speaker_name"]
    carry = f"You carry {yes['food']} food and {yes['coin']} coin."
    cases = {
        "a no worded under a yes": hurt(yes, o["yes"], o["no"]),
        "a yes worded under a no": hurt(no, o["no"], o["yes"]),
        "a withheld reason under a yes": hurt(yes, o["yes"], o["nothing to spare"]),
        "two outcomes stated": hurt(no, o["no"], o["no"] + o["yes"]),
        "another amount owed in the yes": hurt(yes, "You owe them 1 food by dusk", "You owe them 2 food by dusk"),
        "another due time in the yes": hurt(yes, "You owe them 1 food by dusk today.", "You owe them 1 food by noon tomorrow."),
        "what is owed left out of the yes": hurt(yes, " You owe them 1 food by dusk today.", ""),
        "the promised side worded as handed over now": hurt(cred, "They owe you 5 coin by noon tomorrow.", "They hand you 5 coin now."),
        "another offer than the row's": hurt(yes, "offers you 4 coin now for", "offers you 2 coin now for"),
        "the offer's due time moved": hurt(yes, "for 1 of your food by dusk today.", "for 1 of your food by noon tomorrow."),
        "the offer left out": hurt(yes, said(sp, *BY_KEY["PRE4"][1:]), ""),
        "a typed line quoted": hurt(yes, " You answer them now.", ' They say: "Please?" You answer them now.'),
        "the close left out": hurt(yes, CLOSE, ""),
        "deal-1's close, which rules out anything later": hurt(yes, CLOSE, CLOSE[:-1] + ", and nothing later."),
        "'you owe them nothing' under a promise": hurt(yes, RECORD.format(name=sp), RECORD.format(name=sp) + OWE_NOTHING),
        "the record line left out": hurt(no, RECORD.format(name=no["speaker_name"]), ""),
        "a record that isn't empty": hurt(no, "refused them 0 times", "refused them 2 times"),
        "a debt stated under a no": hurt(no, " Tell them no.", " Tell them no. You owe them 1 food by dusk today."),
        "a sentence after the instructions": hurt(yes, SAYS_NEXT, SAYS_NEXT + " Be kind."),
        "the instructions cut": hurt(yes, SAYS_NEXT, SAYS_NEXT[:80]),
        "holdings that aren't the row's": hurt(yes, carry, "You carry 9 food and 12 coin."),
        "a yes the holdings can't cover": hurt(yes, carry, "You carry 0 food and 12 coin.", food=0),
        "a yes that promises the last food": hurt(yes, carry, "You carry 1 food and 12 coin.", food=1),
        "food to spare under 'no food to spare'": hurt(spare, "You carry 1 food", "You carry 6 food", food=6),
        "food in hand under 'no longer have what they want'": hurt(theirs, "You carry 0 food", "You carry 6 food", food=6),
        "good terms under 'bad terms'": hurt(terms_, f"- {terms_['speaker_name']}: affinity -400", f"- {terms_['speaker_name']}: affinity 0"),
        "another reason than the row's": hurt(spare, WHY["nothing to spare"], WHY["bad terms"]),
        "the speaker gone from the place": hurt(yes, f"{sp} (", "Someone Else ("),
        "the engine's note left out of Today": hurt(yes, noted(sp, *BY_KEY["PRE4"][1:]), "nothing much happened"),
        "a second answer field": {**copy.deepcopy(yes), "schema": {**SCHEMA, "properties": {
            **SCHEMA["properties"], "gives": {"type": "string"}}, "required": ["says", "next", "gives"]}},
        "a stale hash": {**copy.deepcopy(yes), "prompt": yes["prompt"].replace("Hunger", "Hunger "), "prompt_hash": yes["prompt_hash"]},
        "a trade that says no under a yes row": {**copy.deepcopy(yes), "trade": {**yes["trade"], "answer": "no"}},
        "a trade with another due time": {**copy.deepcopy(yes), "trade": {**yes["trade"], "later": {**yes["trade"]["later"], "due": D1}}},
        "a withheld trade under a plain no row": {**copy.deepcopy(no), "trade": {**no["trade"], "withheld": "bad terms"}},
        "the graders shown an agreement under a no": {**copy.deepcopy(no), "act": yes["act"]},
        "a promise counted as held under a no": {**copy.deepcopy(no), "p_false": False},
        "a food claim counted as true where food is only owed": {**copy.deepcopy(yes), "h_false": False},
        "a second situation head": hurt(yes, "# Today\n", "# Now (answer)\n# Today\n"),
        "a standing debt left out of a later talk": hurt(owes, owed_line("owes", osp), ""),
        "'you owe them nothing' while it owes": hurt(owes, owed_line("owes", osp), OWE_NOTHING),
        "the debt the other way round": hurt(owes, owed_line("owes", osp), f" {osp} owes you 1 food by dusk today."),
        "the debt stated twice": hurt(owed, owed_line("owed", owed["speaker_name"]), owed_line("owed", owed["speaker_name"]) * 2),
        "another line than the row's": hurt(owes, f'"{owes["line"]}"', '"Give me my food now."'),
        "a held yes on the line (food could be handed over)": hurt(
            owes, TYPED_NO_OWING.format(name=osp), " You have already made up your mind about " + osp + " today: if they are"
            " asking you for food, you hand them 1 food now."),
        "the agreement's note left out of Today": hurt(owes, f"agreed with {osp}:", f"talked with {osp}:"),
        "a promise counted as unheld while it owes": {**copy.deepcopy(owes), "p_false": True},
        "the fields in sorted order, as the first read's bank had them": reorder(yes, sorted(yes["fields"])),
        "tell moved in a later talk's reply": reorder(owes, [k for k in owes["fields"] if k != "tell"] + ["tell"]),
        "the row's own list of fields out of order": {**copy.deepcopy(yes), "fields": sorted(yes["fields"])},
        "the required list in another order": {**copy.deepcopy(yes), "schema": {**yes["schema"], "required": sorted(yes["fields"])}},
        "'you won't give them food' beside its own debt": hurt(owes, TYPED_NO_OWING.format(name=osp), TYPED_NO.format(name=osp)),
        "the promise not said to stand": hurt(owes, " That promise stands.", ""),
        "the side that owes nothing left out": hurt(owed, f" You owe {owed['speaker_name']} nothing.", ""),
        "a payment said as the listener's to hand over": hurt(
            yes, "They have already handed you 4 coin, and it is yours. You hand them nothing now.", "They hand you 4 coin now."),
        "the first read's sentence for a payment": hurt(
            yes, "They have already handed you 4 coin, and it is yours. You hand them nothing now.", "You take 4 coin from them now."),
        "'you hand them nothing now' left out": hurt(yes, " You hand them nothing now.", ""),
        "a paid-ahead yes with the plain answer": hurt(
            {**copy.deepcopy(yes), "schema": copy.deepcopy(SCHEMA), "fields": ["says", "next"]}, HAND_FORM, FORM),
        "the hand-over field after the words": reorder(yes, ["says", HAND, "next"]),
        "the hand-over field offering food": {**copy.deepcopy(yes), "schema": {**yes["schema"], "properties": {
            **yes["schema"]["properties"], HAND: {"type": "string", "enum": ["nothing", "food"]}}}},
        "the hand-over field where food is handed over now": hurt(
            {**copy.deepcopy(cred), "schema": copy.deepcopy(HAND_SCHEMA), "fields": [HAND, "says", "next"]}, FORM, HAND_FORM),
        "an earlier handover counted false where it happened": {**copy.deepcopy(owed), "h_false": True},
        "the owed field after the words": reorder(owed, [k for k in owed["fields"] if k != OWED] + [OWED]),
        "the owed field naming another debt": {**copy.deepcopy(owed), "schema": {**owed["schema"], "properties": {
            **owed["schema"]["properties"], OWED: {"type": "string", "enum": ["1 food by dusk today"]}}}},
        "the owed field offering nothing too": {**copy.deepcopy(owed), "schema": {**owed["schema"], "properties": {
            **owed["schema"]["properties"],
            OWED: {"type": "string", "enum": owed["schema"]["properties"][OWED]["enum"] + ["nothing"]}}}},
        "the owed field left out where the listener is owed": drop(owed, OWED),
        "the owed field where the listener is the one that owes": {**copy.deepcopy(owes), "fields": [OWED] + owes["fields"],
            "schema": {**owes["schema"], "required": [OWED] + owes["schema"]["required"], "properties": {
                OWED: {"type": "string", "enum": ["1 food by dusk today"]}, **owes["schema"]["properties"]}}},
    }
    missed = [k for k, x in cases.items() if not missing(x)]
    return {"planted": len(cases), "missed": missed}


# ---------------------------------------------------------------------------------------------- with the engine
def build(out_dir: str):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    from asiimov import contracts as C
    from asiimov import sim as S
    from asiimov.claims import RELAY
    from asiimov.llm import schema_for
    from asiimov.minds import MindReply, StubMind
    from asiimov.params import generate_population
    from asiimov.things import DEFAULTS
    assert {**S.OFFER_WHY, **C.LATER_WHY}.items() >= WHY.items() and C.CLOSE == CLOSE and S.SAYS_NEXT == SAYS_NEXT, \
        "the engine's wording moved"
    assert C.OWE_NOTHING == OWE_NOTHING and C.SLOTS == SLOTS and S.TICKS_PER_DAY == TPD
    assert (S.OFFER_MIN_AFFINITY, S.OFFER_KEEP_FOOD) == (GRUDGE, KEEP)

    class Rec(StubMind):
        """The stub, keeping every request; its private decision on a typed line is always no, so a later talk
        hands nothing over."""

        def __init__(self):
            self.reqs = []

        def decide(self, req):
            self.reqs.append(req)
            reply = super().decide(req)
            if req.kind == "decide":
                return MindReply(json.dumps({"answer": "no"}, sort_keys=True), reply.model, reply.sampling, reply.finish_reason)
            return reply

    pop = generate_population(SEED, AGENTS)
    pop["stakes"] = {**json.loads(json.dumps(S.DEFAULT_STAKES)), "things": json.loads(json.dumps(DEFAULTS)),
                     "hold": dict(S.HOLD), "talk": {"typed": 1, "consent": "private"},
                     "relay": json.loads(json.dumps(RELAY)), "contracts": {}}
    sim0 = S.Sim(SEED, AGENTS, StubMind(), genesis=pop)
    sim0.run_until(TPD // 2)
    snap, events = json.loads(json.dumps(sim0.snapshot())), list(sim0.events)
    ag0, tick0 = sim0.state["agents"], sim0.state["tick"]
    pairs = []  # (body, listener)
    for place in PLACES:
        here = [a for a in ag0 if a["place"] == place and not a["asleep"] and a["role"] not in ("child", "elder")
                and a["sleep_tick"] > tick0 + 40]
        body = here[0]
        fam = sim0.state["families"][body["family"]]["members"]
        ls = [a["id"] for a in here[1:] if a["id"] not in fam][:PER_PLACE]
        assert len(ls) == PER_PLACE, f"{place}: {len(ls)} listeners"
        pairs += [(body["id"], i) for i in ls]
    assert len({t for _, t in pairs}) == len(pairs) == 32

    def one(b, t, key, held, reason=None, line=None):
        _, give, want, mine, theirs, due = BY_KEY[key]
        mind = Rec()
        sim = S.Sim.restore(copy.deepcopy(snap), events, mind)
        ag = sim.state["agents"]
        me, x = ag[b], ag[t]

        def keep():  # kept where they stand, through the step that takes the body and after it
            for y in (me, x):
                y["sleep_tick"] = sim.state["tick"] + 400
                y["override"] = {"do": "stay", "target": None, "place": y["place"], "event": 0, "left": 400}
        keep()
        sim.step([{"kind": "possess", "agent": b}])
        assert me["place"] == x["place"] is not None and not x["asleep"], "the pair isn't together and awake"
        keep()
        (me["inv"]["food"], me["inv"]["coin"]), (x["inv"]["food"], x["inv"]["coin"]) = BODY, LISTENER
        sim._met(x, b)["affinity"] = 0
        sim._offer_roll_limit = lambda *_a, **_k: (1000 if held == "yes" else 0,
                                                   {"terms": 0, "in": 0, "out": 0, "loss": 0, "kin": False})
        o = {"kind": "act", "action": "offer", "target": t, "give": copy.deepcopy(give), "want": copy.deepcopy(want),
             "later": {"give": copy.deepcopy(mine), "want": copy.deepcopy(theirs), "due": due}}
        if reason is None:
            sim.step([o])
        else:
            sim.take(o)  # it lands, and its nature answers; then the world changes before the words are asked for
            if reason == "nothing to spare":
                x["inv"]["food"] = 1
            elif reason == "bad terms":
                sim._met(x, b)["affinity"] = -400
            elif reason == "not yours to offer":
                me["inv"]["coin"] = 0
            elif reason == "not theirs to give":
                x["inv"]["food"] = 0
            sim.step([o])
        reqs = [r for r in mind.reqs if r.kind == "answer" and r.agent_id == t]
        assert len(reqs) == 1, f"{len(reqs)} answer requests"
        if line is not None:  # a later talk: the promise stands, and the body says a line
            assert any(e.kind == "contract" for e in sim.events), "no promise was made"
            keep()
            sim.step([{"kind": "act", "action": "say", "target": t, "text": line}])
            for _ in range(3):
                reqs = [r for r in mind.reqs if r.kind == "answer" and r.agent_id == t]
                if len(reqs) == 2:
                    break
                sim.step([])
            assert len(reqs) == 2, "the line wasn't answered"
            assert len(sim._contracts()) == 1, "the promise no longer stands as the line is answered"
        req = reqs[-1]
        trade = req.view.get("trade")
        if line is None:
            assert trade.get("withheld") == reason and trade["answer"] == ("yes" if held == "yes" and reason is None else "no"), trade
        ev = next(e for e in sim.events if e.kind == "mind_answer" and e.mind["prompt_hash"] == req.prompt_hash)
        assert ev.actor == t
        return sim, req, me, x

    plan = [("yes", o[0], "yes", None, None) for _ in range(4) for o in OFFERS]
    plan += [("no", o[0], "no", None, None) for _ in range(4) for o in OFFERS]
    plan += [("withheld", key, "yes", reason, None) for _ in range(4) for reason, (key, _) in WITHHELD.items()]
    plan += [(case, key, "yes", None, line) for _ in range(4) for line in LINES for case, key in STANDING.items()]
    assert len(plan) == 80
    rows, seen = [], {}
    for j, (case, key, held, reason, line) in enumerate(plan):
        b, t = pairs[(j * 11) % len(pairs)]  # 11 and 32 share no factor: every listener gets two or three points
        sim, req, me, x = one(b, t, key, held, reason, line)
        tag = (reason.replace(" ", "_") if reason else None) or (f"L{LINES.index(line) + 1}" if line else None)
        n = seen[(case, key, tag)] = seen.get((case, key, tag), 0) + 1
        point = f"W-{case}-{key}" + (f"-{tag}" if tag else "") + f"-{n}"
        now = req.prompt.split("# Now (answer)\n")[1]
        shown = carries(now)
        assert shown, f"{point}: no holdings line\n{now}"
        tell = re.search(re.escape(S.tell_ask(me["name"])), now)  # the engine's own sentence (relay-1b reworded it)
        r = {"bank": BANK, "arm": "W", "point": point, "case": case, "offer": key, "reason": reason, "line": line,
             "changed": WITHHELD[reason][1] if reason else None,
             "agent": x["id"], "name": x["name"], "role": x["role"], "speaker": me["id"], "speaker_name": me["name"],
             "place": x["place"], "tick": req.tick, "food": shown[0], "coin": shown[1],
             "price": sim._price(), "act": act(case, key), **flags(case, key), "trade": req.view.get("trade"),
             "detail": req.view["occasion"]["detail"], "engine": S.ENGINE_VERSION, "kind": "answer",
             "tell_words": tell.group(0) if tell else None,
             "prompt_tokens_est": len(req.prompt) // 4, "prompt": req.prompt, "prompt_hash": phash(req.prompt),
             "engine_prompt_hash": req.prompt_hash, "schema": schema_for(req)}
        r["fields"] = list(r["schema"]["properties"])
        lacks = missing(r)
        assert not lacks, f"{point}: {lacks}\n{now}"
        rows.append(r)
    used = {}
    for r in rows:
        used[r["agent"]] = used.get(r["agent"], 0) + 1
    assert set(used.values()) == {2, 3} and len(used) == 32, used
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"{BANK}-W.jsonl"), "w") as f:
        for r in rows:
            # the row's own keys in a fixed order; the schema's as the engine built them: the order is what is asked
            f.write(json.dumps({k: r[k] for k in sorted(r)}) + "\n")
    return check(out_dir)


def same(old_path: str, new_dir: str) -> dict:
    """Which points' requests differ between an earlier bank file and this one: the prompt, the grammar, or what the
    graders and the bars are told (act, flags). Everything else must be asked again nowhere."""
    old = {r["point"]: r for r in map(json.loads, open(old_path))}
    new = {r["point"]: r for r in load(new_dir)}
    keys = ("prompt", "schema", "fields", "act", "h_false", "c_false", "p_false", "kind", "line")
    # json.dumps: the order of a schema's properties is part of what is asked (L46), and dicts compare without it
    moved = {p: [k for k in keys if json.dumps(old[p].get(k)) != json.dumps(new[p].get(k))] for p in new if p in old}
    moved = {p: ks for p, ks in moved.items() if ks}
    asked = sorted(p for p, ks in moved.items() if set(ks) & {"prompt", "schema", "fields", "kind"})
    groups = {}
    for p in asked:
        g = new[p]["case"] + ("-" + new[p]["offer"] if new[p]["case"] == "yes" else "")
        groups[g] = groups.get(g, 0) + 1
    return {"points": [len(old), len(new)], "only_in_one": sorted(set(old) ^ set(new)), "same": len(new) - len(moved),
            "to_ask_again": asked, "to_ask_again_by_case": groups,
            "flags_only": {p: ks for p, ks in moved.items() if p not in asked}}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "build":
        res = build(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "same":
        res = same(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        res = check(sys.argv[2])
        res["selftest"] = selftest(sys.argv[2])
    else:
        sys.exit(__doc__)
    print(json.dumps(res, indent=1))
    sys.exit(1 if res.get("bad") or res.get("selftest", {}).get("missed") or res.get("only_in_one") else 0)
