"""tune-1: the data rule and the read rule, on made-up replies (no model, no torch)."""
import json
import os

from asiimov import tune


def _reply(speaks: bool, action: str = "rest") -> str:
    return json.dumps({"say_to": 3 if speaks else None, "say": "Good morning." if speaks else "", "action": action,
                       "target": None, "remember": "", "forget": []})


def test_data_keeps_contested_situations_with_the_same_prompts_on_both_sides(tmp_path):
    bank, picks = tmp_path / "bank.jsonl", tmp_path / "picks.jsonl"
    with open(bank, "w") as b, open(picks, "w") as p:
        for i in range(150):
            b.write(json.dumps({"id": str(i), "prompt": f"situation {i}"}) + "\n")
            # 120 contested, 15 always silent, 15 always speaking; one reply does not parse
            replies = ([_reply(True), _reply(False), "{"] if i < 120 else [_reply(i < 135)] * 3)
            p.write(json.dumps({"id": str(i), "replies": replies}) + "\n")
    info = tune.data(str(picks), str(bank), "talk", str(tmp_path / "d"))
    assert info == {"trait": "talk", "situations": 150, "contested": 120, "fallback": False, "up": 120, "down": 120}
    up = [json.loads(l) for l in open(tmp_path / "d" / "up.jsonl")]
    down = [json.loads(l) for l in open(tmp_path / "d" / "down.jsonl")]
    assert [r["prompt"] for r in up] == [r["prompt"] for r in down]
    assert all(json.loads(r["completion"])["say"] for r in up) and not any(json.loads(r["completion"])["say"] for r in down)


def _point(d, name: str, talk: int, work: int, plain=None):
    replies = {str(i): [_reply(i < talk, "work" if i < work else "rest")] for i in range(100)}
    with open(os.path.join(d, name + ".json"), "w") as f:
        json.dump({"name": name, "replies": replies, **({} if plain is None else {"plain_right": plain})}, f)


def test_read_rule(tmp_path):
    d = str(tmp_path)
    for t, share in zip(tune.POINTS, (5, 12, 30, 44, 60)):  # rises in order, halfway point at 0.45 of the gap
        _point(d, f"talk-{t}", share, 50, plain=20 if t in (0, 100) else None)
    for t, share in zip(tune.POINTS, (30, 62, 64, 60, 66)):  # a gap, but the halfway point sits at the top
        _point(d, f"work-{t}", 5, share, plain=20 if t in (0, 100) else None)
    for k, (talk, work) in {"00": (5, 30), "01": (6, 66), "10": (58, 31), "11": (40, 45)}.items():
        _point(d, "stack-" + k, talk, work)
    _point(d, "base", 10, 55)
    res = tune.read(d)
    assert res["traits"]["talk"]["tuning_works"] and res["traits"]["talk"]["spectrum_real"]
    assert res["traits"]["talk"]["midpoint_at"] == 0.45
    assert res["traits"]["work"]["tuning_works"] and not res["traits"]["work"]["spectrum_real"]
    assert res["stack"]["talk_gap_at_work_down_up"] == [53.0, 34.0] and not res["stack"]["stack_real"]
    assert "published" not in res and "speaks %" in tune.markdown(res)


def test_a_tune_that_stops_thinking_does_not_count(tmp_path):
    d = str(tmp_path)
    for t, share in zip(tune.POINTS, (5, 20, 35, 50, 65)):
        _point(d, f"talk-{t}", share, 50, plain=(20 if t == 0 else 11) if t in (0, 100) else None)
    res = tune.read(d)["traits"]["talk"]
    assert not res["tuning_works"] and res["spectrum_real"]
