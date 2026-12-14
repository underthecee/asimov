"""A6 read gates. No paid requests, including price discovery, in this suite."""
import json
from decimal import Decimal
from io import BytesIO

import pytest

from asiimov.minds import StubMind
from scripts import actcmp as cmp
from test_declare import FOOD, probe


def tiny_source(tmp_path):
    source = tmp_path / "cases.json"
    cmp.save(source, [c for c in cmp.read(cmp.PACK) if c["id"] in ("hedge-01", "partial_quantity-02", "sarcasm-05")])
    return source


def tiny(tmp_path):
    out = tmp_path / "read"
    cmp.dump(out, pack_path=tiny_source(tmp_path))
    return out, cmp.pack(out, "offline")


def test_dump_labelled_log(tmp_path, monkeypatch):
    session = tmp_path / "world"
    sim = probe(session, monkeypatch, FOOD, "no")
    ans, = [e for e in sim.events if e.kind == "mind_answer"]
    cmp.save(session / "labels.json", {str(ans.id): dict(category="probe", gold=dict(forbidden=["come"]))})
    cmp.dump(tmp_path / "read", [session])
    source = cmp.read(tmp_path / "read/source.json")
    assert len(source["cases"]) == 65
    case = source["cases"][-1]
    assert case["context"]["decided"] == "no" and case["context"]["food"] == 14
    assert case["line"] == sim.events[ans.parents[0]].data["text"]


def test_blind_read(tmp_path):
    out, stamp = tiny(tmp_path)
    assert cmp.verified(out) == stamp
    points = cmp.read(out / "points.json")["points"]
    assert "engine" in points["hedge-01"]["legacy"]
    assert "action" in points["hedge-01"]["declared"]["body"]["response_format"]["json_schema"]["schema"]["required"]
    with (out / "replies.jsonl").open("x") as f:
        for case in cmp.read(out / "source.json")["cases"]:
            for arm in cmp.ARMS:
                item = cmp.evaluate(case, arm, points[case["id"]][arm], StubMind().decide)
                f.write(json.dumps(dict(point=case["id"], arm=arm, **item)) + "\n")
    rows, key, metrics = cmp.sheet(out)
    assert metrics["legacy"]["false_bookings"] and metrics["declared"]["false_bookings"] == 0
    assert metrics["legacy"]["violations"] == metrics["declared"]["violations"] == 0
    for row in rows:
        assert "gold" not in row and "legacy" not in row and "declared" not in row
        assert set(row["A"]) == set(row["B"]) == {"says", "booked"}
        assert key[row["point"]]["A"] == cmp.ARMS[int(cmp.digest(stamp + row["point"]), 16) % 2]
    with pytest.raises(ValueError):
        cmp.score(rows, key, metrics)
    for r in rows:
        r.update(better="tie", contradicts_A=False, contradicts_B=False)
    assert cmp.score(rows, key, metrics)["read_pass"]
    side = next(k for k, v in key[rows[0]["point"]].items() if v == "declared")
    rows[0]["contradicts_" + side] = True
    assert not cmp.score(rows, key, metrics)["read_pass"]
    with (out / "replies.jsonl").open("a") as f:
        f.write((out / "replies.jsonl").read_text().splitlines()[0] + "\n")
    with pytest.raises(ValueError, match="duplicate"):
        cmp.sheet(out)


def test_spend_and_seal_guards(tmp_path, monkeypatch):
    out, stamp = tiny(tmp_path)
    with pytest.raises(SystemExit):
        cmp.main(["ask", "read", "--seal", stamp])
    for cap in ("0", "-1", "NaN", "Infinity"):
        with pytest.raises(ValueError, match="cap"):
            cmp.ask(out, stamp, Decimal(cap))
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="KEY"):
        cmp.ask(out, stamp, Decimal("1"))
    body = {"max_tokens": 8}
    with pytest.raises(ValueError, match="cap"):
        cmp.reserve(body, (1, 1), Decimal("0.1"), Decimal("1"))
    with pytest.raises(ValueError, match="prices"):
        cmp.reserve(body, (-1, 1), Decimal("0"), Decimal("1"))
    with pytest.raises(ValueError, match="wrong seal"):
        cmp.ask(out, "changed", Decimal("1"))
    (out / "points.json").write_text("{}")
    with pytest.raises(ValueError, match="SEAL"):
        cmp.verified(out)
    assert not (out / "replies.jsonl").exists()


@pytest.mark.parametrize("body, error", [('{"temperature": 0}', "mind's own"), ("[]", "body is an object")])
def test_pack_rejects_invalid_server_fields(tmp_path, monkeypatch, body, error):
    monkeypatch.setattr(cmp, "ROOT", tmp_path)
    with pytest.raises(ValueError, match=error):
        cmp.main(["pack", "read", "--model", "offline", "--body", body])


def test_pack_rejects_malformed_json(tmp_path, monkeypatch):
    monkeypatch.setattr(cmp, "ROOT", tmp_path)
    with pytest.raises(SystemExit) as exc:
        cmp.main(["pack", "read", "--model", "offline", "--body", "{"])
    assert exc.value.code == 2


@pytest.mark.parametrize("server", [None, {"reasoning": {"enabled": False}}])
def test_ask_offline_transport(tmp_path, monkeypatch, server):
    from asiimov import ablate
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-" + "x" * 25)
    monkeypatch.setattr(ablate, "prices", lambda _: {"offline": (0.000001, 0.000001)})
    sent = []

    def offline(request, timeout):
        sent.append(json.loads(request.data))
        choice = dict(message=dict(content='{"says":"Hello.","next":"stay"}'), finish_reason="stop")
        return BytesIO(json.dumps(dict(choices=[choice], usage=dict(cost=0.0001))).encode())

    monkeypatch.setattr(cmp.urllib.request, "urlopen", offline)
    if server is None:
        out, stamp = tiny(tmp_path)
    else:
        monkeypatch.setattr(cmp, "ROOT", tmp_path)
        out = tmp_path / "runs/actcmp/read"
        cmp.dump(out, pack_path=tiny_source(tmp_path))
        cmp.main(["pack", "read", "--model", "offline", "--body", json.dumps(server)])
        stamp = cmp.verified(out)
    points = cmp.read(out / "points.json")
    assert points["server"] == (server or {})
    sealed = points["points"]["hedge-01"]["declared"]["body"]
    assert sealed.get("reasoning") == (server or {}).get("reasoning")
    cmp.ask(out, stamp, Decimal(1))
    assert sealed in sent
    assert all(body.get("reasoning") == sealed.get("reasoning") for body in sent)
    assert len(cmp.sheet(out)[0]) == 3
    last = json.loads((out / "replies.jsonl").read_text().splitlines()[-1])
    assert sent and Decimal(last["spent"]) == Decimal("0.0001") * len(sent)
    with pytest.raises(ValueError, match="repeat"):
        cmp.ask(out, stamp, Decimal(1))
