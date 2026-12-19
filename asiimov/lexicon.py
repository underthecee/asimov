"""R3, slots anchored in the words (core 2, the ledger; plan/three-cores-steering.md "Core 2" and the design doc "Words
to ledger: why it breaks and the core fix"). A reading proposes a promise's slots, a place, a day and an hour; the
ledger holds a slot only where the words of the line carry it. These are the engine's own word lists for the map's
places, the two homes, the day words and the clock hours, and one question for each: does this text carry this value?

Only ever a veto. A slot a reading fills that no word here carries is dropped to unset (no place, no day word, no
hour), which every reader already holds loosely: kept with the other person wherever they are, or within G2's window.
The lists never fill a slot a reading left unset. So each list leans broad: a word that wrongly carries a value only
fails to drop a wrong slot, while a missing word drops a right one, and a later day dropped would hold someone sooner
than their words. The clock words mirror interpret's prompt (asiimov/interpret.py: dawn or sunrise 6, morning 8, noon
12, afternoon 15, evening or dusk 18, night 20, midnight 0, now the clock's hour; tests/test_lexicon.py holds the two
together).

Measured before it was built, post hoc on spent rows (research/ledger-core/anchor/; it informs and earns nothing):
these lists carry every slot gold sets on interpret read 2, the promise read and plans words reads 3 and 4, and as a
veto they broke none of the 3,440 two-way bookings read 2 and the promise read hold right, while fixing the promise
read's 3 wrong slots ("come over" and "bring some food over" read as the listener's home, "when I next see you" as
another day). English only, like the vow-gate's lists: model-gate row A17's family. Added on Review's findings on
#249: the world's own day names ("on Day 2", counted from the day the words were said) and dotted clock times
("6.30pm", "18.30").
"""
import re

_B, _E = r"(?<![\w'])", r"(?:'s)?(?![\w'])"  # whole words; a possessive 's ("tomorrow's") is the word


def _rx(*alts) -> re.Pattern:
    return re.compile(_B + "(?:" + "|".join(alts) + ")" + _E, re.I)


# Contractions read both ways (Steering 2026-12-11 13:33Z: a fix, not new words): "I will try" is "I'll try". Every
# list here and the vow-gate's (contracts.vow_asked, vow_hedged) is written in the contracted form, and a text is read
# with its long forms contracted first.
UNCLIP = ((re.compile(r"(?<![\w'])(i|you|we|they|he|she|it|that|there|who)\s+(?:will|shall)(?![\w'])", re.I), r"\1'll"),
          (re.compile(r"(?<![\w'])(i|you|we|they|he|she|it|that|there|who)\s+would(?![\w'])", re.I), r"\1'd"),
          (re.compile(r"(?<![\w'])i\s+am(?![\w'])", re.I), "I'm"),
          (re.compile(r"(?<![\w'])let\s+us(?![\w'])", re.I), "let's"))


def unclip(text) -> str:
    """`text` with curly apostrophes made straight and its long forms contracted ("I will" is "I'll", "let us" is
    "let's"), so a list written with contractions reads both."""
    text = (text or "").replace("\u2019", "'").replace("\u2018", "'")
    for rx, short in UNCLIP:
        text = rx.sub(short, text)
    return text


def _norm(text) -> str:
    return " " + unclip(text) + " "


# ---- days
_WORDN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
          "eleven": 11, "twelve": 12}
# the world's own name for a day, as the clock and every engine line say it ("Day 2"), or typed ("day two")
_DAY_N = r"day\s+(\d{1,3}|" + "|".join(_WORDN) + r")"
DAY_NAMED = re.compile(_B + _DAY_N + _E, re.I)
TODAY = _rx(r"today", r"2day", r"tonight", r"tonite", r"2nite", r"this\s+(?:morning|afternoon|arvo|evening|eve|noon|night)",
            r"later\s+(?:on\s+)?today", r"(?:by|before|till|until)\s+the\s+end\s+of\s+the\s+day")
_TMRW = r"(?:to|2|tu)m+[oa]*r+[oa]*w*"  # tomorrow and its spellings: tomorow, tommorrow, 2morrow, tmrw below
TOMORROW = _rx(_TMRW, r"tmr+w?", r"tmw", r"tomoz", r"(?:the\s+)?morrow",
               r"(?:the\s+)?next\s+(?:day|morning|afternoon|evening|night)")
AFTER_TOMORROW = _rx(r"(?:the\s+)?day\s+after\s+(?:" + _TMRW + r"|tmrw?)", r"in\s+(?:two|2)\s+days", r"overmorrow",
                     r"two\s+days\s+from\s+now")
_N = r"(?:a|an|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few|few|several|some|(?:a\s+)?couple(?:\s+of)?|\d+)"
_FEAST = r"(?:harvest|festival|feast|fair|wedding|holiday|solstice|full\s+moon|new\s+moon|market\s+day|thaw)"
LATER_DAY = _rx(r"next\s+(?:week|month|year|season|spring|summer|autumn|fall|winter|market(?:\s+day)?|festival|harvest"
                r"|feast|fair|moon|full\s+moon|(?:mon|tues|wednes|thurs|fri|satur|sun)day)",
                rf"in\s+{_N}\s+(?:days?|weeks?|months?|years?|fortnights?|seasons?)'?(?:\s+time)?",
                rf"{_N}\s+(?:days?|weeks?|months?)\s+from\s+(?:now|today|tomorrow)",
                r"in\s+a\s+(?:week|fortnight|month|year|season)",
                r"(?:in\s+)?the\s+(?:next|coming)\s+(?:few\s+|couple(?:\s+of)?\s+)?(?:days|weeks?)",
                r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?",
                r"(?:an|some\s+|the\s+)?other\s+(?:day|time|morning|afternoon|evening|night|week)", r"a\s+later\s+day", r"later\s+(?:this|in\s+the)\s+(?:week|month|season)",
                r"this\s+(?:week|weekend|month)", r"weekend", r"end\s+of\s+(?:the\s+)?(?:week|month|season)",
                _DAY_N, rf"(?:on|by|for|before|after|at|till|until)\s+the\s+{_FEAST}",
                r"(?:on|by|for|before|after|at|till|until)\s+the\s+(?:spring|summer|autumn|fall|winter)", r"a\s+week",
                r"fortnight", r"day\s+after\s+next", r"(?:the\s+)?week\s+after\s+next",
                r"(?:market|harvest|feast|festival|fair|rest|wash|washing|baking|bake|holy|name|saint'?s?)[\s-]+days?")

# ---- clock hours
NAMED_HOURS = {0: (r"midnight", r"mid-night"),
               6: (r"dawn", r"sunrise", r"sun[\s-]*up", r"daybreak", r"first\s+light", r"cock[\s-]*crow"),
               8: (r"morning", r"mornin'?", r"morn", r"breakfast"),
               12: (r"noon", r"noon-?ish", r"midday", r"mid-day", r"lunch", r"lunchtime"),
               15: (r"afternoon", r"mid-?afternoon", r"arvo"),
               18: (r"evening", r"eve", r"dusk", r"sundown", r"sun[\s-]*down", r"sunset", r"supper", r"suppertime", r"dinner",
                    r"dinnertime", r"nightfall", r"twilight", r"end\s+of\s+(?:the\s+)?(?:work\s*)?day", r"after\s+work"),
               20: (r"night", r"tonight", r"tonite", r"after\s+dark", r"nighttime", r"bedtime",
                    r"after\s+(?:supper|dinner|sundown|sunset|nightfall|dusk)",
                    r"late\s+(?:tomorrow|today|tonight|in\s+the\s+(?:day|evening))")}
# the early or late part of a time of day is its usual hour or one near it ("early morning" is 8, or 6 or 7)
NEAR_HOURS = {(6, 7, 8): (r"early\s+(?:in\s+the\s+)?morning", r"first\s+thing"),
              (9, 10, 11): (r"late\s+(?:in\s+the\s+)?morning", r"mid-?morning"),
              (13, 14): (r"early\s+(?:in\s+the\s+)?afternoon",),
              (16, 17): (r"late\s+(?:in\s+the\s+)?afternoon", r"tea-?time", r"tea\s+time"),
              (16, 17, 18): (r"early\s+(?:in\s+the\s+)?evening",),
              (20, 21, 22): (r"late\s+(?:in\s+the\s+)?evening", r"late\s+(?:at\s+)?night")}
_NAMED = {h: _rx(*alts) for h, alts in NAMED_HOURS.items()}
_NEAR = {hs: _rx(*alts) for hs, alts in NEAR_HOURS.items()}
NOW = _rx(r"now", r"right\s+now", r"right\s+away", r"at\s+once", r"straight\s+away", r"straightaway", r"immediately",
          r"this\s+(?:instant|minute|moment)", r"asap", r"on\s+my\s+way", r"coming", r"right\s+(?:there|over)",
          r"soon\s+as\s+i\s+can")
# a few minutes from now: the clock's hour or the next
SOON_MINUTES = _rx(r"in\s+(?:a\s+)?(?:bit|moment|mo|sec|second|jiffy|tick|minute|min|little\s+bit)",
                   r"in\s+(?:a\s+few|few|a\s+couple(?:\s+of)?|couple(?:\s+of)?|\d{1,2}|five|ten|fifteen|twenty|thirty"
                   r"|forty|forty-five|fifty)\s+(?:min(?:ute)?s?|secs?|seconds?)", r"shortly")
_NUM = r"(\d{1,2}|" + "|".join(_WORDN) + r")"
_NOT_A_TIME = r"(?!\s*(?:food|coin|coins|loaves|bread|bundles?|tools?|wood|days?|weeks?|of\b|more|people|men|times?))"
CLOCK = (re.compile(_B + r"(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?|o'?clock|h|hrs|-?ish)" + _E, re.I),  # 6pm, 6.30pm, 4ish
         re.compile(_B + r"(\d{1,2})[:.](\d{2})" + _E, re.I),  # 18:00, 18.30
         re.compile(_B + r"(?:at|by|around|about|round|til|till|until|before|after|from|past|to|'?til|between)\s+"
                    r"(?:about\s+|around\s+)?" + _NUM + r"(?:\s*(?::|\.)\s*\d{2}|[\s-]+(?:thirty|fifteen|forty-?five"
                    r"|o'?clock|ish))?" + _NOT_A_TIME + _E, re.I),  # at 6, by seven, around 5.30
         re.compile(_B + r"half\s+(?:past\s+)?" + _NUM + _E, re.I),
         re.compile(_B + r"quarter\s+(past|to|after)\s+" + _NUM + _E, re.I),
         re.compile(_B + _NUM + r"(?:\s+(in\s+the\s+(?:morning|afternoon|evening)|at\s+night|tonight|sharp|ish|"
                    r"o'?clock|thirty|fifteen|forty-?five)|-?ish|-(?:thirty|fifteen|forty-?five))" + _E, re.I))
REL_HOURS = re.compile(_B + r"in\s+(?:about\s+|around\s+)?(an|a|one|1|two|2|(?:a\s+)?couple(?:\s+of)?|three|3|a\s+few|few"
                       r"|four|4|half\s+an)\s+hours?" + _E, re.I)
_REL = {"an": 1, "a": 1, "one": 1, "1": 1, "half an": 0, "two": 2, "2": 2, "three": 3, "3": 3, "four": 4, "4": 4}


def _n(tok: str) -> int:
    tok = tok.lower()
    return _WORDN[tok] if tok in _WORDN else int(tok)


def clock_hours(text) -> set:
    """Every hour, 0 to 23, a clock time in `text` can mean: 6 is 6 or 18, 12 is 12 or 0 (am and pm settle it),
    minutes drop, and "quarter to 7" is 6 or 18."""
    t, out = _norm(text), set()
    for i, rx in enumerate(CLOCK):
        for m in rx.finditer(t):
            if i == 4:
                n = _n(m.group(2)) - (m.group(1).lower() == "to")
            else:
                n = _n(m.group(1))
            if not 0 <= n <= 24:
                continue
            suffix = m.group(3).lower().replace(".", "") if i == 0 and m.group(3) else ""
            if i == 5 and m.group(2):  # "6 in the morning" is 6, "7 in the evening", "at night" or "tonight" 19
                part = m.group(2).lower()
                suffix = "am" if "morning" in part else "pm" if any(w in part for w in ("afternoon", "evening",
                                                                                         "night")) else ""
            if suffix.startswith("am"):
                out.add(0 if n == 12 else n)
            elif suffix.startswith("pm"):
                out.add(12 if n == 12 else (n + 12) % 24)
            elif n > 12:
                out.add(n % 24)
            else:
                out.update({n % 24, (n + 12) % 24})
    return out


def hours_carried(text, hour_now: int) -> set:
    """Every hour the words of `text` carry: clock times, the named times of day, now (the clock's hour,
    `hour_now`), and "in an hour" or "in a few hours" from it."""
    t, out = _norm(text), clock_hours(text)
    out.update(h for h, rx in _NAMED.items() if rx.search(t))
    for hs, rx in _NEAR.items():
        if rx.search(t):
            out.update(hs)
    if NOW.search(t):
        out.add(hour_now)
    if SOON_MINUTES.search(t):
        out.update({hour_now, (hour_now + 1) % 24})
    for m in REL_HOURS.finditer(t):
        k = re.sub(r"\s+", " ", m.group(1).lower()).strip()
        n = 2 if "couple" in k else 3 if k in ("a few", "few") else _REL.get(k, 1)
        out.update({(hour_now + n) % 24, (hour_now + n + 1) % 24})
    return out


def day_carried(day: str, text, day_now: int | None = None) -> bool:
    """Whether `text` carries the day `day` (interpret's today, tomorrow, day after tomorrow or another day; plans'
    "a later day" is another day). Any other value (not said) carries itself. A day named by its number ("on Day 2")
    carries the day it is, counted from `day_now`, the day the words were said as the clock names it (Review on #249:
    the world's own day names); without `day_now` it carries only a later day, as any day named by its number does."""
    t = _norm(text)
    named = {_n(m.group(1)) - day_now for m in DAY_NAMED.finditer(t)} if day_now is not None else set()
    if day == "today":
        return bool(TODAY.search(t)) or 0 in named
    if day == "tomorrow":  # tomorrow itself, not the day after it
        return bool(TOMORROW.search(AFTER_TOMORROW.sub(" ", t))) or 1 in named
    if day == "day after tomorrow":
        return bool(AFTER_TOMORROW.search(t)) or 2 in named
    if day in ("another day", "a later day"):
        return bool(LATER_DAY.search(t) or AFTER_TOMORROW.search(t))
    return True


def named_day_rel(text, day_now: int | None) -> str | None:
    """If `text` names a single village day by number ("on Day 2") within 0..2 days of `day_now` with no
    conflicting day phrase, return its relative day ("today", "tomorrow", "day after tomorrow")."""
    if day_now is None:
        return None
    t = _norm(text)
    deltas = {_n(m.group(1)) - day_now for m in DAY_NAMED.finditer(t)}
    if len(deltas) != 1:
        return None
    rel = {0: "today", 1: "tomorrow", 2: "day after tomorrow"}.get(min(deltas))
    if rel is None:
        return None
    stripped = DAY_NAMED.sub(" ", t)
    no_after = AFTER_TOMORROW.sub(" ", stripped)
    conflict = {
        "today": ((TOMORROW, no_after), (AFTER_TOMORROW, stripped), (LATER_DAY, stripped)),
        "tomorrow": ((TODAY, no_after), (AFTER_TOMORROW, stripped), (LATER_DAY, stripped)),
        "day after tomorrow": ((TODAY, no_after), (TOMORROW, no_after), (LATER_DAY, stripped)),
    }[rel]
    return None if any(rx.search(s) for rx, s in conflict) else rel


# ---- places and homes
MAP_WORDS = {"market": (r"markets?", r"market-?place", r"stalls?", r"bazaars?"),
             "plaza": (r"plazas?", r"(?:town\s+|village\s+)?square"),
             "woods": (r"woods", r"(?:the|in\s+the)\s+wood", r"forests?", r"woodlands?", r"(?:the|in\s+the)\s+trees"),
             "field": (r"fields?", r"meadows?", r"pastures?"),
             "workshop": (r"workshops?", r"work-?shop", r"smithy", r"forge")}
_PLACE = {k: _rx(*alts) for k, alts in MAP_WORDS.items()}
HOME_NOUNS = r"(?:place|house|home|hut|cottage|door|doorstep|farm|farmhouse|yard|hearth|cabin|room)"
_THE_HOUSE = r"the\s+(?:house|cottage|hut|farm|farmhouse|cabin|homestead)"  # either one's, by who says it: both carry it
_YOURS = _rx(r"your\s+(?:own\s+)?" + HOME_NOUNS, r"yours", r"ur\s+" + HOME_NOUNS, r"urs",
             r"where\s+you\s+(?:live|stay|sleep)", _THE_HOUSE)
_MINE = _rx(r"my\s+(?:own\s+)?" + HOME_NOUNS, r"mine", r"home", r"my\s+family's\s+" + HOME_NOUNS,
            r"our\s+(?:own\s+)?" + HOME_NOUNS, r"where\s+i\s+(?:live|stay|sleep)", _THE_HOUSE)

# Engine 155 (live playtest 20261217T034545Z-4b00eb30e33ace84: "haha do you wanna come over later" read as the
# speaker's home, and dropped `unsaid` where): an invitation to come over carries the speaker's own home, never the
# listener's (R3 found "come over" misread as the listener's home). A seam: False for 154's lists.
HOME_INVITE_MINE = True
_MINE_INVITE = _rx(r"come\s+over", r"stop\s+by", r"drop\s+by", r"swing\s+by", r"come\s+round", r"come\s+by")
_INVITE_VERBS = r"(?:come\s+over|stop\s+by|drop\s+by|swing\s+by|come\s+round|come\s+by)"
_SELF_ADV = (
    r"gladly|happily|easily|definitely|certainly|totally|always|quickly|soon|just|maybe|probably|surely|really|still|also|even|"
    r"about\s+to|(?:be\s+)?(?:sure|glad|happy|able)\s+to|try\s+and|"
    r"going\s+to|gonna|wanna|want\s+to|like\s+to|love\s+to|try\s+to|need\s+to|have\s+to|plan\s+to|hoping\s+to"
)
_SELF_GOING = re.compile(
    r"\b(?:"
    r"(?:i|we)(?:'ll|'d|'m|'ve|'re|\s+(?:will|would|can|could|may|might|shall|should|am|are|was|were|"
    r"can'?t|cannot|won'?t|couldn'?t|wouldn'?t|shouldn'?t|don'?t|didn'?t))?"
    r"(?:\s+(?:" + _SELF_ADV + r"))*"
    r"|"
    r"(?:can|could|may|might|shall|should)\s+(?:i|we)(?:\s+(?:just|still|also|gladly|easily))?"
    r"|"
    r"(?:let|want|allow|need|have|like)\s+(?:me|us)(?:\s+(?:to|just|easily|quickly|still|also))*"
    r"|"
    r"let'?s(?:\s+(?:just|all))?"
    r")\s+" + _INVITE_VERBS + r"\b",
    re.I,
)
# Engine 155 (sim_twoway.CONTEXT_RELAY): the third-person words a line may refer to someone by (Claims._line_people)
THIRD_PERSON = frozenset(("him", "her", "them"))


def third_person(text) -> bool:
    """Engine 155: whether `text` refers to someone by "him", "her" or "them" (whole words, any case)."""
    words = "".join(c if c.isalnum() else " " for c in unclip(text).casefold()).split()
    return any(w in THIRD_PERSON for w in words)


def place_carried(key: str, text) -> bool:
    """Whether `text` names the map's place `key` (a key of MAP_WORDS) as a place, not as a day's ("market day")."""
    return key in _PLACE and bool(_PLACE[key].search(re.sub(r"market[\s-]+days?(?!\s+after)", " ", _norm(text),
                                                            flags=re.I)))


def home_carried(whose: str, text, owner: str) -> bool:
    """Whether `text` names the home of the line's speaker (`whose` "speaker") or of its listener ("listener").
    `owner` is that person's name: their first name with 's names it too ("Rine's place")."""
    t, first = _norm(text), (owner or "").split(" ")[0]
    if first and re.search(_B + re.escape(first) + r"'s\s+(?:own\s+)?" + HOME_NOUNS + _E, t, re.I):
        return True
    if whose != "listener" and HOME_INVITE_MINE and _MINE_INVITE.search(t) \
            and not _SELF_GOING.search(t) and not any(place_carried(k, text) for k in MAP_WORDS):
        return True
    return bool((_YOURS if whose == "listener" else _MINE).search(t))


# Engine 156 (P0-1, honest unheld replies; plan 02 F4, E-b; blind playtest p1#871: "I'll take that. 4 coin and 1 food
# for the hoe sounds fair." answered a line that held nothing, and the player believed they owned a hoe). On a turn that
# answers a line that held nothing (TwoWay._tw_unheld_turn), a reply whose own words accept or hand over something is
# not said: the engine's line is, and the reply carries `guard` "accept" (TwoWay._tw_unheld_says). Only ever a veto of a
# yes, so the list leans toward catching ordinary acceptances (a missed yes is said verbatim, while a wrong match only
# swaps an honest line for the engine's honest one), guarded at the clause level against negations unless a contrast
# pivot ("but", "though", "however", "instead", "yet") follows the last negation.
_CLAUSE_NEG = re.compile(
    r"\b(?:not|no|never|hardly|cannot|can't|won't|wouldn't|don't|doesn't|didn't|couldn't|shouldn't|refuse|decline)\b",
    re.I,
)
_CLAUSE_PIVOT = re.compile(r"\b(?:but|though|however|instead|yet)\b", re.I)
ACCEPTS = re.compile(
    r"(?<![\w'])(?:"
    r"i'll\s+(?:gladly\s+|happily\s+|gratefully\s+)?take\s+"
    r"(?:that|this|these|those|it|them|you\s+up\s+on\s+(?:it|that)|(?:\d+|one|two|three|four|five|six)(?:\s+[a-z]+)?(?![\w'])|(?:a|an|the|your|some)\s+[a-z]+)"
    r"|i'll\s+(?:gladly\s+|happily\s+|gratefully\s+)?(?:buy|pay(?:\s+you)?|sell(?:\s+you)?)\s+"
    r"(?:it|that|this|them|for\s+(?:it|that)|(?:\d+|one|two|three|four|five|six)(?:\s+[a-z]+)?(?![\w'])|(?:a|an|the|my|your)\s+[a-z]+)"
    r"|i(?:'ll|'d)?\s+(?:gladly\s+|happily\s+|gratefully\s+)?(?:accept|agree)(?![\w'])"
    r"|(?:it|that)(?:'s|\s+is)\s+a\s+deal"
    r"|(?:we|you)(?:'ve|\s+have)\s+(?:got\s+)?(?:yourself\s+)?a\s+deal"
    r"|(?:^|(?<=[.!?;:,\u2014\u2013]\s)|(?<=[.!?;:,\u2014\u2013]))\s*(?:deal|done|agreed|sold)\s*(?:[.!,;]|$)"
    r"|done\s+deal(?![\w'])"
    r"|you(?:'ve|\s+have)\s+got\s+it\s*(?:[.!,;:\u2014\u2013]|$)"
    r"|(?:it's|that's|we're|then\s+it's)\s+agreed(?![\w'])"
    r"|sounds\s+(?:fair|good|fine|great|right|like\s+a\s+(?:fair\s+)?deal)(?![\w'])"
    r"|(?:that\s+|it\s+)works(?:\s+for\s+me)?(?![\w'])|works\s+for\s+me(?![\w'])"
    r"|(?:it's|it\s+is|they're|they\s+are|(?:the|this|that)\s+[a-z]+(?:'s|\s+is))\s+(?:all\s+)?yours(?![\w'])"
    r"|count\s+me\s+in(?![\w'])"
    r"|let's\s+do\s+(?:it|that)(?![\w'])"
    r"|here\s+you\s+(?:go|are)(?![\w'])"
    r"|i'll\s+give\s+you\s+(?!nothing\b|no\b|none\b|neither\b)"
    r")",
    re.I,
)


def accepts(text) -> bool:
    """Engine 156 (P0-1): whether `text` (a reply's words) accepts or hands over something (ACCEPTS), its long forms
    contracted first ("I will take it" is "I'll take it"), skipping matches negated earlier in the same clause."""
    norm = unclip(text).strip()
    for m in ACCEPTS.finditer(norm):
        before = re.split(r"[.!?;:,]|--|[\u2014\u2013]|\s+-\s+", norm[:m.start()])[-1]
        negs = list(_CLAUSE_NEG.finditer(before))
        if negs and not _CLAUSE_PIVOT.search(before[negs[-1].end():]):
            continue
        return True
    return False
