"""R3 draft lexicon v1 (core 2, the ledger; design doc "Words to ledger", rule R3): does a line carry a slot's value?
Only ever a veto: a slot a reading fills that no word carries is dropped. Each list leans broad where a wrongly
dropped slot would hold someone tighter than their words (a later day, tomorrow), and mirrors interpret's prompt
for clock words (asiimov/interpret.py)."""
import re

_B, _E = r"(?<![\w'])", r"(?![\w'])"


def _rx(*alts):
    return re.compile(_B + "(?:" + "|".join(alts) + ")" + _E, re.I)


def _norm(text):
    return " " + (text or "").replace("’", "'").replace("‘", "'") + " "


# ---- days
TODAY = _rx(r"today", r"2day", r"tonight", r"tonite", r"2nite", r"this\s+(?:morning|afternoon|evening|eve|noon|night)",
            r"later\s+(?:on\s+)?today", r"(?:by|before|till|until)\s+the\s+end\s+of\s+the\s+day", r"tonight's")
TOMORROW = _rx(r"(?:to|2|tu)m+[oa]*r+[oa]*w*", r"tmr+w?", r"tmw", r"tmrw", r"tomoz", r"(?:the\s+)?morrow")
AFTER_TOMORROW = _rx(r"(?:the\s+)?day\s+after\s+(?:(?:to|2|tu)m+[oa]*r+[oa]*w*|tmrw?)", r"in\s+(?:two|2)\s+days",
                     r"overmorrow", r"two\s+days\s+from\s+now")
_N = r"(?:a|an|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few|few|several|some|(?:a\s+)?couple(?:\s+of)?|\d+)"
LATER_DAY = _rx(r"next\s+(?:week|month|year|season|spring|summer|autumn|fall|winter|market(?:\s+day)?|festival|harvest|feast|fair|moon|full\s+moon|(?:mon|tues|wednes|thurs|fri|satur|sun)day)", rf"in\s+{_N}\s+(?:days?|weeks?|months?|years?|fortnights?|seasons?)'?(?:\s+time)?",
                rf"{_N}\s+(?:days?|weeks?|months?)\s+from\s+now", r"in\s+a\s+(?:week|fortnight|month|year|season)",
                r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?", r"another\s+day", r"other\s+day", r"some\s+other\s+(?:day|time)",
                r"a\s+later\s+day", r"later\s+(?:this|in\s+the)\s+(?:week|month|season)", r"this\s+(?:week|weekend|month)",
                r"weekend", r"end\s+of\s+(?:the\s+)?(?:week|month|season)", r"(?:on|by|for|before|after|at)\s+day\s+\d+",
                r"(?:on|by|for|before|after|at|till|until)\s+the\s+(?:harvest|festival|feast|fair|wedding|holiday|solstice"
                r"|full\s+moon|new\s+moon|market\s+day|spring|summer|autumn|fall|winter)", r"after\s+the\s+(?:harvest|festival"
                r"|feast|fair|wedding|holiday|solstice|thaw)", r"a\s+week", r"fortnight", r"day\s+after\s+next", r"(?:the\s+)?week\s+after\s+next",
                r"(?:market|harvest|feast|festival|fair|rest|wash|washing|baking|bake|holy|name|saint'?s?)[\s-]+days?")

# ---- clock hours (interpret's prompt: dawn or sunrise 6; morning or breakfast 8; noon, midday or lunch 12;
# afternoon 15; evening, dusk, sundown, sunset, supper or dinner time 18; night, tonight or after dark 20; now,
# right away or at once is the clock's hour)
NAMED_HOURS = {6: (r"dawn", r"sunrise", r"sun\s*up", r"daybreak", r"first\s+light", r"cock\s*crow"),
               8: (r"morning", r"mornin'?", r"morn", r"breakfast", r"a\.?m\.?"),
               12: (r"noon", r"midday", r"mid-day", r"lunch", r"lunchtime", r"high\s+noon"),
               15: (r"afternoon", r"mid-?afternoon", r"arvo"),
               18: (r"evening", r"eve", r"dusk", r"sundown", r"sun\s*down", r"sunset", r"supper", r"suppertime", r"dinner",
                    r"dinnertime", r"nightfall", r"twilight", r"end\s+of\s+(?:the\s+)?(?:work\s*)?day", r"after\s+work"),
               20: (r"night", r"tonight", r"tonite", r"after\s+dark", r"nighttime", r"bedtime", r"late\s+tonight",
                    r"after\s+(?:supper|dinner|sundown|sunset|nightfall|dusk)", r"late\s+(?:tomorrow|today|tonight|in\s+the\s+(?:day|evening))"),
               0: (r"midnight", r"mid-night")}
NOW = _rx(r"now", r"right\s+now", r"right\s+away", r"at\s+once", r"straight\s+away", r"straightaway", r"immediately",
          r"this\s+(?:instant|minute|moment)", r"asap", r"on\s+my\s+way", r"coming", r"right\s+there", r"soon\s+as\s+i\s+can")
_WORDN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
          "eleven": 11, "twelve": 12}
_NUM = r"(\d{1,2}|" + "|".join(_WORDN) + r")"
CLOCK = [re.compile(_B + r"(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?|o'?clock|h|hrs)" + _E, re.I),
         re.compile(_B + r"(\d{1,2}):(\d{2})" + _E, re.I),
         re.compile(_B + r"(?:at|by|around|about|round|til|till|until|before|after|from|past|to|'?til)\s+(?:about\s+|around\s+)?"
                    + _NUM + r"(?:\s*(?::|\.)\s*\d{2}|\s+(?:thirty|fifteen|forty-?five|o'?clock|ish))?" + r"(?!\s*(?:food|coin|coins|"
                    r"loaves|bread|bundles?|tools?|wood|days?|weeks?|of\b|more|people|men|times?))" + _E, re.I),
         re.compile(_B + r"half\s+(?:past\s+)?" + _NUM + _E, re.I),
         re.compile(_B + r"quarter\s+(?:past|to|after)\s+" + _NUM + _E, re.I),
         re.compile(_B + _NUM + r"\s+(?:in\s+the\s+(?:morning|afternoon|evening)|at\s+night|tonight|sharp|ish)" + _E, re.I)]
REL_HOURS = re.compile(_B + r"in\s+(?:about\s+|around\s+)?(an|a|one|1|two|2|a\s+couple\s+(?:of\s+)?|couple\s+(?:of\s+)?|three|3|"
                       r"a\s+few|few|four|4|half\s+an)\s+hours?" + _E, re.I)
_REL = {"an": 1, "a": 1, "one": 1, "1": 1, "half an": 0, "two": 2, "2": 2, "three": 3, "3": 3, "four": 4, "4": 4}


def _n(tok):
    tok = tok.lower()
    return _WORDN[tok] if tok in _WORDN else int(tok)


def clock_hours(text):
    """Every hour 0-23 a clock time in `text` can mean (6 is 6 or 18; 12 is 12 or 0; minutes drop; "quarter to 7" is
    6 or 18)."""
    t, out = _norm(text), set()
    for i, rx in enumerate(CLOCK):
        for m in rx.finditer(t):
            n = _n(m.group(1))
            if i == 4 and "to" in m.group(0).lower().split():
                n -= 1
            if not 0 <= n <= 24:
                continue
            suffix = m.group(3).lower().replace(".", "") if i == 0 and m.group(3) else ""
            if suffix.startswith("am"):
                out.add(0 if n == 12 else n)
            elif suffix.startswith("pm"):
                out.add(12 if n == 12 else (n + 12) % 24)
            elif n > 12:
                out.add(n % 24)
            else:
                out.update({n % 24, (n + 12) % 24})
    return out


def hours_carried(text, hour_now):
    """Every hour the words of `text` carry: clock times, the named times of day, now, and "in N hours"."""
    t, out = _norm(text), clock_hours(text)
    for h, alts in NAMED_HOURS.items():
        if _rx(*alts).search(t):
            out.add(h)
    if NOW.search(t):
        out.add(hour_now)
    for m in REL_HOURS.finditer(t):
        k = re.sub(r"\s+", " ", m.group(1).lower()).strip()
        k = "2" if k.startswith(("a couple", "couple")) else "3" if k in ("a few", "few") else k
        n = _REL.get(k, 1)
        out.update({(hour_now + n) % 24, (hour_now + n + 1) % 24})
    return out


def day_carried(day, text):
    """Whether `text` carries interpret's day value `day` (today, tomorrow, day after tomorrow, another day)."""
    t = _norm(text)
    if day == "today":
        return bool(TODAY.search(t))
    if day == "tomorrow":
        return bool(TOMORROW.search(t)) and not AFTER_TOMORROW.search(t) or bool(re.search(
            _B + r"(?:to|2|tu)m+[oa]*r+[oa]*w*" + _E, re.sub(AFTER_TOMORROW, " ", t), re.I))
    if day == "day after tomorrow":
        return bool(AFTER_TOMORROW.search(t))
    if day in ("another day", "a later day"):
        return bool(LATER_DAY.search(t) or AFTER_TOMORROW.search(t))
    return True  # "not said" and anything else: nothing to anchor


# ---- places and homes
MAP_WORDS = {"market": (r"markets?", r"market-?place", r"marketplace"), "plaza": (r"plazas?", r"(?:town\s+|village\s+)?square"),
             "woods": (r"woods", r"forests?", r"woodlands?"), "field": (r"fields?",), "workshop": (r"workshops?",)}
HOME_NOUNS = r"(?:place|house|home|hut|cottage|door|doorstep|farm|farmhouse|yard|hearth|cabin|room)(?:'s)?"


def place_carried(key, text):
    """Whether `text` names the map's place `key` as a place (not as a day's: "market day")."""
    return bool(_rx(*MAP_WORDS[key]).search(re.sub(r"market[\s-]+days?(?!\s+after)", " ", _norm(text), flags=re.I)))


def home_carried(whose, text, owner):
    """Whether `text` names the home of the speaker (`whose` "speaker") or of the listener ("listener"); `owner` is
    that person's name, whose first name with 's names it too ("Rine's place")."""
    t, first = _norm(text), re.escape((owner or "").split(" ")[0])
    named = bool(first) and re.search(_B + first + r"'s\s+(?:own\s+)?" + HOME_NOUNS + _E, t, re.I)
    if whose == "listener":
        return bool(named or _rx(r"your\s+(?:own\s+)?" + HOME_NOUNS, r"yours", r"ur\s+" + HOME_NOUNS, r"urs").search(t))
    return bool(named or _rx(r"my\s+(?:own\s+)?" + HOME_NOUNS, r"mine", r"home", r"my\s+family's\s+" + HOME_NOUNS,
                             r"our\s+(?:own\s+)?" + HOME_NOUNS).search(t))
