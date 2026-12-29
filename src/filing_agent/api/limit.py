"""A small in-memory rate limit for a public demo.

Best effort only: a serverless host may run several instances and restarts them, and each
keeps its own counts. Groq's own daily limit is the hard ceiling.
"""

import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    def __init__(
        self,
        per_client: int,
        window_seconds: float,
        per_day: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.per_client, self.window, self.per_day = per_client, window_seconds, per_day
        self.clock = clock
        self.recent: dict[str, deque[float]] = {}
        self.today: deque[float] = deque()

    def check(self, client: str) -> str | None:
        """Count one question. Returns why it is refused, or None if it may run."""
        now = self.clock()
        while self.today and now - self.today[0] >= 86_400:
            self.today.popleft()
        # Drop clients that have gone quiet, so the table cannot grow without end.
        self.recent = {c: q for c, q in self.recent.items() if now - q[-1] < self.window}
        mine = self.recent.get(client, deque())
        while mine and now - mine[0] >= self.window:
            mine.popleft()
        if len(self.today) >= self.per_day:
            return "This demo has reached its question limit for today."
        if len(mine) >= self.per_client:
            return "Too many questions. Please wait a few minutes."
        mine.append(now)
        self.recent[client] = mine
        self.today.append(now)
        return None
