"""--sandbox (Steering 2026-12-02): the play session's world flags as one preset, so a play world can't be started
with one left off. It sets --things --hold --typed --consent private; a reopen keeps the usual refusals."""
import json

import pytest

from asiimov import live


def started(monkeypatch, out, argv):
    seen = {}

    async def serve(runner, *a, **k):
        seen["genesis"] = runner.sim.events[0].to_json()  # the world's first record: population, stakes, talk
        seen["stakes"] = runner.sim.state.get("stakes", {})
        seen["talk"] = runner.sim._talk_params()  # main closes the runner after serve returns

    monkeypatch.setattr(live, "serve", serve)
    live.main(["--out", str(out), "--no-warm-up", "--agents", "8"] + argv)
    return seen


def test_the_preset_starts_a_world_with_things_hold_typed_and_private_consent(monkeypatch, tmp_path):
    seen = started(monkeypatch, tmp_path / "w", ["--sandbox"])
    assert "things" in seen["stakes"] and "hold" in seen["stakes"]
    assert seen["talk"]["consent"] == "private" and seen["talk"]["typed"]


def test_the_preset_is_the_four_flags_written_out(monkeypatch, tmp_path):
    """Steering 10:36Z: the genesis a --sandbox world records is byte for byte the one the four flags set by hand
    record, so the preset can't drift from what it stands for."""
    a = started(monkeypatch, tmp_path / "a", ["--sandbox"])
    b = started(monkeypatch, tmp_path / "b", ["--things", "--hold", "--typed", "--consent", "private"])
    g = json.loads(a["genesis"])
    assert g["kind"] == "genesis" and {"things", "hold", "talk"} <= set(g["data"]["population"]["stakes"]), g["data"].keys()
    assert a == b


def test_the_preset_refuses_another_consent_and_a_world_started_without_it(monkeypatch, tmp_path):
    with pytest.raises(SystemExit, match="--sandbox sets --consent private"):
        started(monkeypatch, tmp_path / "c", ["--sandbox", "--consent", "nature"])
    started(monkeypatch, tmp_path / "plain", [])
    with pytest.raises(SystemExit, match="started without"):
        started(monkeypatch, tmp_path / "plain", ["--sandbox"])
