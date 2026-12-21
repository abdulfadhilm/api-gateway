from collections import defaultdict, deque
from time import monotonic


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int):
        if limit < 1 or window_seconds < 1:
            raise ValueError("Rate limit settings must be positive.")

        self.limit = limit
        self.window_seconds = window_seconds
        self.requests = defaultdict(deque)

    def _cleanup_expired(self, now: float) -> None:
        cutoff = now - self.window_seconds

        for client_id, history in list(self.requests.items()):
            while history and history[0] <= cutoff:
                history.popleft()

            if not history:
                del self.requests[client_id]

    def check(self, client_id: str) -> tuple[bool, int]:
        now = monotonic()
        self._cleanup_expired(now)

        history = self.requests[client_id]

        if len(history) >= self.limit:
            retry_after = max(
                1,
                int(self.window_seconds - (now - history[0]) + 0.999),
            )
            return False, retry_after

        history.append(now)
        return True, 0
