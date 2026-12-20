import hashlib
from collections import Counter
import json

import pytest

from asiimov.events import ORIGINS, read_jsonl, write_jsonl
from asiimov.memory import SECTION_BUDGETS, assemble_prompt, render_files
from asiimov.metrics import icc1, summarize
from asiimov.minds import NoisyMind, ReplayDivergence, StubMind
from asiimov.replay import replay
from asiimov.rng import Rng
import asiimov.sim as sim_mod
import asiimov.sim_economy as economy_mod  # where FARM_YIELD is read since the split of 2026-12-03
from asiimov.sim import ENGINE_VERSION, TICKS_PER_DAY, Sim

FIRE = {TICKS_PER_DAY + 60: [{"kind": "fire", "family": 2}]}


def log_digest_as(log: bytes, version: str) -> str:
    """Compare a historical pin with the current log, changing only the version in genesis."""
    genesis, events = log.split(b"\n", 1)
    assert json.loads(genesis)["data"]["engine"] == ENGINE_VERSION
    genesis = genesis.replace(f'"engine":"{ENGINE_VERSION}"'.encode(), f'"engine":"{version}"'.encode(), 1)
    return hashlib.sha256(genesis + b"\n" + events).hexdigest()


def run(mind, agents=30, days=2, seed=7, player=None):
    sim = Sim(seed, agents, mind)
    sim.run(days, player or {})
    sim.finish()
    return sim


def test_rng_is_a_pure_function_of_seed_stream_index():
    a, b = Rng(3), Rng(3)
    assert [a.draw("x", 0, 99) for _ in range(5)] == [b.draw("x", 0, 99) for _ in range(5)]
    assert Rng(3).raw("x", 4) == Rng(3).raw("x", 4) != Rng(4).raw("x", 4)


def test_same_seed_same_world():
    s1, s2 = run(StubMind(), player=FIRE), run(StubMind(), player=FIRE)
    assert [e.to_json() for e in s1.events] == [e.to_json() for e in s2.events]
    assert s1.state_hash() == s2.state_hash()


def test_observer_failure_cannot_leave_a_mind_event_unapplied():
    def fail():
        raise RuntimeError("observer failed")

    class BrokenObserver(StubMind):
        def decide(self, req):
            reply = super().decide(req)
            if req.kind == "plan":
                reply.on_commit = (fail,)
            return reply

    sim = Sim(1, 10, BrokenObserver())
    with pytest.raises(RuntimeError, match="observer failed"):
        sim.run_until(TICKS_PER_DAY)
    plan = next(e for e in sim.events if e.kind == "mind_plan")
    assert sim.state["agents"][plan.actor]["plan_event"] == plan.id
    assert any(e.kind == "plan_receipt" and plan.id in e.parents for e in sim.events)


def test_noisy_minds_diverge_but_each_log_replays_exactly(tmp_path):
    s1, s2 = run(NoisyMind(), player=FIRE), run(NoisyMind(), player=FIRE)
    assert s1.state_hash() != s2.state_hash()  # sampled minds are not reproducible by recomputation
    for s in (s1, s2):
        path = tmp_path / f"{id(s)}.jsonl"
        write_jsonl(s.events, str(path))
        r = replay(read_jsonl(str(path)))  # no model is called; recorded outputs are served
        assert r.state_hash() == s.state_hash()
        assert len(r.events) == len(s.events)


def test_replay_detects_a_tampered_mind_output():
    s = run(NoisyMind())
    events = [type(e)(**json.loads(e.to_json())) for e in s.events]
    target = next(e for e in events if e.kind == "mind_plan")
    target.mind["raw_output"] = json.dumps({"plan": [{"activity": "rest", "start_h": 8, "end_h": 20}]})
    with pytest.raises(ReplayDivergence):
        replay(events)


def test_every_event_has_provenance():
    s = run(StubMind(), player=FIRE)
    seen = set()
    for e in s.events:
        assert e.origin in ORIGINS
        assert all(p in seen for p in e.parents), f"event {e.id} cites a later or missing parent"
        if e.origin == "mind":
            assert {"model", "prompt_hash", "prompt_tokens", "sampling", "raw_output"} <= set(e.mind)
        if e.kind == "receipt":  # a deliberation or plan, or an intent a deliberation set, or the neighbor rule
            p = s.events[e.parents[0]]
            assert (p.origin == "mind" or (p.kind == "intent_set" and s.events[p.parents[0]].origin == "mind")
                    or p.kind in ("sick_news", "trade_due"))  # the neighbor channel's and trade-1's rules
        seen.add(e.id)
    deliberations = {e.id for e in s.events if e.kind == "mind_deliberate"}
    assert deliberations == {e.parents[0] for e in s.events if e.kind == "receipt"} & deliberations  # each has one


def test_individual_rhythms_are_stable_within_and_different_between_agents():
    s = run(StubMind(), agents=100, days=5, seed=1)
    m = summarize(s.events, s.metrics["activity"], 100)
    assert m["variety"]["wake_icc"] > 0.8
    lo, hi = m["variety"]["wake_range_min"]
    assert hi - lo >= 180


def test_icc_separates_character_from_noise():
    assert icc1({1: [1, 1, 1], 2: [5, 5, 5], 3: [9, 9, 9]}) > 0.99
    assert icc1({1: [1, 9, 5], 2: [9, 1, 5], 3: [5, 9, 1]}) < 0.1


def test_player_intervention_propagates_against_a_twin(monkeypatch):
    # Propagation runs through scarcity (hunger, theft, grudges). With engine 5's fed world the
    # stub's fire reaches nobody outside the family (seeds 1, 2, 5, every family), a true negative
    # (S4); the propagation machinery is tested in the engine-1..4 economy.
    monkeypatch.setattr(economy_mod, "FARM_YIELD", 1)
    monkeypatch.setitem(sim_mod.DEFAULT_STAKES["year"], "yields", [1] * 7)  # the same scarcity under the year (B5)
    base = run(StubMind(), agents=60, days=4, seed=5)
    fire = run(StubMind(), agents=60, days=4, seed=5, player={TICKS_PER_DAY + 60: [{"kind": "fire", "family": 2}]})

    def seq(sim):
        out = {}
        for e in sim.events:
            if e.kind == "activity" and e.tick >= 3 * TICKS_PER_DAY:
                out.setdefault(e.actor, []).append((e.tick, e.data["activity"]))
        return out

    a, b = seq(base), seq(fire)
    changed = [k for k in set(a) | set(b) if a.get(k) != b.get(k)]
    family = set(fire.state["families"][2]["members"])
    assert set(changed) - family, "the fire changed nobody outside the burned family"
    fire_id = next(e.id for e in fire.events if e.kind == "fire")
    assert any(fire_id in e.parents for e in fire.events), "nothing cites the fire as a cause"


def test_memory_files_and_prompt_budgets():
    s = run(StubMind(), agents=40, days=2)
    souls = {a["soul"] for a in s.state["agents"]}
    assert len(souls) == 40
    for a in s.state["agents"]:
        files = render_files(a, s.state)
        assert set(files) == {"soul.md", "core.md", "goals.md", "relationships.md", "beliefs.md",
                              "recent.md", "episodes.md"}
        _, counts = assemble_prompt(a, s.state, "deliberate", "now")
        for name, n in counts.items():
            assert n <= SECTION_BUDGETS[name] + 1


def test_aborted_run_keeps_its_recorded_events(tmp_path, monkeypatch):
    """A paid run that dies mid-way (here: the mind fails on day 2) must not lose the log, and
    --resume must finish it with exactly the log an uninterrupted run writes."""
    import sys

    from asiimov import run as run_mod

    class Dying(StubMind):
        def decide(self, req):
            if req.tick >= 2 * TICKS_PER_DAY:
                raise RuntimeError("LLM server unreachable")
            return super().decide(req)

    args = ["run", "--agents", "10", "--days", "4", "--fire", "1@1"]
    monkeypatch.setattr(run_mod, "StubMind", Dying)
    monkeypatch.setattr(sys, "argv", args + ["--out", str(tmp_path / "a")])
    with pytest.raises(RuntimeError):
        run_mod.main()
    events = read_jsonl(str(tmp_path / "a" / "events.jsonl"))
    assert events[0].kind == "genesis" and events[-1].tick == 2 * TICKS_PER_DAY - 1

    monkeypatch.setattr(run_mod, "StubMind", StubMind)
    monkeypatch.setattr(sys, "argv", ["run", "--resume", "--days", "4", "--out", str(tmp_path / "a")])
    run_mod.main()
    monkeypatch.setattr(sys, "argv", args + ["--out", str(tmp_path / "b")])
    run_mod.main()
    a, b = ((tmp_path / d / "events.jsonl").read_bytes() for d in "ab")
    assert a == b
    assert replay(read_jsonl(str(tmp_path / "a" / "events.jsonl"))).state_hash() == \
        json.loads((tmp_path / "b" / "metrics.json").read_text())["final_hash"]


# sha256 of a fixed world's log, per engine version. If this fails, the rules or the log format changed:
# bump ENGINE_VERSION (old logs then refuse to replay) and record the new hash here.
GOLDEN = {"1": "fa6d1e9898c97fe570590e1ad322d952375b2941c4828001b5ea933c6e4d369b",
          "2": "6dd170b56c91610ef4359f4850f451a87224fb9ed5cb9edf7ec552d0fe884f4d",  # 42adb9e, never merged
          "3": "7b0e876ed43e135033a9b9b6e819c176e70c2e4aeb3b3b14f9b2f8d3ad71088d",
          "4": "87be8cccf05d032f2dc428e615b7f45ad3981da0c735ff9edb2ce74cb48d3c32",
          "5": "49abfd07071dbe24572a47b4ce6716dbbee71d069b82cd3f6353679e04a20350",
          "6": "c7dfb5029e3ea1dbff76b179761d367530fc7e3cbd54d3508c04e76b1344ced8",
          "7": "0b3a32589883725f55439d837727557df5a288eebba3234aaa59f1f2629d1fb9",  # PR #19
          "8": "845a7abb49589da562cbd54dbc952d62a7d61606d00f13a390f4d3cc669b5560",  # PR #20
          "9": "a852794a80a740798ff7d47b30f8a1346cd6fb2f148d500da799ab52d4cc8179",
          "10": "afe795e982af567282a9742b9b5488e0a377cdfce28e8652bb6c564cdd5a39ac",
          "11": "25de1d51e9406c0aeb94bdae72a9c31a000fd4bca37d133846943404207e8ef5",  # T22 keyed draws
          "12": "a3e7b1d70f26733666ce084896eafa6adfc259a54bf33597b12bda520622ae53",  # a repeat ask in a tick rolls fresh
          "map-1": "7bd6f6567899e387e957f998fdcc095304e135f7545c5c42d6ccc9e4dc595ebe",  # the map branch on engine 11
          "map-2": "7d1afa044e8172f2d4224a322fe9e4c15e3da7f6520729997c402279bcabd0cb",  # the map branch on engine 12 (plan/t6-map-spec.md); on main from PR #30
          "14": "45e315cbf4c4ca75beee96fedf760ce4003e1b0c53763d7785dba2d31ae22cb7",  # T21 reflect retry, finish_reason, on the map
          "t25-1": "664b54b907f9143d0d4ed7140194d1690b034c026fae9ed679d5c417fc96bcc7",  # T25 on engine 14, before its number
          "15": "1a1677ccd7eec0952ccfa9e52dca9ad9d8e1511391a8eddf7525a48158636f9a",  # T25 anchored souls
          "pb-1": "00c77fb3225c8ef16e5ed9d847bb0ecd49943624afb9ae2e5f26641c7a8bf862",  # the player's body on 15, before its number
          "16": "eb9ad93f69adb82ff2a357a437ee45a5e57fc50d813f19ae358aee68432638b5",  # the player's body; only genesis' engine field differs from 15
          "idle-1": "4177bc34b2023defa6c75b6d8e2e3ba7233060ae4ddc8902e8c711a384d3c5ce",  # an idle body's mind takes over, before its number
          "17": "981d6255337c66f57bb9ec1f1230e3aad8ee30ef31d03a3056a55f5e483075a0",  # an idle body's mind takes over; only the engine field differs from 16
          "tithe-1": "d0e6fa0c0ec9feaff5f97040248904c7bf0959d0c5dfa0a7031903db214281b5",  # B5 coin sink, on 17, before its number
          "18": "90ff72036ee3f1a7098a5205eb87322ae78079302f2e1252e81a5a65e7bef4a8",  # B5 coin sink; only the engine field differs from tithe-1
          "pay-1": "68989ccaaca8bef56d493eb158644e2e77a459d831091ca60ebfd87dc068e999",  # B5 pay compression, on 18, before its number
          "19": "fa2887a8e6fd6dcddf0f27b94150b99409a3d9c70ea17cc3887861a4ec98c254",  # B5 pay compression; only the engine field differs from pay-1
          "year-1": "330a666ed148282a5b9cfb4a54df0a8ea5a0d7d1f3810be05f9b880393689059",  # B5 the year and the price, on 19, before its number
          "20": "6a3aa743936f75c44d8dc603cf6197823245ad38b8d5304b26aeb3bc8e769dee",  # B5 the year and the price; only the engine field differs from year-1
          "sick-1": "9355d331182baddd94bca146d71a755411b18d86c10295c514736c263d19bb4d",  # B5 sickness and its ask, on 20, before its number
          "21": "a516d4439513be03a9b37b8077401fd2bc2838b84e2a22dd984c5c4a63f20e8e",  # B5 sickness and its ask; only the engine field differs from sick-1
          "alms-1": "e445c8c92f83f60eb7901cb07ba417dacc5a2c16e3224ce3f92549030a1f82b4",  # G1 fix: the chest covers a short buy, on 21, before its number
          "22": "f8e02d5476a6d4a53eebf1695f43dc57aee0935ac40bb99e744f8e80ee553b78",  # G1 fix; only the engine field differs from alms-1
          "player-ask-1": "0ff5dbc8bbbbc7fca23303b121c9766d616d93b8bd3ce0107115ed57d1ebab38",  # the player answers asks, on 22, before its number; no player: only the engine field differs
          "23": "8256877ebe7404477e3f5a7e660f8a754348e6a32425469f1c34a79afc30fbad",  # the player answers asks; only the engine field differs from player-ask-1
          "go-to-1": "8d0e7638edd81b1228af397331db5001599b59fee135bdde60024a009499e4f1",  # the player's go_to, on 23, before its number; no go_to: only the engine field differs
          "24": "6921592f2151f9bb0daeb15ec6f0072b76ce75b6bc87e6342880eef4915e3e31",  # the player's go_to; only the engine field differs from go-to-1
          "neighbor-2": "1d4c8442506b03c5187f5806aa213b8a88e82a7f76c741a9bf81d0ce7e36c932",  # G3w-b the sick-neighbor channel as a trait rule, on 23, before its number
          "25": "0b305730d87847be5430e52f34ff074a3f2744309513e63d3804fccfea9dc0d3",  # G3w-b; only the engine field differs from neighbor-2
          "trade-1": "52c8b3689e1824890fbd69e0a478edc342072ad899f541e80195bd4351ab359d",  # DEP-a trade needs across families, on 25, before its number
          "26": "3cef40e24fb78a22fc95c2509ac032e65b04986e6aefbc82ec100012ec01dc86",  # trade-1; only the engine field differs
          "pace-1": "f4101d303a04c7f4db9db4e0b3c6055da9fcfef04edc90a6a7c487c31a9aea9d",  # E4 player acts at a fixed point, on 26, before its number; no player: only the engine field differs
          "27": "aee18ad622951b9e03deefbf4067eca691ece557a0ac6377ffbde9fb56235bc2",  # E4 pace-1; only the engine field differs
          "supply-1": "2f70eeac6e909949eb6d35e0e0b0970ca594a35a2f5d215359a433605063348c",  # G1-r: inputs last a day longer, runs off work, none when sick; on 27, before its number
          "28": "2b49daeed7ca48e16d454511eb400be45b70b844cc19d1f58649b7140f7da9fa",  # G1-r supply-1; only the engine field differs
          "say-1": "72f25bb2d64cc327b74bb0611e2b72701b17a7a3b0b4d0e25916dbc8f6448689",  # the player's say, on 28, before its number; no say: only the engine field differs
          "29": "206f21041573c3ea0dfff4f1fe8de21ab90be2ab426077bafd0ab086c0b3952b",  # say-1 (#73), the player says a line; no say: only the engine field differs
          "say-2": "b60c73ac39c36f24162c7a8f4efcb08374d8efe493d6e3c43ae20ed71e20cc49",  # say-2: theft barred in a talk window, on 29, before its number; no say: only the engine field differs
          "30": "a7e119f7285d75e164aaebef401ed44882fec20e46483bb9069b3b69584f65ac",  # say-2 (#75), no theft or gift in a talk window; no say: only the engine field differs
          "say-3": "ab40deb5b201960554d8c5d8f1d5f13593e2ce20c4231c00cee20c2b73db7955",  # say-3: a spoken answer's words in `says`, on 30, before its number; no say: only the engine field differs
          "31": "7d56872a5271feaea7d9a44c51e1e25dedd4a8151e052926a11d2ef493732bf3",  # say-3 (#78), a spoken answer's words; no say: only the engine field differs
          "say-3b": "4a3287eac6834cecf42965d6fb09e339f80b557cb62abb0ca85164db5a8a63a9",  # say-3b: answer prompts name people, leave = avoid, on 31, before its number; no say: only the engine field differs
          "32": "1d0bb80d29a3b688cb7f117765dcfc417a028047e0ffe2ccdef593f4fb5018ed",  # say-3b (#85); no say: only the engine field differs
          "say-3c": "4ada6cc0245843982de2b916d8f327c3deb4193b69229818e51bf11dbf7bfb3f",  # say-3c: replies clipped at a sentence or word, on 32, before its number; no say: only the engine field differs
          "33": "ac999cef1ebf6a1c1340c7ab2a5688431a72d3a92146dbb0f6c4a8820aa70bfe",  # say-3c (#88); no say: only the engine field differs
          "talk-1": "e21c7dfef34ffdb72df958131890a3fe4e5041f0335a9fe3d261b53e44c2a370",  # talk-1: an ask with a chip, a yes moves food, on 33, before its number; no say: only the engine field differs
          "34": "7a0862cc1928d90fd89ead9e29f37b49be5f42a485ffed890865625a77c064de",  # talk-1 (#96), an ask with a chip; no say: only the engine field differs
          "talk-1g": "3682d85d16595b3669729027e7243f23a5af50095fe478074fdd4b239e21f1f4",  # talk-1g: the injection guard on chip lines, on 34, before its number; no say: only the engine field differs
          "35": "bb18713cb07e55973a6dd3cd1fc1783c10d87e43cbd3cef3f68632fec9d12de0",  # talk-1g (#97), the injection guard; no say: only the engine field differs
          "pace-1": "061d34b0c2d8ea7c4c33c89a9495a9060285c37188a758923d9ee6797f12442b",  # pace-1: plan/reflect wait a tick for a player's answer, on 35, before its number; no say: only the engine field differs
          "36": "5300954a78dcdc78cf3f08227dec4738e738c5c8621235ff500a142a64d74c56",  # pace-1 (#99), plan/reflect wait a tick for a player's answer; no say: only the engine field differs
          "text-1": "a1a1cef15b280cd20c28f256310021048dc20a9b5cc3a9d871f788baf02054cb",  # text-1: a private decision and a typed line's give, on 35, before its number; no say: only the engine field differs
          "37": "fe59f5e4ba19f7f35cc67a0382e466367abe13cbffc12bfeae5bfeffc770bb2f",  # text-1 with apart-1 and think-1 (#101), a typed ask settled by the private yes; no say: only the engine field differs
          "apart-1": "f44c05e0c7390243a435a973ea22852b19cfe2b15983a70e12621e4255810e5c",  # apart-1: no yes offered in talk once the two have parted, on text-1 and 36, before its number; no say: only the engine field differs
          "pace-2": "bc1893ff9e820624e8aeacda5927a9bfa434bde68303e685bf57762fff731655",  # pace-2: held plan/reflect calls fly to t+2, on 37, before its number; no player held: only the engine field differs
          "38": "f0221edafa0e75fc34bf9ff766c09b507c6d2d1a09ea794227b152ca0bdae583",  # pace-2 (#104), held plan/reflect calls fly to t+2; no player held: only the engine field differs
          "walk-1": "3296b5cca558495ecec9ebbb5c0f8b8a8b37f6d1e3537733d147c67721f6adf4",  # walk-1: the player walks its body tile by tile, on 38, before its number; no walk: only the engine field differs
          "39": "80e0303b704a8d019f0edb3d4d73cbd50c8a3acc8accf66b6184b02dbace189d",  # walk-1 (#110), the player walks its body tile by tile; no walk: only the engine field differs
          "space-1": "1340d94ae575ea820a10f09c87b75fb2911943dc7d3ea6aafa7963c2677559a6",  # space-1: every body stands on a tile the engine derives, on 39, before its number; no player: only the engine field differs
          "40": "ea0ed1b403edf9ba0618e822da4fa0e45507b487c5b73e81d4cb187824aef984",  # space-1 (#112), every body stands on a tile the engine derives; no player: only the engine field differs
          "time-1a": "8ec013166d9fc8ecc96ff275acdfe859929be833f479c808d74cfb76d50457ba",  # time-1a: an act carries its time inside the tick and a walk is bounded by it, on space-1, before its number; no player: only the engine field differs
          "41": "6e5764944e66ea23394ba99595bd7182bc89d7db410f6291e6b4fa1b2d7611b2",  # time-1a (#113), an act carries its time inside the tick and a walk is bounded by it; no player: only the engine field differs
          "time-1b": "4943672f2428c2b1037619061b26dfdfa5b41871462df6eb24fc001f62be1770",  # time-1b: every act but a line said lands as it is recorded and holds the body for its cost, on time-1a, before its number; no player: only the engine field differs
          "42": "cb2064f6dd6049bb7caac2c9c4cd99ef4cbd39c359ad91ebc6b3e2e7ac0e0241",  # time-1b (#114), every act but a line said lands as it is recorded and holds the body for its cost; no player: only the engine field differs
          "reach-1": "6f5ed9820cd4628047009cf5be7e60881ef10f354a9804a8263cb43cc7df777d",  # reach-1: the player's acts reach a tile across open ground, it can hail a walker in sight, bodies are seen one tick behind their routes, on time-1b, before its number; no player: only the engine field differs
          "43": "65a001f4eb0aad046fd054a2418cf295d5c490b0d3a150ce423eaba55fa69f0d",  # reach-1 (#115), reach is by tile and a walker can be hailed to stop; no player: only the engine field differs
          "verbs-1": "c979925fc91b0fec8d2b97a82caf49b51ab61cb926e73213b318d2f0e41be138",  # verbs-1: every verb is one row of a table the engine's lists, menu, cost and dispatch read, on reach-1, before its number; a pure move: only the engine field differs (tests/test_verbs.py holds that with a player too)
          "44": "4ad8b46ce9d32590505fe90edb5e5f85e4986e2498c12b28f5a22cf311ae4d7f",  # verbs-1 (#116), one table of verbs, a pure move; the log and every prompt differ from 43 only in the engine field
          "things-1": "a432d8d9e4838e611201c3539c313d0b6eeba64897151516bbb2338d96001dce",  # things-1: unique things in one ledger for a world whose stakes hold `things`, from its first possess, on verbs-1, before its number; without the stake or a player: only the engine field differs
          "45": "f2834991d8139a7c39f8243d51bebc431d48b5d23c5a2bb25de6fe39d8ed8dc9",  # things-1 (#118), the same world as 44 with no player, engine field aside: things are made at the first possess, in a world started with --things
          "deal-1": "cdf6bbd71ed835ea4f426c111b6cec3a057e9fdf97c50763da33c4b9e407ea71",  # deal-1: the player's keyed offer (`offer`, `offered`, a `decided` roll, a spoken answer, one `deal`), on things-1, before its number; no player, or no offer: only the engine field differs
          "46": "58603eeb7f1197bd642878158aeafaa4c6ce4ea3ad441800416e877468bcbe45",  # deal-1 (#119), the same world as 45 with no player, engine field aside: the player's offer is settled by a keyed roll and answered in the villager's words
          "hold-1": "6c35a348d975c306821bf3ea444e8143187e5dd2a25171eabb075be4044fba17",  # hold-1: in a world whose stakes hold `hold`, a possessed body's own plan, habit and intent start nothing for an hour after each order, on deal-1, before its number; without the stake, or with no player: only the engine field differs (tests/test_walk.py)
          "47": "b7deb0b2e5297654b0d535d272323fb81aad237c5a80a429ab992e7aeca1bd13",  # hold-1 (#122), the same world as 46 without the stake or with no player, engine field aside: in a world started with --hold nothing of a possessed body's own (plan, habit, intent, a rule's errand) moves it or spends for it for an hour after each order
          "hold-2": "184669dbb12c4539a1f07c656c6e57da57b906689a39efa5bc76ea11b391d7df",  # hold-2: in a world started with --hold a walk's stand lasts the one hour and a `handback` event says once, wherever the body stands, that the hour ran out, and in any player's world a line said reaches a listener about to set off or just set off (tests/test_reach.py) and an answer spoken once the player's body is out of reach is marked `apart` and not heard (tests/test_deal.py), on hold-1, before its number; without the stake, no such line and no such answer, or with no player: only the engine field differs (tests/test_walk.py)
          "48": "7b8bf57557e10170898cf089ee41f22c9c1e62987904c859d9c152eecd9546fc",  # hold-2 (#125), the same world as 47 without the stake, with no line to a listener setting off and no answer out of reach, or with no player, engine field aside: in a world started with --hold a walk's stand lasts the one hour and a `handback` says once that the hour ran out; a line said reaches a listener about to set off; an answer spoken once the player's body is out of reach is marked `apart`, not heard, and an offer's ends "gone"
          "49": "ef5f2f1a86718cf2ab257d22725cf970610a7c9f8f77fcecf4c7d584dd8670b9",  # relay-1 (#126), claims, gossip and a held tell behind the `relay` stake; a world without it, or with no player, is engine 48's
          "50": "36c58e276aeeeca8c5747bc35c7851ed3a901a3c14a40f8c84d7cee40710b39e",  # relay-1b, the words read's fixes: state fields first, strangers told, the cap a queue; a world without the stake, or with no player, is engine 48's
          "51": "fa2825e2b2ec3b31a12f509cfb7f625d1e355d9c7eae28c5c0e0654ee542779b",  # relay-2a, villagers' acts as claims; a world without the stake logs what it did
          "52": "2e2d6a91a7eea1c782ca7a5cf27516bbaea5055e479e4c843646761184eaf0c4",  # relay-2b, a pass said aloud and the listener's turn behind `relay.voice`; a world without it logs what it did
          "53": "57e925043e43b68200c8a28976253414d276f07c6b9dfc072058ab7639562b11",  # body-claims-1, a body a player holds neither receives a claim nor passes one on; a world with nobody playing, or without the stake, logs what it did
          "54": "498d1d5376b81bb99a61a300f789d57233bb7b37a7b3aaab922f37daa60510b8",  # answer-stays, the one spoken to stays until it has answered, and a long reply ends on a whole sentence from 40 characters on; a world where no player speaks or offers logs what it did
          "55": "d6e43bfd8c9d658879e4c66c1ea19d5fc1c83dacac31db7d3d47ba8e05f50a8e",  # contract-1, promises the world holds as records behind `contracts`; a world without the stake logs what it did
          "56": "294676ff1aff239f1ff2be00e6c0a2916c0cf2e6e1b79cb24fcb527d1d81d7a6",  # relay-3, a request a tell carries is drawn and walked behind `relay.come`; a world without it logs what it did
          "57": "d893e346b6d41e4ac68842fe44effe7e1380c5fdf81a84647dcc6c9992c45328",  # contract-1b, after relay-3: days count from 1 in every word the engine writes, and in a world with `contracts` a typed answer opens with the debt each way; this world differs from 56 by the day's number alone
          "58": "1ea4aa894b4427d2ed09c3ec616097c0e019d734058b45315e77923be156668d",  # contract-1c, after contract-1b: in a world with `contracts`, a typed line read as claiming a debt no promise holds is answered by the engine's settled line; this world differs from 57 by the engine name alone
          "59": "0326b5f769aca2737f2c0077f67d023e113b46f1c7a2c3fd2df20738a6a0203b",  # relay-3b, after contract-1c: in a world with `relay.come`, a draw holds until the hearer's bedtime and is said in its answers to the asker, a comer says why it came, and no errand sets off in the asker's last waking hour; this world differs from 58 by the engine name alone
          "60": "6790654298bac9f3c3767d0dee152ba2ff80960e92f3286f8d94882a2a50bf0f",  # contract-1d, after relay-3b: the settled line is never read over the speaker's own unmade-good breach to the listener, and is one of three keyed lines; this world differs from 59 by the engine name alone
          "61": "e62b38c0f8550fab1c18712f93be3f3420f47893c05c03eee1d10fd48c26acbe",  # relay-3c, after contract-1d: the soul-free readings `asks` and `owe` are asked at temperature 0; this world differs from 60 by the engine name alone
          "62": "aca26be063e824df4631271cf7b7106262dee19b562839a37d6a25cd55a62fd5",  # contract-2, after relay-3c: in a world whose contracts stake holds `propose`, a villager with no food to spare but food coming promises the player 1 food later on a draw on its nature, and a villager that broke its word makes good; this world differs from 61 by the engine name alone
          "63": "8ffd2ad75a98299473bfc5758e56b6e36fb7b99f0e2337e9064c708d0a169221",  # heard-1, after contract-2: a line said aloud that lands out of reach of its listener is written apart, unheard and unanswered; this world (no voice stake) differs from 62 by the engine name alone
          "64": "4cbf0622465f85bb048b1106fe725d3aeeab4a1bb9742a9fab82732a2107318c",  # contract-2b, after heard-1: a settled line names a promise just handed over; this world differs from 63 by the engine name alone
          "65": "63f705376c30ee2d385c193e4cf6f68f091b6f082bb76c76ba77bbd3e1a01398",  # deliberate-fly, after contract-2b (64, #149): in a held world with a player, a villager's deliberation lands two ticks after it is filed; this world (no player held) differs from 64 by the engine name alone
          "66": "9fced8f7cda22ebfc22a66c2429194b5d089481ed6c427a0d4ac4c5a045e8e00",  # asks-wording-9, after deliberate-fly: `asks` is read at temperature 0 on words read 9's arm R question; this world differs from 65 by the engine name alone
          "67": "d0f6f100eefe5052a1dcc6975c79d654e0810bfc8f2ac81b478f2863bf5fa23b",  # G2, after asks-wording-9: in a world whose contracts stake holds `vows`, a villager's reply that promises to come to the player later is read and held as a promise to come; this world (no vows) differs from 66 by the engine name alone
          "68": "397b433620c9a983e58acc4649cbbcdb1bdc7dfaee9af4391182a4ab279798a7",  # come-2, after G2: a promise to come wakes its promisee in its own words, and a vow's contract carries the reply's words; this world (no vows) differs from 67 by the engine name alone
          "69": "d0e6ba7a5c69c93c08fafee8882c43f71fd58106fbd69da5ad815d5511ab0853",  # day-label, after come-2: a note goes into Earlier under the day it was made, not the day the reflection lands on; every agent keeps `recent_ticks`
          "70": "29c9dd1afc180f1e777480b0eb32f7a35c21fa78774850bfa5dde4cdbaa3306f",  # core-day, after day-label: a core line led by a bare HH:MM takes its note's day
          "71": "41610f111d1070cc08248aae5f2f216f51973079bce4b0b197eef6579275cc8d",  # fetch-retry + today-heading, after core-day: a displaced fetch goes again, "couldn't" only when true, a clipped section keeps its heading
          "72": "10b59eb7c8f2ef2dc07f870fd252a8ca1f5d3a7c324d16f964800e59934e8cbf",  # fetch-short, after fetch-retry: a fetch is short only when its buy left the villager short
          "73": "ed8c6d74c902bc5171f32c352819439f7da91bf7fe5e7e3817431586e8fcafee",  # live-faults, after fetch-short: a failed model call gives no words and the world goes on; intent amounts bounded; this world (no faults) differs from 72 by the engine name alone
          "74": "20177babfc73a073a7d0f9a1b1fa75b3961d02052417a19d2ec1b6d473a4ed9a",  # meet-1, after #169: talk at work behind the `meet` stake; this world (no stake) differs from 73 by the engine name alone
          "75": "8ea31ed75a9f3b2409320b580d4d8c28e76acee40172923821886e9d4dad7e03",  # relay-4, after meet-1: hearsay past hop 2 behind the relay stake's `hearsay` part; this world (no part) differs from 74 by the engine name alone
          "76": "542d3c1ed7aa2b70b9cda3b942faf6c7aa41ef53c789f75dba697260bb20126b",  # answer-about, after relay-4: an answer to a line that names people shows the claims about them first; this world (no relay) differs from 75 by the engine name alone
          "77": "549bd267dd3765cfce7c0f785c91aeb0a23df8caf4633e5d1598da3faf8b6429",  # contract-3, after answer-about: promises between villagers behind the contracts stake's `between` part; this world (no part) differs from 76 by the engine name alone
          "78": "1ae3d42588dfd6ca9b5594d7b01e19901a45a02f988b27e435ccef810b678009",  # met-truth, after contract-3 (realness check 1): a face-to-face contact with nothing passing stamps both records, the met words read whom one met face to face, no "owe nothing" beside one's own broken word, a stated tail's prompt keeps "and N others"; this world differs from 77 by the engine name alone
          "79": "dd9f6878bd4952f5e2d66ab5f1c71394aa0c9f7af2dd6c0117165fe8675c9829",  # come-timing, after met-truth: a come's drawn answer is read when it is said and ends when its hearer sleeps; this world (no come) differs from 78 by the engine name alone
          "80": "3519ca494b307bb50cc845bb9dbab4677bcb14f1853e30a8bc42bf0aa0c97f8b",  # own-promises, after come-timing: an answer lists the listener's own open promises and unmended broken words to anyone; this world (no contracts) differs from 79 by the engine name alone
          "81": "d23dd61389d853b3323f1beabba6c8e1b4bab82143a45e41b0692a4d20eff183",  # plea-lines, after own-promises: a plea between villagers and its answer are the engine's own lines, no voice call; this world (no contracts) differs from 80 by the engine name alone
          "82": "d6382d33e6bd42dbdb33db4573ff01dd5e06ba249e78b9451b1b3d8aecf5609d",  # record-lines, after plea-lines: an answer's Earlier leads with the listener's own acts of today and yesterday from the log, a heard broken word names whom it was broken to, and the owe-nothing sentence is the pair record's; this world has no answers and differs from 81 by the engine name alone
          "83": "cc49ee4fedbb3e009827f3e3dcc1c59fa6ff8b47b9b98e3104be999a9c78a22e",  # plans-1, after record-lines: a promise to come keeps the place and the time its words name, behind the contracts stake's `plans` part; this world (no contracts) differs from 82 by the engine name alone
          "84": "542c30edde02dc351eab3eba3287bf088f6d403b6df529adae1029322c101ea0",  # plans-1b, after plans-1: the reading names a day and a time of day apart, on a finer grid; this world (no contracts) differs from 83 by the engine name alone
          "85": "75e7be7ccb257190a94ec7fa6f6329d8eddde8648a58cf4eae9a6390d2368aaa",
          "94": "c6ef75d1f453e02277796e375a295c82aa11019deca3a16866cbcafae649403f",  # economy-1 step 3b, the household's purse (`purse` in the goods stake, off by default): this world (no goods) differs from 93 only by the name
          "103": "1df583074f8afce92922b0c5ca93d4fbbff2a6dcbfac4ff414e205cadf8dc9d4",  # buy-words (provisional): a typed line that asks to buy food is a sale (`buy` in the talk stake, off by default): this world (no player line) differs from 102 only by the name
          "100": "86ffd1125ad70d135fb2618e9ac736a4ca1093d943b75c2ac826f9f9b3948fad",  # typed-acts: a typed yes, no or gift is read from the player's line (`answers` and `hands` in the talk stake, off by default): this world (no player line) differs from 99 only by the name (checked: with the name set back to 99 it hashes e1f8f60a)
          "99": "e1f8f60a37177a3a8e68065bf6b34c2adcda6e89ad2d184a8bb0da25b2147771",  # stride-1 (99, the next free number at merge): a held body walks by the real clock (`stride` in the hold stake; in --sandbox): this world (no hold) differs from 98 only by the name (checked: with the name set back to 98 it hashes 98's)
          "97": "a65ee5d410763e34135312f4b9aa25c11b6e113f26c3317558818384e87ab21f",  # free-body (provisional): the held body has no hour and no bedtime (`free` in the hold stake; in --sandbox): this world (no hold) differs from 96 only by the name
          "102": "4b027e5ea0fc904d7bba84ddc6371870c67e06884e4e27de91a558375eea4c11",  # living-2 (#222): a villager's own settle and the ledger's tension wake-ups (rows of the `living` stake, off by default): this world has no such stake, so only the name differs from 101
          "101": "f5740c87ddcffc012fa3343c2839732d530f0a9b864e175e9ffb61d32b02cf67",  # living-1 (pinned 98, 99, then 100, until #216, #217 and #215 merged first): a villager's own turn (stake `living`, off by default): this world has no such stake, so only the name differs from 100
          "95": "fd0a0db4d9b95b1b18adea71b5b44a971a882ef98d2f50231e600e7c9b96ad5f",  # choose-1 (provisional), a mind chooses its economic act (`choose` in the goods stake, off by default): this world (no goods) differs from 94 only by the name
          "98": "345f484df444657d192edf5755557cf63db9460b303e786902afd0a31265939b",  # make work real, step 3a (provisional): tools wear out and are made of wood (`wear` in the goods stake, off by default): this world (no goods) differs from 97 by the engine name alone
          "116": "e7460b33705cf2028fad3cab1597f549d1608143cf542962f06f045d43fd7e07",  # memory and repeats (after vow-hold 115; Neon audit, Steering 2026-12-11 06:00Z): this world (nobody speaks) logs what 115 logs but the name
          "113": "bc3b04702580347ddf6bf6e9ad579be5b70674afb66aec7da0ba80df6d491bad",  # core-outcome (main + 1 at merge; pinned 109 to 112 until #229, #236, #241 and #240 merged first): a core memory of a promise says what came of it: this world (no contracts, and the stub promotes no promise line) differs from 112 only by the name
          "110": "38206566596ea5a2866c8296887d7f47b8651fe5ccdf903972a85fbb5e152e59",  # bring-fix (after the release fault 109): no buying trip in a promise's last tick, and an owed clause breaks as it stands (bring, `plans_bring`, off): this world has no bring, so only the name differs from 109 (checked: with the name set back to 109 it hashes 109's)
          "115": "62a02f6419195dd32e00cb44e86fb5ee76b4c6ae9dba5885db98b7e0d003d558",  # vow-hold (main + 1 at merge; pinned 114 until #242; after interpret step 1 114): a yes whose words name a place or time the clause wouldn't hold is words only: this world (no contracts) differs from 114 only by the name
          "117": "782f8484f2c378b1d99b6198c01e8cf4d33c40f93621aaa9fe01794fb8bdeb7e",  # turns-later (main + 1 at merge; pinned 116 until #239; after memory and repeats 116): a villager's own turn and dawn land a tick after they are filed: this world (no living stake) differs from 116 only by the name
          "108": "647addffd7e22e1fd310991e0e888efc175d37e17bc33edb8d63225607d80dc3",  # quote-stands (provisional, after side work 107): a quote is spoken only where it is filed: this world (no player line) differs from 107 only by the name
          "107": "33de0f50946ef46d6f8cc58f68c3cf64e97678514c8f01bb00301b51dba1a739",  # make work real, step 5a (provisional, after the two-step buy 106): side work (`side` in the goods stake, off by default): this world (no goods) differs from 106 by the engine name alone
          "104": "0930394e870902f231600bbecb5f10cd838ef33d8ce3582459d2b484a775914b",  # make work real, step 3b (provisional, after buy-words 103): each trade's own tool, the hoe and the axe (`split`, off): the name only
          "106": "a2fa6e4a047751886b704b84ce90c0134047bc4537afe0ebe3d9fa5a1c1a3d93",  # the two-step buy (provisional, after living-3 105): a buy is a quote, sold on the player's yes (`buy` in the talk stake, off): this world (no player line) differs from 105 only by the name
          "105": "4c702c1c9e7607c9532c540e10db575b67331c0f16068dbddce4c45487a5f806",  # living-3 (provisional): engine-kept feelings and the plain-talk tail (the `living` stake's row `feel`, off by default): this world has no such stake, so only the name differs from 104
          "111": "cc55067fe69f813cf8c50bf7c464f3e5371692ab00d98921924858c43d3470d5",  # unasked food (after bring-fix 110): a line `hands` reads as plain talk gets no decision or hearing from any listener, and a held yes's hearing reads the words alone at 0: this world (no player line) differs from 110 only by the name (checked: with the name set back to 110 it hashes 110's)
          "109": "6be50828d529e2cb8aec43a14a1509714504b6dab0e9c4d957c066064daf0c47",  # the release fault (provisional, after quote-stands 108): a started step ends with its hold; this world releases no body mid-step, so only the name differs from 108
          "112": "03e4c8d9857190f22b00f9eb0228d8adb5a6cfdbec55858005a550cb4cb8e18b",  # the refused gift (after unasked food 111): a line read as a gift gets no food-ask decision; this world types no line, so only the name differs from 111
          "114": "1bef2dcd092201d2c678f3cca686b186a7afb6e19170ea0b2e85a7ebddc1d814",  # interpret step 1, the shadow reading (after core-outcome 113): one reading of each player line and each reply to the player, landed two ticks on as a mind event that moves nothing (talk key `interpret`, off): this world has no such key, so only the name differs from 113 (checked: with the name set back to 113 it hashes 113's)
          "139": "e24b6d34247899871baa326f2f538e23ccad3f91f74996ef154e5a913ec5d668",  # agenda (5A-2): winter stock defer/refile, sick intent_dropped, displaced rule events (3 supply->intent here)
          "140": "612ea337dbf1164d3e0c7348e235035d994eb64d42f2fad6f1119a3aa7861016",  # no player talk, name only
          "141": "02deab2ed1eb0975c595e1fcb1e4381be2de990eb65671ebd07070344453cf82",  # declared mutual meetings and waking-hour visit counter-proposals (name only here)
          "142": "12278ee8e678a1ab362433aaafe2a5c8eb759fa6f273280a6051df02ffbfa303",  # core-v2 default declare and drop OFF_LIST from declared where (name only here)
          "143": "70f13fadcca619ea9af04ba8d9ccaf7294c95d257cc442324410aaed6e4c1712",  # hold in-flight living turns, readable home notes, goods prices in _economy, player buy_food (name only here)
          "145": "cabe575a4043ef232c9fa00b8c25f12e1c126fc8070bd11c246128e6782c234f",  # universal dialogue deals (buy/sell/trade any good) & deal_quote confirmation asks (name only here)
          "146": "c49606b0e6ca90d2d03ed504e34175eed0e42410251c38bfcaaed6ea62166cef",  # coherent presence & deal counter-offers, declared settle & honest prompts (name only here)
          "147": "fd0772794e825adf869deb8ee91087ab84c12c177fdd3f9cbf44c50de171e1e9",  # grounded living handovers, Day N anchoring, price inquiries & honest prompts (name only here)
          "148": "4e5b0ef6f9dde591bee2f9e6beabcb5c2c97d59aafaac8fbaa86ad0b039e0d26",  # departing living turns, role-grounded village goods, stay-here movement truth & concise replies (name only here)
          "149": "1998b88c0c70d5315d6d154c4233e062bf924a4a53e89609f7f9cb7e491b077c",  # recent villager sightings, complete goods-user/pack grounding & unheld anti-waiting tail (name only here)
          "150": "2d4f531785506763ca524e8a3464a94bd36b3c337441d4c82b296c73948fdb76",  # trade-payment safety, one-way gift grounding & natural gossip pass (name only here)
          "151": "a5e8b09faceafa5648fb522520a95fa9406c2c4043a0a1a64500c092032839b2",  # gossip teller memory, family kin grounding, direct chip gift salience & market goods stock (name only here)
          "152": "986ea42cb210f9d9951804c9dd500c6237c0a341da9b0a97c9e6474da31d3b29",  # make-work-real in CORE_V2, Day-1 sickness/shortage hooks, compound offer guard & worn-tool memory (name only here)
          "153": "22e291aac34d7a7a2caa8b6432415a4b04dbd60994bb7e4ebb64ae9afa882512",  # Day-2 free-body promise slots, player source work & stay-here socialize, trade-quote aim guard & truthful gift/deed grounding (name only here)
          "154": "786b1a1dffbb5e3ccef6066e1f91f3fb133d0cb2b606e4fb54716cd73790d42f",  # sayback window/unheld silence/also-field, stall sell_prices & own-trade source priority, bystander remedy care/Here grounding/sentence cuts, dosed view (name only here)
          "155": "9e6dd483e7ac1ec4649085f764b225ca7687a0aaa2bfca61843c070a917f4c4f",  # unmuzzle unheld dialogue, context relays & come-over, spoken cap 40, sayback agree chips, goods handover settles & free-aid interpret guard (name only here)
          "156": "299f6de989eb5ee8d87c83eef539ff86419c37248dfdfd62e6dc7f2e2dc1508d",  # P0 honest unheld replies, give settles promises, narration/question-gift guards, silence isn't refusal & work where you stand; weighted deed memory, aim since-then, today-between, makers/tithe lines & heard-again: this world differs from 155 by the tithe sentence `_economy` ends with (F5) and its supply sales weighing as deeds at bedtime (F1) (checked: with every 156 seam off, conftest `no_engine_156`, and the name set back it hashes 155's)
          "157": "f79f573a10ff2720f1c0b252acf58abfd8a3b9a75d4a17729101669482eafbff",  # village chest & granary, standing & market commission keys (off by default); work for another, two-good deals & later goods, held food sold by hand, the owed walk to meetings, give to the chest, trade aims; repayments weigh as deeds: this world differs from 156 by Today's repeated talks shown as one line (F7, TODAY_COMPACT) and the season sentence `_economy` ends with (F8a, SEASON_LINE) (checked: with every 157 seam off, conftest `no_engine_157`, and the name set back it hashes 156's)
          "158": "f44ce90f7f66b56cd536c9b588877d8ef71f5d9e56d9c9b0ef2d59e8c6f5e148",  # winter hearth wood, the village shelf & light_hearth (--hearth) and a promise of work (contracts key `work`), both off by default; held food never feeds a dependant by rule; halted listeners inside a place hear, the choose clock & decide's where, a claim heard earlier: this world asks none of those prompts and holds no body, so only the name differs from 157 (checked: with the name set back it hashes 157's, with the seams on and with every 158 seam off, conftest `no_engine_158`)
          "144": "c438035e3aaa7f3ca23f2e90e058dc95e0bd896d88718a96795a5e93b9716930",  # full-goods typed gifts, untimed co-visits, and zero-blindfold unified answer prompts (name only here)
          "138": "e64d58e27de9638c348f709f62987099e03db9fc26111e8140c4b9d50412dd0f",  # declare off: name only
          "137": "91cb82567c0cfd009bf26cefb1d3430ac3dba9606ff16335fe82a583bb5d4330",  # records off: name only
          "136": "7867bc9bf5c889401520f42a15992f28cdfd78fa32fcf1767bb60fa4a2cd9927",  # typed standing, relay preemption, observers after apply, movement during reflection
          "135": "5fe3d79c31adaa6411db7e36f158b4ed1b2b3923a425a6d53a2176aa552f054b",  # commitment preemption, pending-ask awareness, explicit addressee naming
          "134": "8bd5cd9aa8bdf7061768ecc3321d6154c619b23b415a120b76cee81940401a06",  # Unified core v2, name only here
          "133": "e7a02c762b9f15c9b074eb6420dcc4e571fdd740e92a421f9967fb620a49d6d2",  # Breach voids, a breach names the meeting clause it leaves void.
          "132": "b0daccb18f4aacd7041d0b4d1e724a87bdd00437e85897459f9682a04768ae1d",  # R4, a villager says back a newly booked promise while the conversation is still current.
          "131": "ebbc4f0e78c999ca4a72c0ed5c6dc70e44fca5bc51e2ab836c2d2996ca06ccfe",  # player symmetry (provisional, after held body 130): the player's own give, by chip or typed words, of a good its body owes the one it hands it to pays that debt as a villager's does, and the listener's answer says so (keyed on nothing; worlds where a player's body owes and gives differ): this world holds no contracts, so only the name differs from 130
          "130": "546ed721ac75040fc0af2e9c24eeb36547a92153218bf00ac55659653dde1d1d",  # held body, a held debtor's meeting is seen (provisional, after 3a 129): a come with an hour is kept by the body coming, whoever holds it, and a bring the other came for is marked met: this world takes no body, so only the name differs from 129
          "128": "4519094547959470e2bb10136bacf47a01a1216cf8272951c9df75d3e64ff8c3",  # refused-gift memory, a refused typed gift leaves its receiver what came of it (provisional, after aim_comes 127): this world types no line, so only the name differs from 127
          "126": "2c688451496845ffd34481df8766a159442a6ff3d5b16cf88b5b678dbf56f246",  # vow-past, a question about a coming that already happened asks no one to come (provisional, after part B 125): contracts.vow_asked sets aside the clause of did/have/had you + a word for the coming (keyed on nothing; worlds whose player asks such a question differ where a villager answers it); this world has no contracts, so only the name differs from 125
          "125": "35009390a451ba788ca4d588dbbb4292832a159b0f2fc5f1946e207e81426632",  # part B, a give toward a debt pays it (provisional, after aim_on 124): a villager's own give of a good it owes the one it hands it to is paid toward that debt (keyed on nothing; worlds with contracts differ where a villager gives to one it owes): this world holds no contracts, so only the name differs from 123 (checked: with the name set back to 123 it hashes 123's)
          "121": "3eed7f42b7611bcd15263c791b2b8acd6ed14cd6f12c377dd74e80cdec32ff47",  # R3, slots anchored in the words (provisional, after mind-wants 120): a promise's place, day or hour is held only where the words carry it, and contractions read both ways in the vow-gate (keyed on nothing; worlds with `plans`, `plans_bring` or `twoway` differ): this world types no line, so only the name differs from 120 (checked: with the name set back to 120 it hashes 120's)
          "119": "b39821369ef19252974873f12a327052121d6c19846c5119462de41ce733e75d",  # vow-gate (provisional, after two-way step 1 118): a reply is read for a promise to come only where it answers a line of the player's that asks it to come or meet, holds nothing back and takes no message for someone else (keyed on nothing; worlds with `vows` differ): this world types no line, so only the name differs from 118 (checked: with the name set back to 118 it hashes 118's)
          "118": "92d86d5d0c92f3ee578691f7e03f02b1a95876f753cc7532e1cc938451ee042a",  # two-way promises step 1 (provisional, after turns-later 117): the player's own promise, read by interpret, is booked as a clause the body owes (talk key `twoway`, off by default); this world types no line, so only the name differs from 117 (checked: with the name set back to 117 it hashes 117's)
          "120": "39870ab3b110eac5c4e57cb1ed39bd41b4e555d73d53aefe0ddbb4a154dacaf2",  # mind-wants (provisional, after vow-gate 119): a living villager's own turns come only from what it holds, and it keeps intentions until done or dropped (living triggers `wants`, off by default); this world has no living stake, so only the name differs from 119 (checked: with the name set back to 119 it hashes 119's)
          "127": "be35ac28e5e5a45b1abd616cde884c370ff9d6f246982598f9aa73288b5730d9",  # aim_comes, an intention about a promise to come ends once that promise is over (provisional, after vow-past 126): the living stake's row `aim_comes`, on aim_on's key (off by default); this world has no living stake, so only the name differs from 125
          "129": "be3c37e208324d83bb0e931275ab53b7442f995255e748e863d7f891162b772a",  # 3a, each own act once under its own day (provisional, after refused-gift 128): the `memory` stake's row `today` (off by default); this world has no memory stake, so only the name differs from 128
          "124": "655309e90e6c8269392e9979ca55b5afe771193f4d20f8929ee75c8020ef7c25",  # aim_on, an intention ends once the debt it is about is clear (provisional, after remembered days 123): the living stake's row `aim_on` (off by default); this world has no living stake, so only the name differs from 123 (checked: with the name set back to 123 it hashes 123's)
          "123": "a28f7694bb04a50991b2d3d0b2acbb60d4f02a081e99fc1e42293fcba82594de",  # remembered days named relative to now (provisional, after Phase 4 step 1 122): the stake `memory` {"days": 1} (off by default); this world has no `memory` stake, so only the name differs from 122 (checked: with the name set back to 122 it hashes 122's)
          "122": "e373cd7e997fe947bb7cc741a8f29618c8683f43c6b5d15496e4c306b2efc2b7",  # Phase 4 step 1, promises kept or broken from a cause (provisional, after R3 121): the contracts key `cause` (off by default); this world has no contracts, so only the name differs from 121 (checked: with the name set back to 121 it hashes 121's)
          "96": "8759f797d400865bf3ff30f0a1849b7758ca60c47a1229f7ace542e2352ffb7c",  # make work real, step 2 (provisional): sources and timed work (`work` in the goods stake, off by default): this world (no goods) differs from 95 only by the name
          "93": "c57e8747fb030c076a1961304837db77804917fa505a482c704fc72bd20fd7e6",  # economy-1 step 3a, the player's side (acts at the goods stall; one rule for what the stall pays): this world (no goods) differs from 92 by the engine name alone
          "92": "07e6ed817d012635e7d95e4bd1f616d42ce516ff31f6eff6153d85b989f1479e",  # economy-1 step 3a, the goods stall (`stall` in the goods stake, off by default): this world (no goods) differs from 91 by the engine name alone
          "91": "edbc40a981df4414a927331cc5f0ee3d8d58679abff12cac5b2dbb3c86cfc4c3",  # settle-come: a `settle` no longer makes good a missed meeting; this world (no contracts) differs from 90 by the engine name alone (checked: with the name set back to 90 it hashes 90's)
          "90": "a02e9df6e8132c08812c2a9e63b5e084cc60aca5f404a46701cd866680743ef3",  # plans-2b, bring and fetch (plans_bring, off by default): this world (no contracts) differs from 89 by the engine name alone (checked: with the name set back to 89 it hashes 89's). Only worlds without `plans` do: a plans world, so every --sandbox world, also moves by own_acts' hour line (Review of #192, F3; Steering 2026-12-09 08:15Z).
          "89": "3ad298358756878e45bd3a10c6627067a09b1562f18c33a96ecf72e170e33598",  # own-promises-2, after economy-1 step 2a: every unmended broken word is read from the events, any number a pair; this world (no contracts) differs from 88 by the engine name alone
          "88": "5d9801f8a3925b918b0d8dc6b6704b4edbc24c237b636a91c87365a48c20dcae",  # economy-1 step 2a (the player's side of goods; provisional 88): this world (no goods) differs from 87 by the engine name alone
          "87": "2411cc25c8f9a7fa264696f92c1b381aaa33caf71daa564b8036ba0626abaf46",  # economy-1 step 1 (the goods stake, off by default): this world (no goods) differs from 86 by the engine name alone
          "86": "500a7683e49451bad47e0825a41647c97a92a29ec25c64971acf3482e7f0765d"}  # plans-2a, the player's half of a meeting (plans_mine, off by default): this world (no contracts) differs from 85 by the engine name alone. Before, 85:  # plan-hours + plans-1c, after plans-1b: a planned time of day is held in the villager's own day, a place only when the words name it, and the day is today unless the words say otherwise; this world (no contracts) differs from 84 by the engine name alone


def test_log_changes_bump_the_engine_version():
    s = run(StubMind(), agents=20, days=2, seed=3, player=FIRE)
    digest = hashlib.sha256("".join(e.to_json() + "\n" for e in s.events).encode()).hexdigest()
    assert GOLDEN.get(ENGINE_VERSION) == digest, f"engine {ENGINE_VERSION} log hash is now {digest}"


# Same scripted world as live Core v2. Each pin covers log bytes, the ordered prompt hashes and final state.
GOLDEN_CORE_V2 = {
    "136": {
        "core-v2": ("2f79ae2ac0b49527572ce90df46ce37359b8ca95d0f001a22dd571b32e4dfca4",
                    "7b6b76662d4bc95c482a4fe3fe4e503663542d938cf8df398c1e0f9565376ca2",
                    "4ce5b6f09fde7f41e0a6aedce10d00fb344e0a15cd23ad1873286d1392e026fe"),
    },
    "137": {
        "core-v2": ("a669eba570a38a82dd76d17966ec90f03662f205f8d1c0bbafd4253525dd0c9b",
                    "7b6b76662d4bc95c482a4fe3fe4e503663542d938cf8df398c1e0f9565376ca2",
                    "4ce5b6f09fde7f41e0a6aedce10d00fb344e0a15cd23ad1873286d1392e026fe"),
        "core-v2+records": ("88c751f5aa269b438a9644827556b651253a6ee3de8d7f4d434044a80b87b58b",
                            "f690f8be5593ee83cb4429a088244070ad2d2b71d1eadaaa7979257f75cb21ab",
                            "f317fedaea26d440f99671186f498896748c87c25b24ef52f26b0eb5a2c6d4ec"),
    },
    "138": {
        "core-v2": ("983913e2d48089d9cfb1e5b9ad41b9d76c8a57abec6861746a88f9fa0eaef917",
                    "7b6b76662d4bc95c482a4fe3fe4e503663542d938cf8df398c1e0f9565376ca2",
                    "4ce5b6f09fde7f41e0a6aedce10d00fb344e0a15cd23ad1873286d1392e026fe"),
        "core-v2+records": ("b66464ecb5d316df7368faf7fd3aee3b8a5e26a6e1c3aec3cff3d15f2cc0869d",
                            "f690f8be5593ee83cb4429a088244070ad2d2b71d1eadaaa7979257f75cb21ab",
                            "f317fedaea26d440f99671186f498896748c87c25b24ef52f26b0eb5a2c6d4ec"),
    },
    "139": {
        "core-v2": ("bb1a6d51d23b7bb0c5df915e10aa01493593a8fed6b60940ec3348a1425b4655",
                    "7b6b76662d4bc95c482a4fe3fe4e503663542d938cf8df398c1e0f9565376ca2",
                    "4ce5b6f09fde7f41e0a6aedce10d00fb344e0a15cd23ad1873286d1392e026fe"),
        "core-v2+records": ("877f58b9af7199243c28e51a0207ed5f74762f462df990981ed6c2923ab45b30",
                            "f690f8be5593ee83cb4429a088244070ad2d2b71d1eadaaa7979257f75cb21ab",
                            "f317fedaea26d440f99671186f498896748c87c25b24ef52f26b0eb5a2c6d4ec"),
    },
    "140": {
        "core-v2": ("b6698524c7f541712ed209634b7fe71c8dbb7c63d89ec2f7c055c8c047fe5014",
                    "0f02bfa5e65d7d174c4922042610b6ab0e74ad0aad889ef2cbfb99c926670525",
                    "4ce5b6f09fde7f41e0a6aedce10d00fb344e0a15cd23ad1873286d1392e026fe"),
        "core-v2+records": ("55c61a77ed0a0183c52f4024bb06ea3f32603196468458461045e4cdeb92dee7",
                            "7ac00ac79c7563ef01e8242f8d54533df4a746effcf55e95599b5c3496c93a7e",
                            "f317fedaea26d440f99671186f498896748c87c25b24ef52f26b0eb5a2c6d4ec"),
    },
    "141": {
        "core-v2": ("3435ddf3a149051d69ef410aeccc47d7b5de644e004ab0ff16f2987aabf88a0f",
                    "0f02bfa5e65d7d174c4922042610b6ab0e74ad0aad889ef2cbfb99c926670525",
                    "4ce5b6f09fde7f41e0a6aedce10d00fb344e0a15cd23ad1873286d1392e026fe"),
        "core-v2+records": ("e4e3f42fee5dd504a16f7456a9332d22c4d6d856381f32c2992f3cbaf802aab8",
                            "7ac00ac79c7563ef01e8242f8d54533df4a746effcf55e95599b5c3496c93a7e",
                            "f317fedaea26d440f99671186f498896748c87c25b24ef52f26b0eb5a2c6d4ec"),
    },
    "142": {
        "core-v2": ("8737159c1b1031e1134922727abf499513747c02ca622794531774b1c3ba614c",
                    "076a28935c5b9b8a3401e7bef6e68686f97c754760d598299cadf25bda56e622",
                    "e0324dbb4ad4bd916095b9d82a72b12dc5223e24235fd8d375f8109a55119094"),
        "core-v2+records": ("00aa7cee297e5bf804b2ba05072e802a07955aa60398b697daf4b3c62825d336",
                            "5ba201fcb168d779a50fd7e63be3052b3e0eb2a49f98bf511e63953354d20e34",
                            "a9de7acecbb5e4bbb5e96b3dc7d40782ef443ad878c7bb50efa08cdc9164488d"),
    },
    "143": {
        "core-v2": ("ae3f0c9b5abdc8af7b7a6642933010f620742b3890b59c587a97b6c76e062566",
                    "7fb4a2604c01408a00441d3b93b10c1e9cfe1f93d47d4583c4258eef6186d143",
                    "4c2cc5dcbf13085d87e02f6e027759333b7a00ead25fe5e6e77c1c2d7bff0c7b"),
        "core-v2+records": ("6e848cf324039b0fbc628d956c1dd5c9ca5b083b16f2d3d2841ca080dff07bb4",
                            "01eca7c6807a369bd6382853c1f4de6951b433aed99a0c14c80e62c8bfa1dbee",
                            "3202a5d11a6edb2adb280286e8079c9682bddea6326849f0ee9f06872ce6a607"),
        "core-v2:no-declare": ("a7772fa4ffc2b714d9677e020e6d5753439d66d8ad9cc46ff81db8e42dfbe4bd",
                               "2c08d2339b3db117caba21aea18a0957f8f571ba51f8fee65290fdca56f226e4",
                               "0b5ab5a18cd3e6d6dab8cf2696c3e6d0c66d734680369f5d38751ca15d126ddb"),
        "core-v2+records:no-declare": ("fbc4fb030aa6f85f7de4ed6a42779bef55e5f8e68485de4e733cc2e529b7a71b",
                                       "a85a17f9a0b4090f0e8df5b46d86930473dd41f5a859903e658c3707e1bb1434",
                                       "9381ad73ed59bef744bed282b8d083f1773c55028c5ae315fff837ca6566224d"),
    },
    "144": {
        "core-v2": ("6ceeb9ed585354e92c756d7f6eec0f95d14dc2e802343753f8cce84e61398678",
                    "d0c61a2e64efc0846dc80b8f59040415cef6fac931a778acd4710767dc62ab9b",
                    "4c2cc5dcbf13085d87e02f6e027759333b7a00ead25fe5e6e77c1c2d7bff0c7b"),
        "core-v2+records": ("b46d422ddf9c1de0384d28799b1eb40fbec4f85ae1e8d9340878a66a39a827d2",
                            "022b8cd787a3101083f80b807f2b2850ca8875c8218fe0299a3637be9b88dc2a",
                            "3202a5d11a6edb2adb280286e8079c9682bddea6326849f0ee9f06872ce6a607"),
        "core-v2:no-declare": ("4fa062cdb9aa9fb163dcece04fb90397c05804f2d7ebf5ed6930f2e4ef0de0f6",
                               "f0aa2a2312fc51e943a3b6a184dde49b2795e60292ece953dfab877b10152fb9",
                               "0b5ab5a18cd3e6d6dab8cf2696c3e6d0c66d734680369f5d38751ca15d126ddb"),
        "core-v2+records:no-declare": ("cec2729db79515bcc72ef3e2e6f2fbbafb5164257ce3420e4169e14c88f63de6",
                                       "6da1635dd1fd8608547461d68a8ffc244ba356b79adb41d591e56507bd8bdfe6",
                                       "9381ad73ed59bef744bed282b8d083f1773c55028c5ae315fff837ca6566224d"),
    },
    "145": {
        "core-v2": ("c7f1ea0fc325cb8aaa58dc8931abc4715d77b2c70f9a82c49847fdd68af87c00",
                    "410163c5da0b496b5d649c9f6350db546b0368c938712b9f77d7229315c0a98e",
                    "4c2cc5dcbf13085d87e02f6e027759333b7a00ead25fe5e6e77c1c2d7bff0c7b"),
        "core-v2+records": ("d0cca560bf7df710ad9ae8d770cbadd71358b4055685fdfb6cb496ada3f31129",
                            "20548dab530eee459ccc94e2b1a1a420bf1718fdaad57d8261f08919cb6de195",
                            "3202a5d11a6edb2adb280286e8079c9682bddea6326849f0ee9f06872ce6a607"),
        "core-v2:no-declare": ("27309783fe6f90bbf3417d788fa09473038265cc7a18d99972ba10c42e6065a1",
                               "0b9e5ea4891b1b1fca4d5e6e170660afee318e7af4752db0ea7d19dcaf7fadfa",
                               "0b5ab5a18cd3e6d6dab8cf2696c3e6d0c66d734680369f5d38751ca15d126ddb"),
        "core-v2+records:no-declare": ("4fad423fb8529bfcdf87bec94ffa562e9f6caa75d1bd1fc58c88a79b82c5f313",
                                       "854037995e271e85670c7d6540aa66b2a5242da2a21eb5cfac76095c0bcf3b9d",
                                       "9381ad73ed59bef744bed282b8d083f1773c55028c5ae315fff837ca6566224d"),
    },
    "146": {
        "core-v2": ("0eee7a005e804cecd319490b5ae7f14fea273acaef8f8e904e936beefffe2f43",
                    "4b50857b54bcba55612a34676dad85b99b3757d67372f18fe35f19c014e8763b",
                    "d1f303010c46ea546bd11c6caf98dacbc6d2839d741f1785a81a60a0a6be0452"),
        "core-v2+records": ("b8cc9e425a94ab4b970637fdb2d2dcef7e2186329ae17a7751eed2ca09a76f74",
                            "9997f00328375fee833869a84726d6815cd453b09e98958679139cd3434e029d",
                            "ee8dbaec0cc157cc57b91041498431167afde24af58e2caaff67ca21f16eca08"),
        "core-v2:no-declare": ("187b121040462dcac74d8c7c8c708c4fc16245f53eb87bad011502cd7c09eb4f",
                               "53f1229b7f4a2288605816a3d677e60918a7a7c1567f9088468ee882eba638ab",
                               "25e087b5918c3059e1bb93e28c915b698186d1eb5fa507c12984fa2b1f53ae8e"),
        "core-v2+records:no-declare": ("88b4ff031395c8f5b8ed35e9c4f31ab1e74eaae2dec6644aa0897948c8ee531a",
                                       "43a7043bf850eb886d0e0ad02a1aa51916b426d7b8b50fd7f515208f956969b2",
                                       "2c399bd2161f13f90211b9e52f9cba5c8b3f586e3c65e00e6f89f5e69c3a6e9d"),
    },
    "147": {
        "core-v2": ("7ea91cb29a914ec72c6dbdb99f2dacfadd6b848389c5a57e0dbade4ac9d3822f",
                    "cb2fa0b75909a220849487065a028f209d0b097f66ef661267d3de415f835666",
                    "d1f303010c46ea546bd11c6caf98dacbc6d2839d741f1785a81a60a0a6be0452"),
        "core-v2+records": ("8f23c98b99655437615484e94cf5e9275ea9c553d9b80d12edcd13e5ee7b6fbd",
                            "bf2647d6afe35a99ee9455c2f2ba46fe3b4a637b95c5ade887e801049b08a493",
                            "ee8dbaec0cc157cc57b91041498431167afde24af58e2caaff67ca21f16eca08"),
        "core-v2:no-declare": ("c9733a3a8876cbac5ebbbbfe18496fad8ca0674390a8281c44610d96758066ef",
                               "a187f6ba94e198b5db7ba2f20f60ef593ed9473a0c2155947b87fe23aca1bb6d",
                               "25e087b5918c3059e1bb93e28c915b698186d1eb5fa507c12984fa2b1f53ae8e"),
        "core-v2+records:no-declare": ("c965c0e8c2cb54847b623031fe1dc48ac3783df94cce5c66b273d9c869852e98",
                                       "674666c6b3dc9cab52a641879ccde6857cdc79d9adc06239629224d5ab65c2d9",
                                       "2c399bd2161f13f90211b9e52f9cba5c8b3f586e3c65e00e6f89f5e69c3a6e9d"),
    },
    "148": {
        "core-v2": ("acda8ec81329f3856ed5371cc45132adbe3d6b4140fee894b2b2ba0ac1f12026",
                    "b95aaf01386187348f18a4dc5bdf6ab1ab31247aed1b0c1bba502b96673a71ec",
                    "d1f303010c46ea546bd11c6caf98dacbc6d2839d741f1785a81a60a0a6be0452"),
        "core-v2+records": ("69358123ff3852c4caaeabb21ed75c307958e0783ea2a15602988319c6082fdf",
                            "df7e0eaec95c915dc0762470efcc98fd18f79654ae68822433fe039df6b722af",
                            "ee8dbaec0cc157cc57b91041498431167afde24af58e2caaff67ca21f16eca08"),
        "core-v2:no-declare": ("2cc4c21475d5bc02ff66b0b63b00a723c90bfa14188d0f76fa0e48873a6341da",
                               "76eee06610225ec4c843aaae90a59c71882eb6faea2856dfc860c2c77651c4ce",
                               "25e087b5918c3059e1bb93e28c915b698186d1eb5fa507c12984fa2b1f53ae8e"),
        "core-v2+records:no-declare": ("cbddae76c0bd2cb34e3c03569a6c186e7df4ce5b025c11df9cd46198a0ae0030",
                                       "ffcfbb8082a28c1c33c8036718dfd38e35c3600e85000510c33d954804be7e7a",
                                       "2c399bd2161f13f90211b9e52f9cba5c8b3f586e3c65e00e6f89f5e69c3a6e9d"),
    },
    "149": {
        "core-v2": ("970c5e31cf2ab64f1a04721d6ae22234503cc44e7fa0c190be5cde54631ac39a",
                    "9722f947cbfec24e735f8b302a75f3fed9ce12acecb88316c15beace168570bc",
                    "852bcb7825af2fe08c6e9ed620f0faf98df9bb3e2b65dcb946597e5346336ded"),
        "core-v2+records": ("131733206ec208653cd542b61a76ae2977bd4fd50c2d6ee42027b7c064d12baa",
                            "66de79025250abf11db64fe921990d18ac8c5ba10fc0ea0a5f33dd5dca679a8e",
                            "21731d26e1b956c2e11c090b8dc550236e3d6078f2e6597516a23d6bdecc12a8"),
        "core-v2:no-declare": ("4193a14efd08d52e6ce57735c1cc2a2d4f1bc831bb2f01a0cde011320767a3fd",
                               "3cadc38895240ea521f6a8fd050c4fd6d6b22b1f90257cb76cacb7cc5d93f52c",
                               "c5190cf0543e4473145c66fdee3d429b86cc512247a04e9d0b1583f08cbe4755"),
        "core-v2+records:no-declare": ("f430edbba933d94df713565e837dbffcc7eadb919bdc18487cd3b99b7a37c58b",
                                       "e3081b8546c5ee8eee79070c40bb3eba1b64f2e951a716d81279ed3a77fab413",
                                       "ff1c478f0f0303c48ecee474d04ad7a9f69e39778af85406a906e1dc14e3a466"),
    },
    "150": {
        "core-v2": ("7d9971875e36e45fa7373f024f0a821082f20bb6d98e6267d3bde364b27cd3b9",
                    "572a9fe9c21b405783cb138672f5d74c320b05d2ec1d279111f3770257ce8c80",
                    "852bcb7825af2fe08c6e9ed620f0faf98df9bb3e2b65dcb946597e5346336ded"),
        "core-v2+records": ("606f8a58c3dc671d7eece022912a9797e97f66461fda28a18373a304ec05c6b1",
                            "bd6ee4f6b7421054c150f790ea0186248e8c5b4bf479d27e72cfc9732bca8c9f",
                            "21731d26e1b956c2e11c090b8dc550236e3d6078f2e6597516a23d6bdecc12a8"),
        "core-v2:no-declare": ("1db26a42fe24d1b309a2b121fe89e8c4fdda7783c24e07403ddbc358d5d58af4",
                               "94cdcc722f8ba541e579d56b41c5a35d291910d651078cfd1ca5cb1c10d3e58a",
                               "c5190cf0543e4473145c66fdee3d429b86cc512247a04e9d0b1583f08cbe4755"),
        "core-v2+records:no-declare": ("ae329f4f28a6b989825baea2d8b984946dab30d4485ba74f96d3eaebce141b34",
                                       "38bccf84bcea454adab33096be2d5f7da0a9c655a46da745e35404eae6b69069",
                                       "ff1c478f0f0303c48ecee474d04ad7a9f69e39778af85406a906e1dc14e3a466"),
    },
    "151": {
        "core-v2": ("3bbe37165a769687bd67ff84ebe7efbb5d4318a1446d884466fdedacf2b69183",
                    "8e083a3474577bae3bfe818151795c5163382f7045a1099b3b9bb8c7f961fb2b",
                    "1475968ad4f7f6dec8eca6392e7e2077a4f75cefa162c0e54fa7b7ef2ad261d9"),
        "core-v2+records": ("0f90b2aa09ed2ffa247695a389271ed20f2e9677bdaf65075140acd62c507263",
                            "b7614401e5e2b5121043891ded0f80ed0836a91f1df1939b5a1bbc083b91279e",
                            "cb20da4cbe432c8eef049ecabffb7d20593251c8b950fdffb183e8639e0a5ad3"),
        "core-v2:no-declare": ("07306732e363a85d546f384bf52d817145754fda9d19795f21e2d8473b3053f3",
                               "59672c708f8907067277e7b810d9f2e49a0c4e1ac68351ef7b2e8c2d4dae43d8",
                               "b50d609b6561fc1eeb0b52d5fb72b215c6e2f9135107e050ac8927137b4a8377"),
        "core-v2+records:no-declare": ("ae4914ab1f12f56fdd7d0dc32674ac783e06ee9ef4fa2387bb65a9e9b6ccd228",
                                       "36cc23f3547408b0b6e7578b8c2e086303fffdb86e3cc8fcc8ad14721f9ee819",
                                       "98d6a75e9bbb3ada7ed2fc906db441eb5410f97a54003f10e0272a9dc7feb4f8"),
    },
    "152": {
        "core-v2": ("96f01ea8843780ccc39296689308a010f1dcb58b68df84f2d48a883de27079b6",
                    "c9dd1afbc9610dccf1496cdb7d1f2a034a3897c1a2a74ac9df79e9681ee9d51f",
                    "777a113dc9dffa9ad82b1dea0d7d8ec815dd24aef736039fadb41291ee3a26bd"),
        "core-v2+records": ("41b9ef8cb98af67bc0cdb2099edab10f78740f6260d0e0ecda84113ff97466a6",
                            "3834b05d098fd836131bb2ed646ef09b1a2113107b2f42496bebc6388f6465ad",
                            "8571768a2835bcb1efdf918988865b1594568f0752a5bb13ff649622fbc05257"),
        "core-v2:no-declare": ("ce534552194269eae7c340783fb6f0416a872c797c87aa2ca581ce49a3098603",
                               "8d33653d9437f0431af6b4eb4705447d26d4024c8791e6869d828e25c36a9883",
                               "f3a3ea35034da25cb4547959c69e5a4611104b338cfef608c9ebbbb6edc99612"),
        "core-v2+records:no-declare": ("09cdbec7055a56c1dc4bd7ceb55a7987780d9df15f3baa8d1947291b81c15590",
                                       "9587ce18a1a3c3be1cd823bbafb27e4ba4c99ec9e66ac6bfddf3ad062784267b",
                                       "85e0e04d74a713a19484e8113bf6a33c4b688a6d6fde1d5eae752c7c483f0f78"),
    },
    "153": {
        "core-v2": ("1d1ef7f33940346b321911fc573973d604da9942be53c3cec23e4bd96eb71840",
                    "de92df5eee7783814b638e9ce71a04e15a45c90dad06beb3553d469137bcd8b0",
                    "777a113dc9dffa9ad82b1dea0d7d8ec815dd24aef736039fadb41291ee3a26bd"),
        "core-v2+records": ("e60193ac75185dd1176c2a921e5509806a326414172254b95f3ed404cc96b622",
                            "591cbe7de62f31a920fe5705e3f592f648b0238a642d13d7bef1704b01f85549",
                            "8571768a2835bcb1efdf918988865b1594568f0752a5bb13ff649622fbc05257"),
        "core-v2:no-declare": ("69374caff527c08a73eb9c01cb30169228028e424480fe614ce8832fa142abfa",
                               "cf0d64d983fae04302459634354e24c48cb5ee1f81d9834a0a04a6397f753b46",
                               "f3a3ea35034da25cb4547959c69e5a4611104b338cfef608c9ebbbb6edc99612"),
        "core-v2+records:no-declare": ("6b701c0ba588b8103a7e21a505c07c92279e226ac6a19e45a6badf977883db71",
                                       "283244ef50b399aac811eb5074a2e871d257fbc62c8639ec93863dd96b7465a4",
                                       "85e0e04d74a713a19484e8113bf6a33c4b688a6d6fde1d5eae752c7c483f0f78"),
    },
    "154": {
        "core-v2": ("bb857bef109e0c50ebb6032f4d0d1ee2b147df53412c0f54d4c624db28f68da7",
                    "9981b3cd0cc1ee5fda29c0c3aaeee969807902d49832d49d17f73aaeac97712c",
                    "112b1413648e5c6c039fc48df5a2607b7bb68decca5d434589ebc9555d787e34"),
        "core-v2+records": ("b694f8e93a5f178204a5b3eb432d13f62d05c3f622a0fe84cb099ae511c55b26",
                            "3ff28ba0dee85e1a1252201785ad3fa7810cb3dd6b024b83750da85528bd7c06",
                            "17b62396e65dab8a66dbe3e1afa986f1a2321aafd13eb50463ebcd2f305f0cb5"),
        "core-v2:no-declare": ("dd0b01fed70ef4c451b07bfb3a56204e590d9cd1166e4fbc09adb1e1c198493c",
                               "391a5c845e70995a92f58dfcfd0bb75cd5b7379d9c3ac429914215836b5708d4",
                               "8897c11176d5fcc1970af8f02d01086b75ce0224e0ad7947d026cdff8763620f"),
        "core-v2+records:no-declare": ("4e74a6f56706f7498e5e29f719e742b3fa21d07b4a4a064516c670ded68210e4",
                                       "e2f881b9f383f655bc384010c2616a453a2be0d4b5ff49bb63ca2cafa4705a68",
                                       "5c94475f4db101a475701690e8717c04cc3692473e6d94303b3e6d83b5f69f17"),
    },
    "155": {
        "core-v2": ("b94e5701b75d20d4d6229796ba050c111206ab2741a9e7b83eae65b3fdef7f79",
                    "ebe7160ced12e1588a818462446c9f26b4570dc215a8a710d28fbfbd3a2adb86",
                    "d00b130c95a56aabe1b4e04c9db936571f378412b4fff82943de573dd8405db3"),
        "core-v2+records": ("01f85a538f9faccdc68fcdd372317c9894dd245d6605a4ec7ef9308bfa515b36",
                            "4bdda4f00f3041f9fef11997d6dbe3d1fab1a0305a0ed608bfdf93afe1a72880",
                            "3ab6616d6711b8f321d73ff0b827f4fc2f7eb3ad5c1de5743fb3c16e8a9616ba"),
        "core-v2:no-declare": ("ea55e8f989e799b2d78fc87f7cd55533f0f1f807103cec9fea135e2e2d19871b",
                               "8ef89f216b74b5623e289c4f66d23fbec9c7f4262cf497af20342bbdd1efab22",
                               "8395ce341a68b79a58d0e358d006b6eedc9fedfba1af3b64928f436b7831a419"),
        "core-v2+records:no-declare": ("e437ab9ecae927bbf9a270d87b4c8df6c2e2eeffa9cb743e0e465ed6a2dbbfb0",
                                       "e1d9a92e59a56129d8cb5fbef68ac2559ca4ce583642c207289086ea4f64c15c",
                                       "8caddc1ac8904d6cdd9597e527263b4548c7b52f1a2842a98be18516652a552d"),
    },
    "156": {  # (checked: with every 156 seam off, conftest `no_engine_156`, each of these hashes 155's, name set back)
        "core-v2": ("db58fb4de4040189e184732bdec379b0ff2ab8db4d91939ce8d0a197868790b1",
                    "e7c0bdf131b19a7657ac5b84f6f213b219fb1816e820f3c0aaf769457216087a",
                    "9e13056cc2219b8b3cf4bb20475f26cd4b961f3bc80bebd7752a0eb46d170063"),
        "core-v2+records": ("d7f7cc7d6dd3b23bc177ae543210e97f7eb6b0835c413cde41e2d63ee9eb8bc5",
                            "b8c5973f2d9eee3eafc6f610cc7a33c54b5f9c59cd2a8fe63f422102db3bb149",
                            "35e93c3e8616dd0f2ab0c4290f19d7c0bdb89437ff7e8dfc26c60896242a8fb8"),
        "core-v2:no-declare": ("604479a42ab8cbfe17a1c4ef4cf04f80aaee84c8fed5d3e16acd97c70c2ffb65",
                               "aa93e25b9c680e8a4c314311fd0b3c0984c0d4a0d9b67cccf4a4688bdf4bd8d7",
                               "dd29d4cf2faf162cbf75acd636cb9e8dacaa70c0c032661572e99f893bb857db"),
        "core-v2+records:no-declare": ("d99509b7101b6e72eea77ddf4d3b25e2a655928b18ac129573cfd32bf071718c",
                                       "9cf5532e599e993458964ba09c8172195837001290775fd81755efb94bf8e29d",
                                       "1eb661b2560f55ecf1ebb721f2326569606c8e4bed59631b2e48b1d5ee41c28c"),
    },
    "157": {  # (checked: with every 157 seam off, conftest `no_engine_157`, each of these hashes 156's, name set back)
        "core-v2": ("e7317efa948751d35d3ba26a742639fe67de78d6b23d118f49b5b0212b9f3372",
                    "b443ad130417de61b1a19f29491821400ac94d8c165fc5d720986dc41318e120",
                    "e671b0dbd11f58dbc5af57fe88b1264e0434aeb2c14083df40d9e7c6c18824bc"),
        "core-v2+records": ("aa42d8884703710a040685d1f9cdf2e47093bc32918e5df08585000765de7200",
                            "e913bfc6fcc74515aeafdd4543e54deed2a2a785432b0b6f60a1f56957b08cd1",
                            "e9bbfe49a48e6631f6a02feb8ad2d37ded43a71cfcb78f1c629a812030839926"),
        "core-v2:no-declare": ("e06aabf5f0e696891fdbd4c76b11690e13e8201fbeca9b60087c3acc4f8c2fe0",
                               "1f6d2570496cdda0b0c7a4d7b43601ff69666eaf96fea65ef809dcf50882ce5b",
                               "caeb41299970eddb2951bdb1d8444fa4651440999e64aef95a2f142d4c9922bb"),
        "core-v2+records:no-declare": ("d90a1c4a66850759ae418fe72fd6e25f64856d65184bfc0f7018dabef9ea8379",
                                       "6a6de716d70f5551154ff3a35d6d1914d9ba2ce35db1ad5517488a38fac5af1a",
                                       "ea60115804afd416ba9e980cd9ccb162757b3c06e008720d9ed73db800f2ad71"),
    },
    # (checked: with every 158 seam off, conftest `no_engine_158`, each of these hashes 157's, name set back; with the
    # seams on, sim_voice.HEARD_EARLIER's heard-again prompts move the logs and the prompt chains, never the state)
    "158": {
        "core-v2": ("4d63fc44d3083475671a28ccfcdaeb49769e4ed7e7ae6b8e76deefa28b4f37ad",
                    "844b3de7456aad811046c98c5c1888d695457a0dca4a422a547145be0d52b112",
                    "e671b0dbd11f58dbc5af57fe88b1264e0434aeb2c14083df40d9e7c6c18824bc"),
        "core-v2+records": ("48fc614f2f99661b92a57e50d41283b8c3e4c0ac5465773f1154c09cbd7fdc3e",
                            "63613e61aaffd8c3d2168cb0e0e43582f080fd95aa91a730fb558039113b4c3f",
                            "e9bbfe49a48e6631f6a02feb8ad2d37ded43a71cfcb78f1c629a812030839926"),
        "core-v2:no-declare": ("bb0590f73a0ae2ec49405430afcd44caade9e3d4fab49da1a28282d3b3689f7f",
                               "135830b3ac5bfa8d44487c43e8184f49d47cb09c20532ed82f84067857daa024",
                               "caeb41299970eddb2951bdb1d8444fa4651440999e64aef95a2f142d4c9922bb"),
        "core-v2+records:no-declare": ("7b5de76b6392886dadd6e55293104f7c20337d10a7aae7270b9f5e9246a41e13",
                                       "fa2b51270beb8a5271664aadd1cedeefcec99108420644bc18880d73023930ee",
                                       "ea60115804afd416ba9e980cd9ccb162757b3c06e008720d9ed73db800f2ad71"),
    },
}
# Engine 157: the same scripted world with the three keys (civic, standing, market commission) on, as a new world asks
# for them (persist.start records them in genesis); pinned from 157 on, the keys having no world before it
GOLDEN_KEYED = {
    "157": {
        "core-v2+civic+standing+market": ("bdc382d9f1786cf5eea62530daf9fd6ab538175e59f310ac6d19d1ca1af6a965",
                                          "5a2fa87e1ede76c94c350eecb842f846a8131cdcf5a9a39f2dfaacc9c37b2ea1",
                                          "2318c35d58998e02e2592df99104914a8951754f4fbc4b0ec9f6284ca0e49ab5"),
    },
    "158": {  # (checked: with every 158 seam off, conftest `no_engine_158`, it hashes 157's, name set back)
        "core-v2+civic+standing+market": ("8862fe74313aa94c06345cbc62961afcb28e33259ffd0f5f8609ee064b09b168",
                                          "d3c5f2808fa1c1df4788f0522b52fb48466480d5ef41ef88f8ab1ff14efe5aef",
                                          "2318c35d58998e02e2592df99104914a8951754f4fbc4b0ec9f6284ca0e49ab5"),
    },
}
FLOORS = dict(contract=4, kept=3, breach=2, mended=1, ask=3, unheld=1, said=9, reply=10, deal=1, fire=1)


def scripted_core(path, monkeypatch, records=False, crash=False, workers=1, declare=True, **keys):
    """`keys`: Engine 157's world flags (civic, standing, market_commission), as core_v2_stakes takes them."""
    from asiimov import live, persist
    from test_core_v2_unified import Script, population, script

    monkeypatch.setattr(persist, "generate_population", population)
    return persist.start(str(path), 1, 25, Script(crash=crash), "id", script(), workers=workers, days=3,
                         **live.core_v2_stakes(memory_records=records, talk_declare=declare, **keys))


@pytest.mark.parametrize("name", ["core-v2", "core-v2+records"])
@pytest.mark.parametrize("declare", [True, False])
def test_core_v2_log_changes_bump_the_engine_version(tmp_path, monkeypatch, name, declare):
    if not declare:
        from test_core_v2_unified import DAY, LINES
        monkeypatch.setitem(LINES, DAY + 93, (9, "Yes.", None))
    world = scripted_core(tmp_path, monkeypatch, records=name == "core-v2+records", declare=declare)
    world.advance(3 * TICKS_PER_DAY)
    world.finish()
    events = world.sim.events
    log = (tmp_path / "events.jsonl").read_bytes()
    chain = "\n".join(e.mind["prompt_hash"] for e in events if e.mind).encode()
    key = name if declare else f"{name}:no-declare"
    got = log_digest_as(log, ENGINE_VERSION), hashlib.sha256(chain).hexdigest(), world.sim.state_hash()
    assert events[0].data["engine"] == ENGINE_VERSION
    assert GOLDEN_CORE_V2.get(ENGINE_VERSION, {}).get(key) == got, f"{key} on {ENGINE_VERSION} is now {got}"
    counts = Counter(e.kind for e in events)
    assert all(counts[k] >= n for k, n in FLOORS.items()), counts


def test_keyed_core_v2_log_changes_bump_the_engine_version(tmp_path, monkeypatch):
    """Engine 157: the scripted core-v2 world with the keys civic, standing and market commission, which genesis
    records: its log, its prompts and its final state are pinned as the unkeyed world's are, the keys are at work in
    it (the chest's upkeep is spent as upkeep, a word kept is heard of as a `kept:` belief, no trader's wage is
    minted), its ledgers balance every tick under the Checker (checked when pinned), and its log replays."""
    from asiimov.events import read_jsonl
    from asiimov.replay import replay
    world = scripted_core(tmp_path, monkeypatch, civic=True, standing=True, market_commission=True)
    world.advance(3 * TICKS_PER_DAY)
    world.finish()
    events = world.sim.events
    stakes = events[0].data["population"]["stakes"]
    assert {"civic", "standing", "market"} <= set(stakes)
    log = (tmp_path / "events.jsonl").read_bytes()
    chain = "\n".join(e.mind["prompt_hash"] for e in events if e.mind).encode()
    key = "core-v2+civic+standing+market"
    got = log_digest_as(log, ENGINE_VERSION), hashlib.sha256(chain).hexdigest(), world.sim.state_hash()
    assert events[0].data["engine"] == ENGINE_VERSION
    assert GOLDEN_KEYED.get(ENGINE_VERSION, {}).get(key) == got, f"{key} on {ENGINE_VERSION} is now {got}"
    counts = Counter(e.kind for e in events)
    assert all(counts[k] >= n for k, n in FLOORS.items()), counts
    roles = [a["role"] for a in world.sim.state["agents"]]
    assert any(e.kind == "chest_spent" and e.data.get("for") == "upkeep" for e in events)  # civic (K1)
    assert any(k.startswith("kept:") for a in world.sim.state["agents"] for k in a["beliefs"])  # standing (K2)
    assert "trader" in roles and not any(e.kind == "produce" and "coin" in e.data and roles[e.actor] == "trader"
                                         for e in events)  # market (K3): no trader's wage
    assert replay(read_jsonl(str(tmp_path / "events.jsonl"))).state_hash() == world.sim.state_hash()
