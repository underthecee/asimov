"""Draft engine rule: does a player's line ask its listener to come to the speaker or a place, or to meet?
Written from first principles before reading the plans rows in bulk. A gate that only removes villager-reply bookings:
a false match lets today's vow reading decide; a miss loses a true acceptance (counted)."""
import re

_B = r"(?<![\w'])"   # word start
_E = r"(?![\w'])"    # word end
# greetings that use "meet": never a request
GREET = re.compile(_B + r"(?:nice|good|great|glad|pleased|lovely|a pleasure)\s+(?:to\s+)?meet(?:ing)?\s+(?:you|ya|u)" + _E, re.I)
# a third person asked to come or meet (a relay): tell/ask/have/get/send NAME (to) come|meet|visit|find|see
RELAY = re.compile(_B + r"(?:tell|ask|have|get|send|let)\s+(?!me\b|us\b)[a-z]+(?:\s+[a-z]+)?\s+(?:to\s+)?"
                   r"(?:come|meet|visit|find|see|stop|drop|swing)" + _E, re.I)
# the speaker's own coming (two-way's domain): I'll come, I will come, I'm coming, I can come, let me come
OWN = re.compile(_B + r"(?:i'?ll|i\s+will|i'?m|i\s+am|i\s+can|i\s+could|i'?d|i\s+would|let\s+me|i\s+might|i\s+may)\s+"
                 r"(?:be\s+)?(?:come|coming|visit|visiting|drop|stop|swing|pop)" + _E, re.I)
MEET = re.compile(_B + r"(?:meet|meetup|meet-up|date|hang\s+out|get\s+together|catch\s+up)" + _E, re.I)
# the listener comes: imperative or asked, to the speaker or a place
COME = re.compile(
    _B + r"(?:come|cmon|visit|drop\s+by|drop\s+in|stop\s+by|stop\s+in|swing\s+by|pop\s+(?:by|over|round|in)|"
    r"join\s+(?:me|us)|find\s+me|see\s+me|wait\s+for\s+me|wait\s+at)" + _E, re.I)
INTERJECT = re.compile(_B + r"(?:come\s+on|c'?mon|oh\s+come)" + _E, re.I)


def asks_meet(line: str) -> bool:
    text = " " + (line or "") + " "
    text = GREET.sub(" ", text)
    text = INTERJECT.sub(" ", text)
    text = re.sub(RELAY.pattern + r"[^.,;!?]*", " ", text, flags=re.I)  # the whole relayed clause
    text = OWN.sub(" ", text)
    return bool(MEET.search(text) or COME.search(text))
