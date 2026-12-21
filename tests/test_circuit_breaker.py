import time

import pytest

from app.gateway.circuit_breaker import CircuitBreaker


def test_circuit_opens_after_failure_threshold():
    breaker = CircuitBreaker(failure_threshold=2)

    first = breaker.try_acquire()
    assert first is not None
    breaker.record_failure(first)

    assert breaker.state == "closed"

    second = breaker.try_acquire()
    assert second is not None
    breaker.record_failure(second)

    assert breaker.state == "open"
    assert breaker.try_acquire() is None


def test_success_resets_failure_count():
    breaker = CircuitBreaker(failure_threshold=2)

    permit = breaker.try_acquire()
    assert permit is not None
    breaker.record_failure(permit)

    success_permit = breaker.try_acquire()
    assert success_permit is not None
    breaker.record_success(success_permit)

    assert breaker.state == "closed"
    assert breaker.failure_count == 0


def test_open_circuit_moves_to_half_open_after_timeout():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0.01,
    )

    permit = breaker.try_acquire()
    assert permit is not None
    breaker.record_failure(permit)

    time.sleep(0.02)

    probe = breaker.try_acquire()
    assert probe is not None
    assert probe.is_probe is True
    assert breaker.state == "half-open"

    assert breaker.try_acquire() is None


def test_half_open_failure_reopens_circuit():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0.01,
    )

    permit = breaker.try_acquire()
    assert permit is not None
    breaker.record_failure(permit)

    time.sleep(0.02)

    probe = breaker.try_acquire()
    assert probe is not None
    breaker.record_failure(probe)

    assert breaker.state == "open"
    assert breaker.probe_in_progress is False


def test_half_open_success_closes_circuit():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0.01,
    )

    permit = breaker.try_acquire()
    assert permit is not None
    breaker.record_failure(permit)

    time.sleep(0.02)

    probe = breaker.try_acquire()
    assert probe is not None
    breaker.record_success(probe)

    assert breaker.state == "closed"
    assert breaker.failure_count == 0
    assert breaker.probe_in_progress is False


def test_stale_success_cannot_close_newly_opened_circuit():
    breaker = CircuitBreaker(failure_threshold=1)

    older_permit = breaker.try_acquire()
    newer_permit = breaker.try_acquire()

    assert older_permit is not None
    assert newer_permit is not None

    breaker.record_failure(older_permit)
    assert breaker.state == "open"

    breaker.record_success(newer_permit)

    assert breaker.state == "open"


def test_stale_failure_cannot_change_newer_circuit_state():
    breaker = CircuitBreaker(failure_threshold=1)

    older_permit = breaker.try_acquire()
    newer_permit = breaker.try_acquire()

    assert older_permit is not None
    assert newer_permit is not None

    breaker.record_failure(older_permit)
    assert breaker.state == "open"

    breaker.record_failure(newer_permit)

    assert breaker.state == "open"
    assert breaker.failure_count == 1


def test_stale_request_cannot_close_half_open_circuit():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0.01,
    )

    older_permit = breaker.try_acquire()
    assert older_permit is not None
    breaker.record_failure(older_permit)

    time.sleep(0.02)

    probe = breaker.try_acquire()
    assert probe is not None
    assert breaker.state == "half-open"

    breaker.record_success(older_permit)

    assert breaker.state == "half-open"
    assert breaker.probe_in_progress is True

    breaker.record_success(probe)

    assert breaker.state == "closed"


@pytest.mark.parametrize(
    "recovery_timeout",
    [0, -1, float("inf"), float("-inf"), float("nan")],
)
def test_invalid_recovery_timeout_is_rejected(recovery_timeout):
    with pytest.raises(ValueError):
        CircuitBreaker(recovery_timeout=recovery_timeout)


@pytest.mark.parametrize(
    "failure_threshold",
    [0, -1, 1.5, True],
)
def test_invalid_failure_threshold_is_rejected(failure_threshold):
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=failure_threshold)
