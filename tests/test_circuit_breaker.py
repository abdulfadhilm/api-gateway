from app.gateway.circuit_breaker import CircuitBreaker


def test_circuit_opens_after_failure_threshold():
    breaker = CircuitBreaker(failure_threshold=2)

    assert breaker.allow_request() is True
    breaker.record_failure()

    assert breaker.state == "closed"

    breaker.record_failure()

    assert breaker.state == "open"
    assert breaker.allow_request() is False


def test_success_resets_failure_count():
    breaker = CircuitBreaker(failure_threshold=2)

    breaker.record_failure()
    breaker.record_success()

    assert breaker.state == "closed"
    assert breaker.failure_count == 0


def test_open_circuit_moves_to_half_open_after_timeout():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0.01,
    )

    breaker.record_failure()

    import time

    time.sleep(0.02)

    assert breaker.allow_request() is True
    assert breaker.state == "half-open"

    assert breaker.allow_request() is False


def test_half_open_failure_reopens_circuit():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0.01,
    )

    breaker.record_failure()

    import time

    time.sleep(0.02)

    assert breaker.allow_request() is True

    breaker.record_failure()

    assert breaker.state == "open"


def test_half_open_success_closes_circuit():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0.01,
    )

    breaker.record_failure()

    import time

    time.sleep(0.02)

    assert breaker.allow_request() is True

    breaker.record_success()

    assert breaker.state == "closed"
    assert breaker.failure_count == 0
