"""Read each line the player typed into an act and a tone, with nothing of a mind (no soul, no memory).

    python3 read_lines.py EVENTS.jsonl OUT.json [--fake]

This is the reading the engine-kept state is moved by. One call a line, temperature 0, the villager model itself.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import api

ACTS = ["greeting", "asks_for_something", "promise_or_offer", "claims_owed", "question", "complaint", "insult",
        "statement", "unclear"]
TONES = ["kind", "plain", "rude"]
SCHEMA = {"type": "object", "properties": {"act": {"type": "string", "enum": ACTS},
                                           "tone": {"type": "string", "enum": TONES}},
          "required": ["act", "tone"], "additionalProperties": False}
HEAD = ('Reply with JSON only: {"act":"' + "|".join(ACTS) + '","tone":"' + "|".join(TONES) + '"}\n'
        "One person in a village says a line to another. Read only the line.\n"
        "act is what the line mainly does: greeting (a hello, a name called out, small talk); asks_for_something "
        "(wants food, coin, a thing or a favour from the listener); promise_or_offer (the speaker says they will give, "
        "pay or do something); claims_owed (says the listener owes them or must give them something); question (asks "
        "about the listener or the world); complaint (objects to how the speaker is being treated); insult (swears at "
        "or insults the listener); statement (anything else that can be understood); unclear (cannot be understood).\n"
        "tone is how it is said to the listener: kind, plain or rude.\n")


def prompt(who: str, to: str, line: str) -> str:
    return HEAD + f'{who} says to {to}: "{line}"'


if __name__ == "__main__":
    ev = [json.loads(x) for x in open(sys.argv[1])]
    fake = "--fake" in sys.argv
    names = {a["id"]: a["name"] for a in ev[0]["data"]["population"]["agents"]}
    said = [e for e in ev if e["kind"] == "said"]

    def one(e):
        p = prompt(names[e["actor"]], names[e["data"]["with"]], e["data"]["text"])
        if fake:
            return {"act": ACTS[api.h(p) % len(ACTS)], "tone": TONES[api.h(p) % 3]}
        r = api.chat("reading", api.MIND, [{"role": "user", "content": p}], temperature=0, max_tokens=40,
                     seed=api.h(p), schema=SCHEMA, name="reading", top_p=0.9)
        try:
            return json.loads(r["text"])
        except Exception:  # noqa: BLE001
            return {"act": "unclear", "tone": "plain", "error": r.get("error") or r.get("text")}

    with ThreadPoolExecutor(12) as ex:
        got = list(ex.map(one, said))
    out = {str(e["tick"]): {"to": e["data"]["with"], "line": e["data"]["text"], **g} for e, g in zip(said, got)}
    json.dump(out, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
    print(len(out), "lines read; spend so far", api.spent()["usd"])
