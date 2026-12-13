"""Unasked food (Steering 2026-12-11 06:00Z and 06:04Z, plan/neon-audit-steering.md, point 3).

In joon's play 2 (engine 105) Rine handed Bane 1 food for "hey rine", and later Mirode 1 food for an innuendo line.
The `hands` reading read both lines right, as plain talk. The food came from the hidden hearing (llm.Hearer): it ran
because Rine's private decision about Bane that day was yes, and it was asked at the mind's temperature (0.7) on the
answer's "# Now" section, which says "You have already made up your mind ... if they are asking you for food, you hand
them 1 food now". It heard food in 3 of the 11 plain lines it was asked on (results/raw/clunk-core/README.md).

living-3's gate already kept such lines from a decision, but only for a listener whose feelings are kept (5 of 25
villagers in that world). Now, where `hands` is on: a line it reads as plain talk gets no decision, no hearing and no
record of asks from ANY listener; and a held yes's hearing reads the words alone, as a reading at temperature 0
(kind `hearing`). Worlds without `hands` keep text-1's tail and hearing as they were."""
import json

from asiimov.llm import Hearer, hear_prompt
from asiimov.memory import prompt_hash
from asiimov.minds import MindReply
from asiimov.sim import HEAR_ASK
from asiimov.sim_typed import NOTHING_CHANGES
from test_text1 import Client, Mind, PRIVATE, ready, typed

HANDS = {**PRIVATE, "hands": 1}
PRIMER = "You have already made up your mind about"
ASKS = {"act": "asks for", "owed": "no", "hands": "food", "count": "1"}


class Heard(Mind):
    """A private yes, `hands` read as `read` (None: the stub's own stand-in, which reads a line that isn't
    "Here, take ..." as other), and every answer that offers a give sent through an LLMMind that hears first."""

    def __init__(self, read=None, hear='{"gives":"food"}'):
        super().__init__(decide="yes")
        self.read = read
        self.client = Client(lambda body: hear if body["response_format"]["json_schema"]["name"] in ("hear", "hearing")
                             else '{"says":"Here you are.","next":"carry_on"}')
        self.client.hear = Hearer(self.client)

    def decide(self, req):
        if req.kind == "hands" and self.read is not None:
            self.reqs.append(req)
            return MindReply(json.dumps(self.read), self.model, {"temperature": 0}, "stop")
        if req.kind == "answer" and req.view.get("gives"):
            self.reqs.append(req)
            return self.client.decide(req)
        return super().decide(req)


def food_moved(evs, to):
    return [e for e in evs if e.kind == "deal" and e.data.get("ok") and e.data.get("from") == to]


def test_a_plain_line_gets_no_decision_and_no_food_from_a_villager_whose_feelings_arent_kept():
    """Play 2's "hey rine", in a world with `hands` and no living stake: the listener holds a private yes, yet its
    answer shows no decision, asks no hearing and hands nothing over."""
    mind = Heard()
    sim, me, to, ag = ready(mind, talk=HANDS)
    food = ag[me]["inv"]["food"]
    evs = typed(sim, to, "hey rine")
    read = next(e for e in evs if e.kind == "mind_hands" and e.actor == to)
    assert read.data["read"]["act"] == "other"
    [areq] = mind.of("answer", to)
    assert PRIMER not in areq.prompt and "gives" not in areq.view and areq.hear is None and areq.told is None
    assert areq.view["typed"] == {"plain": read.id}
    assert areq.prompt.split(f"You answer {ag[me]['name']} now.")[1].startswith(NOTHING_CHANGES)
    assert not mind.client.bodies, "no hearing, and no words through the hearing's client"
    assert not food_moved(evs, to) and ag[me]["inv"]["food"] == food


def test_without_hands_a_plain_line_keeps_text1s_held_yes_and_its_hearing():
    """The same line and listener in a world without `hands`: today's tail and hearing, at the mind's temperature."""
    mind = Heard()
    sim, me, to, ag = ready(mind, talk=PRIVATE)
    evs = typed(sim, to, "hey rine")
    [areq] = mind.of("answer", to)
    assert PRIMER in areq.prompt and areq.view["gives"] == ["food", "nothing"] and "hearing" not in areq.view["typed"]
    hear = next(b for b in mind.client.bodies if b["response_format"]["json_schema"]["name"] == "hear")
    assert hear["temperature"] == 0.7 and PRIMER in hear["messages"][0]["content"]
    assert food_moved(evs, to), "the fault this fix removes where `hands` is on"


def test_a_held_yes_is_heard_on_the_words_alone_as_a_reading_at_temperature_0():
    """A line `hands` reads as an ask: the decision stands as before, and the words are written on its prompts, but
    the hearing reads the line alone, with no line that leans it toward a give."""
    mind = Heard(read=ASKS)
    sim, me, to, ag = ready(mind, talk=HANDS)
    evs = typed(sim, to, "Could you spare some food?")
    [areq] = mind.of("answer", to)
    assert PRIMER in areq.prompt and areq.view["gives"] == ["food", "nothing"]
    assert areq.hear is not None and PRIMER not in areq.hear and HEAR_ASK in areq.hear
    assert areq.view["typed"]["hearing"] == prompt_hash(areq.hear) and "hear" not in areq.view["typed"]
    hear, words = mind.client.bodies
    assert hear["response_format"]["json_schema"]["name"] == "hearing" and hear["temperature"] == 0
    assert hear["messages"][0]["content"] == hear_prompt(areq.hear) and PRIMER not in hear["messages"][0]["content"]
    assert words["messages"][0]["content"] == areq.told["food"] and words["temperature"] == 0.7
    assert food_moved(evs, to), "a real ask that is heard still gets its food"


def test_an_unprimed_hearing_that_hears_nothing_moves_nothing():
    mind = Heard(read=ASKS, hear='{"gives":"nothing"}')
    sim, me, to, ag = ready(mind, talk=HANDS)
    evs = typed(sim, to, "Could you spare some food?")
    assert not food_moved(evs, to)
