"""Draft engine rule v2 (v1 707689fd + a rendezvous form): does a player's line ask its listener to come or meet?
v1: an explicit meet/come/visit word addressed to the listener (greetings, 'come on', relays and the speaker's own
coming taken out). v2 adds: a line naming a place of the village AND a time ahead, said in the present or future,
is rendezvous talk ("Plaza tomorrow at noon?"). Only removes villager-reply bookings: a false match lets today's
reading decide; a miss loses a true acceptance."""
import re
from asks_meet_v1 import asks_meet as _v1

_B, _E = r"(?<![\w'])", r"(?![\w'])"
PLACE = re.compile(_B + r"(?:plaza|square|market|woods?|forest|field|fields|workshop|"
                   r"(?:my|your|our)\s+(?:place|house|home|door|hut|cottage))" + _E, re.I)
AHEAD = re.compile(_B + r"(?:today|tonight|tomorrow|tmrw|tmr|this\s+(?:morning|afternoon|evening)|"
                   r"morning|noon|midday|afternoon|evening|dusk|sundown|sunset|nightfall|night|dawn|sunrise|"
                   r"now|right\s+away|straight\s+away|at\s+once|rn|"
                   r"\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.|o'?clock)|at\s+\d{1,2}(?::\d{2})?)" + _E, re.I)
PAST = re.compile(_B + r"(?:was|were|went|came|met|yesterday|last\s+(?:night|week|time)|ago|did|had)" + _E, re.I)
GREET = re.compile(_B + r"good\s+(?:morning|afternoon|evening|night|day)" + _E, re.I)


def asks_meet(line: str) -> bool:
    if _v1(line):
        return True
    text = GREET.sub(" ", line or "")
    return bool(PLACE.search(text) and AHEAD.search(text) and not PAST.search(text))
