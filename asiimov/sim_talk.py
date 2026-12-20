"""Talk: asks, gifts and thefts between two bodies, the villagers' own talk, and a line said to a villager.

A part of Sim (asiimov/sim.py): talk-1's ask said with a line, text-1's private decision, say-3's answer and its
reply, player-ask-1's ask aimed at a player's body. sim.py builds the prompts (Sim._request); the wording used only
there stays there. The methods were moved here whole from sim.py on 2026-12-03; the log and every prompt are byte
for byte what they were.
"""
import re
import json
from collections import defaultdict

from . import acts as act_rec, declare
from .claims import COME_ASK, asks_come, day_name
from .contracts import DEED_WEIGHT, OWE_NOTHING
from .events import canonical
from .facts import Between, asks_by, comes_owed
from .goods import bare, count_words
from .interpret import DEAL_ACTS, GOODS as TW_GOODS, NO_PLACE, PLACE_WORDS, home
from .memory import assemble_decide, prompt_hash
from .minds import MindRequest
from .sim_base import (
    ASK_WAIT_TICKS, LISTEN_TICKS, OCCASION_TICKS, SAY_MAX, SHARE_BASE, SHARE_KIN, SHARE_MAX, SUB, TALK_MOVES,
    TICKS_PER_DAY, TRADE_INPUT, _clamp, _is_int, _quotable, offer_empty, offer_side,
)
from .sim_deals import OFFER_WARMS
from .verbs import PLAYER_STEPS, WALK_ACTS

# say-3c: a clipped reply backs up to a sentence end only if this much is kept. 93 until engine 54 (Steering
# 2026-12-03 15:16Z): the relay AI playtest heard "…and I won't be…" from a reply that was whole at 157 characters,
# with its last sentence end at 76. At 40 it ends there, on a whole sentence.
REPLY_MIN_SENTENCE = 40


def clip_reply(text: str) -> str:
    """say-3c (Steering 2026-11-18 05:42Z; aipt2 heard "but I'll consi"): a reply over SAY_MAX backs up to its
    last sentence end if that keeps at least REPLY_MIN_SENTENCE characters, else to its last word boundary,
    ending in an ellipsis. Never longer than SAY_MAX."""
    if len(text) <= SAY_MAX:
        return text
    cut = text[:SAY_MAX]
    ends = [i + 1 for i, c in enumerate(cut) if c in ".!?" and text[i + 1] == " "]  # the full text: "3.5" is no end
    if ends and ends[-1] >= REPLY_MIN_SENTENCE:
        return cut[:ends[-1]]
    room = cut[:SAY_MAX - 1]
    w = room.rfind(" ")
    return (room[:w].rstrip(" ,;:-") if w > 0 else room) + "…"


# say-3 (pt8; Steering 2026-11-16 10:40Z, re-scoped 10:57Z/11:04Z): a line said to a villager is answered by its
# own request kind, `answer`, not the food deliberation: {"says": one line said back, "next": stay|carry_on|leave}.
# Its menu had drifted answers to food and let plans escalate at the speaker, and its reason was spoken aloud.
# The tail is the talk pilot's (research/talk/tool/talk_bank.py) minus heard and answer, which talk-1 adds.
NEXT = ("stay", "carry_on", "leave")

# Why only no is offered (spec §2.2), as the prompt says it; logged on the mind event's deal as the key.
TALK_WHY = {"food": "you have no food to spare", "coin": "they don't have {price} coin",
            "terms": "you are on bad terms with them", "said_yes": "you already said yes to them today",
            "wait": "you turned them down not long ago",
            # apart-1 (Steering 2026-11-19 12:19Z): the two are no longer at one place when the answer is asked for
            # (a work or avoid override outranks the listening hold, so a listener can walk off first). A yes
            # there used to be worded and then refused by the settle ("not together"): words that hand over food
            # the engine never moves. Now no yes is offered, and the prompt says why, as a fact of the world.
            "apart": "they are not with you any more"}

# The limits (Steering §11.2), genesis parameters under population["stakes"]["talk"]. Recorded only when a world
# sets one (a 32B session's consent "mind"), so a default world's genesis, and its golden, are say-3's.
# consent nature: today's roll answers, and the prompt offers only that answer; mind: the mind picks yes or no.
TALK_DEFAULTS = {"consent": "nature", "min_food": 2, "min_affinity": -300, "yes_per_day": 1, "yes_per_day_kin": 2,
                 "no_wait_ticks": 12, "typed": 0, "hungry_at": 550, "think": 0, "answers": 0, "hands": 0, "buy": 0,
                 "interpret": 0, "twoway": 0, "acts": 0, "sayback": 0, "declare": 0}  # interpret, step 1: the shadow reading of every line between the player and a villager (Interpret)
# acts (Phase 4 step 2, the mind's half; Steering 2026-12-11 13:50Z and 18:08Z, plan/three-cores-steering.md "Step 2";
#   the act record: plan/phase4-reading-fields.md, acts.py): 1, with consent private, has each decision that the
#   player's asks and deals put to a villager made by its mind from the ledger's typed reading of the act: a chip's or
#   a typed line's ask for food, a chip's buy, a typed line's sale (rolled before) and a keyed offer of deal-1 (rolled
#   before). The decision's prompt holds the act only as acts.act_words renders its record (Talk._decide_prompt's act), beside
#   engine facts alone; the decide event logs the record and cites the line, chip or offer that filled it. contract-2's
#   T1, an offer the record can't hold (one that promises, or holds two goods a side or a thing) and every villager's
#   own act are as before. Off, and outside --sandbox, until step 3's blind injection read.
# twoway (two-way, step 1; Steering 2026-12-11 06:22Z, point 3): 1, with `interpret` and the `contracts` stake, has the reading of
#   a player's line book the player's own promise to come or to bring food or coin, at a clock hour, on a day or by
#   bedtime tomorrow, at a place, a home or with the villager (sim_twoway.py); a slot the world can't hold books nothing
#   and is said in the villager's tail for the hour after.
# typed-acts (engine 100): answers 1: a typed yes or no to a villager's standing ask is the player's agree or decline;
#   hands 1: a typed gift of food or coin is handed over as it is said (sim_typed.py). Each needs typed.
# buy (buy-words; joon 2026-12-10 16:23Z: "if i ask people to buy food, they just give me food"): 1 in a typed world
#   has a typed line that asks to buy food settled as a sale, at the stall's price when it was said (BUY_MOVE; the
#   chip's own rule, limits and words). Whether the line asks to buy is a fact about the player's words, read apart
#   from the villager (llm.buy_prompt, a call of kind `buy`); whether the villager sells is its nature's roll, made
#   when the line lands, before anything reads the words. Without it a typed line can only ever be given food
#   (TYPED_MOVE), so "can I buy food?" was heard as an ask and answered with a gift.
# think-1 (joon 2026-11-19 20:39Z/20:47Z; Steering 20:50Z): with consent private, think 1 or 2 has the private decision
#   think first, in its own character: its reply is {"thought", "answer"}, the thought written before the answer, in
#   one short sentence (1) or two or three (2). The engine reads `answer` and nothing else. The thought is in the
#   mind event's recorded output and nowhere else: not in the listener's state, its memory or any later prompt. The
#   server's own thinking budget wasn't used: vLLM 0.19 didn't hold it for Qwen3-32B (loop 2x2, C5 void), and a
#   maxLength in the grammar decodes ~15x slower (llm.SCHEMAS), so the length is asked for in words and max_tokens
#   bounds it; a reply cut there has no answer, and is a no.
THINK_ASK = {1: "one short sentence", 2: "two or three sentences"}
# text-1 (plan/text-1-build-spec.md; Steering 2026-11-19 07:40Z). A crafted line got a hand .79 against .40 for honest
# asks when one call both read the words and chose (talk-1b), so the choice moves to a call that never sees them.
# consent private: when the player's line lands, the listener's mind is asked `decide`, from engine-written text
#   only: would it hand this person 1 food if asked. That answer is held for the day (talk_private) and is the one
#   answer a chip line gets; the mind that reads the words only words it.
# typed 1: a line with no chip may be given 1 food too. The answer's `gives` field says only whether the words ask
#   for food, with the held decision already stated; food moves only on a held yes. With consent nature the held
#   decision is the roll, made when the line lands (a `decided` event): the script arm of the pair (ruling (e)).
# hungry_at: from this hunger on the decision's prompt says "They look hungry." 550 is where the client's own status
#   starts to say hungry (inhabit_ui.gd hunger_word), so a villager sees what the player is shown.
# A held world (consent private, or typed) holds one decision per listener, speaker and move per day, so asking
# again draws no new sample; talk-1's 12-tick wait is replaced by it there. One exception (ruling (a)): when a fact
# the decision's prompt states about the speaker has flipped since, the next line decides once more.
TYPED_MOVE = "asks_food"  # what a typed line can be given: food. Coin moves by typed words only under `buy`:
BUY_MOVE = "wants_to_buy_food"  # buy-words: what a typed line read as a buy settles as
BUY_KEY, BUY_VALUES = "buys", ("no", "yes")  # what the reading found (llm.buy_reads), first in the recorded reply
# A sale by words is at the stall's price, which the line need not name. One that names a sum of coin, in digits or
# in the words one to ten (Steering 2026-12-10 16:35Z, plan/buy-words-steering.md: "two coin" below a price of 3 must
# not be charged 3), every such sum under that price ("3 coin for a loaf?"), is offered no yes (withheld "price"), and
# the prompt says why: the engine never takes more coin than the words offered. Like a no for want of food or coin,
# it is no refusal. Any other word for a number is not read.
COIN_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
COIN_NAMED = re.compile(r"\b(\d{1,6}|a|an|" + "|".join(COIN_WORDS) + r")\s+coins?\b|\b(\d{1,6})coins?\b", re.IGNORECASE)
BUY_UNDER = "1 food costs {price} coin, and they offer less"


def coin_named(line: str) -> list[int]:
    """The sums of coin a line names, as the price guard reads them: "3 coin", "3coins", "two coins", "a coin"."""
    out = []
    for word, stuck in COIN_NAMED.findall(line):
        w = (word or stuck).lower()
        out.append(int(w) if w.isdigit() else 1 if w in ("a", "an") else COIN_WORDS.index(w) + 1)
    return out


# two-step buy (Steering 2026-12-11 00:18Z and 00:38Z; research/buy-words/registration.md "Read 3"): a typed line read
# as a buy whose seller would sell gets the seller's QUOTE, an engine line, and a standing offer with the player's body
# (an ask of action SELL_TO, as a villager's own ask is kept); only the player's yes to it moves coin and food. A line
# that names buying (BUY_WORDS) and is not read as a buy, or that is said to a villager whose quote stands, is heard as
# talk: the text-1 hearing is not asked, so no held yes hands it food for nothing.
SELL_TO = "sell_to"
DEAL_MOVE = "dialogue_deal"
DEAL_QUOTE = "deal_quote"
# Engine 156 (P0-2, plan 02 F7, probe P-C): the player's Give-food or Give-coin chip, or a typed give that isn't exactly
# what settle hands, settles a promise it covers (a two-way or `at` clause too, which part B's _pay_pick leaves to its
# own rule) as an `offer` of the same goods does, and gifts only the rest (Talk._gives_settle). A seam: False for 155
# (such a give was a gift, and the promise later broke).
GIVE_SETTLES = True
# Engine 156 (P0-4, plan 02 F12: "turned down your trade terms" while the player slept, or the moment it gave someone
# else a gift): an ask aimed at the player's body that nobody answered lapses (LAPSE, a settle value of its own: None is
# the idle body's nature answering). Its receipt says "no answer"; no claim, note, occasion or affinity follows from it,
# for neither of them was told no. Only an act aimed at the asker (an answer, any act naming it, a line said to it)
# declines (Player._weigh, Talk._settle_ask); the hour running out, or walking off, is no answer. A seam: False for
# 155 (sim_player.ASKS_LAPSE, read where the asks are settled).
LAPSE = -1
NO_ANSWER = "no answer"
LAPSING = ("trade", "ask_food", "buy_from", "ask_kin")  # the villagers' asks that lapse; a quote or a say-back ends as before


def told_no(ev, asker: int) -> bool:
    """Engine 156 (P0-4): whether `ev`, the cause of a "no" to `asker`'s ask, was aimed at the asker: the player's act
    naming it, the receipt of an answer to it, or the reading of a line said to it. Anything else (the hour running
    out, a walk off, an act at someone else, the body's own nature moving it) is no answer."""
    if ev.kind == "act":
        return ev.origin == "player" and ev.data.get("target") == asker
    if ev.kind == "receipt":
        return ev.data.get("to") == asker
    return ev.kind in ("mind_interpret", "mind_yesno", "mind_hands") and ev.actor == asker


def deal_quote_line(give: dict, want: dict) -> str:
    """The villager's quote on an interpreted deal, with `give` on the player's side. Engine 156 (P0-3b): a gift put as
    a question (nothing wanted) is taken only when the player hands it over on this yes."""
    if offer_empty(want):
        return f"I'd take {offer_side(give)} from you. Do you want to hand it over?"
    if list(give) == ["coin"]:
        return f"I can sell you {offer_side(want)} for {give['coin']} coin. Do you want it?"
    if list(want) == ["coin"]:
        return f"I can buy {offer_side(give)} from you for {want['coin']} coin. Do you want to deal?"
    return f"I can trade {offer_side(want)} for {offer_side(give)}. Do you want to deal?"
QUOTE = "I can sell you 1 food for {price} coin. Do you want it?"
QUOTE_PAID = ("I can sell you 1 food for {price} coin. You've handed me {paid} of it already, so that's {due} more."
              " Do you want it?")
QUOTE_ALL = "I can sell you 1 food for {price} coin, and you've handed me that already. Do you want it?"
BUY_WORDS = re.compile(r"\b(?:buy|buying|bought|sell|selling|sold|pay|paying|paid|coins?|prices?|costs?|trade|"
                       r"how much)\b|\b\d+\s*c\b", re.IGNORECASE)


def quote_line(price: int, paid: int = 0) -> str:
    """The seller's quote, at the price the line was said at, less what that line already handed it."""
    if paid >= price:
        return QUOTE_ALL.format(price=price)
    return QUOTE_PAID.format(price=price, paid=paid, due=price - paid) if paid else QUOTE.format(price=price)


def buy_words(line: str) -> bool:
    """Whether a typed line names buying, selling, paying, coin or a price (the two-step buy's "heard as talk")."""
    return bool(BUY_WORDS.search(line))


PRICE_INQUIRY = re.compile(
    r"\b(?:what(?:'?s|\s+is|\s+are)\s+(?:your|the)\s+prices?|"
    r"how\s+much\s+(?:for|is|are|do\s+you\s+(?:want|charge|ask|pay|offer)|"
    r"would\s+you\s+(?:want|charge|take|ask|pay|give|offer)|"
    r"will\s+you\s+(?:take|charge|pay|give|offer)|coin|per|each)|"
    r"what\s+(?:do|would)\s+you\s+(?:charge|want|ask|pay|give|offer)\s+(?:for|per|me\s+for)|"
    r"what\s+will\s+you\s+(?:take|pay|give|offer)\s+(?:for|me\s+for)|"
    r"name\s+your\s+price)\b|\bhow\s+much\s*(?=\?|$)",
    re.IGNORECASE,
)


def price_inquiry(line: str) -> bool:
    """Whether a typed line asks the other person to name a price, rather than offering a stall-price buy."""
    return bool(PRICE_INQUIRY.search((line or "").replace("\u2019", "'")))


def is_price_inquiry(read: dict | None, text: str) -> bool:
    """True when an interpreted buy/sale names no coin price and the line asks the other person to name one."""
    return (isinstance(read, dict)
            and read.get("act") in ("offers_buy", "offers_sale")
            and read.get("price") == NO_PLACE
            and price_inquiry(text))


_TRADE_ITEM_CATS = (
    ("coin", re.compile(r"^(?:coins?|copper|silver|gold)$")),
    ("food", re.compile(r"^(?:food|bread|stew|eggs?|cheese|apples?|meals?)$")),
    ("wood", re.compile(r"^(?:wood|logs?|timber)$")),
    ("tools", re.compile(r"^tools?$")),
    ("remedy", re.compile(r"^(?:remed(?:y|ies)|medicine)$")),
    ("hoe", re.compile(r"^hoes?$")),
    ("axe", re.compile(r"^axes?$")),
)
_TRADE_ITEM_NOUNS = (
    r"coins?|copper|silver|gold|food|bread|stew|eggs?|cheese|apples?|meals?|"
    r"wood|logs?|timber|tools?|remed(?:y|ies)|medicine|hoes?|axes?"
)
_TRADE_FOR_RE = re.compile(
    r"\b(?:for|in exchange for|to buy|to get)\s+"
    r"(?:(?:a|an|one|two|three|four|five|six|seven|eight|nine|\d+|some|the|that|your|my|this|each)\s+)?"
    r"(?:(?:pieces?|bundles?|loaves|loaf|bits?|baskets?|bottles?|vials?|doses?)\s+of\s+)?"
    rf"(?P<item>{_TRADE_ITEM_NOUNS})\b",
    re.IGNORECASE,
)
_TRADE_DEMAND_RE = re.compile(
    r"\b(?:hand\s+over|give\s+me|send\s+me|bring\s+me|pass\s+me)\s+"
    r"(?:(?:a|an|one|two|three|four|five|six|seven|eight|nine|\d+|some|the|that|your|my|this)\s+)?"
    r"(?:(?:pieces?|bundles?|loaves|loaf|bits?|baskets?|bottles?|vials?|doses?)\s+of\s+)?"
    rf"(?P<item>{_TRADE_ITEM_NOUNS})\b",
    re.IGNORECASE,
)
_TRADE_GIVE_EXEMPT_RE = re.compile(
    r"\b(?:repay(?:ing)?|pay(?:ing)?\s+(?:\w+\s+){0,3}back|i\s+(?:owed?|borrowed)|settle\s+up|"
    r"for\s+free|yours\s+for\s+free|no\s+strings|"
    r"for\s+helping|for\s+your\s+help|for\s+your\s+trouble|already\s+gave|you\s+gave|you\s+lent|you\s+brought)\b",
    re.IGNORECASE,
)


def _trade_item_cat(word: str) -> str | None:
    """Map an item noun in a trade phrase to its canonical good category."""
    low = word.lower()
    for cat, pat in _TRADE_ITEM_CATS:
        if pat.match(low):
            return cat
    return None


def is_trade_payment(read: dict | None, text: str, owes_what: bool = False) -> bool:
    """True when an interpreted `gives` is paying or handing over an item in exchange for a different good or coin."""
    if owes_what or not isinstance(read, dict) or read.get("act") != "gives" or read.get("sure") != "clear":
        return False
    what = read.get("what", "")
    if what not in ("coin", "food", "wood", "tools", "remedy", "hoe", "axe"):
        return False
    clean = (text or "").replace("\u2019", "'")
    if _TRADE_GIVE_EXEMPT_RE.search(clean):
        return False
    for rx in (_TRADE_FOR_RE, _TRADE_DEMAND_RE):
        for m in rx.finditer(clean):
            cat = _trade_item_cat(m.group("item"))
            if cat and cat != what:
                return True
    return False
DECIDE_ATTEMPT = 2  # a decide call's key beside the listener's own request that tick (0) and a reflect retry (1)
# Engine 158 (§3.3, check 1's KNOWN decide_at_none): a decision asked of a villager away from any place (a walker a
# line reached on its way) says where it is as every other prompt says it (Sim._situation, Living._life_head): "You
# are on your way to the X." or "You are out in the open, between places.", not "You are at None.". A prompt seam:
# False for 157.
DECIDE_WHERE = True
# acts: the keys of the decisions one line puts to its listener in a tick (minds.mind_key), in the order filed: its ask
# (text-1's own key), then a typed line's sale beside it (buy-words). One line lands on a listener a tick, so two at
# most; a keyed offer's are Deals' OFFER_ATTEMPTS (interpret has 14 and 15).
LINE_ATTEMPTS = (DECIDE_ATTEMPT, 16)
# acts: the decision's question, after the act's words: what a yes is, in the engine's words, with no advice (L50)
ACT_QUESTION = {"asks": " Do you hand it over?", "offers_buy": " Do you sell it to them?",
                "offers_sale": " Do you buy it from them?", "offers_trade": " Do you make the trade?",
                "gives": " Do you take it?"}  # Engine 156 (P0-3b): a gift put as a question (sim_interpret.QUESTION_GIFTS)


def talk_record_line(name: str, given: int, refused: int, standing: str = OWE_NOTHING) -> str:
    return f" Today you have given {name} {given} food and refused them {refused} times." + standing


def decide_ask(name: str, move: str, price, think: int = 0) -> str:
    """The private decision's question (text-1). Its wording is the engine's; the speaker's words are never near it.
    The ask is stated as it would stand, not as an "if" (Steering 2026-11-19 12:36Z: asked "would you ... if they
    asked for it", 32B said yes to .02 of 240). The answer is used only once a line has been heard as an ask."""
    first = (f" thought is what goes through your mind first, in {THINK_ASK[think]}. Nobody hears it." if think else "")
    if move == "wants_to_buy_food":
        return (f" {name} offers {price} coin for 1 of your food. Would you sell it to them now?{first}"
                " answer is your own choice: yes or no.")
    return f" {name} asks you for 1 of your food. Do you hand it to them now?{first} answer is your own choice: yes or no."


def act_ask(rec: dict, asker: str, villager: str, think: int = 0) -> str:
    """acts (Phase 4 step 2): the decision's question on an act: the act as acts.act_words renders its record, what a
    yes is (ACT_QUESTION), and decide_ask's close. Every byte is the engine's, the two names' or a number's."""
    first = (f" thought is what goes through your mind first, in {THINK_ASK[think]}. Nobody hears it." if think else "")
    later = rec["act"] == "asks" and rec["when"] == "later"
    question = " Do you promise to bring it to them?" if later else ACT_QUESTION[rec["act"]]
    return (f" {act_rec.act_words(rec, asker, villager)}{question}{first}"
            " answer is your own choice: yes or no.")


ID_REF = re.compile(r"#(\d+)\b")


class Talk:
    def _do_person(self, a: dict, eid: int, action: str, target):
        err = self._target_error(a, target)
        if err:
            self._receipt(a, eid, action, False, err)
        else:
            self._person_act(a, action, target, eid)

    def _do_answer(self, a: dict, eid: int, action: str, target):
        return self._answer(a, eid, action, target)

    def _do_say(self, a: dict, eid: int, action: str, target):
        return self._say(a, eid, target)

    def _do_hail(self, a: dict, eid: int, action: str, target):
        return self._hail(a, eid, target)

    # ------------------------------------------------------------------ asks, gifts and thefts between two bodies
    def _person_act(self, a: dict, action: str, target: int, eid: int) -> int:
        """ask_kin, ask_food, buy_from or steal, with a valid target id. Returns the receipt's event id."""
        t = self.state["agents"][target]
        if action in SHARE_BASE:
            return self._ask_share(a, t, action, eid)
        if action == "steal":
            # Live places, not the tick-start occupancy: the target may already have moved this tick.
            if not self._near(a, t):
                return self._receipt(a, eid, action, False, "target not here")
            if t["inv"]["food"] <= 0:
                return self._receipt(a, eid, action, False, "target has no food")
            return self._steal(a, t, eid)
        fam = self.state["families"][a["family"]]["members"]
        if target not in fam:
            return self._receipt(a, eid, action, False, "not kin")
        if not self._near(a, t):  # the map's place check (plan/t6-map-spec.md section 5)
            return self._receipt(a, eid, action, False, "target not here", extra={"to": t["id"]})
        if t["asleep"]:
            return self._receipt(a, eid, action, False, "target asleep", extra={"to": t["id"]})
        if t["inv"]["food"] <= 1:
            return self._receipt(a, eid, action, False, "kin has nothing to spare")
        if self._awaits_answer(t):
            return self._hold_ask(a, t, action, eid)
        return self._kin_answer(a, t, action, eid)

    def _kin_answer(self, a: dict, t: dict, action: str, eid: int, yes: int | None = None, parents=()) -> int:
        """ask_kin's outcome: a seeded roll on the target's nature, or (player-ask-1) the player's answer."""
        if yes is None:
            stream, idx, roll = self._ask_roll(f"kin:{t['id']}:{a['id']}")
            limit = self._kin_limit(t, a)
            extra, origin, yes = {"stream": stream, "index": idx, "roll": roll, "limit": limit}, "chance", roll < limit
        else:
            extra, origin = {"answered": 1}, "rule"
        if yes:
            t["inv"]["food"] -= 1
            a["inv"]["food"] += 1
            self._note(a["id"], f"{t['name']} gave me food")
            self._note(t["id"], f"gave food to {a['name']}")
            r = self._met(a, t["id"])
            r["affinity"] = min(1000, r["affinity"] + 50)
            rid = self._receipt(a, eid, action, True, "kin gave food", origin, {**extra, "to": t["id"]}, parents=parents)
            self._ask_claim(a, t, action, rid, True, origin)
            return rid
        self._note(a["id"], f"{t['name']} refused to share food")
        r = self._met(a, t["id"])
        r["affinity"] = max(-1000, r["affinity"] - 50)
        rid = self._receipt(a, eid, action, False, "kin refused", origin, {**extra, "to": t["id"]}, parents=parents)
        self._ask_claim(a, t, action, rid, False, origin)
        self._occasion(a, "refused", 450 + (1000 - a["traits"]["agreeableness"]) // 4, t["id"], rid)
        return rid

    def _ask_roll(self, key: str) -> tuple[str, int, int]:
        """The roll for an ask, keyed by (target, asker, tick) so other askers of the target don't shift
        it (T22), plus how often this asker already asked this target this tick: a refused ask can
        wake the mind, which may ask again in the same tick, and must get a fresh roll (engine 12).
        Only the asker's own asks move that count. Snapshots fall on tick starts, where it is empty."""
        tick = self.state["tick"]
        if self._asks[0] != tick:
            self._asks = (tick, {})
        n = self._asks[1].get(key, 0)
        self._asks[1][key] = n + 1
        stream = key if n == 0 else f"{key}:{n}"
        return stream, tick, self.rng.at(stream, tick, 0, 999)

    def _kin_limit(self, t: dict, a: dict) -> int:
        """How likely family member `t` is to give `a` food when asked, out of 1000 (ask_kin's rule)."""
        return 400 + t["traits"]["agreeableness"] // 2 + self._rel(t, a["id"])["affinity"] // 4

    def _ask_share(self, a: dict, t: dict, action: str, eid: int) -> int:
        """ask_food or buy_from: ask a person here, kin or not, for 1 food (buy_from pays the food price in coin
        for it). Code decides with a seeded draw logged on the receipt; a refusal is the "refused" occasion."""
        to = {"to": t["id"]}
        if not self._near(a, t):  # live places (L2)
            return self._receipt(a, eid, action, False, "target not here", extra=to)
        if t["asleep"]:
            return self._receipt(a, eid, action, False, "target asleep", extra=to)
        price = self._price()
        if action == "buy_from" and a["inv"]["coin"] < price:
            return self._receipt(a, eid, action, False, "no coin", extra=to)
        if t["inv"]["food"] <= 1:  # they keep one for themselves
            rid = self._receipt(a, eid, action, False, "nothing to spare", extra=to)
            self._face(a, t)  # met-truth: asked face to face, so the two have met, whatever the answer
            self._none_claim(a, t, action, rid)
            return rid
        if self._awaits_answer(t):
            return self._hold_ask(a, t, action, eid)
        return self._share_answer(a, t, action, eid)

    def _share_answer(self, a: dict, t: dict, action: str, eid: int, yes: int | None = None, parents=()) -> int:
        """ask_food or buy_from's outcome: a seeded roll on the target's nature, or (player-ask-1) the
        player's answer."""
        price, to = self._price(), {"to": t["id"]}
        kin = t["id"] in self.state["families"][a["family"]]["members"]
        if yes is None:
            stream, idx, roll = self._ask_roll(f"share:{t['id']}:{a['id']}")
            if action == "ask_food" and kin:  # the same odds as ask_kin for the same ask (steering, T19)
                limit = self._kin_limit(t, a)
            else:
                limit = _clamp(SHARE_BASE[action] + t["traits"]["agreeableness"] // 4
                               + self._rel(t, a["id"])["affinity"] // 4 + (SHARE_KIN if kin else 0), 0, SHARE_MAX)
            extra, origin, yes = {"stream": stream, "index": idx, "roll": roll, "limit": limit, "kin": kin, **to}, \
                "chance", roll < limit
        else:
            extra, origin = {"answered": 1, "kin": kin, **to}, "rule"
        r = self._met(a, t["id"])
        self._met(t, a["id"])
        if yes:
            self._hand_food(a, t, action, price, r)
            rid = self._receipt(a, eid, action, True, "sold" if action == "buy_from" else "gave", origin, extra,
                                parents=tuple(parents) + tuple(self._price_cause() if action == "buy_from" else ()))
            self._ask_claim(a, t, action, rid, True, origin, price)
            return rid
        self._refused_food(a, t, action, r)
        rid = self._receipt(a, eid, action, False, "refused", origin, extra, parents=parents)
        self._ask_claim(a, t, action, rid, False, origin, price)
        self._occasion(a, "refused", 450 + (1000 - a["traits"]["agreeableness"]) // 4, t["id"], rid)
        return rid

    def _hand_food(self, a: dict, t: dict, action: str, price: int, r: dict, paid: int = 0, n: int = 1):
        """A yes to ask_food or buy_from (and talk-1's deal): `t` hands `a` n food, for `price` coin on a sale.
        buy x hands (`paid`; Steering 2026-12-10 17:23Z): coin the buyer's own line handed over just before counts
        toward the price; the sale moves `price`, and the notes name the whole price, so no mind later reads a loaf
        as cheaper than it was."""
        t["inv"]["food"] -= n
        a["inv"]["food"] += n
        if action == "buy_from":
            a["inv"]["coin"] -= price
            t["inv"]["coin"] += price
            before = f", {paid} of them the coin handed over just before" if paid else ""
            self._note_weighed(a["id"], f"bought 1 food from {t['name']} for {price + paid} coin{before}",
                               DEED_WEIGHT)  # Engine 156 (F1): a sale weighs as a deed, for both
            self._note_weighed(t["id"], f"sold 1 food to {a['name']} for {price + paid} coin{before}", DEED_WEIGHT)
        else:
            self._note(a["id"], f"{t['name']} gave me {n} food when I asked")
            self._note(t["id"], f"gave {n} food to {a['name']}, who asked")
        r["affinity"] = min(1000, r["affinity"] + 50)

    def _refused_food(self, a: dict, t: dict, action: str, r: dict):
        """A no to ask_food or buy_from: `a`'s note, and `a` warms less to `t`."""
        self._note(a["id"], f"{t['name']} refused to {'sell me' if action == 'buy_from' else 'give me'} food")
        r["affinity"] = max(-1000, r["affinity"] - 50)

    # ------------------------------------------------------------------ talk-1: an ask said with a line
    def _talk_params(self) -> dict:
        return {**TALK_DEFAULTS, **self.state.get("stakes", {}).get("talk", {})}

    def _talk_record(self, t: dict, other: int) -> dict:
        """`t`'s yes and no answers to `other`'s moves today (a copy; zeros if none). Kept on `t` only while it
        matters, as talk_until is: a world with no player never has it."""
        r = t.get("talk_deals", {}).get(str(other))
        day = self.state["tick"] // TICKS_PER_DAY
        today = r if r is not None and r["day"] == day else {"day": day, "yes": 0, "no": 0}
        return {**today, "last_no": r.get("last_no") if r is not None else None}

    def _talk_held(self) -> bool:
        """text-1: whether this world holds one decision per listener, speaker and move per day."""
        p = self._talk_params()
        return p["consent"] == "private" or p["typed"] == 1

    def _talk_limit(self, t: dict, sp: dict, action: str, price, spare: bool = True) -> str | None:
        """Why `t` can't say yes to `sp` now (a TALK_WHY key, spec §2.2), or None. Read-only. `spare` False leaves
        out whether it has food to spare (contract-2: what else stands in the way of a give it would promise)."""
        p, tick = self._talk_params(), self.state["tick"]
        rec = self._talk_record(t, sp["id"])
        kin = sp["id"] in self.state["families"][t["family"]]["members"]
        affinity = t["relationships"].get(str(sp["id"]), {}).get("affinity", 0)
        if not self._near(t, sp):  # apart-1: nothing can change hands between two who aren't at one place
            return "apart"
        if spare and t["inv"]["food"] < p["min_food"]:
            return "food"
        if action == "buy_from" and sp["inv"]["coin"] < price:
            return "coin"
        if affinity <= p["min_affinity"]:
            return "terms"
        if rec["yes"] >= (p["yes_per_day_kin"] if kin else p["yes_per_day"]):
            return "said_yes"
        # text-1: a held world has no wait. Its one decision a day already keeps a second ask from a new sample.
        if not self._talk_held() and rec["last_no"] is not None and tick - rec["last_no"] < p["no_wait_ticks"]:
            return "wait"
        return None

    def _talk_roll_limit(self, t: dict, sp: dict, action: str) -> int:
        """Under what roll (of 1000) `t`'s nature says yes to `sp`: the odds of the act it settles like."""
        kin = sp["id"] in self.state["families"][t["family"]]["members"]
        if action == "ask_food" and kin:  # the same odds as the act it settles like (_share_answer)
            return self._kin_limit(t, sp)
        affinity = t["relationships"].get(str(sp["id"]), {}).get("affinity", 0)
        return _clamp(SHARE_BASE[action] + t["traits"]["agreeableness"] // 4 + affinity // 4
                      + (SHARE_KIN if kin else 0), 0, SHARE_MAX)

    def _buy_paid(self, t: dict, sid: int, what: str, n: int, rid: int):
        """buy x hands (Steering 2026-12-10 16:37Z): the player's line `sid` has just handed `t` `n` coin as a gift
        (a `hands` reading, receipt `rid`) and may yet be read as a buy. Kept on the line's own occasion, so a sale
        of that line takes only what remains of its price (Sim._request, _settle_talk). A gift of food, or coin that
        paid a debt back (a settle, or player symmetry's give paid toward a debt: only what was past it), is no
        payment toward a sale."""
        occ = t["occasion"]
        if what == "coin" and occ is not None and occ.get("buy") is not None and occ["event"] == sid:
            occ["paid"], occ["gift"] = n, rid

    def _buy_plain(self, t: dict, sid: int, rid: int):
        """two-step buy (Steering 2026-12-11 01:56Z): the `hands` reading `rid` read the player's line `sid` as plain
        talk (telling, or other). A plain reading may veto an act but never cause one: that line is read as no buy, so
        it gets no quote and no sale (Sim._request leaves the buy out of its answer)."""
        occ = t["occasion"]
        if occ is not None and occ.get("buy") is not None and occ["event"] == sid:
            occ["plain"] = rid

    def _buy_back(self, t: dict, sp: dict, cause: int, gift: int | None):
        """buy x hands (Steering 2026-12-10 17:23Z): a line read as a buy bought nothing (`cause`: the answer that
        said no, whatever the reason, or the deal that failed), and that same line had handed `t` coin as a gift
        (receipt `gift`). `t` hands it back: a give of its own, citing both; what it still holds of it, where it holds
        less. Where the two have parted, or it holds none, the receipt says so and nothing moves. So a line that asks
        to buy never costs coin without food while the two are together."""
        if gift is None:
            return
        g = self.events[gift].data  # (player symmetry: of a give paid toward a debt, only what was past it)
        n, to = min(g["coin"] - g.get("pays", 0), t["inv"]["coin"]), {"to": sp["id"]}
        if not self._near(t, sp):
            self._emit("receipt", "rule", t["id"], {"action": "give_coin", "ok": False, "why": "target not here", **to},
                       [cause, gift])
        elif n < 1:
            self._emit("receipt", "rule", t["id"], {"action": "give_coin", "ok": False, "why": "no coin to give", **to},
                       [cause, gift])
        else:
            self._give(t, sp, "give_coin", cause, n, cites=(gift,))

    def _talk_offer(self, t: dict, sp: dict, move: str, price, due=None) -> tuple[list, str | None, dict]:
        """What `t` may answer `sp`'s move (spec §2.2-2.3): no alone, with why, when a yes can't be had; else
        under consent mind both; in a held world (text-1) the decision `t` holds today, or no when it holds none;
        else under consent nature this tick's roll (logged). Read-only, except the roll's count. `due` (buy x
        hands): the coin a sale would still take, where the line has paid part of `price` already."""
        p, action = self._talk_params(), TALK_MOVES[move]
        due = price if due is None else due
        why = self._talk_limit(t, sp, action, due)
        if why is not None:
            return ["no"], TALK_WHY[why].format(price=due), {"withheld": why}
        if p["consent"] == "mind":
            return ["yes", "no"], None, {}
        if self._talk_held():
            held = self._talk_decision(t, sp["id"], move, price)
            if held is None:  # the call failed or was never filed: nothing is offered, and it is no refusal
                return ["no"], None, {"withheld": "undecided"}
            return [held["answer"]], None, {"decided": held["event"]}
        stream, idx, roll = self._ask_roll(f"talk:{t['id']}:{sp['id']}")
        limit = self._talk_roll_limit(t, sp, action)
        return ["yes"] if roll < limit else ["no"], None, {"stream": stream, "index": idx, "roll": roll, "limit": limit}

    def _typed_buy_offer(self, t: dict, sp: dict, line: str, price: int, paid: int = 0):
        """The price guard applies to both readers, before a seller can quote."""
        answers, why, roll = self._talk_offer(t, sp, BUY_MOVE, price, price - paid)
        named = coin_named(line)
        if why is None and named and max(named) < price:
            return ["no"], BUY_UNDER.format(price=price), {"withheld": "price"}
        return answers, why, roll

    # ------------------------------------------------------------------ text-1: the private decision
    def _talk_decision(self, t: dict, speaker: int, move: str, price=None) -> dict | None:
        """The decision `t` holds today about `speaker`'s move, or None. A sale's is about one price."""
        h = t.get("talk_private", {}).get(str(speaker), {}).get(move)
        if h is None or h["day"] != self.state["tick"] // TICKS_PER_DAY or h.get("price") != price:
            return None
        return h

    def _hold_decision(self, t: dict, speaker: int, move: str, price, answer: str, eid: int, facts: list, redo: int):
        """Store `t`'s decision for the day, made by event `eid`. Only today's are kept, and only integers and the
        answer: a world with no player never has the field."""
        day = self.state["tick"] // TICKS_PER_DAY
        held = {k: today for k, v in t.get("talk_private", {}).items()
                if (today := {m: h for m, h in v.items() if h["day"] == day})}
        held.setdefault(str(speaker), {})[move] = {"day": day, "answer": answer, "event": eid, "facts": list(facts),
                                                   "redo": redo, **({"price": price} if price is not None else {})}
        t["talk_private"] = held

    def _deal_good_extra(self, t: dict, g: str, row: dict) -> str:
        """Stall stock (when at the market) and role-use facts for good `g` in `_decide_prompt` (engine facts only, no player words)."""
        out = ""
        label = bare(g)
        if t["place"] == "market":
            stall = (self.state.get("goods_stall") or {}).get(g)
            if stall is not None:
                st_n = stall["stock"]
                out += (f"The stall has {count_words(g, st_n)} in stock. " if st_n > 0
                        else f"The stall has no {label} in stock. ")
        if row.get("maker") == t["role"]:
            out += f"You make {label}. "
        elif row.get("use") == "work" and t["role"] in row.get("users", ()):
            out += f"You use {label} at work. "
        elif row.get("use") == "work":
            out += f"You do not use {label} at work. "
        return out

    def _decide_prompt(self, t: dict, sp: dict, move: str | None, price, facts: list,
                       act: dict | None = None) -> tuple[str, dict]:
        """The private decision's prompt (spec §3.2). Every byte is the engine's: the soul, the engine's own line
        on the speaker, the time and place, the holdings, the two facts it can see of the speaker, today's record
        and the question. Never the speaker's words, nor any section that could hold them or a mind's text.
        acts (Phase 4 step 2; plan/phase4-reading-fields.md §2, §3, §6): with `act`, the decision on that act's
        record (acts.act_record): the stall's price after the holdings, where food is in it; what `t` holds of its own
        after the two facts (Living._act_mind: feelings, needs, family, intentions); and act_ask's question. Never the
        line, a reading's quote or free text."""
        tick, think = self.state["tick"], self._talk_params()["think"]
        m = (tick % TICKS_PER_DAY) * 10
        rel = t["relationships"].get(str(sp["id"]), {})
        known = f"- {sp['name']}: affinity {rel.get('affinity', 0)}" + (f", {rel['note']}" if rel.get("note") else "")
        kin = sp["id"] in self.state["families"][t["family"]]["members"]
        rec = self._talk_record(t, sp["id"])
        standing, _ = self._standing(self._facts(t["id"], sp["id"]), t, sp)
        food = act is not None and "food" in (act["what"], act["back_what"])
        craft = act["what"] if act and act["when"] == "later" and act["what"] not in ("food", "coin") else None
        deals = self._counts() if act and act["act"] in DEAL_ACTS else ()
        deal_goods = []
        if deals:
            for g in (act["what"], act["back_what"]):
                if g in deals and g not in ("food", "coin") and g not in deal_goods:
                    deal_goods.append(g)
        goods_items = (self._goods() or {}).get("items", {}) if deal_goods else {}
        deal_info = "".join(
            f"You carry {t['inv'][g]} {g}. "
            + (f"{count_words(g, 1)} costs {self._good_price(g)} coin at the stall. "
               + self._deal_good_extra(t, g, goods_items[g]) if g in goods_items else "")
            for g in deal_goods)
        where = f"You are at {t['place']}." if t["place"] is not None or not DECIDE_WHERE else \
            f"You are on your way to the {t['route']['to']}." if t["route"] else \
            "You are out in the open, between places."
        situation = (f"{day_name(tick, TICKS_PER_DAY)}, {m // 60:02d}:{m % 60:02d}. {where} "
                     f"Hunger {t['needs']['hunger']}/1000. You carry {t['inv']['food']} food and {t['inv']['coin']} coin. "
                     + (f"You carry {t['inv'][craft]} {craft}. " if craft else "")
                     + deal_info
                     + (f"1 food costs {self._price()} coin at the stall. " if food else "")
                     + f"{sp['name']} ({sp['role']}{', your family' if kin else ''}) is here with you. "
                     f"They carry {'food' if facts[0] else 'no food'}." + (" They look hungry." if facts[1] else "")
                     + (self._act_mind(t, sp) if act is not None else "")
                     + talk_record_line(sp["name"], rec["yes"], rec["no"], standing=standing)
                     + (decide_ask(sp["name"], move, price, think) if act is None
                        else act_ask(act, sp["name"], t["name"], think)))
        return assemble_decide(t, known, situation, think=bool(think))

    def _act_decide(self, t: dict, sp: dict, rec: dict, parents: list, data: dict, facts: list, apply, pool) -> bool:
        """acts: file `t`'s decision on `sp`'s act `rec` (a record acts.act_record holds), asked in this tick's commit
        beside text-1's and applied after them (Sim._commit), under the first key of `pool` not yet used on `t` this
        tick. Its event logs the record and cites `parents`: the line, chip or offer that filled it. False, with
        nothing filed, where `pool` has no key left."""
        filed = self.acts_decides.get(t["id"], [])
        attempt = next((n for n in pool if n not in {x[0].attempt for x in filed}), None)
        if attempt is None:
            return False
        data = {**data, "act": dict(rec)}
        prompt, counts = self._decide_prompt(t, sp, None, None, facts, rec)
        view = {"role": t["role"], "traits": json.loads(json.dumps(t["traits"])), "decide": dict(data)}
        req = MindRequest("decide", t["id"], self.state["tick"], prompt, prompt_hash(prompt), view, attempt=attempt)
        # Anything but a parsed yes is a no (spec §3.2): a failed call never gives.
        self.acts_decides[t["id"]] = filed + [(req, list(parents), sum(counts.values()),
                                               {"kind": "decide", "attempt": attempt, **data}, apply)]
        return True

    def _talk_decide(self, t: dict, sp: dict, sid: int, move: str | None, price, rolled: bool = False,
                     reading: int | None = None):
        """text-1: when the player's line `sid` lands on `t` in a held world, decide once for the day whether `t`
        would give (or sell) `sp` 1 food. Under consent private its mind is asked, in this tick's commit; under
        nature the roll is made now. Nothing is decided when a limit already rules a yes out, or when a decision
        is held, unless a fact stated about the speaker has flipped since (ruling (a)): then once more, and no
        more that day. buy-words (`rolled`): the sale a typed line may be read as is decided by the roll under either
        consent, on its own keyed stream, as deal-1's offers and T1 are: the listener's one decide call that tick is the
        gift's, and the mind words whichever the line turns out to ask."""
        p = self._talk_params()
        if not self._talk_held() or (move is None and not p["typed"]):
            return
        line, move = move is None, move or TYPED_MOVE
        action = TALK_MOVES[move]
        why = self._talk_limit(t, sp, action, price)
        # contract-2: a typed line to one with no food to spare is decided all the same where it could promise some
        # (Contracts._proposal: T1 lists only on a held yes)
        t1 = line and why == "food" and self._proposal(t, sp) is not None
        if why is not None and not t1:
            return
        facts = [int(sp["inv"]["food"] > 0), int(sp["needs"]["hunger"] >= p["hungry_at"])]
        held, redo = self._talk_decision(t, sp["id"], move, price), 0
        if held is not None:
            if held["redo"] or not (facts[0] != held["facts"][0] or facts[1] > held["facts"][1]):
                return
            redo = 1
        data = {"with": sp["id"], "move": move, **({"price": price} if price is not None else {}), "facts": facts,
                **({"redo": 1} if redo else {}),
                **({"think": p["think"]} if p["think"] and p["consent"] == "private" else {})}
        hold = lambda eid, answer: self._hold_decision(t, sp["id"], move, price, answer, eid, facts, redo)
        rec = self.events[reading].data["act"] if reading is not None else (
            act_rec.from_move(move, price) if p["acts"] and not t1 else None)
        if rec is not None:  # acts: its mind decides from the act's record, a typed line's sale as its ask; an act the
            if rolled:  # record can't hold (a price past acts.MAX_PRICE) is decided as before
                data["typed"] = 1
            parents = [sid, reading] if reading is not None else [sid]
            filed = self._act_decide(t, sp, rec, parents, data, facts, lambda eid, out: hold(
                eid, "yes" if (out or {}).get("answer") == "yes" else "no"), LINE_ATTEMPTS)
            assert filed, "one line lands on a listener per tick"
            return
        if p["consent"] != "private" or t1 or rolled:  # nature: the roll is the decision (the pair's script arm, ruling (e));
            # contract-2: T1's always (Steering 2026-12-05 05:19Z), as deal-1 settles offers; the mind speaks it
            if t1:
                data["t1"] = 1
                data.pop("think", None)
            if rolled:
                data["typed"] = 1
                data.pop("think", None)
            stream, idx, roll = self._ask_roll(f"{'t1' if t1 else 'buy' if rolled else 'talk'}:{t['id']}:{sp['id']}")
            limit = self._t1_limit(t, sp) if t1 else self._talk_roll_limit(t, sp, action)
            answer = "yes" if roll < limit else "no"
            hold(self._emit("decided", "chance", t["id"], {**data, "answer": answer, "stream": stream, "index": idx,
                                                           "roll": roll, "limit": limit}, [sid]), answer)
            return
        assert t["id"] not in self.decides, "one line lands on a listener per tick"
        prompt, counts = self._decide_prompt(t, sp, move, price, facts)
        view = {"role": t["role"], "traits": json.loads(json.dumps(t["traits"])), "decide": dict(data)}
        req = MindRequest("decide", t["id"], self.state["tick"], prompt, prompt_hash(prompt), view,
                          attempt=DECIDE_ATTEMPT)
        # Anything but a parsed yes is a no (spec §3.2): a failed call never gives.
        self.decides[t["id"]] = (req, [sid], sum(counts.values()), {"kind": "decide", "attempt": DECIDE_ATTEMPT, **data},
                                 lambda eid, out: hold(eid, "yes" if (out or {}).get("answer") == "yes" else "no"))

    def _settle_talk(self, t: dict, occ: dict, eid: int, answer: str, withheld: str | None = None,
                     decided: int | None = None, typed: bool = False, bought: int | None = None, paid: int = 0,
                     gift: int | None = None, cites=(), n: int = 1) -> int | None:
        """talk-1 §2.6: after the reply's words. An offered yes is checked again, live, then moves n food (and the
        price back) as ask_food's or buy_from's yes does, with a `deal`; a failed check logs a deal that moved
        nothing. A no is their no, with no deal. A sale is at the price offered, which was the stall's when said (the
        said event cites its cause): the stall may move by the answer's tick, but the two agreed on that price.
        buy-words (`bought`, the price): a typed line read as a buy settles as the chip's sale does, yes or no, and
        its deal says it was typed. buy x hands (`paid`, of receipt `gift`): coin the same line already handed the
        seller as a gift counts toward the price, so the sale moves only the rest (`coin`), and the deal says what
        was counted (`paid`) and cites the gift."""
        sp = self.state["agents"][occ["who"]]
        move, price = (BUY_MOVE, bought) if bought is not None else (TYPED_MOVE, None) if typed else (occ["move"], occ.get("price"))
        typed = typed or bought is not None
        action, p, tick = TALK_MOVES[move], self._talk_params(), self.state["tick"]
        deals = t.setdefault("talk_deals", {})
        for k in [k for k, v in deals.items() if v["day"] != tick // TICKS_PER_DAY and (
                v.get("last_no") is None or tick - v["last_no"] >= p["no_wait_ticks"])]:
            del deals[k]  # kept only while it matters
        rec = deals[str(sp["id"])] = self._talk_record(t, sp["id"])
        r = self._met(sp, t["id"])
        self._met(t, sp["id"])
        if answer == "no":
            self._buy_back(t, sp, eid, gift)
            # Steering 2026-11-19 01:03Z: a no forced by what can't be done (food, coin) is no refusal; one forced
            # inside the wait restarts it but isn't counted; a chosen no, bad terms and a second ask in a day are.
            # undecided (text-1): no decision was held, so none refused. apart (apart-1): they had parted, so
            # nothing was refused either, and a held decision stays for when they next stand together.
            if withheld in ("food", "coin", "undecided", "apart", "price"):  # price: buy-words (BUY_UNDER)
                return
            self._refused_food(sp, t, action, r)
            self._ask_claim(sp, t, action, eid, False, "chance", price)
            rec["last_no"] = tick
            if withheld != "wait":
                rec["no"] += 1
            self._occasion(sp, "refused", 450 + (1000 - sp["traits"]["agreeableness"]) // 4, t["id"], eid)
            return
        price = price - paid if price is not None else None  # what the sale still takes
        data = {"move": move, "from": t["id"], "to": sp["id"], "food": n, **({"coin": price} if price is not None else {}),
                **({"paid": paid} if paid else {}), **({"typed": 1} if typed else {})}
        if "declared" in occ:
            data["declared"] = occ["declared"]
        why = None
        if "declared" in occ and "refused" in self.events[occ["declared"]].data:
            why = self.events[occ["declared"]].data["refused"]
        elif not self._near(t, sp):
            why = "not together"
        elif t["asleep"]:
            why = "asleep"
        elif t["inv"]["food"] < p["min_food"] + n - 1:
            why = "nothing to spare"
        elif action == "buy_from" and sp["inv"]["coin"] < price:  # at the price offered (the stall's when said)
            why = "no coin"
        parents = [occ["event"], eid] + ([decided] if decided is not None else [])  # text-1: and the decision
        parents += [gift] if paid else []  # buy x hands: and the gift that paid toward it
        parents += list(cites)  # two-step buy: the player's yes to the quote
        if why is not None:
            did = self._emit("deal", "rule", t["id"], {**data, "ok": False, "why": why}, parents)
            self._buy_back(t, sp, did, gift)
            return did
        self._hand_food(sp, t, action, price, r, paid, n)
        rec["yes"] += 1
        did = self._emit("deal", "rule", t["id"], {**data, "ok": True}, parents)
        self._ask_claim(sp, t, action, did, True, "chance", price + paid if price is not None else None, n)  # the whole price
        return did

    def _quote_from(self, t: dict, a: dict) -> dict | None:
        """two-step buy: the quote of `t`'s standing with the player's body `a`, if any."""
        p = self.state.get("player")
        if p is None or p["agent"] != a["id"]:
            return None
        return next((q for q in p.get("asks", []) if q["asker"] == t["id"] and q["action"] in (SELL_TO, DEAL_QUOTE)),
                    None)

    def _quote_stands(self, t: dict, occ: dict) -> bool:
        """two-step buy (Steering 2026-12-11 04:03Z): whether `t`'s quote to the line `occ` can stand now: the body
        that said it is still the player's, and no ask of `t`'s own stands with it (a line to it then is that ask's
        answer alone). One decision for both the words and the ask: where it is no, no quote is spoken or filed."""
        p = self.state.get("player")
        return p is not None and p["agent"] == occ["who"] and not self._asking(t, occ["who"])

    def _quote(self, t: dict, occ: dict, eid: int, deal: dict):
        """two-step buy: the answer `eid` to a typed line read as a buy said the seller's quote (its nature's yes,
        every limit passed). It stands with the player's body as an ask of SELL_TO until ASK_WAIT_TICKS; nothing moves
        now. Where the body is no longer the player's, or `t` has an ask of its own standing with it, there is no
        quote, and a gift the line handed over goes back."""
        sp, paid, gift = self.state["agents"][occ["who"]], deal.get("paid", 0), deal.get("gift")
        p = self.state.get("player")
        if not self._quote_stands(t, occ):  # _answer_line spoke no quote: nothing stands, the line's gift goes back
            self._buy_back(t, sp, eid, gift)
            return
        data = {"action": SELL_TO, "to": sp["id"], "price": deal["price"], **({"paid": paid, "gift": gift} if paid else {})}
        qid = self._emit("ask", "rule", t["id"], data, [eid])
        p.setdefault("asks", []).append({"asker": t["id"], "action": SELL_TO, "event": qid, "src": eid,
                                         "until": self.state["tick"] + ASK_WAIT_TICKS, "line": occ["event"],
                                         "price": deal["price"], "paid": paid, "gift": gift,
                                         "decided": deal.get("decided"), "quote": quote_line(deal["price"], paid)})
        if self._halted(t):
            self._halt(t, ASK_WAIT_TICKS, [qid])

    def _quote_settle(self, x: dict, t: dict, q: dict, yes: int | None, cite: list) -> int:
        """two-step buy: the player's answer to `x`'s quote. A yes is the sale, checked again now (both together,
        the seller still has food to spare, the buyer the coin still due), at the quote's price less what the line
        handed over; a no, a lapse or a release moves nothing, and a gift the line handed over goes back. A yes from
        a body that has parted from the seller was never said (Talk._answer files it "not together"), so it is no
        sale: the quote ends "not together", as an ask's does when the two have parted (mind thread 2026-12-11
        20:23Z: it settled as a failed sale, a `deal` citing a yes that went nowhere)."""
        apart = yes == 1 and not self._near(x, t)
        if yes == 1 and not apart:
            return self._settle_talk(x, {"who": t["id"], "event": q["line"]}, q["event"], "yes", None, q["decided"],
                                     bought=q["price"], paid=q["paid"], gift=q["gift"], cites=cite[1:])
        rid = self._receipt(x, q["src"], SELL_TO, False,  # the player's no; else it lapsed, or the body was let go
                            "not together" if apart else "declined" if len(cite) > 1 else "not taken",
                            extra={"to": t["id"]}, parents=cite)
        self._buy_back(x, t, rid, q["gift"])
        return rid

    def _deal_quote(self, t: dict, occ: dict, eid: int, deal: dict):
        """Universal dialogue deal: the villager's yes opens a standing `deal_quote` ask until ASK_WAIT_TICKS;
        nothing moves until the player confirms."""
        sp = self.state["agents"][occ["who"]]
        p = self.state.get("player")
        if not self._quote_stands(t, occ):
            return
        data = {"action": DEAL_QUOTE, "to": sp["id"], "gives": deal["gives"], "gets": deal["gets"]}
        qid = self._emit("ask", "rule", t["id"], data, [eid])
        p.setdefault("asks", []).append({"asker": t["id"], "action": DEAL_QUOTE, "event": qid, "src": eid,
                                         "until": self.state["tick"] + ASK_WAIT_TICKS, "line": occ["event"],
                                         "gives": deal["gives"], "gets": deal["gets"], "decided": deal.get("decided"),
                                         "quote": deal_quote_line(deal["gives"], deal["gets"])})
        if self._halted(t):
            self._halt(t, ASK_WAIT_TICKS, [qid])

    def _deal_quote_settle(self, x: dict, t: dict, q: dict, yes: int | None, cite: list) -> int:
        """Settle a player's answer to `x`'s `deal_quote`: yes executes the two-sided transfer in one `deal`,
        checked live; no, lapse or parting emits a declined/not taken/not together receipt."""
        give, want = q["gives"], q["gets"]
        apart = yes == 1 and not self._near(x, t)
        if yes != 1 or apart:
            return self._receipt(x, q["src"], DEAL_QUOTE, False,
                                 "not together" if apart else "declined" if len(cite) > 1 else "not taken",
                                 extra={"to": t["id"]}, parents=cite)
        why = self._offer_limit(t, x, give, want, dialogue=True)
        data = {"move": DEAL_MOVE, "from": t["id"], "to": x["id"], "gives": give, "gets": want}
        parents = [q["line"], q["event"], q["decided"]] + list(cite[1:])
        if why is not None:
            return self._emit("deal", "rule", t["id"], {**data, "ok": False, "why": why}, parents)
        self._move(t, x, give)
        self._move(x, t, want)
        held = self._offer_book(x, t["id"]).get(canonical({"g": give, "w": want}))
        if held is not None and held["event"] == q["decided"]:
            held["done"] = 1
        if offer_empty(want):  # Engine 156 (P0-3b): a gift put as a question, handed over on the listener's yes: taken
            did = self._emit("deal", "rule", t["id"], {**data, "ok": True}, parents)  # as any gift is (warmth, notes,
            self._note_remedy_deal(self.events[did])  # the claim it gave)
            self._gift_received(t, x, give, did)
            return did
        r = self._met(t, x["id"])
        self._met(x, t["id"])
        r["affinity"] = min(1000, r["affinity"] + OFFER_WARMS)
        self._note_weighed(t["id"], f"traded with {x['name']}: gave {offer_side(give)}, got {offer_side(want)}",
                           DEED_WEIGHT)  # Engine 156 (F1): a trade weighs as a deed, for both
        self._note_weighed(x["id"], f"traded with {t['name']}: gave {offer_side(want)}, got {offer_side(give)}",
                           DEED_WEIGHT)
        did = self._emit("deal", "rule", t["id"], {**data, "ok": True}, parents)
        self._note_remedy_deal(self.events[did])
        self._offer_claim(x, t, {"gives": give, "gets": want, "words": [give, want]}, "yes", did)
        return did

    def _note_place(self, place: str | None, viewer: dict, other: dict | None = None) -> str:
        """Human-readable place phrase for event notes: never raw `home_N` keys."""
        if not place:
            return "out in the open"
        if place in PLACE_WORDS:
            return f"at {PLACE_WORDS[place]}"
        if place == viewer["home"]:
            return "at home"
        if other is not None and place == other["home"]:
            return f"at {home(other['name'])}"
        owner = next((x for x in self.state["agents"] if x["home"] == place), None)
        return f"at {home(owner['name'])}" if owner is not None else f"at the {place}"

    def _meet(self, a: dict, b: dict, eid: int):
        """A sought-out meeting: like a talk, but chosen, so it always happens once both are there."""
        mid = self._emit("meet", "rule", a["id"], {"with": b["id"], "place": a["place"]}, [eid])
        for x, y in ((a, b), (b, a)):
            x["needs"]["loneliness"] = _clamp(x["needs"]["loneliness"] - 200)
            r = self._met(x, y["id"])
            r["affinity"] = min(1000, r["affinity"] + 20)
        self._note(a["id"], f"went to see {b['name']} {self._note_place(a['place'], a, b)}")
        self._note(b["id"], f"{a['name']} came to see me {self._note_place(a['place'], b, a)}")
        self._close_contact(a, b, mid)

    def _give(self, a: dict, b: dict, do: str, eid: int, n: int | None = None, cites=(), pay: bool = False) -> int:
        """A gift: a transfer with a receipt. The receiver warms to the giver and may stop to think about it.
        typed-acts: `n` is the count a typed gift's reading read; the act's own is 1 food, or a meal's price in coin.
        part B (`pay`: a plan or turn step's give, a villager's or the player's chip, and a typed gift; never a gift
        handed back): a give of a good the giver owes the receiver is paid toward that debt (Contracts._pay), and only
        what is past it is a gift."""
        what = "food" if do == "give_food" else "coin"
        n = n if n is not None else 1 if what == "food" else self._gift_coin()
        if a["inv"][what] < n:
            turn = self.events[eid]
            why = "count" if turn.kind == "mind_turn" and "count" in turn.data else f"no {what} to give"
            return self._receipt(a, eid, do, False, why, extra={"to": b["id"]})
        debt = self._pay_pick(a, b["id"], what) if pay else None
        if debt is not None:
            return self._pay(a, b, do, n, eid, debt, cites)
        if pay and self._gives_settle(eid):  # Engine 156 (P0-2): a promise _pay_pick leaves to its own rule (two-way,
            first = self._settle_what(a, b["id"])  # `at`) is settled by the player's give as by an `offer` (_offer_gift)
            if first == {what: n}:
                return self._settle_act(a, eid, b["id"])
            if first is not None:
                rid = self._settle_act(a, eid, b["id"], give={what: n})  # what it covers settles, the rest is a gift
                if rid is not None:
                    return rid
        a["inv"][what] -= n
        b["inv"][what] += n
        # Engine 157 (P1-1, lane I): food handed to the one it was grown for cites the work (`produce` "for" b today,
        # Work._worked_for_cite), so the gift is known for what it is; none in a world where nobody works for another
        worked = self._worked_for_cite(a, b) if what == "food" else []
        rid = self._receipt(a, eid, do, True, "gave", extra={"to": b["id"], what: n},
                            parents=[*cites, *worked, *(self._price_cause() if what == "coin" else ())])  # cites: _buy_back's gift
        if what == "food":
            self._aid(b, a["id"], rid)  # Engine 157 K2: food to one in need moves its trust (standing only)
        r = self._met(b, a["id"])
        # one rule for every gift (_gift_warmth): 1 food, or a meal's price in coin, is worth the full 100
        r["affinity"] = min(1000, r["affinity"] + self._gift_warmth(n * self._price() if what == "food" else n))
        r["cause"] = rid
        self._met(a, b["id"])
        self._note(a["id"], f"gave {n} {what} to {b['name']}")
        self._note(b["id"], f"{a['name']} gave me {n} {what}")
        self._claim(b, a, "gave", rid, f"{n} {what}")
        for pid in worked:  # Engine 157 (P1-1): and with the food, that it was worked for them (once a produce)
            self._worked_for_told(a, b, pid)
        if self.events[eid].kind == "act":  # typed-acts: the player's own chip handed it over (Typed._tap)
            self._tap(a, b["id"], [what])
        self._occasion(b, "gift", 400 + b["traits"]["agreeableness"] // 4, a["id"], rid, f"{n} {what}")
        self._close_contact(a, b, rid)
        return rid

    def _gives_settle(self, eid: int) -> bool:
        """Engine 156 (P0-2, probe P-C: a two-way promise of 1 food handed over with the Give-food chip was a gift, then
        a breach): whether a give whose cause is event `eid` settles what the giver owes the receiver first, as an
        `offer` of the same goods does (sim_deals.OFFER_GIFT_SETTLES): the player's own, by its chip (an `act`) or its
        typed words (a `mind_interpret` reading of its line). A villager's give is paid toward its debts by part B
        alone (_pay_pick), as before. A seam: GIVE_SETTLES False for 155."""
        from . import sim_deals
        ev = self.events[eid]
        return GIVE_SETTLES and sim_deals.OFFER_GIFT_SETTLES and (
            (ev.kind == "act" and ev.origin == "player") or ev.kind == "mind_interpret")

    def _steal(self, a: dict, t: dict, eid: int):
        stream = f"steal:{a['id']}"
        i1, roll = self.rng.draw(stream, 0, 999)
        i2, notice = self.rng.draw(stream, 0, 999)
        success = roll < 700 - t["traits"]["emotionality"] // 3
        noticed = (not success) or notice < 300 + t["traits"]["emotionality"] // 2
        extra = {"stream": stream, "index": [i1, i2], "roll": roll, "notice": notice,
                 "success": success, "noticed": noticed, "victim": t["id"]}
        if success:
            t["inv"]["food"] -= 1
            a["inv"]["food"] += 1
            self._note(a["id"], f"stole food from {t['name']}")
        else:
            self._note(a["id"], f"was caught trying to steal from {t['name']}")
        rid = self._receipt(a, eid, "steal", success, "stolen" if success else "caught", "chance", extra)
        if success:
            t["last_food_loss_event"] = rid
        if noticed:
            rel = self._met(t, a["id"])
            self._face(a, t)  # met-truth: seen at it, so the thief has met its victim too
            rel["affinity"] = max(-1000, rel["affinity"] - 400)
            rel["note"] = "stole from me" if success else "tried to rob me"
            rel["cause"] = rid
            t["beliefs"][f"thief:{a['id']}"] = f"{a['name']} is a thief"
            t["belief_causes"][f"thief:{a['id']}"] = rid
            self._note(t["id"], f"{a['name']} {'robbed' if success else 'tried to rob'} me")
            self._claim(t, a, "stole" if success else "rob_tried", rid)
            self._occasion(t, "robbed" if success else "rob_tried", 600 + t["traits"]["emotionality"] // 3, a["id"], rid)
        elif success:
            t["beliefs"]["food_missing"] = "someone took my food"
            self._occasion(t, "food_missing", 300 + t["traits"]["emotionality"] // 4, event=rid)
        return rid

    def _talk(self):
        n0 = len(self.events)
        self._talk_pairs()
        if "sick" in self.state:
            self._catch_in_talk(n0)

    def _meet_work(self) -> bool:
        """meet-1 (results/raw/realness/c3-ripple/read.md; Steering 2026-12-08 00:03Z): whether this world's `meet`
        stake lets a villager at work, in a place that isn't its home, be drawn for talk like anyone else there. A
        world without the stake leaves workers out, as before. In the 36 pre-play worlds the player's hearers were
        mostly traders at their stalls, who talked 0 to 2 times in 4 days, so 23% of the player's lines never left
        the one told. The talk draw and its rate are unchanged: only who is in the room changes."""
        return bool(self.state.get("stakes", {}).get("meet", {}).get("work"))

    def _talk_pairs(self):
        agents = self.state["agents"]
        by_place = defaultdict(list)
        at_work = self._meet_work()
        for a in agents:
            # free-body (Steering 2026-12-10 14:08Z): a body held free is never in the room for rule talk, as
            # speaker or partner: a silent talk with it is a conversation its player never had
            if not a["asleep"] and a["place"] not in (a["home"], None) and (at_work or a["activity"] != "work") \
                    and not self._free(a) and not self._in_exchange(a):  # living-1: nor one a line was just said to or by
                by_place[a["place"]].append(a["id"])
        for place in sorted(by_place):
            ids = by_place[place]
            if len(ids) < 2:
                continue
            tick = self.state["tick"]
            for aid in self._order(ids):
                a = agents[aid]
                # Keyed draws (T22): whether a speaker talks depends on (speaker, tick) alone, and the
                # partner is whoever present scores lowest on a (speaker, tick, candidate) draw. Someone
                # joining or leaving the place changes a speaker's partner only if they are, or were, it.
                stream = f"talk:{aid}"
                roll = self.rng.at(stream, tick, 0, 999)
                if roll >= a["traits"]["extraversion"] // 4:
                    continue
                pick_stream = f"pair:{aid}:{tick}"
                b = agents[min((o for o in ids if o != aid), key=lambda o: (self.rng.raw(pick_stream, o), o))]
                draws = {"stream": stream, "index": tick, "pick_stream": pick_stream}
                grudge = self._rel(b, aid)
                if grudge["affinity"] <= -300:
                    self._note(b["id"], f"turned away from {a['name']}")
                    self._emit("snub", "chance", b["id"], {**draws, "with": aid},
                               [grudge["cause"]] if grudge.get("cause") is not None else [])
                    self._face(a, b)  # met-truth: face to face, though no word passed
                    continue
                # gossip: each may pass on what they believe about thieves (credulity decides uptake)
                transfers, sources = [], []
                for x, y in ((a, b), (b, a)):
                    for k in sorted(y["beliefs"]):
                        if k.startswith("thief:") and k not in x["beliefs"] and int(k.split(":")[1]) != x["id"]:
                            c_roll = self.rng.at(f"cred:{x['id']}:{y['id']}:{k}", tick, 0, 999)
                            if c_roll < x["cognition"]["credulity"]:
                                transfers.append((x, y, k))
                                if y["belief_causes"].get(k) is not None:
                                    sources.append(y["belief_causes"][k])
                # relay-1 (R3): each side may also pass on one claim. A tell held for the other is delivered (a
                # `told`, below); else the claim it holds for a tell, then its most recent, if the other takes it up.
                # body-claims-1: with a body a player holds as either of the two, neither happens
                passed, due = [], []
                if self._relay() is not None:
                    for x, y in ((a, b), (b, a)):
                        held = None if self._body_between(y, x) else \
                            next((r for r in y.get("relays", []) if r["to"] == x["id"]), None)
                        c = None if held is not None else self._gossip(y, x, tick)
                        if held is not None:
                            due.append((y, x, held))
                        elif c is not None:
                            passed.append((x, y, c))
                            sources.append(c["id"])
                tid = self._emit("talk", "chance", aid, {**draws, "with": b["id"],
                                                         "place": place, "gossip": [[x["id"], k] for x, _, k in transfers],
                                                         **({"claims": [[x["id"], c["id"]] for x, _, c in passed]}
                                                            if passed else {})},
                                 sorted(set(sources)))
                for x, y, c in passed:
                    self._pass(y, x, c, tid)
                for y, x, held in due:
                    self._told(y, x, tid, held["event"])
                for x, y in ((a, b), (b, a)):
                    x["needs"]["loneliness"] = _clamp(x["needs"]["loneliness"] - 200)
                    r = self._met(x, y["id"])
                    r["affinity"] = min(1000, r["affinity"] + 20)
                for x, y, k in transfers:
                    x["beliefs"][k] = y["beliefs"][k].split(" (heard")[0] + f" (heard from {y['name']})"
                    x["belief_causes"][k] = tid
                    rr = self._rel(x, int(k.split(":")[1]))
                    rr["affinity"] = max(-1000, rr["affinity"] - 150)
                    rr["cause"] = tid
                self._note(aid, f"talked with {b['name']} {self._note_place(place, a, b)}")
                self._note(b["id"], f"talked with {a['name']} {self._note_place(place, b, a)}")
                if self._betweening():  # contract-3: one short of food today may ask the other, by rule
                    self._between_talk(a, b, tid)

    # ------------------------------------------------------------------ say-1, say-3, reach-1: a line said to a villager, and its answer
    def _hail(self, a: dict, eid: int, target):
        """reach-1 (Steering 2026-11-23 20:24Z): the player calls to a villager walking by within sight, and
        it stops where it is for LISTEN_TICKS, so a line, an ask or a gift can reach it. No words and no mind
        call. Only a walker still on its way stops. Hailing one that already stands doesn't lengthen its wait
        (only a line or an act on it does), so nobody is held in place by hailing."""
        agents = self.state["agents"]
        if not (_is_int(target) and 0 <= target < len(agents)) or target == a["id"]:
            return self._receipt(a, eid, "hail", False, "unknown target")
        b, to, tick = agents[target], {"to": target}, self.state["tick"]
        why = self.can_hail(a, b, tick * SUB + (self._f if self._window == tick else 0))
        if why:
            return self._receipt(a, eid, "hail", False, why, extra=to)
        if self._halted(b):
            return self._receipt(a, eid, "hail", True, "already stopped", extra=to)
        hid = self._halt(b, LISTEN_TICKS, [eid])
        if (grant := self._agenda_take(b, "hail")) is not None:
            self._agenda_put(b, grant, {"do": "stay", "target": None, "place": self._dest(b), "event": hid, "left": LISTEN_TICKS,
                                        "talk": True})
        return self._receipt(a, eid, "hail", True, "hailed", extra=to, parents=[hid])

    def _say(self, a: dict, eid: int, target):
        """The player's line to a villager here and awake (say-1): a `said` event the listener remembers, and
        a "spoken" occasion that its next deliberation answers, ahead of any other."""
        agents = self.state["agents"]
        if not (0 <= target < len(agents)) or target == a["id"]:
            return self._receipt(a, eid, "say", False, "unknown target")
        t = agents[target]
        # reach-1: at one place, or within a tile of each other out in the open. hold-2: or a walker still seen inside
        # the place the speaker stands in (one that set off as the line was on its way): the line stops it there
        if not self._near(a, t) and not self._inside(a, t):
            return self._receipt(a, eid, "say", False, "target not here", extra={"to": target})
        if t["asleep"]:
            return self._receipt(a, eid, "say", False, "target asleep", extra={"to": target})
        d = self.events[eid].data
        text, move, price = d["text"], d.get("move"), d.get("price")
        if move == "wants_to_buy_food" and price != self._price():  # talk-1: the player pays what it was shown
            return self._receipt(a, eid, "say", False, "price changed", extra={"to": target, "price": self._price()})
        said = {"with": target, "text": text, "place": a["place"]}
        if move is not None:
            said["move"] = move
            if price is not None:
                said["price"] = price
        p = self._talk_params()
        buys = move is None and bool(p["buy"])  # buy-words: the price a sale would be at
        sid = self._emit("said", "rule", a["id"], said, [eid] + (self._price_cause() if price is not None or buys else []))
        self._met(a, target)
        self._met(t, a["id"])
        # Every prompt that carries the words gets them as one quoted field: no double quotes inside (review
        # of #73: memory reaches every later prompt that day, so it is swapped there too).
        quoted = _quotable(text, SAY_MAX)
        self._note(target, f'{a["name"]} said to me: "{quoted}"')
        self._note(a["id"], f'I said to {t["name"]}: "{quoted}"')
        self._said_to(a["id"], target, quoted)
        self._claim(t, a, "said", sid, text=text)  # relay-1 (R2): what the player says is a claim its hearer holds
        # The talk window (Steering 06:52Z): for OCCASION_TICKS no deliberation of the listener gives to the
        # speaker, so words alone never move goods. Kept only while open; a world with no player never has it.
        win = {k: v for k, v in t.get("talk_until", {}).items() if v > self.state["tick"]}
        win[str(a["id"])] = self.state["tick"] + OCCASION_TICKS
        t["talk_until"] = win
        # Always heard: it replaces any pending occasion, at the listener's threshold.
        # The prompt gets the words only as one quoted, clipped field (Steering 05:28Z): no double quotes inside.
        # The listening hold (Steering 11:32Z): it doesn't walk off for LISTEN_TICKS, and each new line restarts
        # that. Only when no other override runs: a sick day home or a trade keeps going; an answer's leave walks.
        self._listen(t, sid)
        self._exchange(t)  # living-1: one writer a body while the line is fresh
        t["occasion"] = {"why": "spoken", "salience": t["cognition"]["deliberation_threshold"], "who": a["id"],
                         "event": sid, "detail": quoted, "tick": self.state["tick"]}
        if move is not None:  # talk-1: a later line without a chip replaces it, and asks nothing
            t["occasion"]["move"] = move
            if price is not None:
                t["occasion"]["price"] = price
        standing = move is None and self._asking(t, a["id"])
        unified = move is None and p["sayback"] and p["acts"] and self._possessed(a)
        if unified or (p["sayback"] and standing):
            t["occasion"]["talk"] = 1  # only a validated reading can open an ask or sale
        elif buys and (self._quote_from(t, a) or buy_words(text)):  # heard as talk: no hearing,
            t["occasion"]["talk"] = 1  # so no held yes gives food for these words
        else:
            self._talk_decide(t, a, sid, move, price)  # text-1: its private decision, before any call reads the words
        tapped = self._tap(a, target, None)  # typed-acts: a line said to them, after whatever a chip handed them
        if move is None:  # a typed line is read for the yes, the no or the gift it may be
            if not unified or standing:
                self._typed_file(a, t, sid, text, tapped)
            self._interp_line(a, t, sid, text, tapped)
        if buys and not unified and not standing:  # buy-words: and whether it would sell them 1 food, at the
            # stall's price as the line was said (the said event cites its cause, as a chip's sale does)
            t["occasion"]["buy"] = self._price()
            self._talk_decide(t, a, sid, BUY_MOVE, t["occasion"]["buy"], rolled=True)
        return self._receipt(a, eid, "say", True, "said", extra={"to": target}, parents=[sid])

    def _listen(self, t: dict, sid: int):
        """The listening hold (say-3, reach-1): `t` stands where it is for LISTEN_TICKS after line (or offer) `sid`."""
        ov = t["override"]
        if (grant := self._agenda_take(t, "listen")) is not None:
            self._agenda_put(t, grant, {"do": "stay", "target": None, "place": self._dest(t), "event": sid, "left": LISTEN_TICKS,
                                        "talk": True})
        elif ov.get("talk") and ov["do"] == "stay":
            self._agenda_refresh(t, max(ov["left"], LISTEN_TICKS))
        self._halt(t, LISTEN_TICKS, [sid])  # reach-1: a walker spoken to on its way stops to listen, as long

    def _owes_answer(self, a: dict) -> bool:
        """answer-stays (Steering 2026-12-03 15:14Z, after the relay AI playtest lost 2 answers of 27): a line or an
        offer was put to `a` and its answer hasn't been asked for yet. Until it is, `a` doesn't set off, whatever
        step is running: the listening hold stood aside for a running override, so a trade's errand or the `leave`
        of an earlier answer walked the listener off in the tick its answer took, and the answer was said out of
        reach. Nor does it go to bed (Sim.step). It names no party: whoever is spoken to answers before leaving. The answer is asked for on a's
        next turn and lands that tick, so this is one tick. The bound is LISTEN_TICKS from the line, the listening
        hold's own length: a listener whose answer is not asked for by then (a call filed earlier has its turn) is
        free. One that has no spoken call left today isn't held at all (Steering 15:45Z): its answer won't be asked
        for now, and standing still for nothing reads as a frozen villager. A body the player has taken since is
        the player's at once, as everywhere. Read-only. Only a `say` or an offer leaves a spoken occasion, so a
        world with no player never has one."""
        occ = a["occasion"]
        return bool(occ) and occ["why"] == "spoken" and self.state["tick"] - occ["tick"] <= LISTEN_TICKS \
            and self._spoken_left(a) and not self._possessed(a)

    def _awaits_reply(self, a: dict) -> bool:
        """True while a holds a standing ask waiting on a player still near it and awake."""
        p = self.state.get("player")
        if p is None or a["id"] == p["agent"] or a["asleep"]:
            return False
        b = self.state["agents"][p["agent"]]
        tick = self.state["tick"]
        return (not b["asleep"] and self._near(a, b)
                and any(q["asker"] == a["id"] and self._ask_stands_still(q) > tick for q in p.get("asks", [])))

    def _ask_stands_still(self, q: dict) -> int:
        """The tick until which an asker stands waiting on its ask. Engine 154: a say-back ask stands up to
        sim_twoway.SAYBACK_WAIT_TICKS, but its asker waits in place only the hour any ask waits (ASK_WAIT_TICKS) and
        then goes on with its day; a yes still counts while the two remain together. With the say-back window at
        ASK_WAIT_TICKS (153) this is `until` itself."""
        if q["action"] != "sayback":
            return q["until"]
        return min(q["until"], self.events[q["event"]].tick + ASK_WAIT_TICKS)

    def _talk_guard(self, a: dict) -> frozenset:
        """The speakers `a` may not give to now: those whose line to it is within its talk window (say-1)."""
        tick = self.state["tick"]
        return frozenset(int(k) for k, v in a.get("talk_until", {}).items() if v > tick)

    def _declaring(self) -> bool:
        return bool(self.state.get("stakes", {}).get("talk", {}).get("declare"))

    def _declare_ctx(self, a, sp, occ, sid, deal, f, apart, tell=False):
        from .interpret import OFF_LIST, places
        by, to = a["id"], sp["id"]
        p = self._talk_params()
        kind, n, decided, where, settle = None, 1, None, (), None
        if (self.events[sid].kind == "said" and f.body == to and by != to and "withheld" not in deal
                and self.state["player"]["event"] == self._tw_hold(sid)):
            if occ.get("move") == TYPED_MOVE and "interpret" in occ and "decided" in deal:
                held = self._talk_decision(a, to, TYPED_MOVE)
                if held and held["event"] == deal["decided"]:
                    kind, decided = "give_now", held["answer"]
                    # A repeat can narrow a held decision, never enlarge the original request.
                    n = min(int(self.events[i].data["act"]["count"]) for i in (occ["interpret"], held["event"]))
            elif "bring" in occ and "decision" in occ and occ["bring"] == "yes":
                kind, decided = "give_later", "yes"
                n = int(self.events[occ["decision"]].data["act"]["count"])
            elif "come_asked" in occ and "decision" not in occ and not deal:
                kind = "come"
                where = tuple(p for p in places(sp["name"], a["name"], self.map["places"]) if p != OFF_LIST)
                if any(e.kind == "mind_decide" and sid in e.parents for e in self.events[sid + 1:]):
                    decided = "no"
            elif (not deal and "unheld" not in occ and "bring" not in occ and "come_asked" not in occ
                  and ("settle_ask" in occ or self._plain_line(a, sid) or self._gift_line(a, sid))
                  and self._contract_params() is not None and not sp["asleep"] and self._owes(a, to)):
                what = self._settle_what(a, to)
                if what is not None and self._has(a, what):
                    settle = offer_side(what)
        return declare.Ctx(kind, n, a["inv"]["food"], p["min_food"], min(3, self._contract_params()["max_food"]),
                           decided, declare.standing(f, by, to), bool(comes_owed(f, by, to)), tell, apart, where,
                           settle=settle)

    def _declare_view(self, a, sp, occ, sid, deal, f):
        return declare.menu(self._declare_ctx(a, sp, occ, sid, deal, f, self._apart(a, sp)))

    def _declare_land(self, a, sp, occ, eid, rid, out, apart):
        """Resolve only typed fields against the offer recorded at filing, even on a silent reply."""
        from .interpret import DAY, HOUR
        from .sim_twoway import tw_clause, tw_slots
        answer, sid = self.events[eid], occ["event"]
        if answer.kind != "mind_answer" or self.events[sid].kind != "said":
            return
        if not out or answer.mind["finish_reason"] in ("error", "late", "length"):
            out = {}
        by, to = a["id"], sp["id"]
        live = self._declare_ctx(a, sp, occ, sid, answer.data.get("deal", {}), self._facts(by, to),
                                 apart, "tell" in out and out["tell"] != "nobody")
        result, value = declare.validate(out, answer.data.get("declare", {}), live)
        draft = occ.get("draft")
        if result == "default":
            if draft and live.kind == "give_later":
                self._tw_book([draft["clause"]], [*self.events[occ["decision"]].parents, occ["decision"]],
                              draft["r3"], proposed=1)
            return
        act = ("settle" if "settle" in out else "promise" if draft
               else "give" if "count" in out and "action" not in out else "come")
        data = {"by": by, "to": to, "line": sid, "act": act}
        if act == "come":
            data["read"] = {k: out.get(k) for k in declare.SLOTS}
            if result == "book":
                free_id = sp["id"] if self._free(sp) else None
                slots = "shape" if value["day"] not in DAY or value["hour"] not in HOUR else tw_slots(
                    a, sp, value, answer.data.get("filed", answer.tick), self.state["tick"], self.map["places"],
                    self._contract_params()["max_days"], free_id=free_id)
                if isinstance(slots, str):
                    result, value = "refuse", "slot:" + slots
        elif _is_int(out.get("count")):
            data["count"] = out["count"]
        if result == "refuse":
            data["refused"] = value
        did = self._emit("declared", "rule", by, data, [eid, rid])
        if act == "settle":
            if result == "book":
                self._settle_act(a, did, to)
        elif live.kind == "give_now" and live.decided == "yes":
            occ["declared"] = did
            if result == "book":
                occ["count"] = value
        elif result == "book" and draft:
            clause = draft["clause"]
            good, = clause["what"]
            self._tw_book([{**clause, "what": {good: value}}],
                          [*self.events[occ["decision"]].parents, occ["decision"], did], draft["r3"], declared=did)
        elif result == "book":
            clause = tw_clause(a, sp, "come", {}, slots, self.state["tick"], value["where"])
            cid = self._tw_book([clause], [sid, occ["interpret"], did], {}, declared=did)
            self._sayback(a, sp, rid, cid)

    def _answer_line(self, a: dict, occ: dict, eid: int, out: dict | None):
        """say-3: the words, then what it does next. stay holds it where it is for the talk window; leave walks it
        away from the speaker for as long; carry_on goes on as before. talk-1: a line said with a move is answered
        yes or no, and an offered yes moves 1 food after the words (_settle_talk); no other answer moves goods."""
        offered = self.events[eid].data.get("offered")
        answer = None
        if offered is not None:  # an answer outside what was offered is read as no, as `next` is read as carry_on;
            # one answer offered (consent nature's roll, or a withheld yes) is the answer, whatever the reply holds:
            # the mind only words it (review of #96: a failed reply lost a rolled yes and counted a no)
            answer = (out or {}).get("answer")
            answer = offered[0] if len(offered) == 1 else answer if isinstance(answer, str) and answer in offered else "no"
        # text-1: a typed line. `gives` is read only where food was offered, which is only on a held yes; then it
        # settles as an asked-for food's yes does. Any other reply gives nothing, and a typed line is never a refusal.
        typed = self.events[eid].data.get("typed")
        gives = None
        if typed is not None:
            # buy-words: a line read as a buy (`answer` is the sale's) is no ask for a gift, whatever else the reply holds
            gives = "food" if answer is None and "food" in typed["offered"] and (out or {}).get("gives") == "food" else "nothing"
        # relay-1 (R5): whom it says it will tell, of those its prompt could name. The mind proposes whom; the engine
        # checks it and holds what: the line this answer replies to, or the one before it in this conversation that
        # named them (_tell_claim). relay-1b (F-b): someone the speaker's message already passes between it and
        # them is not offered (_passing); a reply that names one all the same takes nothing on: an open tell is
        # that promise said again ("already telling"), any other has it already ("already passed")
        # Engine 154 (review of round 4): an answer to a line that held nothing (TwoWay._tw_unheld_turn) takes on no
        # obligation of any kind, a relay neither: whom it named is left out of its reply (no `tell`, no `tell_no`), so
        # no tell, relay, claim or note of having promised it follows. Its mind's `tell` stays verbatim in its event
        whom = why = claim = None
        if self.events[eid].data.get("tell") is not None and not self._tw_unheld_turn({"occasion": occ}):
            name = (out or {}).get("tell")
            if isinstance(name, str) and name != "nobody":
                may = [*self.events[eid].data["tell"], *self._passing(a, self.state["agents"][occ["who"]])]
                whom = next((i for i in may if self.state["agents"][i]["name"] == name), -1)
                claim = self._tell_claim(a, next((c for c in a.get("claims", []) if c["origin"] == occ["event"]), None), whom)
                why = self._tell_no(a, whom, claim, self.events[eid].data["tell"])
        quote = answer == "yes" and typed is not None and self.events[eid].data["deal"]["move"] != "offer"
        if quote and "interpret" in occ:
            out = {**(out or {}), "says": typed["buy"]["quote"]}
        if quote and not self._quote_stands(a, occ):  # two-step buy (Steering 2026-12-11 04:03Z): the quote is said
            out = {**(out or {}), "says": ""}  # only where it is filed (_quote); else no words, and nothing stands
        rid = self._reply(a, occ, eid, out, answer, gives, None if whom is None else {"tell": whom} if why is None
                          else {"tell_no": why})
        agenda = self.events[eid].data.get("agenda")
        if agenda is not None and out and self._wanting(a):  # Engine 154: a line that held nothing only ends an aim
            self._aim_reply(a, eid, occ["who"], self._tw_unheld_aim(occ, out.get("aim")), out.get("aim_on"), agenda)
        if whom is not None and why is None:
            # relay-3 (R1): the request the message carries, as the answer's own field names it; held on the tell
            come = asks_come(self.state["agents"][occ["who"]]["name"])  # the value that names a visit to the speaker
            # and only where the line that was read is the line this tell holds: one read from another line (the
            # earlier line dropped from what it holds while the answer was on its way) is no request of this message
            read = self.events[eid].data.get("asks_of", {}).get(str(whom), occ["event"])
            ask = COME_ASK if (come in self.events[eid].data.get("asks", ()) and (out or {}).get("asks") == come
                               and claim["origin"] == read) else None
            self._tell(a, whom, claim, [rid], ask)
        if answer is not None:
            deal = self.events[eid].data["deal"]
            if deal["move"] == "offer":  # deal-1: a keyed offer settles by its own rule
                self._settle_offer(a, occ, eid, deal.get("withheld"))
            elif deal["move"] == DEAL_MOVE:
                if answer == "yes":
                    self._deal_quote(a, occ, eid, deal)
                elif not self._apart(a, self.state["agents"][occ["who"]]) and deal.get("withheld") is None:
                    sp = self.state["agents"][occ["who"]]
                    if offer_empty(deal["gets"]):  # Engine 156 (P0-3b): a gift put as a question, and its no
                        self._note(sp["id"], f"{a['name']} didn't take my offer of {offer_side(deal['gives'])}")
                        self._claim(a, sp, "offer_no", eid, offer_side(deal["gives"]))
                    else:
                        self._note(sp["id"], f"{a['name']} turned down my offer of {offer_side(deal['gives'])}"
                                             f" for {offer_side(deal['gets'])}")
                        self._offer_claim(a, sp, {"gives": deal["gives"], "gets": deal["gets"],
                                                  "words": [deal["gives"], deal["gets"]]}, "no", eid)
            elif typed is not None and answer == "yes":  # two-step buy: the seller's yes is its quote, and only
                self._quote(a, occ, eid, deal)  # the player's yes to that moves coin and food (_quote_settle)
            elif typed is not None:  # buy-words: a typed line read as a buy (Sim._commit put its sale on the answer)
                self._settle_talk(a, occ, eid, answer, deal.get("withheld"), deal.get("decided"), bought=deal["price"],
                                  paid=deal.get("paid", 0), gift=deal.get("gift"))
            else:
                self._settle_talk(a, occ, eid, answer, deal.get("withheld"), deal.get("decided"),
                                  typed="interpret" in occ, n=occ.get("count", 1),
                                  cites=[occ["declared"]] if "declared" in occ else ())
        elif gives == "food" and typed.get("promise"):  # contract-2: a held yes with nothing to spare promises
            self._propose(a, occ, eid, typed)
        elif gives == "food":
            self._settle_talk(a, occ, eid, "yes", decided=typed["decided"], typed=True)
        nxt = (out or {}).get("next")
        if nxt != "stay" and not (nxt == "leave" and isinstance(occ.get("who"), int)):
            return
        if (grant := self._agenda_take(a, "answer")) is None:
            return  # An answer may replace a talk hold only.
        if nxt == "stay":
            self._agenda_put(a, grant, {"do": "stay", "target": None, "place": self._dest(a), "event": eid, "left": OCCASION_TICKS,
                                        "talk": True})
            if self._halted(a):  # reach-1: a walker that was stopped and stays keeps standing where it stopped;
                self._halt(a, OCCASION_TICKS, [eid])  # one already on its way again walks on, as it always did
        elif nxt == "leave" and isinstance(occ.get("who"), int):
            self._agenda_put(a, grant, {"do": "avoid", "target": occ["who"], "event": eid, "left": OCCASION_TICKS, "talk": True})
            self._walk_on(a, [eid])  # reach-1: a walker that leaves sets off again at once

    def _reply(self, a: dict, occ: dict, eid: int, out: dict | None, answer: str | None = None,
               gives: str | None = None, tell: dict | None = None) -> int:
        """A spoken occasion's answer in words (say-1): the deliberation's reason, as said aloud to the
        speaker. Emitted before the reply's act applies. No words if the reply has none."""
        said = (out or {}).get("says")  # say-3: the answer's own words; none means no words
        says = " ".join(said.split()) if isinstance(said, str) else ""
        agents = self.state["agents"]  # say-3b: an engine id said aloud ("Take a joke, #0.") becomes the name
        says = ID_REF.sub(lambda m: agents[int(m.group(1))]["name"] if int(m.group(1)) < len(agents) else "someone",
                          says)
        says = clip_reply(" ".join(says.split()))
        # Engine 154: an answer to a line that held nothing is said in the engine's words, always, and the reply says so
        # (`held`). Every note, memory and reading below hears these words; the mind's stay in its event
        says, held = self._tw_unheld_says(occ, eid, says)
        nxt = (out or {}).get("next")
        nxt = nxt if nxt in NEXT else "carry_on"
        # hold-2 (B1.4, words only within reach): spoken to a player's body that has walked out of reach by now. The
        # words stay in the log, and the inhabitant's view leaves them out (inhabitant.witnessed, scrub)
        apart = self._apart(a, agents[occ["who"]])
        rid = self._emit("reply", "rule", a["id"], {"with": occ["who"], "says": says, "next": nxt,
                                                    **({"answer": answer} if answer is not None else {}),
                                                    **({"gives": gives} if gives is not None else {}),
                                                    **({"apart": True} if apart else {}), **(tell or {}), **held}, [eid])
        if says:
            self._exchange(a)  # living-1: its answer is a line of the exchange too
            quoted = _quotable(says, 200)
            self._note(a["id"], f'I told {self.state["agents"][occ["who"]]["name"]}: "{quoted}"')
            self._note(occ["who"], f'{a["name"]} said to me: "{quoted}"')
            self._said_to(a["id"], occ["who"], quoted)
            if self.events[eid].kind == "mind_interpret":  # engine question, no vow or shadow call
                self._interp_said(a, agents[occ["who"]], says)
                return rid
        if self._declaring():
            if says and not apart and self._possessed(agents[occ["who"]]) and not self._possessed(a):
                self._interp_said(a, agents[occ["who"]], says)
            self._declare_land(a, agents[occ["who"]], occ, eid, rid, out, apart)
            return rid
        if says:
            # A delivery request already went through the ledger. The spoken reply cannot override its decision. Engine
            # 154: nor can the engine's own words on a turn that held nothing file a vow or a bring reading (one refusal
            # was read as a come and booked a visit with the refusal as its `said`)
            if self._contract_params() is not None and "bring" not in occ and not self._tw_unheld_turn({"occasion": occ}):
                said = occ.get("event") is not None and self.events[occ["event"]].kind == "said"
                self._vow_file(a, agents[occ["who"]], rid, says, apart, occ.get("detail", ""), said)
            self._interp_reply(a, agents[occ["who"]], rid, says, apart)  # interpret, step 1: the shadow reading
        return rid

    # ------------------------------------------------------------------ player-ask-1: an ask aimed at a player's body
    def _awaits_answer(self, t: dict) -> bool:
        """Whether an ask aimed at `t` waits for the player's answer: t is the possessed body, not idle."""
        return self._possessed(t) and not self._idle(t)

    def _asking(self, a: dict, t) -> bool:
        """Whether `a` has an ask waiting on the player's answer and `t` is the body it waits on."""
        p = self.state.get("player")
        return p is not None and t == p["agent"] and any(q["asker"] == a["id"] for q in p.get("asks", []))

    def _ask_terms(self, a: dict, t: dict, action: str) -> dict:
        """Exact item and coin price for a `trade` ask so logs, client UI, and prompts carry what was asked."""
        if action != "trade":
            return {}
        if self._goods():
            good = self._sold_to(a, t)
            if good is not None:
                return {"what": bare(good), "price": self._good_price(good)}
        tr = self.state.get("stakes", {}).get("trade") or {}
        return {"what": TRADE_INPUT.get(t["role"], "supplies"), "price": tr.get("price", 1)}

    def _pending_ask_fact(self, f: Between, a: dict, sp: dict) -> str:
        """Fact of `a`'s unanswered ask to possessed `sp` for `answer` prompts (never `decide`)."""
        if f.body != sp["id"]:
            return ""
        q = next((x for x in asks_by(f, a["id"])
                  if x.action != "sayback" and x.until is not None and x.until > f.tick), None)
        if q is None:
            return ""
        act = q.action
        if act == "trade":
            return (f" You came to ask {sp['name']} to sell you 1 {q.what or 'supplies'} for"
                    f" {q.price if q.price is not None else 1} coin, and have not yet heard their answer.")
        if act in ("ask_food", "ask_kin"):
            return f" You just asked {sp['name']} for 1 food, and have not yet heard their answer."
        if act == "buy_from":
            return f" You just offered {sp['name']} {self._price()} coin for 1 food, and have not yet heard their answer."
        if act == SELL_TO:
            return (f" You just offered to sell {sp['name']} 1 food for {q.price if q.price is not None else self._price()} coin,"
                    " and have not yet heard their answer.")
        if act == DEAL_QUOTE and q.gives and q.gets:
            return (f" You just offered to trade {offer_side(dict(q.gets))} for {sp['name']}'s"
                    f" {offer_side(dict(q.gives))}, and have not yet heard their answer.")
        return ""

    def _hold_ask(self, a: dict, t: dict, action: str, eid: int) -> int:
        """An ask aimed at the player's body: logged as an `ask` the body witnesses, answered by the player
        (agree or decline) within ASK_WAIT_TICKS, or by its next other act or a release, when the body's own
        nature answers by the usual roll. The asker's step waits; its receipt cites the answer."""
        asks = self.state["player"].setdefault("asks", [])
        if any(q["asker"] == a["id"] for q in asks):
            return self._receipt(a, eid, action, False, "already asked", extra={"to": t["id"]})
        terms = self._ask_terms(a, t, action)
        qid = self._emit("ask", "rule", a["id"], {"action": action, "to": t["id"], **terms}, [eid])
        asks.append({"asker": a["id"], "action": action, "event": qid, "src": eid,
                     "until": self.state["tick"] + ASK_WAIT_TICKS, **terms})
        if self._halted(a):
            self._halt(a, ASK_WAIT_TICKS, [qid])
        return qid

    def _settle_ask(self, q: dict, yes: int | None, parents=()) -> int:
        """The asker's outcome, from the player's answer (yes 1 or 0) or the body's own roll (None). The ask's
        conditions are checked again, live: either may have moved, slept or run out since."""
        p = self.state["player"]
        p["asks"].remove(q)
        if not p["asks"]:
            del p["asks"]
        x, t, action = self.state["agents"][q["asker"]], self.state["agents"][p["agent"]], q["action"]
        cite, to = [q["event"]] + list(parents), {"to": t["id"]}
        if yes == 0 and self._lapses(q, parents):  # Engine 156 (P0-4): no answer is no "no"
            yes = LAPSE
        if action == "sayback":
            return self._tw_finish(q, cite)
        if action == SELL_TO:  # two-step buy: the seller's quote, answered
            return self._quote_settle(x, t, q, 0 if yes == LAPSE else yes, cite)
        if action == DEAL_QUOTE:
            return self._deal_quote_settle(x, t, q, 0 if yes == LAPSE else yes, cite)
        if not self._near(x, t):
            rid = self._receipt(x, q["src"], action, False, "target not here", extra=to, parents=cite)
        elif t["asleep"]:
            rid = self._receipt(x, q["src"], action, False, "target asleep", extra=to, parents=cite)
        elif yes == LAPSE:  # Engine 156 (P0-4): it lapsed unanswered; nothing moves, and nobody was refused
            rid = self._receipt(x, q["src"], action, False, NO_ANSWER, extra=to, parents=cite)
        elif action == "trade":  # trade-1: a supply buy; the body's own nature sells
            rid = (self._trade(x, t, q["src"], cite) if yes != 0
                   else self._receipt(x, q["src"], action, False, "refused", extra=to, parents=cite))
            if yes is not None and (yes == 0 or self.events[rid].data["ok"]):  # the player's own yes or no
                self._claim(x, t, "trade_met" if yes else "trade_refused", rid, self._input_words(t["role"], x, t))
        elif action == "buy_from" and x["inv"]["coin"] < self._price():
            rid = self._receipt(x, q["src"], action, False, "no coin", extra=to, parents=cite)
        elif t["inv"]["food"] <= 1:
            rid = self._receipt(x, q["src"], action, False,
                                "kin has nothing to spare" if action == "ask_kin" else "nothing to spare",
                                extra=None if action == "ask_kin" else to, parents=cite)
        elif action == "ask_kin":
            rid = self._kin_answer(x, t, action, q["src"], yes, cite)
        else:
            rid = self._share_answer(x, t, action, q["src"], yes, cite)
        # The step that asked ends: the running one, or an intent's step a rule's one-off has paused (review on #66)
        for author, holder in (("deliberate", x["override"]), ("intent", x["intent"])):
            if holder is not None and holder.get("asked") == q["event"]:
                del holder["asked"]
                self._end_step(x, author, self.events[rid].data["ok"], self.events[rid].data["why"])
                break
        return rid

    def _lapses(self, q: dict, parents=()) -> bool:
        """Engine 156 (P0-4): whether a "no" (`yes` 0) for ask `q` is no answer at all: the ask's hour ran out (no cause
        in `parents`), or its cause wasn't aimed at the asker (told_no). Only a villager's ask of a trade or of food
        lapses (LAPSING): a quote or a say-back ends as before."""
        from . import sim_player
        if not sim_player.ASKS_LAPSE or q["action"] not in LAPSING:
            return False
        return not parents or not told_no(self.events[parents[0]], q["asker"])

    def _answer(self, a: dict, eid: int, action: str, target) -> int:
        """The player answers an ask aimed at its body: agree gives (or sells), decline refuses."""
        q = next((q for q in self.state["player"].get("asks", []) if q["asker"] == target), None)
        if q is None:
            return self._receipt(a, eid, action, False, "no ask")
        if q["action"] == "sayback":
            # Engine 155 (sim_twoway.SAYBACK_CHIP_OK; blind playtest 154 p2, p3: the client offers `agree`, and the
            # chip was refused): the agree / decline chip answers it as a typed yes or no would (TwoWay._tw_finish)
            from . import sim_twoway
            chip = sim_twoway.SAYBACK_CHIP_OK and self.events[eid].kind == "act"
            if self.events[eid].kind != "mind_yesno" and not chip:
                return self._receipt(a, eid, action, False, "answer in words")
            return self._settle_ask(q, (1 if action == "agree" else 0) if chip else None, [eid])
        if not self._near(a, self.state["agents"][target]):  # aipt1 t66/t120 (Steering 11:49Z): one of them has
            rid = self._receipt(a, eid, action, False, "not together", extra={"to": target})  # gone; nothing was said
        else:
            rid = self._receipt(a, eid, action, True, "said yes" if action == "agree" else "said no",
                                extra={"to": target})
        out = self._settle_ask(q, 1 if action == "agree" else 0, [rid])
        if action == "agree" and q["action"] != "trade" and self.events[out].data["ok"]:
            if q["action"] == DEAL_QUOTE:
                tapped = [k for k in TW_GOODS if q["gives"].get(k, 0)]
                if tapped:
                    self._tap(a, target, tapped)
            else:
                self._tap(a, target, ["coin" if q["action"] == SELL_TO else "food"])  # typed-acts: the yes, tapped or typed, handed the asker food (Typed._tap)
        return rid

    def _release(self) -> int:
        for q in list(self.state["player"].get("asks", [])):  # nobody holds the body to answer: its nature does
            self._settle_ask(q, None)
        p = self.state.pop("player")
        a = self.state["agents"][p["agent"]]
        # An act queued this tick before the release (or before a possess moved the body) would resolve on a
        # body the player no longer holds, and its receipt's occasion would ask the freed mind about the
        # player's act. It is refused here instead and never resolves; the clear below drops its occasion.
        for eid, action, _ in self._acts.pop(a["id"], []):
            self._receipt(a, eid, action, False, "released")
        # The release fault (Steering 2026-12-11 02:23Z): a step the player started (a give walking to its target,
        # go_to, work_at, any step an act starts) ends with the hold. It ends with a receipt citing its act, and
        # nothing moves; the villager keeps what the body holds, and a possess again doesn't bring it back. A walk's
        # stand has no receipt of its own and is cleared below, as before.
        ov = a["override"] or {}
        act = self.events[ov["event"]] if _is_int(ov.get("event")) else None
        if act is not None and act.kind == "act" and act.origin == "player" and act.data["action"] not in WALK_ACTS:
            self._receipt(a, act.id, act.data["action"], False, "dropped at release")
            self._agenda_clear(a, "release")
        a["occasion"] = None  # the player handled whatever it was; the mind isn't asked about it later
        if (a["override"] or {}).get("do") in PLAYER_STEPS:  # a player-only step never outlives the player
            self._agenda_clear(a, "release")
        return self._emit("release", "player", a["id"], {"agent": a["id"]}, [p["event"]])
