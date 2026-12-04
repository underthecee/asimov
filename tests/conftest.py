import pytest


@pytest.fixture
def days_from_0(monkeypatch):
    """Until contract-1b the engine's words named the world's first day "Day 0"; from it on, "Day 1"
    (claims.FIRST_DAY). That moved every prompt and so every log. A test that pins an earlier engine's bytes asks
    for the old count, and so shows that nothing else has moved since."""
    from asiimov import claims
    monkeypatch.setattr(claims, "FIRST_DAY", 0)
