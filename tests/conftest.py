import pytest


@pytest.fixture
def days_from_0(monkeypatch, days_at_landing, tail_clip, met_by_record, no_record_lines, no_lately,
                no_playtest_v3, no_displaced, no_engine_143, no_engine_156, no_engine_155, no_engine_154, no_engine_153,
                no_engine_152, no_engine_151, no_engine_150, no_engine_149, no_engine_148, no_engine_147, no_engine_146):
    """Until contract-1b the engine's words named the world's first day "Day 0"; from it on, "Day 1"
    (claims.FIRST_DAY). That moved every prompt and so every log. A test that pins an earlier engine's bytes asks
    for the old count, and so shows that nothing else has moved since. Every such engine also filed notes under the
    day a reflection landed on (days_at_landing, below), clipped a long section's bare tail (tail_clip), read
    any relationship record as a meeting (met_by_record), wrote record-lines' three lines as before
    (no_record_lines), and kept memory as before memory-and-repeats (no_lately)."""
    from asiimov import claims
    monkeypatch.setattr(claims, "FIRST_DAY", 0)


@pytest.fixture
def no_engine_143(monkeypatch):
    """Before 143: in-flight living turns didn't hold departures/bedtime, meet/talk notes wrote raw place keys,
    `_economy` omitted goods prices, `_life_head` omitted carried goods, and `_do_buy` used `_buy_want` alone."""
    from asiimov.sim import Sim

    monkeypatch.setattr(Sim, "_turn_pending", lambda self, a: False)
    monkeypatch.setattr(Sim, "_note_place", lambda self, place, viewer, other=None: f"at the {place}")
    monkeypatch.setattr(Sim, "_goods_prices_line", lambda self, a=None: "")
    monkeypatch.setattr(Sim, "_life_goods", lambda self, a: ())
    monkeypatch.setattr(Sim, "_do_buy", lambda self, a, eid, action, target: (self._buy(a, eid), None)[1])


@pytest.fixture
def no_engine_158(monkeypatch):
    """Before 158: a walker the player halted inside the body's place was out of reach of its line there
    (sim_movement.HEAR_INSIDE); the choose call's clock line and decide's where-line were Engine 157's
    (sim_choose.CHOOSE_CLOCK, sim_talk.DECIDE_WHERE), and a claim heard again didn't say it was heard earlier
    (sim_voice.HEARD_EARLIER); and the farmer's rule fed a dependant from a held body's food
    (sim_economy.HELD_NOT_DONOR). Engine 158's keys (the hearth stake, the contracts key `work`) are a world's to
    choose, so a world that names neither is 157's with these seams off."""
    from asiimov import sim_choose, sim_economy, sim_movement, sim_talk, sim_voice

    for mod, seam in ((sim_movement, "HEAR_INSIDE"), (sim_choose, "CHOOSE_CLOCK"), (sim_talk, "DECIDE_WHERE"),
                      (sim_voice, "HEARD_EARLIER"), (sim_economy, "HELD_NOT_DONOR")):
        monkeypatch.setattr(mod, seam, False)


@pytest.fixture
def no_engine_157(monkeypatch, no_engine_158):
    """Before 157: a deal's side held one good and coin (acts.DEAL_TWO_GOODS), and a reading no good for a good and
    some coin (interpret.READ_PLUS); an offer's promised part counted food and coin only (contracts.LATER_GOODS); only
    the one who owes walked to a meeting at a place and an hour (contracts.RECIPIENT_WALKS), and a `missed` said
    nothing of where the other side was (contracts.MISSED_OTHER); a promise of goods kept in full left both notes
    unweighed (contracts.KEPT_WEIGHT, the R0 gate's bug B1); `# Today` listed every note as it came
    (memory.TODAY_COMPACT); a held farmer's food was sold at the market by rule (sim_economy.HELD_NO_AUTOSELL), and a
    year world's `_economy` named no season (sim_economy.SEASON_LINE). Engine 157's keys (civic, standing, market
    commission, living aim_trade) and acts (work_at `for`, sell_food, give_chest) are a world's or a player's to
    choose, so a world that names none of them is 156's with these seams off."""
    from asiimov import acts, contracts, interpret, memory, sim_economy as SE

    for mod, seam in ((acts, "DEAL_TWO_GOODS"), (interpret, "READ_PLUS"), (contracts, "LATER_GOODS"),
                      (contracts, "RECIPIENT_WALKS"), (contracts, "MISSED_OTHER"), (contracts, "KEPT_WEIGHT"),
                      (memory, "TODAY_COMPACT"), (SE, "HELD_NO_AUTOSELL"), (SE, "SEASON_LINE")):
        monkeypatch.setattr(mod, seam, False)


@pytest.fixture
def no_engine_156(monkeypatch, no_engine_157):
    """Before 156: an unheld answer's note and the engine's fallback lines told the villager to ask for "one thing at a
    time" (UNHELD_ANSWER, UNHELD_SAY), and a reply in its own words carried no `held` and was said whatever it accepted
    (UNHELD_HONEST); the player's give was a gift beside a promise it covered (GIVE_SETTLES); talk of a handover just
    made was a give refused (NARRATION_GUARD); a gift put as a question moved at once (QUESTION_GIFTS); any act
    declined every standing ask, and one left unanswered was refused (ASKS_LAPSE); supply asks reached a resting body,
    or one already owing the good (SUPPLY_WAITS); `work` beside a source walked to the workplace (WORK_HERE); notes
    kept no weight of their own (NOTE_WEIGHTS); aims, turns and answers said nothing of what changed hands since or
    today (AIM_SINCE, BETWEEN_SAID); `_economy` named trades, never their makers, nor the tithe (MAKERS_LINE); a
    living turn's head named twelve of the people here and stopped (HERE_SAID); and a claim heard again didn't say so
    (HEARD_AGAIN). The words are set back on the very dicts, item by item, so a test module that imported them reads
    what is in force."""
    from asiimov import (
        sim as S,
        sim_economy as SE,
        sim_interpret as SIN,
        sim_living as SL,
        sim_player as SP,
        sim_talk as ST,
        sim_twoway as SW,
        sim_typed as STY,
        sim_voice as SV,
    )
    nothing_handed = (" That request or trade cannot be settled from those words alone; nothing changes hands and no"
                      " deal or promise was made. You did NOT hand over any food, coin, or goods (regardless of anything"
                      " said earlier): say plainly that nothing changed hands, and do not claim a trade or handover"
                      " happened, or say you are handing anything over, lending, or agreeing to a deal.")
    monkeypatch.setitem(SW.UNHELD_ANSWER, "request", nothing_handed + " If they asked to buy, sell, or trade more than"
                        " one kind of item at once, tell them to settle one item at a time.")
    monkeypatch.setitem(SW.UNHELD_ANSWER, "mixed", (
        " That line asked for, offered or promised two different things in one breath; nothing was booked or recorded"
        " from it, neither of them, and nothing changed hands for it: you did NOT hand over, sell, buy or trade"
        " anything, and no deal was made. Tell them plainly nothing is set yet and nothing has changed hands: do not"
        " agree to either, quote a price, thank them for anything, or say you will expect it; ask them to say one"
        " thing at a time."))
    for k, v in {
        "": "Nothing's set between us from that. If you mean something, say it plainly, one thing at a time.",
        "unsure": "I'm not sure what you mean, so nothing's set between us. Say it plainly, one thing at a time.",
        "mixed": ("Nothing's set between us from that, and nothing has changed hands for it; I can't take two things"
                  " from one line. Ask me one thing at a time."),
        "request": "Nothing has changed hands and no deal is made. Ask me for one thing at a time, plainly.",
        "bring": "I'm not promising anything from that, and nothing has changed hands. Ask me plainly, one thing at a time.",
    }.items():
        monkeypatch.setitem(SW.UNHELD_SAY, k, v)
    for mod, seam in ((SW, "UNHELD_HONEST"), (ST, "GIVE_SETTLES"), (STY, "NARRATION_GUARD"), (SIN, "QUESTION_GIFTS"),
                      (SP, "ASKS_LAPSE"), (SE, "SUPPLY_WAITS"), (SP, "WORK_HERE"), (S, "NOTE_WEIGHTS"),
                      (SL, "AIM_SINCE"), (SL, "BETWEEN_SAID"), (SE, "MAKERS_LINE"), (SL, "HERE_SAID"),
                      (SV, "HEARD_AGAIN")):
        monkeypatch.setattr(mod, seam, False)


# Engine 156: tests that pin a 155 behaviour that 156 changes by spec. Each keeps checking 155's rule with the 156
# seams off, as a test that asks for `no_engine_156` does, and a 156 test checks the same property of 156's rule. By
# file, the test's own name (every case of a parametrized one). Each is here for one reason:
ENGINE_156_PINS = {
    # P0-1 (plan 02 §4 P0-1, steps 1, 3 and 4): no note or fallback asks for "one thing at a time" or to "settle one
    # item at a time", and a reply in the villager's own words on an unheld turn carries `held` too
    # (test_engine_156_refinement: test_p0_1_*)
    "test_engine_154_promises.py": ("test_unheld_notes_say_nothing_was_booked_and_keep_every_asserted_phrase",
                                    "test_unheld_say_covers_every_said_reason_in_short_truthful_lines"),
    "test_engine_155_fluency.py": ("test_an_unheld_turn_speaks_the_villagers_own_words_and_keeps_every_guard",
                                   "test_own_words_on_an_unheld_turn_are_cleaned_as_any_reply_and_take_nothing_on",
                                   "test_checker_holds_an_unheld_reply_to_the_minds_own_words"),
    "test_engine_150.py": ("test_sim_vetoes_misread_gives_on_bundle_purchase_without_moving_coin",),
    # P0-3a (plan 02 §4 P0-3a): a typed give of more than is held, just after handing that good to the same listener,
    # is talk about the handover, with no "no X to give" receipt (test_p0_3a_*)
    "test_typed_acts.py": ("test_only_the_last_act_toward_them_and_only_one_that_handed_the_good_over_marks_the_words",),
    "test_unified_talk_foundation.py": ("test_full_goods_typed_gift_refusal_and_debt_settle",),
    # P0-4 (plan 02 §4 P0-4): only an act aimed at the asker declines its ask, and an ask nobody answered lapses "no
    # answer" (test_p0_4_*). An ask so left stands its hour, so a villager's own act asking the body again meanwhile
    # is refused "already asked" as it was when the player idled
    "test_player_ask.py": ("test_acting_otherwise_declines_and_letting_go_lets_the_bodys_nature_answer_at_once",
                           "test_a_step_that_asks_the_body_again_waits_for_the_first_ask_rather_than_failing"),
    "test_talk1.py": ("test_an_active_player_who_lets_an_ask_lapse_has_declined",
                      # F5 (plan 05 §5.4 point 2): the Makers line and the tithe sentence add their length back to
                      # the "Here:" room, as concerns do, so "# Now" grows by their size past the section's budget
                      # (test_engine_156_social: test_f5_*)
                      "test_crowded_plaza_keeps_the_head"),
    "test_engine_149.py": ("test_real_answer_prompt_surfaces_sighting_and_keeps_here_people",),
    "test_prompt_contract.py": ("test_a_crowd_is_cut_to_fit_and_the_schema_offers_only_the_people_shown",),
}


@pytest.fixture(autouse=True)
def engine_156_pins(request):
    """The tests ENGINE_156_PINS names run with `no_engine_156`; every other test is left as it is."""
    name = getattr(request.node, "originalname", request.node.name)
    if name in ENGINE_156_PINS.get(request.node.path.name, ()):
        request.getfixturevalue("no_engine_156")


@pytest.fixture
def no_engine_155(monkeypatch, no_engine_156):
    """Before 155: unheld answers always spoke static UNHELD_SAY with `held`, SPOKEN_CALLS was 8, 'come over' didn't
    carry speaker's home, pronoun context relays and sayback agree/decline chips were off, one-way handovers didn't
    settle matching debts, and unpriced aid could become offers_sale."""
    from asiimov import (
        interpret as I,
        lexicon as L,
        sim as S,
        sim_deals as SD,
        sim_twoway as SW,
    )
    monkeypatch.setattr(SW, "UNHELD_USE_MIND_SAYS", False)
    monkeypatch.setattr(S, "SPOKEN_CALLS", 8)
    monkeypatch.setattr(L, "HOME_INVITE_MINE", False)
    monkeypatch.setattr(SW, "CONTEXT_RELAY", False)
    monkeypatch.setattr(SW, "SAYBACK_CHIP_OK", False)
    monkeypatch.setattr(SD, "OFFER_GIFT_SETTLES", False)
    monkeypatch.setattr(I, "INTERPRET_GIFT_GUARD", False)


@pytest.fixture
def no_engine_154(monkeypatch, no_engine_155):
    """Before 154: say-back asks stood ASK_WAIT_TICKS, 'Yes. I promise ...' was shape, readings had no `also`,
    unheld turns kept raw words/aims/relays, side workers stayed on full sources without work_waiting/sell_prices,
    ANSWER_NOTE omitted future-barter warnings, and 2C care/presence/cut naturalness rules were off."""
    from asiimov import (
        claims as C,
        interpret as I,
        memory as M,
        sim as S,
        sim_living as SL,
        sim_twoway as SW,
    )
    from asiimov.sim_base import ASK_WAIT_TICKS

    # 2A restorations (must apply before no_engine_153 copies UNHELD_ANSWER)
    main_shape = (
        " Nothing binding was recorded from that line; nothing changes hands and no deal or promise was made."
        " Tell them plainly nothing is set yet: do not agree to a trade, accept a promise, say you will wait"
        " for it, or hand anything over; settle priced trades now in person, or state a simple delivery or"
        " meeting with a clear time and place."
    )
    main_unsure = (
        " Nothing binding was recorded from that line; nothing changes hands and no deal or new promise was made."
        " You did NOT hand over any food, coin, or goods: tell them nothing is set yet, and do not accept a promise,"
        " say you will wait for it, or say you are handing anything over, lending, or agreeing to a deal."
    )
    main_slot = (
        " No promise or meeting holds from that line; tell them plainly you cannot hold them to it, "
        "and do not accept it or say you expect or will wait for it."
    )
    old_unheld = {k: v for k, v in SW.UNHELD_ANSWER.items() if k != "mixed"}
    old_unheld.update(shape=main_shape, unsure=main_unsure,
                      **{k: main_slot for k in ("place", "day", "past", "late", "asleep", "away", "count")})
    monkeypatch.setattr(SW, "SAYBACK_WAIT_TICKS", ASK_WAIT_TICKS)
    monkeypatch.setattr(SW, "tw_answer_shape", lambda read: read["answer"] != "none")
    monkeypatch.setattr(I, "ALSO", None)
    monkeypatch.setattr(SW, "tw_attaches", lambda talk, reading: "act" in reading)
    monkeypatch.setattr(SW.TwoWay, "_tw_unheld_turn", lambda self, view: False)
    monkeypatch.setattr(SW.TwoWay, "_tw_relays_unheld", lambda self, claim: False)
    monkeypatch.setattr(S.Sim, "_answer_unheld_free", lambda self, extra: 0)
    monkeypatch.setattr(SW, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "UNHELD_ANSWER", old_unheld)

    # 2B restorations
    yields = S.Sim._yields
    monkeypatch.setattr(
        S.Sim, "_yields",
        lambda self, i, a, r: not self._possessed(a) and yields(self, i, a, r),
    )
    monkeypatch.setattr(S.Sim, "_pack_full_for", lambda self, a, kind: False)
    monkeypatch.setattr(S.Sim, "_stall_quotes", lambda self, prices, a: prices)

    # 2C restorations
    monkeypatch.setattr(C, "CLEAN_CUT", False)
    monkeypatch.setattr(M, "ANSWER_NOTE", M.ANSWER_NOTE.partition(" Check Here")[0])
    monkeypatch.setattr(SL, "TURN_HOOK_NOTE", SL.TURN_HOOK_NOTE.partition(" Check Here")[0])
    monkeypatch.setattr(M, "PASS_NOTE", "")
    monkeypatch.setattr(M, "HEARD_NOTE", "")
    for name in ("_note_dose_care", "_note_remedy_handover", "_note_remedy_deal"):
        monkeypatch.setattr(S.Sim, name, lambda *args: None)
    monkeypatch.setattr(S.Sim, "_dose_giver_note", lambda self, a: f"gave {a['name']} my remedy for the sickness")
    monkeypatch.setattr(S.Sim, "_life_sick_status", lambda self, a: "")
    monkeypatch.setattr(S.Sim, "_sick_detail_status", lambda self, a: "")
    monkeypatch.setattr(
        S.Sim,
        "_learn_sick_note",
        lambda self, y, x, data: f"saw that {x['name']} is sick"
        if data["how"] == "seen"
        else f"heard from {self.state['agents'][data['by']]['name']} that {x['name']} is sick",
    )


@pytest.fixture
def no_engine_153(monkeypatch, no_engine_154):
    """Before 153: `_bed_for` returned raw `sleep_tick`, `dialogue_deal` yes quotes offered `agenda`, player
    `work` stayed idle in `make-work-real`, `_use_source_spot` wasn't separated from `Movement.pos`, player
    `socialize` always walked to `plaza`, and prompts omitted errand-offer chat / unreceived-gift grounding."""
    from asiimov import interpret as I, memory as M, sim as S, sim_interpret as SI, sim_living as SL, sim_twoway as SW, sim_typed as ST

    old_nothing = (" Nothing changes hands in this talk. Do not claim you handed over coin, food, or goods, or that a"
                   " deal is settled. If they ask whether you handed something over, say plainly that nothing changed hands.")
    old_shape = (" Nothing binding was recorded from that line; nothing changes hands and no deal or promise was made."
                 " Tell them plainly nothing is set yet: do not agree to a trade, accept a promise, say you will wait"
                 " for it, or hand anything over; ask for a clear time and amount.")
    old_unheld = {**SW.UNHELD_ANSWER, "shape": old_shape}
    old_note = ("\nKeep says brief (under 140 chars, main point first). Unless a move is noted below,"
                " stay and carry_on keep you here; do not ask to follow you elsewhere."
                " Never invent recipes or paid chores; use they/them if unsure."
                " When asked for news or making small talk, share a real concern, shortage, rumor, or opinion"
                " from your notes rather than saying all is steady.")
    old_hook = ("- If someone here can help with a real concern (sickness, missing tools or wood,"
                " a trade, or gossip you heard), bring it up directly in say.")
    old_interp = I.interpret_prompt

    def legacy_interp_prompt(*args, **kwargs):
        return old_interp(*args, **kwargs).replace(
            ' Offering to go work, tend a field or woods, or run an errand on someone\'s behalf without agreeing to meet them there'
            ' ("I could go see to the field for you", "I\'ll check the woods") is chat, not promises of a visit.',
            "",
        )

    monkeypatch.setattr(SW, "_bed_for", lambda a, now, free_id=None: a["sleep_tick"])
    monkeypatch.setattr(S.Sim, "_answer_agenda", lambda self, a, view, sp: True)
    monkeypatch.setattr(S.Sim, "_player_source_work", lambda self, a, step: False)
    monkeypatch.setattr(S.Sim, "_use_source_spot", lambda self, a: True)
    monkeypatch.setattr(S.Sim, "_socialize_here", lambda self, a, step: False)
    monkeypatch.setattr(ST, "NOTHING_CHANGES", old_nothing)
    monkeypatch.setattr(S, "NOTHING_CHANGES", old_nothing)
    monkeypatch.setattr(SW, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(I, "interpret_prompt", legacy_interp_prompt)
    monkeypatch.setattr(SI, "interpret_prompt", legacy_interp_prompt)
    monkeypatch.setattr(M, "ANSWER_NOTE", old_note)
    monkeypatch.setattr(SL, "TURN_HOOK_NOTE", old_hook)


@pytest.fixture
def no_engine_152(monkeypatch, no_engine_153):
    """Before 152: CORE_V2 left goods_work/wear/split/side off, interpret_prompt omitted compound
    offers_sale/offers_trade rules, spent tools/inputs wrote no memory note, situations omitted
    `_current_concerns`, ANSWER_NOTE omitted small-talk guidance, and living turns omitted `TURN_HOOK_NOTE`
    and `_want_hooks`."""
    from asiimov import interpret as I, live as L, memory as M, sim as S, sim_economy as SE, sim_interpret as SI, sim_living as SL, world as W

    old_core_v2 = {k: v for k, v in W.CORE_V2.items()
                   if k not in ("goods_work", "goods_wear", "goods_split", "goods_side")}
    old_presets = {**W.PRESETS, "core-v2": W.WorldSpec.from_flags(old_core_v2)}
    old_interp = I.interpret_prompt
    old_note = ("\nKeep says brief (under 140 chars, main point first). Unless a move is noted below,"
                " stay and carry_on keep you here; do not ask to follow you elsewhere."
                " Never invent recipes or paid chores; use they/them if unsure.")

    def legacy_interp_prompt(*args, **kwargs):
        s = kwargs["speaker"] if "speaker" in kwargs else args[0]
        return old_interp(*args, **kwargs).replace(
            f'; if {s} offers or asks for a mix of coin plus a good or two different goods in one deal'
            f' ("my 3 wood for 1 tool plus 3 coin"), use offers_sale or offers_trade with what="something else".',
            ".",
        )

    monkeypatch.setattr(W, "CORE_V2", old_core_v2)
    monkeypatch.setattr(L, "CORE_V2", old_core_v2)
    monkeypatch.setattr(W, "PRESETS", old_presets)
    monkeypatch.setattr(I, "interpret_prompt", legacy_interp_prompt)
    monkeypatch.setattr(SI, "interpret_prompt", legacy_interp_prompt)
    monkeypatch.setattr(SE.Economy, "_note_tool_spent", lambda self, a, good: None)
    monkeypatch.setattr(S.Sim, "_current_concerns", lambda self, a: "")
    monkeypatch.setattr(M, "ANSWER_NOTE", old_note)
    monkeypatch.setattr(SL, "TURN_HOOK_NOTE", "")
    monkeypatch.setattr(SL.Living, "_want_hooks", lambda self, a, occupancy, pressed, idle: [])


@pytest.fixture
def no_engine_151(monkeypatch, no_engine_152):
    """Before 151: `_pass` left no note with the teller, `known_words` and `_life_head` omitted household kin
    grounding, direct chip gifts got default gift salience, `_market_stall_line` omitted goods stock, and
    `_decide_prompt` omitted stall stock and role usage."""
    from asiimov import sim as S, sim_living as SL, sim_talk as ST

    old_known = SL.known_words
    monkeypatch.setattr(S.Sim, "_note_pass_teller", lambda self, y, x, c: None)
    monkeypatch.setattr(SL, "known_words", lambda n, kin=False: old_known(n))
    monkeypatch.setattr(SL.Living, "_life_kin_tag", lambda self, p: "")
    monkeypatch.setattr(SL.Living, "_life_kin_line", lambda self, view: "")
    monkeypatch.setattr(S.Sim, "_direct_player_gift", lambda self, why, who, event: False)
    monkeypatch.setattr(
        S.Sim,
        "_market_stall_line",
        lambda self, view: f" The market has {view['market_food']} food at {self._price()} coin."
        if "market_food" in view else "",
    )
    monkeypatch.setattr(ST.Talk, "_deal_good_extra", lambda self, t, g, row: "")


@pytest.fixture
def no_engine_150(monkeypatch, no_engine_151):
    """Before 150: interpret_prompt omitted gives-vs-purchase bundle rules, no is_trade_payment guard,
    UNHELD_ANSWER['request'] omitted one-item-at-a-time instruction, GIFT_ONE_WAY was empty, and PASS_ASK
    omitted anti-verbatim ellipsis paraphrase instruction."""
    from asiimov import interpret as I, sim as S, sim_interpret as SI, sim_twoway as SW, sim_voice as SV

    old_interp = I.interpret_prompt
    old_unheld = {
        **SW.UNHELD_ANSWER,
        "request": " That request or trade cannot be settled from those words alone; nothing changes hands and no deal or promise was made. You did NOT hand over any food, coin, or goods (regardless of anything said earlier): say plainly that nothing changed hands, and do not claim a trade or handover happened, or say you are handing anything over, lending, or agreeing to a deal.",
    }
    old_pass_ask = (" says is what you say to {who} now, aloud, in one line: tell them this in your own words, and add nothing"
                    " that is not written here.")

    def legacy_interp_prompt(*args, **kwargs):
        s = kwargs["speaker"] if "speaker" in kwargs else args[0]
        p = old_interp(*args, **kwargs)
        p = p.replace(
            f' Use gives ONLY for a free gift with nothing expected in return, or for paying back an existing debt'
            f' already owed. Never use gives when {s} expects food, a good, or something else in return right now'
            f' (even if {s} says "Here is 6 coin" or "Take 4 coin for 1 food"): if {s} offers coin for one item now,'
            f' use offers_buy; if {s} names two or more different items in one purchase'
            f' ("4 coin for 1 food and 2 coin for 1 wood"), use offers_buy with what="something else".',
            "",
        )
        return p

    monkeypatch.setattr(I, "interpret_prompt", legacy_interp_prompt)
    monkeypatch.setattr(SI, "interpret_prompt", legacy_interp_prompt)
    monkeypatch.setattr(SW, "is_trade_payment", lambda *a, **kw: False)
    monkeypatch.setattr(SW, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "GIFT_ONE_WAY", "")
    monkeypatch.setattr(SV, "PASS_ASK", old_pass_ask)


@pytest.fixture
def no_engine_149(monkeypatch, no_engine_150):
    """Before 149: no sighting tracking/recall, `_goods_prices_line` omitted good users/pack usage notes
    and wasn't counted in answer `free` room, and `UNHELD_ANSWER` omitted anti-waiting wording."""
    from asiimov import sim as S, sim_twoway as SW

    old_unheld = {
        **SW.UNHELD_ANSWER,
        "unsure": " Nothing binding was recorded from that line; nothing changes hands and no deal or new promise was made. You did NOT hand over any food, coin, or goods: do not accept a promise, or say you are handing anything over, lending, or agreeing to a deal.",
        "shape": " Nothing binding was recorded from that line; nothing changes hands and no deal or new promise was made. Do not agree to a trade, accept a promise, or say you are handing anything over.",
        "busy": " Nothing could be booked or agreed right now; nothing changes hands and no deal or new promise was made. Do not agree to a trade, accept a future promise, or say you are handing anything over.",
    }

    def old_role_line(self, a=None):
        g = self._goods()
        if not g:
            return ""
        items = g["items"]
        line = "; no other goods or ingredients exist."
        if a is not None:
            role = a["role"]
            made = [k for k in sorted(items) if items[k]["maker"] == role]
            used = [k for k in sorted(items) if items[k]["use"] == "work" and role in items[k]["users"]
                    and items[k]["maker"] != role]
            if made and used:
                line += f" As a {role}, you make {'/'.join(made)} (using {'/'.join(used)}), not other trades' goods."
            elif made:
                line += f" As a {role}, you make {'/'.join(made)}, not other trades' goods."
            elif used:
                line += f" As a {role}, you use {'/'.join(used)} and make no goods."
            elif role not in ("child", "elder"):
                line += f" As a {role}, you make no goods."
        return line

    monkeypatch.setattr(S.Sim, "_record_sightings", lambda self, tick: None)
    monkeypatch.setattr(S.Sim, "_prune_sightings", lambda self, tick: None)
    monkeypatch.setattr(S.Sim, "_seen_facts", lambda self, a, sp, text, view: "")
    monkeypatch.setattr(S.Sim, "_answer_goods_free", lambda self, a: 0)
    monkeypatch.setattr(S.Sim, "_goods_item_label", lambda self, good, row: f"{good} {self._good_price(good)} coin ({row['maker']}s)")
    monkeypatch.setattr(S.Sim, "_goods_role_line", old_role_line)
    monkeypatch.setattr(SW, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "UNHELD_ANSWER", old_unheld)


@pytest.fixture
def no_engine_148(monkeypatch, no_engine_149):
    """Before 148: departing living turns (`home`/`avoid` or `depth >= max_depth`) still held/waited to listen,
    `_goods_prices_line` omitted makers and role truth, and `answer` schemas omitted `ANSWER_NOTE`."""
    from asiimov import memory as M, sim as S, sim_living as SL

    monkeypatch.setattr(SL.Living, "_turn_departs", lambda self, a, action, target, ctx, to: False)
    monkeypatch.setattr(S.Sim, "_goods_item_label", lambda self, good, row: f"{good} {self._good_price(good)} coin")
    monkeypatch.setattr(S.Sim, "_goods_role_line", lambda self, a=None: ".")
    monkeypatch.setattr(M, "ANSWER_NOTE", "")


@pytest.fixture
def no_engine_147(monkeypatch, no_engine_148):
    """Before 147: living gifts/settles still spoke when gated, `another day` did not resolve relative `Day N`,
    price inquiries ran as stall-price offers, and `NOTHING_CHANGES`/`UNHELD_ANSWER`/`bring=unheld` had shorter tails."""
    from asiimov import interpret as I, sim as S, sim_interpret as SI, sim_living as SL, sim_twoway as SW, sim_typed as ST

    old_nothing = " Nothing changes hands in this talk. Do not claim you handed over coin, food, or goods, or that a deal is settled."
    old_bring_unheld = " This request cannot be promised and made no new promise; decline and do not promise to bring it."
    old_unheld = {
        "request": " That request or trade cannot be settled from those words alone; nothing changes hands and no deal was made. Do not claim a trade or handover happened, or say you are handing anything over, lending, or agreeing to a deal.",
        "goods": " No promise for that item was recorded; nothing changes hands and do not promise to bring it.",
        "terms": " No visit or meeting was scheduled from that line; do not claim a meeting is set.",
        "unsure": " Nothing binding was recorded from that line; nothing changes hands and no new promise was made. Do not say you are handing anything over, lending, or agreeing to a deal.",
        "shape": " Nothing binding was recorded from that line; nothing changes hands and no new promise was made.",
        "busy": " Nothing could be booked right now; nothing changes hands and no new promise was made.",
        "repayment": " No new promise was recorded from that line; nothing changed hands.",
        "duplicate": " That promise already stands between you; no new promise was added.",
    }
    old_interp = I.interpret_prompt

    def legacy_interp_prompt(*args, **kwargs):
        p = old_interp(*args, **kwargs)
        p = p.replace(
            ' Asking for a price or what someone sells without naming a coin price or asking to buy right now'
            ' ("What\'s your price?", "How much for food?", "What do you charge?", "How much would you pay?")'
            ' is chat, not offers_buy or offers_sale.',
            "",
        )
        p = p.replace(
            ' A numbered day counts from the current day in "It is Day D"'
            ' (Day D is today, Day D+1 is tomorrow, Day D+2 is day after tomorrow, any later Day is another day).',
            "",
        )
        return p

    monkeypatch.setattr(SL.Living, "_turn_hand_ok", lambda self, a, eid, action, target, out: True)
    monkeypatch.setattr(SW, "named_day_rel", lambda *a: None)
    monkeypatch.setattr(SW, "is_price_inquiry", lambda *a: False)
    monkeypatch.setattr(ST, "is_price_inquiry", lambda *a: False)
    monkeypatch.setattr(S.Sim, "_bring_unheld_line", lambda self: old_bring_unheld)
    monkeypatch.setattr(ST, "NOTHING_CHANGES", old_nothing)
    monkeypatch.setattr(S, "NOTHING_CHANGES", old_nothing)
    monkeypatch.setattr(SW, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(I, "interpret_prompt", legacy_interp_prompt)
    monkeypatch.setattr(SI, "interpret_prompt", legacy_interp_prompt)


@pytest.fixture
def no_engine_146(monkeypatch, no_engine_147):
    """Before 146: standing asks did not hold departures/bedtime/living turns, `answer` prompts omitted movement
    context, `turn` showed raw activity during `stay(talk=True)`, and `NOTHING_CHANGES`/`UNHELD_ANSWER` had shorter
    tails."""
    from asiimov import sim as S, sim_living as SL, sim_twoway as SW, sim_typed as ST

    old_nothing = " Nothing changes hands in this talk."
    old_unheld = {
        **SW.UNHELD_ANSWER,
        "request": " That request or trade cannot be settled from those words alone; nothing changes hands and no deal was made. Do not claim a trade or handover happened.",
        "unsure": " Nothing binding was recorded from that line; nothing changes hands and no new promise was made.",
    }
    monkeypatch.setattr(S.Sim, "_movement_context", lambda self, a, sp: "")
    monkeypatch.setattr(S.Sim, "_awaits_reply", lambda self, a: False)
    monkeypatch.setattr(
        S.Sim, "_turn_doing",
        lambda self, a, held, say_ids: SL.VERBS.get(a["activity"], {}).get("words", {}).get("now", a["activity"].capitalize()),
    )
    monkeypatch.setattr(ST, "NOTHING_CHANGES", old_nothing)
    monkeypatch.setattr(S, "NOTHING_CHANGES", old_nothing)
    monkeypatch.setattr(SW, "UNHELD_ANSWER", old_unheld)
    monkeypatch.setattr(S, "UNHELD_ANSWER", old_unheld)


@pytest.fixture
def no_displaced(monkeypatch):
    """Before 139 a rule step lost its slot without a displaced event. Preserve the old event ids for byte pins."""
    from asiimov.sim import Sim

    monkeypatch.setattr(Sim, "_displaced", lambda self, a, displaced, by, new_event: None)


@pytest.fixture(params=[False, True], ids=["current", "before-139"])
def before_139(request):
    """Check the current log and keep the original byte control for the same inputs."""
    if request.param:
        request.getfixturevalue("no_displaced")
        request.getfixturevalue("no_engine_143")
        request.getfixturevalue("no_engine_156")
        request.getfixturevalue("no_engine_155")
        request.getfixturevalue("no_engine_154")
        request.getfixturevalue("no_engine_153")
        request.getfixturevalue("no_engine_152")
        request.getfixturevalue("no_engine_151")
        request.getfixturevalue("no_engine_150")
        request.getfixturevalue("no_engine_149")
        request.getfixturevalue("no_engine_148")
        request.getfixturevalue("no_engine_147")
        request.getfixturevalue("no_engine_146")
    return request.param


@pytest.fixture
def days_at_landing(monkeypatch):
    """Until day-label (engine 69) a bedtime reflection filed every note under the day it landed on, and "# Today"
    showed bare HH:MM whatever day a note was made: a reflection after midnight moved the prompts and so the log. A
    test that pins an earlier engine's bytes asks for the old labels: notes keep no ticks, so both fall back, and the
    state's hash leaves out the key 69 added (`recent_ticks`), so shows that nothing else has moved. Core lines keep
    their bare times too (core-day, engine 70)."""
    import hashlib

    from asiimov import sim as S
    note = S.Sim._note

    def untimed(self, aid, text):
        note(self, aid, text)
        self.state["agents"][aid]["recent_ticks"] = []  # never as long as "recent": the fallback, every time

    def unticked_hash(self):
        state = {**self.state, "agents": [{k: v for k, v in a.items() if k != "recent_ticks"}
                                          for a in self.state["agents"]]}
        return hashlib.sha256(S.canonical({"state": state, "rng": self.rng.counters}).encode()).hexdigest()
    monkeypatch.setattr(S.Sim, "_note", untimed)
    monkeypatch.setattr(S.Sim, "state_hash", unticked_hash)
    monkeypatch.setattr(S.Sim, "_core_day", lambda self, a, line, told=None: line)  # core-day (70): core lines as written


@pytest.fixture
def tail_clip(monkeypatch):
    """Until fetch-retry + today-heading (engine 71) memory._clip kept a long section's last characters, heading or
    not. A test that pins an earlier engine's prompts or log asks for that clip."""
    from asiimov import memory
    monkeypatch.setattr(memory, "_clip", lambda text, budget: text if len(text) <= budget * 4 else text[-budget * 4:])


@pytest.fixture
def no_lately(monkeypatch):
    """Until memory-and-repeats (engine 109) "# Earlier" was clipped as any section (_clip), a note quoting words said
    aloud weighed 1 at bedtime, and no one kept its lines with another (`talks`), so no prompt had "# Lately with". A
    test that pins an earlier engine's bytes asks for that."""
    from asiimov import memory, sim as S
    monkeypatch.setattr(memory, "_clip_head", lambda text, budget: memory._clip(text, budget))
    monkeypatch.delitem(S.IMPORTANT_WORDS, ': "')
    monkeypatch.setattr(S.Sim, "_said_to", lambda self, speaker, listener, quoted: None)


@pytest.fixture
def met_by_record(monkeypatch):
    """Until met-truth (realness check 1) three face-to-face contacts stamped no contact (an ask met with nothing to
    spare, a theft seen on the thief's side, a snub), the words read any relationship record, hearsay's
    too, as a meeting, an answer's tail said "You know X." of anyone its line named who was here, and the prompts of
    its stated tails fit "Here:" from its own cut list, and "People I know" didn't say "never met" of anyone. A test
    that pins an earlier engine's bytes asks for that."""
    from asiimov import memory, sim as S, sim_claims
    monkeypatch.setattr(memory, "NEVER_MET", "")
    monkeypatch.setattr(S, "TOLD_HERE_ALL", False)
    monkeypatch.setattr(S.Sim, "_face", lambda self, a, b: None)
    monkeypatch.setattr(S.Sim, "_met_in_person", S.Sim._has_met)
    monkeypatch.setattr(sim_claims, "HERE_FACT", " You know {name}.")


@pytest.fixture
def no_record_lines(monkeypatch):
    """Until record-lines (engine 82) an answer's "# Earlier" led with no own acts of the listener's (own_acts), the
    owe-nothing sentence of an answer's tail was "Every yes of yours was handed over at once, so you owe them
    nothing.", and a heard broken word named no one it was broken to, nor said "me" to the one it was broken to. A
    test that pins an earlier engine's bytes asks for that. (82's "You owe X nothing." beside the speaker's own
    broken word is not set aside: no pin reaches it.)"""
    from asiimov import contracts, own_acts, sim as S, sim_claims, sim_talk
    old, new, line = " Every yes of yours was handed over at once, so you owe them nothing.", contracts.OWE_NOTHING, \
        sim_talk.talk_record_line
    monkeypatch.setattr(own_acts, "OWN_ACTS", False)
    for mod in (contracts, S):
        monkeypatch.setattr(mod, "OWE_NOTHING", old)
    for mod in (sim_talk, S):  # the talk's own decide prompt, and every tail
        monkeypatch.setattr(mod, "talk_record_line",
                            lambda name, given, refused, standing=new: line(name, given, refused, standing).replace(new, old))
    monkeypatch.setattr(contracts, "HEARD_BROKE", "{name} broke their word ({heard})")
    monkeypatch.setattr(contracts, "HEARD_LATE", "{name} broke their word and paid late ({heard})")
    monkeypatch.setattr(sim_claims, "BROKEN", ())


@pytest.fixture
def no_playtest_v3(monkeypatch):
    """Until engine 135 (playtest-v3 fixes), answer/offer tails said `You answer them now.` and `back to them`,
    `trade` asks emitted no `what`/`price` fields, and `mind_answer` did not surface pending-ask context."""
    from asiimov import sim as S
    monkeypatch.setattr(S, "answer_to", lambda who: "them")
    monkeypatch.setattr(S.Sim, "_ask_terms", lambda self, a, t, action: {})
    monkeypatch.setattr(S.Sim, "_pending_ask_fact", lambda self, f, a, sp: "")
