"""Replay viewer (asiimov/viewer.py): who-is-where read from the log matches the world, tick by tick.

The viewer never replays; it reads places from wake, activity and sleep events. That is only right if
every place change is emitted (AGENTS.md: no silent state edits), so this checks it against the live sim.
"""
import gzip
import json
import os
import shutil
import subprocess

import pytest

from asiimov.minds import StubMind
from asiimov.sim import TICKS_PER_DAY, Sim
from asiimov.viewer import build, main, moves, read_log, render

FIRE = {TICKS_PER_DAY + 60: [{"kind": "fire", "family": 2}]}


@pytest.fixture(scope="module")
def world():
    """A 30-agent, 3-day stub world with a fire, and each villager's (place, activity) after every tick."""
    sim = Sim(7, 30, StubMind())
    truth = []
    for tick in range(3 * TICKS_PER_DAY):
        sim.step(FIRE.get(tick, []))
        truth.append([(a["place"], a["activity"]) for a in sim.state["agents"]])
    sim.finish()
    return [json.loads(e.to_json()) for e in sim.events], truth


def at(m, tick):
    return next(x for x in reversed(m) if x[0] <= tick)[1:3]


def test_places_and_activities_from_the_log_match_the_world_every_tick(world):
    events, truth = world
    mv = moves(events)
    for tick, row in enumerate(truth):
        for aid, (place, activity) in enumerate(row):
            assert at(mv[aid], tick) == [place, activity], (tick, aid)
    # the check covered the cases that matter: visits to a person, the public places, and sleep at home
    seen = {(p, a) for row in truth for p, a in row}
    assert "visit" in {a for _, a in seen} and "sleep" in {a for _, a in seen}
    assert {"market", "field", "plaza", None} <= {p for p, _ in seen}  # None: walking


def test_page_embeds_the_log_and_cant_be_broken_by_text_in_it(world):
    events, _ = world
    events = json.loads(json.dumps(events))
    m = next(e for e in events if e["origin"] == "mind")
    m["mind"]["raw_output"] = '{"reason":"</script><script>alert(1)</script>"}'
    html = render(build(events, "test"))
    assert html.count("</script>") == html.count("<script")  # the mind's text didn't close a tag
    blob = html.split('<script id="view" type="application/json">', 1)[1].split("</script>", 1)[0]
    view = json.loads(blob)
    assert len(view["events"]) == len(events) and view["complete"] and view["end_tick"] == 3 * TICKS_PER_DAY
    assert "population" not in view["events"][0][5]  # carried once, as view["agents"]


def test_a_cut_off_gzipped_log_still_opens(world, tmp_path):
    events, _ = world
    lines = [json.dumps(e) for e in events[:-1]]  # no end event, as when a run crashed
    path = tmp_path / "events.jsonl.gz"
    with gzip.open(path, "wt") as f:
        f.write("\n".join(lines) + "\n" + lines[-1][:40])  # and a half-written last line
    got, bad = read_log(str(tmp_path))
    assert bad == 1 and len(got) == len(events) - 1
    main([str(path), "--out", str(tmp_path / "v.html")])
    assert "application/json" in (tmp_path / "v.html").read_text()
    view = build(got, "x", bad)
    assert not view["complete"] and view["end_tick"] == got[-1]["tick"] + 1


# Mind outputs the engine would reject are still recorded verbatim, and the page reads raw_output, so it must
# survive any shape (PR #24 review: an <img onerror> in a plan's start_h ran script; a string "then" or "core"
# threw and blanked every pane listing it).
HOSTILE = {
    "mind_plan": '{"plan":[{"activity":"work","start_h":"<img src=x onerror=window.pwned=1>","end_h":9},"x",null]}',
    "mind_deliberate": '{"action":"<img src=x onerror=window.pwned=2>","target":"0","then":"shop","goal":{"a":1},"reason":7}',
    "mind_reflect": '{"core":"<img src=x onerror=window.pwned=3>","summary":["<b>x</b>"]}',
}
BROWSER = """
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage(); const errs = [];
  p.on('pageerror', e => errs.push(String(e)));
  await p.goto('file://' + process.argv[2]);
  await p.click('.tabs button[data-tab="feed"]'); await p.selectOption('#win', {index: 3});
  const rows = await p.locator('#pane .ev').count();
  await p.locator('#pane .ev').first().click();
  await p.evaluate(a => { S.agent = a; S.tab = "agent"; drawPane(); }, +process.argv[3]);
  await p.waitForTimeout(200);
  console.log(JSON.stringify({rows, errs, pwned: await p.evaluate(() => window.pwned || null),
    imgs: await p.locator('#pane img').count(), timeline: await p.locator('#tl .ev').count()}));
  await b.close();
})();
"""


def test_hostile_mind_output_is_shown_as_text_and_breaks_no_pane(world, tmp_path):
    node = shutil.which("node")
    root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip() if node else ""
    if not node or not os.path.isdir(f"{root}/playwright"):
        pytest.skip("needs node and a global playwright (not installed in CI)")
    events = json.loads(json.dumps(world[0]))
    for kind, raw in HOSTILE.items():  # the first output of each kind
        hit = next(e for e in events if e["kind"] == kind)
        hit["mind"]["raw_output"] = raw
    page, script = tmp_path / "v.html", tmp_path / "check.js"
    page.write_text(render(build(events, "hostile")))
    script.write_text(BROWSER)
    out = subprocess.run([node, str(script), str(page), str(hit["actor"])], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "NODE_PATH": root})
    assert out.stdout.strip(), out.stderr[-2000:]  # the page broke before the checks could run
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got["errs"] == [] and got["pwned"] is None and got["imgs"] == 0, got
    assert got["rows"] > 100 and got["timeline"] > 0, got


def test_a_gzip_cut_off_mid_stream_still_opens(world, tmp_path):
    """A .gz copied while it was written stops mid-stream (no gzip trailer): the whole lines before the cut are read,
    the cut is counted once, and the page is written."""
    events, _ = world
    path = tmp_path / "events.jsonl.gz"
    path.write_bytes(gzip.compress("".join(json.dumps(e) + "\n" for e in events).encode())[:-200])
    got, bad = read_log(str(path))
    assert bad == 1 and 0 < len(got) < len(events) and got == events[:len(got)]
    main([str(tmp_path), "--out", str(tmp_path / "v.html")])
    view = build(got, "cut", bad)
    assert not view["complete"] and view["skipped_lines"] == 1


# ---------------------------------------------------------------------- Engines 155-157 in the page
# The page's own script, run under node with a stub DOM: what each event says, who it is on the timeline of, which
# filter holds it, and what the villager, feed and event panes draw. node is on GitHub's ubuntu runners; without it
# these skip, as the playwright check above does.
PAGE_JS = r"""
const fs = require("fs"), vm = require("vm");
const [page, probePath] = process.argv.slice(2);
const html = fs.readFileSync(page, "utf8"), probe = JSON.parse(fs.readFileSync(probePath, "utf8"));
const blob = html.split('<script id="view" type="application/json">')[1].split("</script>")[0];
const code = html.split("<script>")[1].split("</script>")[0];
const el = () => ({ textContent: "", innerHTML: "", value: "", style: {}, dataset: {}, classList: { toggle() {} },
  setAttribute() {}, addEventListener() {}, querySelector() { return null; }, querySelectorAll() { return []; },
  scrollIntoView() {}, focus() {}, setSelectionRange() {} });
const els = {};
const document = { title: "", body: el(), addEventListener() {}, querySelectorAll() { return []; },
  getElementById: id => id === "view" ? { textContent: blob } : (els[id] = els[id] || el()) };
const ctx = vm.createContext({ document, performance, setInterval: () => 0, clearInterval() {}, console });
vm.runInContext(code + `
;globalThis.T = { E, A, S, END, byAgent, byId, catOf, safeDescribe, paneAgent, paneFeed, paneEvent };
` + (probe.extra || ""), ctx);
const T = ctx.T, out = { started: els.pane ? els.pane.innerHTML.length > 0 : false };
const text = h => h.replace(/<[^>]+>/g, "");
out.timelines = T.byAgent.map(evs => evs.map(e => e[0]));
out.cats = Object.fromEntries(T.E.map(e => [e[0], T.catOf(e)]));
if (probe.describe) out.describe = Object.fromEntries(T.E.map(e => [e[0], text(T.safeDescribe(e))]));
if (probe.agents) out.agents = Object.fromEntries(probe.agents.map(a => { T.S.agent = a; T.S.showRoutine = false; return [a, T.paneAgent()]; }));
if (probe.events) out.events = Object.fromEntries(probe.events.map(id => { T.S.ev = id; return [id, T.paneEvent()]; }));
if (probe.feeds) out.feeds = probe.feeds.map(f => { Object.assign(T.S.feed, f, { win: T.END, q: "" }); T.S.t = T.END - 1; T.S.feedPlace = null; return T.paneFeed(); });
if (probe.eval) out.eval = vm.runInContext(probe.eval, ctx);
console.log(JSON.stringify(out));
"""
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="needs node to run the page's script")


def _probe(view: dict, tmp_path, **probe) -> dict:
    page, script, spec = tmp_path / "v.html", tmp_path / "page.js", tmp_path / "probe.json"
    page.write_text(render(view))
    script.write_text(PAGE_JS)
    spec.write_text(json.dumps(probe))
    out = subprocess.run([NODE, str(script), str(page), str(spec)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and out.stdout.strip(), out.stderr[-3000:]
    got = json.loads(out.stdout)
    assert got["started"], "the page drew no pane at load"
    return got


ROSTER = [("Ada", "farmer"), ("Bo", "trader"), ("Cy", "guard"), ("Di", "healer"), ("Eli", "child"), ("Fen", "trader")]
HOSTILE_TEXT = "</script><img src=x onerror=window.pwned=1>"


def _e157_log() -> tuple[list[dict], dict]:
    """A recorded world with every Engine 155-157 kind the page reads, the older ones beside them, a relay whose
    `for` names whom it is about, a walk whose `to` is a tile, and hostile values in the new kinds' fields. It stops
    without an end event, as a crashed run does."""
    events, ids = [], {}

    def ev(name, tick, kind, actor, data, parents=(), origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": list(parents), "mind": None})
        ids[name] = len(events) - 1
        return ids[name]

    agents = [{"id": i, "name": n, "role": r, "age": 30, "family": i % 2, "traits": {"warmth": 500}}
              for i, (n, r) in enumerate(ROSTER)]
    families = [{"id": 0, "surname": "Arden", "home": "home_0", "members": [0, 2, 4]},
                {"id": 1, "surname": "Brook", "home": "home_1", "members": [1, 3, 5]}]
    ev("genesis", 0, "genesis", None, {"engine": "157", "seed": 3, "order": "id", "map": None,
                                       "population": {"agents": agents, "families": families}}, origin="chance")
    ev("wake", 36, "wake", 0, {"place": "home_0"})
    ev("activity", 40, "activity", 0, {"activity": "work", "place": "field"})
    hold = ev("possess", 50, "possess", 1, {"agent": 1}, origin="player")
    a = ev("act", 51, "act", 1, {"action": "say", "target": 0, "text": "Take 2 coins for a remedy."}, [hold], "player")
    said = ev("said", 51, "said", 1, {"with": 0, "text": "Take 2 coins for a remedy.", "place": "field"}, [a])
    read = ev("interpret", 51, "mind_interpret", 0, {"act": {}}, [said])
    ev("unheld", 51, "unheld", 1, {"to": 0, "why": "request", "line": said}, [said, read])
    ev("guarded", 52, "reply", 0, {"with": 1, "says": "I don't follow.", "next": "carry_on", "held": "unheld",
                                   "guard": "accept"}, [read])
    said2 = ev("said2", 53, "said", 1, {"with": 0, "text": "I'll bring you 1 food tomorrow at 12", "place": "field"})
    ask = ev("ask", 53, "ask", 0, {"action": "sayback", "to": 1, "question": "Do you mean 1 food at 12:00?",
                                   "until": 70}, [said2])
    con = ev("contract", 54, "contract", 0, {"parties": [0, 1], "with": 1, "clauses": []})
    ev("closed", 70, "sayback_closed", 0, {"why": "expired"}, [ask])
    work = ev("work_at", 72, "act", 1, {"action": "work_at", "place": "field", "for": 2}, [hold], "player")
    ev("work_receipt", 72, "receipt", 1, {"action": "work_at", "ok": True, "why": "worked", "for": 2}, [work])
    ev("worked_for", 72, "produce", 1, {"food": 2, "source": 3, "for": 2}, [work])
    pay = ev("watch", 80, "produce", 2, {"coin": 4, "from": "chest"})
    ev("watch_short", 80, "receipt", 2, {"action": "watch", "ok": False, "why": "chest short", "short": 2}, [pay])
    ev("produce", 81, "produce", 0, {"food": 3, "source": 1})
    ev("eat", 82, "eat", 0, {})
    ev("tithe", 90, "tithe", 3, {"coin": 2})
    ev("alms", 91, "alms", 3, {"coin": 1, "chest": 50})
    ev("gift_coin", 92, "chest_gift", 1, {"coin": 5, "chest": 125}, [hold])
    ev("gift_food", 93, "chest_gift", 1, {"food": 2, "store": 6}, [hold])
    ev("spent", 143, "chest_spent", None, {"coin": 40, "chest": 60, "for": "upkeep"})
    ev("store_in", 143, "store_in", None, {"food": 3, "coin": 6, "price": 2, "rot": 5, "room": 4, "chest": 54,
                                           "store": 9})
    kin = ev("kin", 150, "store_out", 4, {"food": 1, "why": "kin", "store": 8})
    ev("granary_eat", 150, "eat", 4, {"granary": 1}, [kin])
    buy = ev("no_stock", 151, "receipt", 3, {"action": "buy_food", "ok": False, "why": "no stock"})
    ev("alms_food", 151, "store_out", 3, {"food": 1, "why": "alms", "store": 7}, [buy])
    sold = ev("bought", 160, "receipt", 0, {"action": "buy_food", "ok": True, "why": "bought", "food": 2})
    ev("commission", 160, "commission", None, {"coin": 4, "meals": 2, "to": [[1, 2], [5, 2]]}, [sold])
    ev("payees", 161, "commission", None, {"coin": 3, "meals": 1, "to": [], "payees": [[5, 3]]}, [sold])  # an empty to
    ev("missed_held", 200, "missed", 0, {"contract": con, "clause": 0, "to": 1, "due": 300, "why": "held"}, [con])
    ev("missed_alone", 216, "missed", 0, {"contract": con, "clause": 0, "to": 1, "due": None, "why": "alone"}, [con])
    ev("missed_sick", 217, "missed", 0, {"contract": con, "clause": 0, "to": 1, "due": 444, "why": "sick",
                                         "other": {"place": "plaza", "activity": "visit"}}, [con])
    ev("missed_old", 218, "missed", 0, {"contract": con, "clause": 0, "to": 1, "due": 444}, [con])
    tell = ev("tell", 220, "tell", 0, {"to": 5, "claim": 9, "for": 2, "day": 1})
    ev("told", 220, "told", 5, {"to": 0, "claim": 9, "for": 2}, [tell])
    ev("walk", 221, "act", 1, {"action": "walk", "to": [2, 3]}, [hold], "player")
    bad = ev("bad_said", 222, "said", 1, {"with": 0, "text": HOSTILE_TEXT, "place": "field"})
    ev("bad_unheld", 222, "unheld", 1, {"to": 0, "why": "<img src=x onerror=window.pwned=2>", "line": bad})
    ev("bad_commission", 223, "commission", None, {"coin": "<b>1</b>", "meals": 1, "to": [["<i>", 1], [5, "<u>2</u>"]]})
    ev("bad_missed", 224, "missed", 0, {"contract": "<s>c</s>", "clause": 0, "to": 1, "why": "<em>x</em>",
                                        "other": {"place": "<img src=y onerror=window.pwned=3>"}})
    ev("bad_closed", 225, "sayback_closed", 0, {"why": "<script>"}, ["x"])
    ev("bad_gift", 226, "chest_gift", 1, {"coin": "<img src=z onerror=window.pwned=4>"})
    ev("release", 230, "release", 1, {"agent": 1}, [hold], "player")
    return events, ids


@needs_node
def test_e155_to_e157_kinds_render_filter_and_reach_the_right_timelines(tmp_path):
    events, ids = _e157_log()
    view = build(events, "e157")
    assert not view["complete"] and view["ending"] == "no end event; cut off at tick 230, mid-day"
    assert view["places"] == ["field", "home_0", "home_1"]  # a missed's `other` place is not a place of the map
    agents = [1, 2, 4, 5]
    probe_events = [ids[k] for k in ("unheld", "closed", "commission", "worked_for", "missed_sick", "bad_unheld",
                                     "bad_commission", "bad_missed", "bad_closed", "bad_gift")]
    got = _probe(view, tmp_path, describe=True, agents=agents, events=probe_events, feeds=[
        {"mind": True, "social": True, "acts": True, "civic": True, "world": True, "routine": False},
        {"mind": True, "social": True, "acts": True, "civic": False, "world": True, "routine": False},
        {"mind": True, "social": True, "acts": True, "civic": False, "world": True, "routine": True}])
    said = {k: got["describe"][str(ids[k])] for k in ids}
    assert not [k for k, v in said.items() if "unexpected shape" in v], said
    assert said["unheld"] == "Bo #1's line “Take 2 coins for a remedy.” to Ada #0 held nothing (request)"
    assert said["closed"] == "Ada #0's say-back to Bo #1 closed with no promise (expired)"
    assert said["worked_for"] == "Bo #1 made 2 food working for Cy #2"
    assert said["watch"] == "Cy #2 was paid 4 coin from the village chest for the watch"
    assert said["produce"] == "Ada #0 made 3 food" and said["eat"] == "Ada #0 ate"
    assert said["tithe"] == "Di #3 paid 2 coin to the village chest"
    assert said["alms"] == "the village chest gave Di #3 1 coin for food (it keeps 50)"
    assert said["gift_coin"] == "Bo #1 gave 5 coin to the village chest (it holds 125)"
    assert said["gift_food"] == "Bo #1 gave 2 food to the village granary (it holds 6)"
    assert said["spent"] == "the village chest spent 40 coin on upkeep; it keeps 60"
    assert said["store_in"] == "the village granary bought 3 food that would rot, for 6 coin (2 a meal); it holds 9, " \
                               "the chest 54"
    assert said["kin"] == "Eli #4 was fed from the village granary (kin); it holds 8"
    assert said["granary_eat"] == "Eli #4 ate from the village granary"
    assert said["alms_food"] == "Di #3 got 1 food from the village granary (alms); it holds 7"
    assert said["commission"] == "market commission: 4 coin on 2 meal(s), to Bo #1 2, Fen #5 2"
    assert said["payees"] == "market commission: 3 coin on 1 meal(s), to Fen #5 3"
    c = ids["contract"]
    assert said["missed_held"] == f"Ada #0 couldn't keep promise #{c} to Bo #1 while held; next due day 2 02:00"
    assert said["missed_alone"] == f"Ada #0 waited with what promise #{c} holds, and Bo #1 didn't come: owed when " \
                                   "the two next meet"
    assert said["missed_sick"] == f"Ada #0 was sick and couldn't keep promise #{c} to Bo #1; next due day 3 02:00; " \
                                  "Bo #1 was at plaza (visit)"
    assert said["missed_old"] == f"Ada #0 couldn't find Bo #1 to keep promise #{c}; next due day 3 02:00"

    # who each event is on the timeline of: the one work was for, each payee, the body a say-back was put to; never
    # whom a relay is about, nor the agents a walk's tile happens to number
    on = {k: {a for a, evs in enumerate(got["timelines"]) if ids[k] in evs} for k in ids}
    assert on["unheld"] == {0, 1} and on["guarded"] == {0, 1} and on["closed"] == {0, 1}
    assert on["work_at"] == on["work_receipt"] == on["worked_for"] == {1, 2}
    assert on["watch"] == {2} and on["kin"] == on["granary_eat"] == {4} and on["alms_food"] == {3}
    assert on["commission"] == {1, 5} and on["payees"] == {5} and on["bad_commission"] == {5}
    assert on["spent"] == on["store_in"] == set()  # the village's, on no one's timeline: in the feed
    assert on["missed_held"] == {0, 1} and on["tell"] == {0, 5} and on["told"] == {0, 5} and on["walk"] == {1}
    assert on["bad_closed"] == {0}

    cat = {k: got["cats"][str(ids[k])] for k in ids}
    civic = {"worked_for", "watch", "tithe", "alms", "gift_coin", "gift_food", "spent", "store_in", "kin", "granary_eat",
             "alms_food", "commission", "payees", "bad_commission", "bad_gift"}
    assert {k for k, v in cat.items() if v == "civic"} == civic
    assert {k for k, v in cat.items() if v == "routine"} == {"wake", "activity", "produce", "eat"}
    assert cat["unheld"] == cat["closed"] == cat["missed_alone"] == cat["watch_short"] == "acts"

    rows = lambda h: {int(x.split('"')[0]) for x in h.split('data-open="')[1:]}
    tl = {a: rows(h) for a, h in got["agents"].items()}  # routine hidden, as a timeline opens
    assert {ids["work_at"], ids["worked_for"], ids["watch"], ids["watch_short"]} <= tl["2"]
    assert not {ids["tell"], ids["told"]} & tl["2"]
    assert {ids["kin"], ids["granary_eat"]} <= tl["4"]
    assert {ids["commission"], ids["payees"]} <= tl["5"] and {ids["closed"], ids["unheld"], ids["commission"]} <= tl["1"]
    shown, no_civic, routine_only = (rows(h) for h in got["feeds"])
    assert {ids[k] for k in civic} <= shown and not {ids[k] for k in ("wake", "produce", "eat")} & shown
    assert not {ids[k] for k in civic} & no_civic and ids["unheld"] in no_civic
    assert {ids["produce"], ids["eat"]} <= routine_only and not {ids["worked_for"], ids["granary_eat"]} & routine_only

    pane = got["events"]
    assert "held nothing" in pane[str(ids["unheld"])] and f'data-open="{ids["said"]}"' in pane[str(ids["unheld"])]
    assert f'data-open="{ids["ask"]}"' in pane[str(ids["closed"])]  # its cause, the ask, in the inspector
    assert f'data-open="{ids["bought"]}"' in pane[str(ids["commission"])]
    for name in ("bad_unheld", "bad_commission", "bad_missed", "bad_closed", "bad_gift"):
        html = pane[str(ids[name])]
        assert "<img" not in html and "<script" not in html and "<b>1" not in html and "<i>" not in html, name
    assert "&lt;/script&gt;&lt;img src=x" in pane[str(ids["bad_unheld"])]
    assert all("<img" not in h for h in [*got["agents"].values(), *got["feeds"]])


@needs_node
def test_e158_hearth_kinds_say_the_shelf_and_the_stipend(tmp_path):
    """Engine 158 (F-C): the village shelf's buys and draws are store_in and store_out of wood or a remedy (no food),
    the healers' stipend a produce of coin from the chest "for" "healer", and a cold hearth a `cold` naming the family
    and its members: each said as itself, never as "undefined food" from the granary or a watch's wage, a cold night
    on every member's timeline."""
    events, ids = [], {}

    def ev(name, tick, kind, actor, data, parents=(), origin="rule"):
        events.append({"id": len(events), "tick": tick, "kind": kind, "origin": origin, "actor": actor,
                       "data": data, "parents": list(parents), "mind": None})
        ids[name] = len(events) - 1

    agents = [{"id": i, "name": n, "role": r, "age": 30, "family": i % 2, "traits": {"warmth": 500}}
              for i, (n, r) in enumerate(ROSTER)]
    families = [{"id": 0, "surname": "Arden", "home": "home_0", "members": [0, 2, 4]},
                {"id": 1, "surname": "Brook", "home": "home_1", "members": [1, 3, 5]}]
    ev("genesis", 0, "genesis", None, {"engine": "158", "seed": 3, "order": "id", "map": None,
                                       "population": {"agents": agents, "families": families}}, origin="chance")
    ev("stipend", 108, "produce", 3, {"coin": 18, "from": "chest", "for": "healer"})
    ev("wood_in", 143, "store_in", None, {"wood": 4, "coin": 4, "price": 1, "room": 9, "chest": 115, "store": 4})
    ev("remedy_in", 143, "store_in", None, {"remedy": 1, "coin": 3, "price": 3, "room": 3, "chest": 112, "store": 1})
    ev("remedy_out", 180, "store_out", 3, {"remedy": 1, "why": "sick", "to": 3, "store": 0})
    ev("wood_out", 252, "store_out", 0, {"wood": 1, "why": "hearth", "household": 0, "store": 3})
    ev("wood_none", 252, "store_out", None, {"wood": 1, "why": "hearth", "household": 1, "store": 2})
    ev("cold", 252, "cold", None, {"household": 1, "members": [1, 3, 5]})
    got = _probe(build(events, "e158"), tmp_path, describe=True)
    said = {k: got["describe"][str(ids[k])] for k in ids}
    assert said["stipend"] == "Di #3 was paid 18 coin from the village chest, the healers' stipend"
    assert said["wood_in"] == "the village shelf bought 4 wood for 4 coin (1 each); it holds 4, the chest 115"
    assert said["remedy_in"] == "the village shelf bought 1 remedy for 3 coin (3 each); it holds 1, the chest 112"
    assert said["remedy_out"] == "Di #3 took 1 remedy from the village shelf (sick); it holds 0"
    assert said["wood_out"] == "Ada #0 took 1 wood from the village shelf for the Arden family's hearth; it holds 3"
    assert said["wood_none"] == "the village took 1 wood from the village shelf for the Brook family's hearth; it holds 2"
    assert said["cold"] == "the Brook family's hearth was cold tonight (Bo #1, Di #3, Fen #5)"
    assert not [k for k, v in said.items() if "undefined" in v or "granary" in v], said
    on = {k: {a for a, evs in enumerate(got["timelines"]) if ids[k] in evs} for k in ids}
    assert on["cold"] == {1, 3, 5} and on["wood_out"] == {0} and on["wood_none"] == set()
    assert got["cats"][str(ids["cold"])] == "world" and got["cats"][str(ids["wood_in"])] == "civic"


# A log's own fields, not only a mind's words, can carry markup (a hand-made or foreign log): before this they reached
# the page raw where an event's id became a row's data-open, an unknown parent id the inspector's "(not in log)" line,
# an event's tick its header, a villager's age and trait values their pane, and the end event's tick the feed's
# "whole run" option. Each payload closes its attribute first, as an attack on an attribute would.
XSS = {k: f'"><img src=x onerror=window.pwned={i}>' for i, k in enumerate(("id", "parent", "tick", "age", "trait",
                                                                           "end"), 1)}


def _xss_log(end: bool = False) -> tuple[list[dict], dict]:
    events, ids = [], {}

    def ev(name, tick, kind, actor, data, parents=(), origin="rule", eid=None):
        events.append({"id": len(events) if eid is None else eid, "tick": tick, "kind": kind, "origin": origin,
                       "actor": actor, "data": data, "parents": list(parents), "mind": None})
        ids[name] = events[-1]["id"]

    agents = [{"id": i, "name": n, "role": r, "age": 30, "family": i % 2, "traits": {"warmth": 500}}
              for i, (n, r) in enumerate(ROSTER)]
    agents[1].update(age=XSS["age"], traits={"warmth": XSS["trait"], "grit": 700})
    families = [{"id": 0, "surname": "Arden", "home": "home_0", "members": [0, 2, 4]},
                {"id": 1, "surname": "Brook", "home": "home_1", "members": [1, 3, 5]}]
    ev("genesis", 0, "genesis", None, {"engine": "157", "seed": 3, "order": "id", "map": None,
                                       "population": {"agents": agents, "families": families}}, origin="chance")
    ev("wake", 36, "wake", 0, {"place": "home_0"})
    ev("odd_id", 40, "tithe", 0, {"coin": 1}, eid=XSS["id"])
    ev("odd_parent", 41, "receipt", 0, {"action": "work", "ok": True, "why": "worked"}, [XSS["parent"], ids["wake"]])
    ev("odd_tick", XSS["tick"], "receipt", 1, {"action": "work", "ok": False, "why": "tired"})
    ev("after", 50, "activity", 0, {"activity": "work", "place": "field"})
    if end:
        ev("end", XSS["end"], "end", None, {"hash": "0" * 64})
    return events, ids


@needs_node
def test_a_log_s_own_fields_are_escaped_where_the_page_shows_them(tmp_path):
    events, ids = _xss_log()
    got = _probe(build(events, "xss"), tmp_path, describe=True, agents=[0, 1],
                 events=[ids["odd_id"], ids["odd_parent"], ids["odd_tick"]],
                 feeds=[{"mind": True, "social": True, "acts": True, "civic": True, "world": True, "routine": True}])
    panes = {"agent 0": got["agents"]["0"], "agent 1": got["agents"]["1"], "feed": got["feeds"][0],
             **{f"event {k}": got["events"][str(ids[k])] for k in ("odd_id", "odd_parent", "odd_tick")}}
    for name, html in panes.items():  # no payload whole: no attribute closed early, no tag formed
        assert "<img" not in html and not [k for k, v in XSS.items() if v in html], name
    esc = {k: v.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
           for k, v in XSS.items()}
    row = f'data-open="{esc["id"]}"'
    assert row in panes["agent 0"] and row in panes["feed"]  # the odd id's row, on Ada's timeline and in the feed
    assert f"#{esc['parent']} (not in log)" in panes["event odd_parent"]
    assert f'data-open="{ids["wake"]}"' in panes["event odd_parent"]  # the known parent beside it, as a row
    assert f"(tick {esc['tick']})" in panes["event odd_tick"]
    assert f"Event #{esc['id']}: tithe" in panes["event odd_id"]
    assert f"age {esc['age']}," in panes["agent 1"] and f'<span class="sub">{esc["trait"]}</span>' in panes["agent 1"]
    assert '<span class="sub">700</span>' in panes["agent 1"]  # a number reads as it did

    events, _ = _xss_log(end=True)  # a complete log: its end's tick is the page's END
    got = _probe(build(events, "xss-end"), tmp_path, feeds=[{"mind": True}])
    feed, = got["feeds"]
    assert "<img" not in feed and f'<option value="{esc["end"]}">whole run</option>' in feed


OLD_INVOLVED = """
globalThis.OLD = JSON.stringify((() => {  // who an event was on the timeline of, before Engine 157's kinds
  function involved(e) {
    const d = e[5] || {}, out = new Set();
    if (e[4] !== null) out.add(e[4]);
    for (const k of ["with", "to", "from", "target"]) if (Number.isInteger(d[k])) out.add(d[k]);
    if (e[2] === "fire" && V.families[d.family]) for (const m of V.families[d.family].members) out.add(m);
    if (e[2] === "talk" && Array.isArray(d.gossip)) for (const g of d.gossip) if (Array.isArray(g)) out.add(g[0]);
    const o = parseRaw(e[7]); if (o && Number.isInteger(o.target)) out.add(o.target);
    return out;
  }
  const by = A.map(() => []);
  for (const e of E) for (const x of involved(e)) if (by[x]) by[x].push(e[0]);
  return by;
})());
"""
OLD_CAT = {"mind": lambda k: k.startswith("mind_"), "social": lambda k: k in ("talk", "meet", "snub"),
           "acts": lambda k: k in ("receipt", "displaced", "intent_set", "intent_done", "intent_failed",
                                   "intent_dropped", "plan_receipt"),
           "world": lambda k: k in ("fire", "spoil", "genesis", "end", "checkpoint"),
           "routine": lambda k: k in ("activity", "wake", "sleep", "eat", "produce", "sell", "intent_step",
                                      "day_rhythm")}


@needs_node
def test_an_older_log_reads_in_the_page_as_it_did(world, tmp_path):
    """Every villager's timeline on a log of today's stub world is exactly what it was before the new kinds, and every
    event keeps its filter but the village chest's, which moved from acts to civic: both are shown as the feed opens."""
    events, _ = world
    got = _probe(build(events, "w"), tmp_path, extra=OLD_INVOLVED, eval="OLD")
    assert got["timelines"] == json.loads(got["eval"]) and sum(map(len, got["timelines"])) > 1000
    moved = set()
    for e in events:
        old = next((c for c, f in OLD_CAT.items() if f(e["kind"])), "acts")
        new = got["cats"][str(e["id"])]
        if new != old:
            assert (old, new) == ("acts", "civic"), e
            moved.add(e["kind"])
    assert moved == {"tithe"}  # the stub world's only chest events


@needs_node
def test_a_real_engine_log_of_lines_that_held_nothing(tmp_path_factory):
    """The engine's own unheld, guarded reply, say-back ask and declined close, as the page reads them."""
    from test_playtest_digest import REQUEST, real_talk_run
    run = tmp_path_factory.mktemp("talk")
    who = real_talk_run(run)
    events, bad = read_log(str(run))
    assert bad == 0
    by = {k: [e for e in events if e["kind"] == k] for k in ("unheld", "sayback_closed", "ask")}
    u, = by["unheld"]
    closed, = by["sayback_closed"]
    guarded, = [e for e in events if e["kind"] == "reply" and e["data"].get("guard") == "accept"]
    assert closed["parents"][0] == by["ask"][-1]["id"] and by["ask"][-1]["data"]["to"] == who["body"]
    got = _probe(build(events, str(run)), tmp_path_factory.mktemp("page"), describe=True, events=[closed["id"]])
    body, listener = got["timelines"][who["body"]], got["timelines"][who["listener"]]
    assert {u["id"], closed["id"], guarded["id"]} <= set(body) and {u["id"], closed["id"]} <= set(listener)
    assert f"“{REQUEST}”" in got["describe"][str(u["id"])] and "held nothing (request)" in got["describe"][str(u["id"])]
    assert "closed with no promise (declined)" in got["describe"][str(closed["id"])]
    assert f'data-open="{by["ask"][-1]["id"]}"' in got["events"][str(closed["id"])]
    assert not [d for d in got["describe"].values() if "unexpected shape" in d]
