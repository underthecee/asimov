"""interpret (plan/interpret-design.md; Steering 2026-12-11 06:22Z, plan/neon-audit-steering.md): one reading of each
line, said by one person to another face to face, that sees the conversation.

The rule the design rests on: a line is read once, by one reader that sees the conversation; the ledger books what a
line commits its own speaker to, and a proposal only when the other side agrees in words. The reader is symmetric (it
reads a line said by A to B, whoever of the two is the player), asked at temperature 0 with a strict schema, and sees
no soul and no memory: the last lines between the two, what stands between them, the clock and the places.

Step 1 (this module and Sim's shadow): the reading is asked off the critical path and logged as a mind event
(`mind_interpret`) beside today's readings; it moves nothing. Step 2 books from it, and only after its registered
blind read passes (research/interpret/read-1/registration.md). The prompt below is the one that read reads.
"""
import json

ACTS = ("chat", "tells", "asks", "gives", "promises", "proposes", "answers")
BY = ("speaker", "listener", "both", "someone else")
GOODS = ("food", "coin", "wood", "tools", "hoe", "axe", "remedy")
WHAT = (*GOODS, "something else", "visit", "meeting", "nothing")
COUNT = tuple(str(n) for n in range(1, 10)) + ("all",)
NO_PLACE, OFF_LIST = "not said", "not on the list"
DAY = ("today", "tomorrow", "day after tomorrow", "not said", "another day")
HOUR = tuple(str(h) for h in range(24)) + ("not said",)
ANSWER = ("yes", "no", "neither", "none")
SURE = ("clear", "unsure")
FIELDS = ("quote", "act", "by", "what", "count", "where", "day", "hour", "answer", "sure")
# the map's named places a line may name, in the words the prompt lists them by (contracts.PLAN_PLACES' keys)
PLACE_WORDS = {"market": "the market", "plaza": "the plaza", "woods": "the woods", "field": "the field",
               "workshop": "the workshop"}
EARLIER = 4  # the earlier lines between the two the reading sees, oldest first
INTERPRET_LINE, INTERPRET_REPLY = 14, 15  # the readings' mind events: a player's line (found by its listener, the
# filing tick and this) and a villager's reply to the player (by the villager, the tick and this); minds.mind_key.
# 12 and 13 are living's dawn and turn (sim_living.ATTEMPT), which a living villager can ask in the same tick.


def home(name: str) -> str:
    return f"{name}'s home"


def places(speaker: str, listener: str, world=PLACE_WORDS) -> list[str]:
    """The `where` values a line between these two may take: the map's places, the two homes, and the two ways out."""
    return [PLACE_WORDS[k] for k in PLACE_WORDS if k in world] + [home(speaker), home(listener), NO_PLACE, OFF_LIST]


def clock(day: int, time: str) -> str:
    return f"Day {day}, {time}"


def _when(day: str, hour: str) -> str:
    at = "" if hour == "not said" else f" at {int(hour):02d}:00"
    if day == "not said":
        return at.strip()
    word = {"day after tomorrow": "the day after tomorrow", "another day": "on another day"}.get(day, day)
    return f"{word}{at}"


def _where(where: str) -> str:
    if where == NO_PLACE:
        return ""
    if where == OFF_LIST:
        return "somewhere not on the list"
    return f"in {where}" if where == "the woods" else f"at {where}"


def _goods(what: str, count) -> str:
    return f"{count} {what}"


def standing_words(item: dict, speaker: str, listener: str) -> str:
    """One thing that stands between the two when the line is said, in the engine's words. `item` names the two as
    "speaker" and "listener": {"kind": "ask"|"quote"|"proposal"|"promise", "by", and its terms}."""
    by = speaker if item["by"] == "speaker" else listener
    other = listener if item["by"] == "speaker" else speaker
    what, count = item.get("what"), item.get("count", 1)
    slots = " ".join(x for x in (_where(item.get("where", NO_PLACE)),
                                 _when(item.get("day", "not said"), str(item.get("hour", "not said")))) if x)
    slots = f" {slots}" if slots else ""
    if item["kind"] == "ask":
        return f"{by} asked {other} for {_goods(what, count)} now, and {other} hasn't answered."
    if item["kind"] == "quote":
        return f"{by} offered to sell {other} {_goods(what, count)} for {item['price']} coin, and {other} hasn't answered."
    if item["kind"] == "proposal":
        doer = item["doer"]
        if doer == "both":
            ask = f"asked {other} to meet{slots}"
        elif what in GOODS or what == "something else":
            goods = _goods(what, count) if what in GOODS else "something"
            ask = (f"offered to bring {other} {goods}{slots}" if doer == item["by"]
                   else f"asked {other} to bring {by} {goods}{slots}")
        else:
            ask = (f"offered to come and see {other}{slots}" if doer == item["by"]
                   else f"asked {other} to come and see {by}{slots}")
        return f"{by} {ask}, and {other} hasn't answered."
    if item["kind"] == "promise":
        if what in GOODS:
            return f"{by} promised to bring {other} {_goods(what, count)}{slots}. It still stands."
        return f"{by} promised to come and see {other}{slots}. It still stands."
    raise ValueError(f"not a standing item: {item['kind']}")


def interpret_prompt(speaker: str, listener: str, line: str, before: list, standing: list[str], now: str,
                     where: list[str], hour_now: int) -> str:
    """The reading's whole prompt. `before`: up to EARLIER (name, words) pairs, oldest first; `standing`: lines of
    standing_words; `now`: clock(); `where`: places(); `hour_now`: the clock's hour, for "now"."""
    head = ('Reply with JSON only: {"quote":"<the words of the line that carry what it does>",'
            f'"act":"{"|".join(ACTS)}","by":"{"|".join(BY)}","what":"{"|".join(WHAT)}","count":"{"|".join(COUNT)}",'
            f'"where":"{"|".join(where)}","day":"{"|".join(DAY)}","hour":"0|1|...|23|not said",'
            f'"answer":"{"|".join(ANSWER)}","sure":"{"|".join(SURE)}"}}')
    earlier = "\n".join(f'{who}: "{says}"' for who, says in before[-EARLIER:]) or "(nothing yet)"
    stands = "\n".join(f"- {s}" for s in standing) or "- Nothing."
    s, li = speaker, listener
    return (f"{head}\n\nIt is {now}, in a small farming village. {s} and {li} are talking face to face.\n"
            f"Earlier between them:\n{earlier}\nWhat stands between them now:\n{stands}\n\n"
            f'{s} says to {li}: "{line}"\n\n'
            f"What does {s}'s line do?\n"
            f"quote: copy the words of the line that carry what it does.\n"
            f"act: chat for greetings, jokes, flirting, insults, small talk and questions about {li}; tells for news, gossip, feelings,"
            f" the past, {s}'s own plans that promise {li} nothing, or what other people said, want or will do; asks for asking {li} to hand over food,"
            f" coin or a good now; gives for handing {li} something now, or paying back what {s} owes; promises where"
            f" {s} says, on {s}'s own word, that {s} will bring or hand over something later, or come, visit or be"
            f" somewhere for {li}, and {li} need do nothing; proposes for asking for something later that needs {li}: to meet, to come, or to"
            f" bring something; answers for a yes, a no, or neither (a question back, thinking it over, putting it off)"
            f" to something that stands between them. A line that ignores what stands is not an answer to it.\n"
            f"by: who will do it: speaker ({s}), listener ({li}), both for a meeting, someone else for another person."
            f" speaker for chat, tells and answers.\n"
            f"what: the good; something else for any other thing; visit where one comes to the other or to a place"
            f" for them; meeting where both come; nothing for chat, tells and answers.\n"
            f"count: the number said; 1 for a, some or none said, and for a visit, a meeting or nothing; 2 for a"
            f" couple; 3 for a few; all for all or everything.\n"
            f"where: the place the line names for it, from the list. Words that plainly mean a listed place are it:"
            f" {s}'s place, house or home (\"my place\") is {home(s)}; {li}'s (\"your house\") is {home(li)}; the"
            f" forest is the woods; the square is the plaza. {NO_PLACE} where no place is named; {OFF_LIST} for a"
            f" place the list lacks, never the nearest listed one.\n"
            f"day: today (tonight and this evening too), tomorrow, day after tomorrow, another day for any later day"
            f" or a day left open, {DAY[3]} where no day and no time is named. A clock time with no day is today if"
            f" that hour is still to come, else tomorrow.\n"
            f"hour: the clock hour, 0 to 23: 6pm is 18, 6 in the morning is 6, noon is 12, midnight is 0; minutes"
            f" drop. dawn or sunrise 6; morning or breakfast 8; noon, midday or lunch 12; afternoon 15; evening, dusk,"
            f" sundown, sunset, supper or dinner time 18; night, tonight or after dark 20; now, right away or at once is"
            f" {hour_now}. not said where no time is named.\n"
            f"answer: yes, no or neither for answers; none for every other act.\n"
            f"sure: clear where the line plainly does this; unsure where it might or might not (a maybe, a hedge, a"
            f" joke, a line that breaks off).")


def interpret_schema(where: list[str]) -> dict:
    """The strict schema the reading is asked under: every field, in FIELDS' order, each a listed value."""
    enum = {"act": ACTS, "by": BY, "what": WHAT, "count": COUNT, "where": tuple(where), "day": DAY, "hour": HOUR,
            "answer": ANSWER, "sure": SURE}
    props = {k: ({"type": "string"} if k == "quote" else {"type": "string", "enum": list(enum[k])}) for k in FIELDS}
    return {"type": "object", "properties": props, "required": list(FIELDS), "additionalProperties": False}


def interpret_read(out, where: list[str]) -> dict | None:
    """A parsed reply as the reading it is, or None where it is out of form (a field missing or not a listed value):
    a reading out of form books nothing."""
    if not isinstance(out, dict):
        return None
    enum = {"act": ACTS, "by": BY, "what": WHAT, "count": COUNT, "where": where, "day": DAY, "hour": HOUR,
            "answer": ANSWER, "sure": SURE}
    if any(not isinstance(out.get(k), str) for k in FIELDS) or any(out[k] not in v for k, v in enum.items()):
        return None
    return {k: out[k] for k in FIELDS}


def parse(raw: str, where: list[str]) -> dict | None:
    try:
        return interpret_read(json.loads(raw), where)
    except (ValueError, RecursionError):
        return None
