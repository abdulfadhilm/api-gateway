from time import monotonic


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: float = 15.0,
    ):
        if failure_threshold < 1 or recovery_timeout <= 0:
            raise ValueError("Circuit breaker settings must be positive.")

        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.state = "closed"
        self.opened_at = 0.0
        self.probe_in_progress = False

    def allow_request(self) -> bool:
        if self.state == "closed":
            return True

        if self.state == "open":
            if monotonic() - self.opened_at < self.recovery_timeout:
                return False

            self.state = "half-open"
            self.probe_in_progress = True
            return True

        return False

    def record_success(self) -> None:
        self.failure_count = 0
        self.state = "closed"
        self.probe_in_progress = False

    def record_failure(self) -> None:
        self.failure_count += 1
        self.probe_in_progress = False

        if self.state == "half-open" or (self.failure_count >= self.failure_threshold):
            self.state = "open"
            self.opened_at = monotonic()
