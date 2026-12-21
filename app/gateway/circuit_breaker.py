import math
from dataclasses import dataclass
from threading import Lock
from time import monotonic


@dataclass(frozen=True)
class RequestPermit:
    generation: int
    is_probe: bool = False


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: float = 15.0,
    ):
        if (
            isinstance(failure_threshold, bool)
            or not isinstance(failure_threshold, int)
            or failure_threshold < 1
        ):
            raise ValueError("Failure threshold must be a positive integer.")

        if (
            not isinstance(recovery_timeout, (int, float))
            or isinstance(recovery_timeout, bool)
            or not math.isfinite(recovery_timeout)
            or recovery_timeout <= 0
        ):
            raise ValueError("Recovery timeout must be finite and positive.")

        self.failure_threshold = failure_threshold
        self.recovery_timeout = float(recovery_timeout)
        self.failure_count = 0
        self.state = "closed"
        self.opened_at = 0.0
        self.probe_in_progress = False
        self._generation = 0
        self._lock = Lock()

    def try_acquire(self) -> RequestPermit | None:
        with self._lock:
            if self.state == "closed":
                return RequestPermit(self._generation)

            if self.state == "open":
                if monotonic() - self.opened_at < self.recovery_timeout:
                    return None

                self.state = "half-open"
                self.probe_in_progress = True
                return RequestPermit(self._generation, is_probe=True)

            return None

    def record_success(self, permit: RequestPermit) -> None:
        with self._lock:
            if permit.generation != self._generation:
                return

            if permit.is_probe:
                if self.state != "half-open" or not self.probe_in_progress:
                    return

                self.failure_count = 0
                self.state = "closed"
                self.probe_in_progress = False
                self._generation += 1
                return

            if self.state != "closed":
                return

            self.failure_count = 0

    def record_failure(self, permit: RequestPermit) -> None:
        with self._lock:
            if permit.generation != self._generation:
                return

            if permit.is_probe:
                if self.state != "half-open" or not self.probe_in_progress:
                    return

                self._open_circuit()
                return

            if self.state != "closed":
                return

            self.failure_count += 1

            if self.failure_count >= self.failure_threshold:
                self._open_circuit()

    def _open_circuit(self) -> None:
        self.state = "open"
        self.opened_at = monotonic()
        self.probe_in_progress = False
        self._generation += 1
