import time

from app.gateway.rate_limiter import RateLimiter


def test_requests_within_limit_are_allowed():
    limiter = RateLimiter(limit=2, window_seconds=60)

    assert limiter.check("client-1") == (True, 0)
    assert limiter.check("client-1") == (True, 0)


def test_requests_over_limit_are_rejected():
    limiter = RateLimiter(limit=1, window_seconds=60)

    assert limiter.check("client-1") == (True, 0)

    allowed, retry_after = limiter.check("client-1")

    assert allowed is False
    assert retry_after >= 1


def test_clients_have_separate_limits():
    limiter = RateLimiter(limit=1, window_seconds=60)

    assert limiter.check("client-1") == (True, 0)
    assert limiter.check("client-2") == (True, 0)


def test_expired_client_histories_are_removed():
    limiter = RateLimiter(limit=2, window_seconds=60)

    limiter.requests["inactive-client"].append(time.monotonic() - 120)

    allowed, retry_after = limiter.check("active-client")

    assert allowed is True
    assert retry_after == 0
    assert "inactive-client" not in limiter.requests
    assert "active-client" in limiter.requests
