from pathlib import Path

from fastapi.testclient import TestClient

from filing_agent.api.limit import RateLimiter
from filing_agent.api.main import create_app
from filing_agent.models import Answer


def test_limits_per_client_and_per_day_then_recovers() -> None:
    now = [0.0]
    limiter = RateLimiter(per_client=2, window_seconds=60, per_day=3, clock=lambda: now[0])

    assert [limiter.check("a") for _ in range(2)] == [None, None]
    assert "Too many" in limiter.check("a")
    assert limiter.check("b") is None
    assert "today" in limiter.check("c")
    now[0] = 86_400
    assert limiter.check("a") is None


def test_api_refuses_over_the_limit_without_asking(tmp_path: Path) -> None:
    asked: list[str] = []

    def ask(question: str) -> Answer:
        asked.append(question)
        return Answer(found=False, text="x")

    limiter = RateLimiter(per_client=1, window_seconds=60, per_day=10)
    client = TestClient(create_app(ask, tmp_path, limiter))

    assert client.post("/ask", json={"question": "one"}).status_code == 200
    # A forged header must not give a fresh allowance when no proxy is trusted.
    forged = {"x-vercel-forwarded-for": "203.0.113.9"}
    assert client.post("/ask", json={"question": "two"}, headers=forged).status_code == 429
    assert asked == ["one"]
