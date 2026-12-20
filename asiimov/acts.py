"""Phase 4 step 2, the ledger's half (plan/phase4-reading-fields.md, signed by the ledger and mind threads
2026-12-11 14:05Z; Steering 13:50Z, plan/three-cores-steering.md): the typed act a decision reads.

Asks and deals are decided by the villager's mind from the ledger's reading of what was asked, never from the words
that asked it. A reading of a line or a chip becomes one act record, every field a closed list (`act_record`): what
is asked, who does it, how many, for what in return, when and where. The decision's prompt sees the act only as
`act_words`, rendered from this module's fixed table, the population's names and numbers. No byte the player typed
reaches it, the `quote` of a reading included. The record is filled in play by the readers already in play
(`from_move`, `from_offer`, `from_action`, `from_hands`, `from_ask_to_come`). Core v2 fills it from the
single player-line reading (`from_interpret`) before asking the mind.

`prompt_faults` is the positive form of the rule (the file's §3 and §6): a decision's logged prompt holds the
`act_words` its logged record renders, and no run of 4 words of the line it answers outside them.

Nothing here moves state. A record that is off its lists is no act, and nothing is decided on it.
"""
import re

from .interpret import (
    COUNT, DAY, DEAL_ACTS, GOODS, HOUR, LEGACY_COUNT, MAX_COUNT, NO_PLACE, OFF_LIST, SURE, home, interpret_read,
    places, reciprocal_meeting,
)

ACT = ("asks", "offers_sale", "offers_buy", "offers_trade", "gives", "proposes_meet", "none")
BY = ("speaker", "listener", "both")  # who does the act's doing: the speaker is the one who asks or offers
WHAT = (*GOODS, "visit", "meeting")
PRICE = tuple(str(n) for n in range(MAX_COUNT + 1)) + (NO_PLACE,)  # coin, or "not said": a sale at the stall's price
BACK = ("nothing", "coin", "goods", "later")  # what the asker gives back: nothing, coin (`price`), a good, or later
WHEN = ("now", "later")
FIELDS = ("act", "by", "what", "count", "price", "back", "back_what", "back_count", "when", "day", "hour", "where",
          "sure")
# what each act may hold: who does it and what may come back (one encoding per act: an ask for coin back is a buy)
SHAPES = {"asks": (("listener",), ("nothing", "later")), "gives": (("speaker",), ("nothing",)),
          "offers_buy": (("listener",), ("coin", "later")), "offers_sale": (("speaker",), ("coin", "later")),
          "offers_trade": (("speaker",), ("goods",)), "proposes_meet": (BY, ("nothing",))}
MAX_PRICE = MAX_COUNT
# Engine 157 (P1-2, plan 02 F22; seam DEAL_TWO_GOODS, False for 156): an immediate deal's record may hold a second good
# of the speaker's own that the speaker hands over too (PLUS: `plus_what`, `plus_count`, in the record only then; never
# coin, never `what` or `back_what`), and an offers_trade a `price`, the coin the listener adds besides `back_what`.
# deal_sides then gives sides of two keys, at most two goods a side: "4 coin and 1 food for the hoe" is offers_buy
# {coin 4, food 1} for {hoe 1}; "my 3 wood for 1 tool plus 3 coin" is offers_trade {wood 3} for {tools 1, coin 3}.
DEAL_TWO_GOODS = True
PLUS = ("plus_what", "plus_count")
PLUS_GOODS = tuple(g for g in GOODS if g != "coin")


def act_record(d, asker: str, villager: str, world=None) -> dict | None:
    """The act record `d` as the engine holds it, or None where it is no act: a field off its list, a shape the
    act can't take, `act` none, or a reading that is unsure. `asker`, `villager`: the two names, whose homes
    `where` may name; `world`: the map's places (interpret.places' default when None)."""
    if not isinstance(d, dict):
        return None
    plus = DEAL_TWO_GOODS and set(d) == {*FIELDS, *PLUS}  # Engine 157 (P1-2): a second good of the speaker's
    if set(d) != set(FIELDS) and not plus:
        return None
    if not all(isinstance(d[k], str) for k in (*FIELDS, *(PLUS if plus else ()))):
        return None
    where = places(asker, villager) if world is None else places(asker, villager, world)
    # The world applies its own cap after reading the quantity of a future delivery.
    counts = COUNT if d["what"] == "coin" or (d["what"] in GOODS and d["when"] == "later") else LEGACY_COUNT
    lists = {"act": ACT, "by": BY, "what": WHAT, "count": counts, "price": PRICE, "back": BACK,
             "back_what": (*GOODS, NO_PLACE), "back_count": (*LEGACY_COUNT[:-1], NO_PLACE), "when": WHEN, "day": DAY,
             "hour": HOUR, "where": where, "sure": SURE}
    if any(d[k] not in lists[k] for k in FIELDS) or d["act"] == "none" or d["sure"] != "clear":
        return None
    bys, backs = SHAPES[d["act"]]
    meet = d["act"] == "proposes_meet"
    if d["by"] not in bys or d["back"] not in backs:
        return None
    if meet != (d["what"] in ("visit", "meeting")) or (meet and (d["what"] == "meeting") != (d["by"] == "both")):
        return None
    if meet and d["count"] != "1":
        return None
    if (d["back"] == "goods") != (d["back_what"] != NO_PLACE) or (d["back"] == "goods") != (d["back_count"] != NO_PLACE):
        return None
    if d["act"] == "offers_trade" and (d["back_what"] == d["what"] or "coin" in (d["what"], d["back_what"])):
        return None  # a trade is goods for other goods: coin for goods is a buy or a sale
    if d["act"] in ("offers_buy", "offers_sale") and d["what"] == "coin":
        return None
    if d["price"] != NO_PLACE and d["act"] not in ("offers_buy", "offers_sale"):
        if not (DEAL_TWO_GOODS and d["act"] == "offers_trade" and d["price"] != "0"):  # Engine 157: coin added
            return None
    if plus and (d["act"] not in DEAL_ACTS or d["when"] != "now" or d["back"] == "later"
                 or d["plus_what"] not in PLUS_GOODS or d["plus_what"] in (d["what"], d["back_what"])
                 or d["plus_count"] not in LEGACY_COUNT[:-1] or d["price"] == NO_PLACE and d["act"] != "offers_trade"):
        return None  # a second good rides an immediate deal only, with its price said
    slots = (d["day"], d["hour"], d["where"])
    if not (meet or d["when"] == "later") and slots != (NO_PLACE,) * 3:
        return None
    if meet and d["when"] != "later":
        return None
    return dict(d)


def record(act, by, what, count="1", price=NO_PLACE, back="nothing", back_what=NO_PLACE, back_count=NO_PLACE,
           when="now", day=NO_PLACE, hour=NO_PLACE, where=NO_PLACE, sure="clear") -> dict:
    """An act record with every field, unchecked (act_record checks it)."""
    return {"act": act, "by": by, "what": what, "count": str(count), "price": str(price), "back": back,
            "back_what": back_what, "back_count": str(back_count), "when": when, "day": day, "hour": str(hour),
            "where": where, "sure": sure}


# ---- the renderer: the only way a decision's prompt sees an act

def _theirs(count: str, what: str) -> str:
    return f"all their {what}" if count == "all" else f"{count} {what}"


def _yours(count: str, what: str) -> str:
    return f"all of your {what}" if count == "all" else f"{count} of your {what}"


def _slots(d: dict, asker: str, villager: str) -> str:
    """Where, at what hour and on what day, as held after R3: only the slots the record holds."""
    out, where = "", d["where"]
    if where == home(villager):
        out += " at your home"
    elif where == home(asker):
        out += f" at {asker}'s home"
    elif where == OFF_LIST:
        out += " at a place not on the map"
    elif where != NO_PLACE:
        out += f" in {where}" if where == "the woods" else f" at {where}"
    if d["hour"] != NO_PLACE:
        out += f" at {int(d['hour']):02d}:00"
    if d["day"] != NO_PLACE:
        out += " " + {"day after tomorrow": "the day after tomorrow", "another day": "on another day"}.get(d["day"],
                                                                                                         d["day"])
    return out


def act_words(d: dict, asker: str, villager: str) -> str:
    """The act `d` (a record act_record holds) in the engine's words, to the villager who decides it: "Rine asks
    you for 2 of your food now." Every byte is this table's, the two names', or a number's."""
    a, n, what = asker, d["count"], d["what"]
    slots = _slots(d, asker, villager)
    when = " now" if d["when"] == "now" else slots or " later"
    price = None if d["price"] == NO_PLACE else int(d["price"])
    if d["act"] == "proposes_meet":
        head = {"both": f"{a} asks to meet you", "listener": f"{a} asks you to come and see them",
                "speaker": f"{a} offers to come and see you"}[d["by"]]
        return f"{head}{slots}."
    if d["act"] == "asks":
        back = ", and says they will give it back later" if d["back"] == "later" else ""
        if d["when"] == "later":
            return f"{a} asks you to bring them {_yours(n, what)}{when}{back}."
        return f"{a} asks you for {_yours(n, what)} now{back}."
    if d["act"] == "gives":
        return f"{a} gives you {_theirs(n, what)} now." if d["when"] == "now" \
            else f"{a} promises to give you {_theirs(n, what)}{when}."
    plus = f" and {d['plus_count']} {d['plus_what']}" if "plus_what" in d else ""  # Engine 157 (P1-2)
    if d["act"] == "offers_trade":
        added = "" if price is None else f" and {_yours(str(price), 'coin')}"  # Engine 157: the coin they add
        return f"{a} offers {_theirs(n, what)}{plus} for {_yours(d['back_count'], d['back_what'])}{added}{when}."
    paid = ", paid later" if d["back"] == "later" else ""
    if d["act"] == "offers_buy":
        if price is None:
            return f"{a} offers to buy {_yours(n, what)}{when}, at the stall's price{paid}."
        return f"{a} offers {price} coin{paid}, for {_yours(n, what)}{when}." if paid \
            else f"{a} offers {price} coin{plus} for {_yours(n, what)}{when}."
    if price is None:  # offers_sale
        return f"{a} offers to sell you {_theirs(n, what)}{when}, at the stall's price{paid}."
    return f"{a} offers to sell you {_theirs(n, what)}{plus}{when} for {price} coin{paid}."


# ---- filled in play from the readers already in play (the file's §4)

def deal_sides(d: dict) -> tuple[dict, dict] | None:
    """For an immediate deal act (`offers_buy`, `offers_sale`, `offers_trade`), return `(give, want)`
    from the speaker/player side (`give` leaves speaker, `want` leaves listener), or None."""
    if not isinstance(d, dict) or d.get("act") not in DEAL_ACTS or d.get("when") != "now":
        return None
    count = d.get("count")
    if not isinstance(count, str) or not count.isdigit() or int(count) < 1:
        return None
    n, what, act = int(count), d.get("what"), d["act"]
    if what not in GOODS or what == "coin":
        return None
    plus = {}
    if "plus_what" in d or "plus_count" in d:  # Engine 157 (P1-2): a second good of the speaker's, on its side
        pw, pc = d.get("plus_what"), d.get("plus_count")
        if not DEAL_TWO_GOODS or pw not in PLUS_GOODS or pw in (what, d.get("back_what")) \
                or not isinstance(pc, str) or not pc.isdigit() or int(pc) < 1:
            return None
        plus = {pw: int(pc)}
    if act == "offers_buy":
        price = d.get("price")
        if not isinstance(price, str) or not price.isdigit() or int(price) < 1:
            return None
        return {"coin": int(price), **plus}, {what: n}
    if act == "offers_sale":
        price = d.get("price")
        if not isinstance(price, str) or not price.isdigit() or int(price) < 1:
            return None
        return {what: n, **plus}, {"coin": int(price)}
    back_what, back_count = d.get("back_what"), d.get("back_count")
    if back_what not in GOODS or back_what == "coin" or back_what == what:
        return None
    if not isinstance(back_count, str) or not back_count.isdigit() or int(back_count) < 1:
        return None
    added, price = {}, d.get("price", NO_PLACE)
    if DEAL_TWO_GOODS and price != NO_PLACE:  # Engine 157: the coin the listener adds besides back_what
        if not isinstance(price, str) or not price.isdigit() or int(price) < 1:
            return None
        added = {"coin": int(price)}
    return {what: n, **plus}, {back_what: int(back_count), **added}


def from_interpret(read: dict, asker: str, villager: str, world=None, *, price=None, prices=None) -> dict | None:
    """A closed record, never the quote. A purchase inquiry can request a stall quote, never authorize payment."""
    where = places(asker, villager) if world is None else places(asker, villager, world)
    has_deal = (prices is not None
                or (isinstance(read, dict) and (any(k in read for k in ("price", "back_what", "back_count"))
                                               or read.get("act") in DEAL_ACTS)))
    r = interpret_read(read, where, deals=has_deal)
    if not r or r["answer"] != "none" or r["where"] == OFF_LIST:
        return None
    act, by, what = r["act"], r["by"], r["what"]
    plus = _read_plus(r, what)
    if plus is None or plus and act not in DEAL_ACTS:
        return None  # Engine 157 (P1-2): a second good a record can't hold is no act, never the first good alone
    if act in DEAL_ACTS:
        if r["day"] not in (NO_PLACE, "today") or not r["count"].isdigit() or what not in GOODS or what == "coin":
            return None
        n = int(r["count"])
        if act == "offers_trade":
            if (by != "speaker" or r["price"] != NO_PLACE and not DEAL_TWO_GOODS or r["back_what"] not in GOODS
                    or r["back_what"] == "coin" or r["back_what"] == what or not r["back_count"].isdigit()
                    or plus.get("plus_what") == r["back_what"]):
                return None
            d = record("offers_trade", "speaker", what, r["count"], price=r["price"], back="goods",
                       back_what=r["back_what"], back_count=r["back_count"], when="now", sure=r["sure"])
            return act_record({**d, **plus}, asker, villager, world)
        want_by = "listener" if act == "offers_buy" else "speaker"
        if by != want_by or r["back_what"] != NO_PLACE or r["back_count"] != NO_PLACE:
            return None
        if r["price"] != NO_PLACE:
            total = int(r["price"])
        elif plus:
            return None  # a second good needs the deal's price said: the stall's price is for the first alone
        elif prices and what in prices:
            total = prices[what] * n
        elif price is not None and what == "food" and n == 1:
            total = price
        else:
            return None
        if not 1 <= total <= MAX_PRICE:
            return None
        d = record(act, want_by, what, r["count"], price=total, back="coin", when="now", sure=r["sure"])
        return act_record({**d, **plus}, asker, villager, world)
    later = act in ("promises", "proposes")
    if reciprocal_meeting(r):
        act, by = "proposes_meet", "both"
    elif act == "promises":
        if r["by"] != "speaker" or what not in ("visit", *GOODS):
            return None
        act = "proposes_meet" if what == "visit" else "gives"
    elif act == "proposes":
        act = "asks" if what in GOODS else "proposes_meet"
    elif act not in ("asks", "gives"):
        return None
    if not later and r["day"] not in (NO_PLACE, "today"):
        return None
    slots = {k: r[k] for k in ("day", "hour", "where")} if later else {}
    d = record(act, by, what, r["count"], when="later" if later else "now", sure=r["sure"], **slots)
    rec = act_record(d, asker, villager, world)
    if price is not None and rec == from_move("asks_food"):
        return from_move("wants_to_buy_food", price)
    return rec


def _read_plus(r: dict, what: str) -> dict | None:
    """Engine 157 (P1-2): a reading's second good as the record holds it ({"plus_what", "plus_count"}), {} where the
    reading names none (or has no plus fields: an older log, a stub), or None where it names one off the record's
    lists (DEAL_TWO_GOODS off, coin, the first good again, half of the pair)."""
    pw, pc = r.get("plus_what", NO_PLACE), r.get("plus_count", NO_PLACE)
    if pw == NO_PLACE and pc == NO_PLACE:
        return {}
    if not DEAL_TWO_GOODS or pw not in PLUS_GOODS or pw == what or pc not in LEGACY_COUNT[:-1]:
        return None
    return {"plus_what": pw, "plus_count": pc}


def from_move(move: str, price=None) -> dict | None:
    """text-1's decision moves: a chip's or a typed line's ask for 1 food (asks_food), and a buy of 1 food at the
    stall's price (wants_to_buy_food, the chip's or buy-words' sale)."""
    if move == "asks_food":
        return record("asks", "listener", "food")
    if move == "wants_to_buy_food" and type(price) is int and 0 <= price <= MAX_PRICE:
        return record("offers_buy", "listener", "food", price=price, back="coin")
    return None


def from_action(action: str, price=None) -> dict | None:
    """A villager's typed act toward another villager (the file's §6): ask_food and ask_kin ask for 1 food; buy_from
    buys 1 food at the stall's price (`price`)."""
    if action in ("ask_food", "ask_kin"):
        return record("asks", "listener", "food")
    if action == "buy_from":
        return from_move("wants_to_buy_food", price)
    return None


def _side(side: dict) -> tuple | None:
    """One good and its count, () for an empty side, or None for a side the record can't hold (two goods, a
    thing, a count off the list)."""
    held = {k: v for k, v in (side or {}).items() if v}
    if not held:
        return ()
    if len(held) != 1:
        return None
    (good, n), = held.items()
    if good not in GOODS or type(n) is not int or not 1 <= n <= (MAX_PRICE if good == "coin" else 9):
        return None
    return good, n


def from_offer(give: dict, want: dict, later=None) -> dict | None:
    """deal-1's keyed offer, sides in counts (`give`: what the asker hands over, `want`: what it asks for): an ask,
    a gift, a buy, a sale or a trade of one good a side. An offer that promises (contract-1's `later`), two goods
    on a side, a thing, or a count off the lists is no record."""
    g, w = _side(give), _side(want)
    if g is None or w is None or later is not None or (not g and not w):
        return None
    if not g:
        return record("asks", "listener", w[0], count=w[1])
    if not w:
        return record("gives", "speaker", g[0], count=g[1])
    if g[0] == "coin" and w[0] != "coin":
        return record("offers_buy", "listener", w[0], count=w[1], price=g[1], back="coin")
    if w[0] == "coin" and g[0] != "coin":
        return record("offers_sale", "speaker", g[0], count=g[1], price=w[1], back="coin")
    if "coin" not in (g[0], w[0]) and g[0] != w[0]:
        return record("offers_trade", "speaker", g[0], count=g[1], back="goods", back_what=w[0], back_count=w[1])
    return None


def from_hands(value: str, what: str, count) -> dict | None:
    """typed-acts' `hands` reading of a typed line: only "gives now" is a positive signal (the other values failed
    Steering's bar and never cause an act)."""
    if value != "gives now" or what not in GOODS or str(count) not in (COUNT if what == "coin" else LEGACY_COUNT):
        return None
    return record("gives", "speaker", what, count=count)


def from_ask_to_come(where=NO_PLACE, day=NO_PLACE, hour=NO_PLACE, meet: bool = False) -> dict:
    """A line that asks the villager to come (contracts.vow_asked): to the asker (a visit), or to meet at a place
    (`meet`, a meeting). The slots are those a reading holds after R3, "not said" where none does."""
    return record("proposes_meet", "both" if meet else "listener", "meeting" if meet else "visit", when="later",
                  day=day, hour=str(hour), where=where)


# ---- the positive form of the rule

_WORD = re.compile(r"[a-z0-9']+")


def _words(text: str) -> list:
    return _WORD.findall((text or "").lower().replace("’", "'"))


def _runs(words: list, n: int = 4) -> set:
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def prompt_faults(prompt: str, d: dict, asker: str, villager: str, line: str, fixed=()) -> list:
    """What breaks the decision's rule in a logged prompt: the act words its logged record `d` renders are missing,
    or a run of 4 words of the answered `line` stands in it outside those words. Runs that the engine's own fixed
    text holds (`fixed`: the sections every such prompt has) are no fault: a line can use the table's phrasing."""
    out = []
    words = act_words(d, asker, villager)
    if words not in prompt:
        out.append("act words missing")
    rest = _runs(_words(prompt.replace(words, " | ")))
    allowed = _runs(_words(words)).union(*(_runs(_words(x)) for x in fixed)) if fixed else _runs(_words(words))
    if (_runs(_words(line)) & rest) - allowed:
        out.append("the line's words")
    return out
