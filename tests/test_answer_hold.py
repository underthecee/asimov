"""answer-hold (Steering 2026-12-08 08:18Z, the realness-78 latency note): with answer_hold, the world's other calls
wait to be sent while a reply to the player or one of its readings is at the model server (and HOLD_GRACE_S after),
at most HOLD_MAX_S each. Timing only; the world log is the same (research/answer-hold/check.py, gate a)."""
import time
from concurrent.futures import ThreadPoolExecutor

from asiimov import llm
from asiimov.llm import FIRST_KINDS

from test_lane import Served, _raw, req


class Watched(Served):
    """Served, also noting whether a FIRST_KINDS call was at the server when each other call reached it."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.stub.decide = lambda r: _raw()
        self.first_now, self.overlapped = 0, []

    def post(self, path, body):
        r = body["_req"]
        first = r.kind in FIRST_KINDS
        with self._mu:
            if first:
                self.first_now += 1
            else:
                self.overlapped.append(self.first_now > 0)
        try:
            return super().post(path, body)
        finally:
            if first:
                with self._mu:
                    self.first_now -= 1


def _run(m, answer_s=0.15):
    m.waits = {"answer": answer_s, "plan": 0.01, "pass": 0.01}
    with ThreadPoolExecutor(32) as ex:
        a = ex.submit(m.decide, req("answer", 0))
        time.sleep(0.02)  # the answer is at the server first
        others = [ex.submit(m.decide, req(k, i)) for i in range(1, 9) for k in ("plan", "pass")]
        a.result(); [f.result() for f in others]


def test_no_other_call_reaches_the_server_beside_an_answer():
    m = Watched()
    m.answer_hold = True
    _run(m)
    assert m.overlapped and not any(m.overlapped)
    held = [c["hold_s"] for c in m.calls if "hold_s" in c]
    assert len(held) == 16 and min(held) > 0.1  # each waited out the answer
    assert all("hold_s" not in c for c in m.calls if c["kind"] in FIRST_KINDS)


def test_without_the_hold_they_overlap_and_log_no_hold():
    m = Watched()
    _run(m)
    assert any(m.overlapped)
    assert all("hold_s" not in c for c in m.calls)


def test_a_held_call_goes_after_hold_max(monkeypatch):
    monkeypatch.setattr(llm, "HOLD_MAX_S", 0.05)
    m = Watched()
    m.answer_hold = True
    _run(m, answer_s=0.4)
    held = [c["hold_s"] for c in m.calls if "hold_s" in c]
    assert max(held) < 0.2 and any(m.overlapped)  # the cap let them in while the answer was still out


def test_the_grace_bridges_a_decide_then_answer_gap(monkeypatch):
    monkeypatch.setattr(llm, "HOLD_GRACE_S", 0.2)
    m = Watched()
    m.answer_hold = True
    m.waits = {"decide": 0.05, "answer": 0.05, "plan": 0.01}
    def chain():
        m.decide(req("decide", 0)); time.sleep(0.05); m.decide(req("answer", 0))
    with ThreadPoolExecutor(8) as ex:
        c = ex.submit(chain)
        time.sleep(0.01)
        p = ex.submit(m.decide, req("plan", 1))
        c.result(); p.result()
    assert not any(m.overlapped)  # the plan didn't slip in between the decide and the answer
