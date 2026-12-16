"""Engine 154. What a household knows, what others witness, and what a speaker can pass on."""
import pytest

from asiimov import claims, inhabitant, memory, persist, sim_living
from asiimov.invariants import Checker, claim_violations, relay_violations, state_violations, voice_violations
from asiimov.minds import StubMind
from asiimov.replay import replay
from asiimov.sim import Sim, TICKS_PER_DAY
from asiimov.world import core_v2_stakes
from test_engine_149 import _hold_at
from test_persist import Dies
from test_relay2b import fly, scene


@pytest.fixture
def village(tmp_path):
    run = persist.start(str(tmp_path), 31, 25, StubMind(), **core_v2_stakes())
    run.log.close()
    sim = run.sim
    agents = sim.state["agents"]
    # A farmer, two housemates, a healer, a witness, a sleeper and someone away.
    patient, kin, other, giver, witness, sleeper, away = (agents[i] for i in (10, 7, 8, 5, 0, 1, 2))
    assert patient["family"] == kin["family"] == other["family"] != witness["family"]
    assert giver["role"] == "healer"
    for o in (patient, kin, other, giver, witness, sleeper, away):
        _hold_at(sim, o["id"], "market" if o is away else "plaza", asleep=o is sleeper)
    patient["inv"]["coin"] = 10
    return sim, patient, kin, other, giver, witness, sleeper, away


def handover(sim, giver, patient, path):
    remedy = {"remedy": 1}
    if path == "offer":
        eid = sim._emit("act", "player", giver["id"], {"action": "offer", "give": remedy, "want": {}}, [])
        sim._do_offer(giver, eid, "offer", patient["id"])
    elif path == "typed":
        sim._typed_give_good(giver, patient, 0, 0, "remedy", "1")
    elif path in ("kept", "mended"):
        later = {"give": remedy, "want": {}, "due": 72}
        sim._contract_open(giver, patient, {"gives": {}, "gets": {}, "words": ({}, {}), "later": later}, [], 0)
        rec = sim.state["contracts"]["open"][-1]
        if path == "kept":
            sim._perform(rec, 0, [])
        else:
            sim._mend(giver, patient, sim._breach(rec, 0), None)
    elif path in ("buy_good", "trade"):
        sim._goods_trade(patient, giver, 0, action=path, units=1, good="remedy")
    elif path == "later":
        later = {"give": {}, "want": {"coin": 3}, "due": 72}
        off = {"gives": remedy, "gets": {}, "words": (remedy, {}), "answer": "yes", "decided": 0, "key": "test",
               "later": later}
        sim._settle_offer(patient, {"who": giver["id"], "event": 0, "offer": off}, 0, None)
    else:
        sp, target = (giver, patient) if path == "gives" else (patient, giver)
        give, want = (remedy, {"coin": 3}) if sp is giver else ({"coin": 3}, remedy)
        off = {"gives": give, "gets": want, "words": (give, want), "answer": "yes", "decided": 0, "key": "test"}
        sim._settle_offer(target, {"who": sp["id"], "event": 0, "offer": off}, 0, None)
    assert patient["inv"]["remedy"] == 1
    sim._feel_scan()
    sim._feel_scan()  # Each witness gets one note even after both receipt and deal have been scanned.


@pytest.mark.parametrize("path", ["offer", "typed", "kept", "mended", "buy_good", "trade", "gives", "gets", "later"])
@pytest.mark.parametrize("dosed", [False, True])
def test_handover_knowledge_is_local(village, path, dosed):
    sim, patient, kin, other, giver, witness, sleeper, away = village
    sim._make_sick(patient, [])
    if dosed:
        # The dose happened at home, before the witness met the patient.
        patient["place"] = patient["home"]
        patient["inv"]["remedy"] = 1
        sim._take_dose(patient, patient, "remedy")
        patient["place"] = "plaza"
    other["asleep"] = True
    observers = (kin, other, witness, sleeper, away)
    before = [len(o["recent"]) for o in observers]
    handover(sim, giver, patient, path)
    name = patient["name"]
    action = (f"saw {name} get a remedy from {giver['name']}" if path in ("buy_good", "trade", "gives", "gets")
              else f"saw {giver['name']} give {name} a remedy")
    public = f"00:00 {action} ({name} now holds a remedy)"
    private = f"00:00 {action} ({name} already took a remedy, 2 days left)"
    assert [o["recent"][n:] for o, n in zip(observers, before)] == [
        [private if dosed else public], [], [public], [], [],
    ]
    assert not any("already took" in note for note in witness["recent"])
    assert not any(action in note for o in (giver, patient) for note in o["recent"])


def test_healthy_patient_refusals_and_other_goods_are_skipped(village):
    sim, patient, kin, _, giver, witness, *_ = village
    handover(sim, giver, patient, "offer")
    sim._make_sick(patient, [])
    giver["inv"]["wood"] = 1
    sim._offer_gift(giver, patient, 0, {"wood": 1}, {"wood": 1})
    failed = {"from": giver["id"], "to": patient["id"], "gives": {"remedy": 1}, "gets": {"coin": 1}, "ok": False}
    sim._emit("deal", "rule", giver["id"], failed)
    promise_only = {"gives": {}, "gets": {}, "words": ({}, {}), "answer": "yes", "decided": 0, "key": "later_only",
                    "later": {"give": {"remedy": 1}, "want": {"coin": 3}, "due": 72}}
    sim._settle_offer(patient, {"who": giver["id"], "event": 0, "offer": promise_only}, 0, None)
    sim._feel_scan()
    for kind, data in (("kept", {"alone": 1, "gives": {"remedy": 1}}),
                       ("receipt", {"action": "trade", "ok": False, "goods": {"remedy": 1}})):
        eid = sim._emit(kind, "rule", giver["id"], {**data, "to": patient["id"]})
        sim._close_contact(giver, patient, eid)
    assert not kin["recent"] and not witness["recent"]


def test_handover_does_not_require_neighbor_news(village):
    sim, patient, kin, _, giver, *_ = village
    del sim.state["sick"]["news"]
    sim._make_sick(patient, [])
    handover(sim, giver, patient, "typed")
    assert kin["recent"][-1].endswith(f"({patient['name']} now holds a remedy)")


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize("remaining,detail", [(0, "almost well"), (1, "1 day left"),
                                               (TICKS_PER_DAY, "1 day left"), (TICKS_PER_DAY + 1, "2 days left")])
def test_dose_care_and_recovery_days(village, own, remaining, detail):
    sim, patient, kin, other, _, witness, sleeper, away = village
    aid = patient["id"]
    assert sim._sick_days_left(aid) == 0 and sim._sick_status(aid) == ""
    sim._make_sick(patient, [])
    assert sim._sick_status(aid) == "still needs a remedy"
    sim.state["sick"]["ill"][str(aid)] = sim.state["tick"] + TICKS_PER_DAY + remaining
    other.update(asleep=True, place="market")
    giver = patient if own else kin
    giver["inv"]["remedy"] = 1
    if own:
        assert sim._holds_remedy(patient) and sim._sick_status(aid) == "already holds a remedy"
    sim._take_dose(patient, giver, "remedy")
    status = f"already took a remedy, {detail}"
    assert sim._sick_status(aid) == status
    source = "a remedy" if own else f"{kin['name']}'s remedy"
    original = "took a remedy for the sickness" if own else f"took a remedy {kin['name']} had for the sickness"
    assert patient["recent"][-2].endswith(original)
    assert patient["recent"][-1].endswith(f"recovering from sickness ({status})")
    assert other["recent"] == [f"00:00 {patient['name']} took {source} ({status})"]
    if own:
        assert kin["recent"] == other["recent"]
    else:
        assert kin["recent"] == [f"00:00 gave {patient['name']} my remedy for the sickness ({status})"]
    assert witness["recent"] == [f"00:00 saw {patient['name']} take {source} ({status})"]
    assert not sleeper["recent"] and not away["recent"]
    assert f"you are sick ({status});" in sim._sick_detail(patient)
    del sim.state["stakes"]["goods"]
    assert sim._sick_detail(patient).startswith("you are sick;") and not sim._holds_remedy(patient)
    assert sim._life_sick_status(patient) == ""


def test_remedy_deals_are_witnessed_without_living_or_feel(tmp_path):
    # 1. No living stake at all (goods + sick + talks/offers).
    plain_stakes = {k: v for k, v in core_v2_stakes().items() if k != "living"}
    run1 = persist.start(str(tmp_path / "noliving"), 31, 25, StubMind(), **plain_stakes)
    run1.log.close()
    sim1 = run1.sim
    ag1 = sim1.state["agents"]
    patient, kin, giver, witness = (ag1[i] for i in (10, 7, 5, 0))
    for o in (patient, kin, giver, witness):
        _hold_at(sim1, o["id"], "plaza", asleep=False)
    patient["inv"]["coin"] = 10
    sim1._make_sick(patient, [])
    handover(sim1, giver, patient, "later")
    assert kin["recent"] == [f"00:00 saw {giver['name']} give {patient['name']} a remedy ({patient['name']} now holds a remedy)"]
    assert witness["recent"] == [f"00:00 saw {giver['name']} give {patient['name']} a remedy ({patient['name']} now holds a remedy)"]

    # dialogue_deal two-way trade without living layer also notifies bystanders via _feel_scan().
    giver["inv"]["remedy"] = 2
    patient["inv"]["coin"] = 10
    q = {"asker": giver["id"], "src": 0, "line": 0, "event": 0, "decided": 0,
         "gives": {"remedy": 1}, "gets": {"coin": 3}}
    sim1._deal_quote_settle(patient, giver, q, 1, [0])
    sim1._feel_scan()
    sim1._feel_scan()
    assert len(kin["recent"]) == 2 and f"saw {patient['name']} get a remedy from {giver['name']}" in kin["recent"][-1]
    assert len(witness["recent"]) == 2 and f"saw {patient['name']} get a remedy from {giver['name']}" in witness["recent"][-1]

    # 2. living stake present with feel=0 (living-2): two-way remedy deals still notify bystanders.
    feel0_stakes = core_v2_stakes(living_feel=False, living_triggers="self")
    assert feel0_stakes["living"].get("feel") is None
    run2 = persist.start(str(tmp_path / "feel0"), 31, 25, StubMind(), **feel0_stakes)
    run2.log.close()
    sim2 = run2.sim
    ag2 = sim2.state["agents"]
    patient2, kin2, giver2, witness2 = (ag2[i] for i in (10, 7, 5, 0))
    for o in (patient2, kin2, giver2, witness2):
        _hold_at(sim2, o["id"], "plaza", asleep=False)
    patient2["inv"]["coin"] = 10
    sim2._make_sick(patient2, [])
    handover(sim2, giver2, patient2, "gives")
    assert kin2["recent"] == [f"00:00 saw {patient2['name']} get a remedy from {giver2['name']} ({patient2['name']} now holds a remedy)"]
    assert witness2["recent"] == [f"00:00 saw {patient2['name']} get a remedy from {giver2['name']} ({patient2['name']} now holds a remedy)"]


@pytest.mark.parametrize("source", ["seen", "kin", "neighbor"])
def test_only_household_tellers_know_remedy_status(village, source):
    sim, patient, kin, _, healer, witness, *_ = village
    sick = sim._make_sick(patient, [])
    sim._met(witness, patient["id"])
    teller = kin if source == "kin" else healer
    data = {"how": "seen", "place": "plaza"} if source == "seen" else {"how": "told", "by": teller["id"]}
    sim._learn_sick(witness, patient, data, [sick])
    intro = "saw" if source == "seen" else f"heard from {teller['name']}"
    suffix = " (still needs a remedy)" if source == "kin" else ""
    assert witness["recent"] == [f"00:00 {intro} that {patient['name']} is sick{suffix}"]


def test_living_turn_shows_only_own_household_status(village):
    sim, patient, kin, _, giver, witness, *_ = village
    for o in (patient, kin, giver):
        sim._make_sick(o, [])
    patient["inv"]["remedy"] = 1
    kin["inv"]["remedy"] = 0
    sim.state["sick"].setdefault("dosed", {})[str(giver["id"])] = 0
    patient["life"]["heard"] = {"who": witness["id"], "text": "Hello.", "tick": 0, "depth": 0, "event": 0}
    sim._maybe_turn(patient, {"plaza": [o["id"] for o in sim.state["agents"] if o["place"] == "plaza"]})
    prompt = sim.lives[-1][1].prompt
    assert f"Your recovery: already holds a remedy. {kin['name']} (your family): still needs a remedy." in prompt
    assert "already took a remedy" not in prompt
    assert sim._life_sick_status(witness) == ""
    assert sim_living.TURN_HOOK_NOTE in prompt
    assert sim_living.TURN_HOOK_NOTE not in sim_living.how("dawn", wait=False)
    for phrase in ("bring it up directly in say", "never for mere offers", "end it as done",
                   "Check Here with you before speaking: anyone listed there is right here now, so never say you haven't seen them.",
                   "Share gossip naturally in plain words without robotic forwarding."):
        assert phrase in sim_living.TURN_HOOK_NOTE


def test_presence_and_guidance_fit_the_right_schemas(village, monkeypatch):
    sim, patient, *_ = village
    assert "Check Here before speaking: anyone listed in Here is right here now; never say you haven't seen them." in memory.ANSWER_NOTE
    for note in (memory.ANSWER_NOTE, memory.PASS_NOTE, memory.HEARD_NOTE):
        assert all(key not in note for key in ("tell", "gives", '"action"'))
    for note in (memory.PASS_NOTE, memory.HEARD_NOTE):
        assert all(key not in note for key in ("do", "whom", "seek", "give_food"))
    budget = memory.SECTION_BUDGETS["schema"]
    assert memory.tokens(memory.schema_text(answer=True)) <= budget
    args = dict(gives=True, tell=True, states=[["A's message", "told"]], agenda=None, declare={"actions": True})
    heavy = memory.schema_text(answer=True, **args)
    assert memory.tokens(heavy) > budget
    prompt, _ = memory.assemble_prompt(patient, sim.state, "answer", "now", **args)
    assert prompt.split("\n\n", 1)[0] == heavy
    assert memory.schema_text(line=memory.PASS_LINE).endswith(memory.PASS_NOTE)
    assert memory.schema_text(line=memory.PLEA_LINE) == memory.SCHEMA.replace(memory.DELIBERATE_LINE, memory.PLEA_LINE)
    monkeypatch.setattr(memory, "ANSWER_NOTE", "")
    for kind, line in (("pass", memory.PASS_LINE), ("heard", memory.heard_line())):
        assert memory.schema_text(line=line, kind=kind) == memory.SCHEMA.replace(memory.DELIBERATE_LINE, line)


NEWS = "Elder Samiel, what's the news in the village? Is anyone in trouble or in need of wood?"


def test_complete_sentences_and_legacy_quote_cut(monkeypatch):
    assert claims.cut(NEWS, 60) == "Elder Samiel, what's the news in the village?"
    assert claims.cut("Go now. Be careful! We need you.", 19) == "Go now. Be careful!"
    assert claims.cut("Hi! The mill needs wood today.", 20) == "Hi! The mill needs…"
    assert claims.cut("It cost 3.5 coin at the stall.", 18) == "It cost 3.5 coin…"
    assert claims.cut("So, well, ... the mill closed today.", 23) == "So, well, ... the mill…"
    assert claims.cut("An old fragment…", 15) == "An old fragment…"
    assert claims.cut("Unbroken", 4) == "Unbr…"
    assert claims.cut("Hi if the remedy comes", 9) == "Hi if…"
    assert claims.cut("He said he is not coming today", 17) == "He said he is not…"
    assert claims.cut("She has no remedy left today", 10) == "She has no…"
    monkeypatch.setattr(claims, "CLEAN_CUT", False)
    assert claims.cut(NEWS, 60) == NEWS[:61].rsplit(" ", 1)[0] + "…"
    assert claims.cut("Bring wood to the mill", 17) == "Bring wood to the…"


@pytest.mark.parametrize("tail", ["if", "the", "was", "and", "to", "if the", "FROM", "with my", "who had"])
def test_word_cut_removes_dangling_tail(tail):
    lead = "The market closed"
    head = f"{lead} {tail}"
    assert claims.cut(head + " next", len(head)) == lead + "…"


def test_voiced_relay_schemas_and_invariants():
    sim, _, _, _, mind, _ = scene()
    fly(sim)
    fly(sim)
    (sent,), (heard,) = mind.of("pass"), mind.of("heard")
    assert memory.PASS_NOTE in sent.prompt and memory.HEARD_NOTE not in sent.prompt
    assert memory.HEARD_NOTE in heard.prompt and memory.PASS_NOTE not in heard.prompt
    for a in sim.state["agents"]:
        assert claim_violations(sim, a) == []
    assert relay_violations(sim.events) == voice_violations(sim) == state_violations(sim) == []


def test_core_v2_replay_and_crash_resume_with_care(tmp_path):
    full, interrupted = tmp_path / "full", tmp_path / "interrupted"
    run = persist.start(str(full), 31, 25, StubMind(), days=1, **core_v2_stakes())
    check = Checker(run.sim)
    for tick in range(72):
        check.before()
        run.advance(tick + 1)
        assert check.after() == []
    run.finish()
    assert any(e.kind == "spent" and e.data.get("on") == "sick" for e in run.sim.events)
    assert any("recovering from sickness" in n for a in run.sim.state["agents"] for n in a["recent"])
    crash = persist.start(str(interrupted), 31, 25, Dies(48), days=1, **core_v2_stakes())
    with pytest.raises(RuntimeError, match="server gone"):
        crash.advance(72)
    crash.log.close()
    resumed = persist.resume(str(interrupted), StubMind())
    resumed.advance(72)
    resumed.finish()
    assert (full / "events.jsonl").read_bytes() == (interrupted / "events.jsonl").read_bytes()
    assert run.sim.state_hash() == resumed.sim.state_hash() == replay(run.sim.events).state_hash()


@pytest.mark.parametrize("path", ["offer", "gets", "later"])
def test_no_engine_154_social_care_restores_legacy_behavior(village, monkeypatch, path):
    """Exercise the Engine 153 seams locally, without shadowing the shared historical fixtures."""
    sim, patient, kin, _, giver, witness, *_ = village
    sim._make_sick(patient, [])
    methods = ("_note_dose_care", "_dose_giver_note", "_note_remedy_handover", "_note_remedy_bystanders",
               "_note_remedy_deal", "_life_sick_status", "_sick_detail_status",
               "_learn_sick_note", "_sick_days_left", "_holds_remedy", "_sick_status")
    original = {name: getattr(Sim, name) for name in methods}
    notes = memory.ANSWER_NOTE, memory.PASS_NOTE, memory.HEARD_NOTE, sim_living.TURN_HOOK_NOTE
    with monkeypatch.context() as old:
        old.setattr(claims, "CLEAN_CUT", False)
        old.setattr(memory, "ANSWER_NOTE", memory.ANSWER_NOTE.partition(" Check Here")[0])
        old.setattr(sim_living, "TURN_HOOK_NOTE", sim_living.TURN_HOOK_NOTE.partition(" Check Here")[0])
        old.setattr(memory, "PASS_NOTE", "")
        old.setattr(memory, "HEARD_NOTE", "")
        for name in ("_note_dose_care", "_note_remedy_handover", "_note_remedy_deal"):
            old.setattr(Sim, name, lambda *args: None)
        old.setattr(Sim, "_dose_giver_note", lambda self, a: f"gave {a['name']} my remedy for the sickness")
        old.setattr(Sim, "_life_sick_status", lambda self, a: "")
        old.setattr(Sim, "_sick_detail_status", lambda self, a: "")
        old.setattr(Sim, "_learn_sick_note", lambda self, y, x, data: f"saw that {x['name']} is sick"
                    if data["how"] == "seen" else f"heard from {self.state['agents'][data['by']]['name']} that {x['name']} is sick")

        assert claims.cut(NEWS, 60).endswith(claims.CUT)
        assert "Check Here" not in memory.schema_text(answer=True) + sim_living.how("turn", wait=False)
        for kind, line in (("pass", memory.PASS_LINE), ("heard", memory.heard_line())):
            assert memory.schema_text(kind=kind, line=line) == memory.SCHEMA.replace(memory.DELIBERATE_LINE, line)
        handover(sim, giver, patient, path)
        kin["inv"]["remedy"] = 1
        sim._take_dose(patient, kin, "remedy")
        assert sim._sick_detail(patient).startswith("you are sick; it passes in about 2 days.")
        assert sim._life_sick_status(patient) == ""
        assert sim._learn_sick_note(witness, patient, {"how": "told", "by": kin["id"]}).endswith("is sick")
        assert kin["recent"] == [f"00:00 gave {patient['name']} my remedy for the sickness"]
        assert patient["recent"][-1].endswith(f"took a remedy {kin['name']} had for the sickness")
        assert not witness["recent"]
    assert claims.CLEAN_CUT and claims.cut(NEWS, 60).endswith("?")
    assert notes == (memory.ANSWER_NOTE, memory.PASS_NOTE, memory.HEARD_NOTE, sim_living.TURN_HOOK_NOTE)
    assert all(getattr(Sim, name) is method for name, method in original.items())
    assert sim._life_sick_status(patient) == " Your recovery: already took a remedy, 2 days left."


def test_inhabitant_view_dosed_flag(tmp_path):
    plain = Sim(1, 10, StubMind())
    assert "dosed" not in inhabitant.view(plain, 0)

    run = persist.start(str(tmp_path / "v2"), 31, 25, StubMind(), **core_v2_stakes())
    run.log.close()
    sim = run.sim
    sim.run_until(48)
    aid = next(
        a["id"] for a in sim.state["agents"]
        if a["role"] != "child" and str(a["id"]) not in sim.state["sick"]["ill"]
        and str(a["id"]) not in sim.state["sick"]["immune"]
    )
    a = sim.state["agents"][aid]
    assert inhabitant.view(sim, aid)["dosed"] is False
    sim._make_sick(a, [])
    v = inhabitant.view(sim, aid)
    assert v["sick"] >= 1 and v["dosed"] is False
    a["inv"]["remedy"] = 1
    sim._take_dose(a, a, "remedy")
    v = inhabitant.view(sim, aid)
    assert v["sick"] >= 1 and v["dosed"] is True
    recover_at = sim.state["sick"]["ill"][str(aid)]
    sim.run_until(recover_at + 1)
    assert str(aid) not in sim.state["sick"]["ill"]
    v = inhabitant.view(sim, aid)
    assert v["sick"] == 0 and v["dosed"] is False


def test_answer_note_future_barter_guard_and_schema_budget(tmp_path):
    guard = "Unless a booking or deal option is shown below, do not agree to or promise a future trade or delivery."
    assert guard in memory.ANSWER_NOTE
    for forbidden in ("tell", "gives", '"action"'):
        assert forbidden not in memory.ANSWER_NOTE
    budget = memory.SECTION_BUDGETS["schema"]
    for move in (False, True):
        for gives in (False, True):
            for tell in (False, True):
                text = memory.schema_text(answer=True, move=move, gives=gives, tell=tell, states=())
                assert memory.tokens(text) <= budget

    run = persist.start(str(tmp_path / "schema_states"), 31, 25, StubMind(), **core_v2_stakes())
    run.log.close()
    sim = run.sim
    speaker, agent = sim.state["agents"][0], sim.state["agents"][1]
    others = [a for a in sim.state["agents"] if a not in (speaker, agent)]
    for count in (1, 4, 6):
        states = [[claims.tell_key(speaker["name"], o["name"]), "not yet told"] for o in others[:count]]
        states.append([f"come to {speaker['name']}", "no"])
        prompt, _ = memory.assemble_prompt(
            agent, sim.state, "answer", "now", gives=True, tell=True, states=states, agenda=None, declare={},
        )
        schema = prompt.split("\n\n", 1)[0]
        assert "You are one person living in a village. Reply with JSON only." in schema
        assert memory.ANSWER_NOTE in schema
        for label, _ in states:
            assert label in schema


def test_same_tick_remedy_purchase_and_dose_keeps_witness_order(tmp_path, monkeypatch):
    from test_dialogue_deals import _deal_read as dd_read
    from test_engine_154_promises import Mind154

    monkeypatch.setitem(persist.DEFAULT_STAKES, "sick", {**persist.DEFAULT_STAKES["sick"], "cases": [[48, 2]]})
    line = "Can I buy 1 remedy for 3 coin?"
    rd = {**dd_read("offers_buy", by="listener", what="remedy", count="1", price="3", quote=line), "also": "nothing"}
    mind = Mind154(interprets={line: rd})
    sim = persist.start(str(tmp_path / "same_tick"), 31, 25, mind, **core_v2_stakes()).sim
    sim.run_until(48)
    check = Checker(sim)
    agents = sim.state["agents"]
    me = agents[2]
    assert check.step([{"kind": "possess", "agent": 2}]) == []
    for _ in range(10):
        if me["place"] == "plaza":
            break
        assert check.step() == []
    healer = next(a for a in agents if a["role"] == "healer" and a["place"] == "plaza" and a["inv"]["remedy"])
    assert check.step([{"kind": "act", "action": "say", "target": healer["id"], "text": line}]) == []
    for _ in range(5):
        if sim.state["player"].get("asks"):
            break
        assert check.step() == []
    assert check.step([
        {"kind": "act", "action": "agree", "target": healer["id"]},
        {"kind": "act", "action": "take_remedy", "f": 100},
    ]) == []
    assert me["inv"]["remedy"] == 0 and inhabitant.view(sim, 2)["dosed"] is True

    witnesses = [
        a for a in agents
        if a["id"] not in (me["id"], healer["id"]) and a["family"] != me["family"]
        and not a["asleep"] and sim._near(me, a)
    ]
    assert witnesses
    for w in witnesses:
        remedy_notes = [n for n in w["recent"] if me["name"] in n and "remedy" in n]
        got_idx = next(i for i, n in enumerate(remedy_notes)
                       if f"saw {me['name']} get a remedy from {healer['name']}" in n and "now holds a remedy" in n)
        took_idx = next(i for i, n in enumerate(remedy_notes) if f"saw {me['name']} take a remedy" in n)
        assert got_idx < took_idx
    sim.finish()
    assert replay(sim.events).state_hash() == sim.state_hash()
