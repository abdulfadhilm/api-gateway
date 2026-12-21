import pytest

from app.config import Settings


def valid_settings(**overrides):
    values = {
        "api_keys": ("test-key",),
        "request_limit": 60,
        "rate_window_seconds": 60,
        "upstream_timeout_seconds": 10.0,
        "max_request_body_bytes": 1048576,
        "backend_services": {
            "users": "http://127.0.0.1:8101",
            "orders": "http://127.0.0.1:8102",
        },
    }
    values.update(overrides)
    return Settings(**values)


def test_valid_configuration_is_accepted():
    settings = valid_settings()

    assert settings.request_limit == 60
    assert settings.max_request_body_bytes == 1048576
    assert "users" in settings.backend_services


@pytest.mark.parametrize(
    "overrides",
    [
        {"api_keys": ()},
        {"api_keys": ("",)},
        {"request_limit": 0},
        {"rate_window_seconds": 0},
        {"upstream_timeout_seconds": 0},
        {"upstream_timeout_seconds": float("nan")},
        {"upstream_timeout_seconds": float("inf")},
        {"upstream_timeout_seconds": float("-inf")},
        {"max_request_body_bytes": 0},
        {"max_request_body_bytes": -1},
        {"backend_services": {}},
    ],
)
def test_invalid_configuration_is_rejected(overrides):
    with pytest.raises(ValueError):
        valid_settings(**overrides)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://127.0.0.1:8101",
        "http://",
        "http://user:password@127.0.0.1:8101",
        "http://127.0.0.1:8101?token=secret",
        "http://127.0.0.1:8101#fragment",
        "http://127.0.0.1:99999",
    ],
)
def test_invalid_backend_urls_are_rejected(url):
    with pytest.raises(ValueError):
        valid_settings(backend_services={"users": url})
