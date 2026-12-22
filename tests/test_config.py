import pytest

from app.config import Settings, load_settings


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


def test_load_settings_uses_default_values(monkeypatch):
    variables = [
        "API_KEYS",
        "REQUEST_LIMIT",
        "RATE_WINDOW_SECONDS",
        "UPSTREAM_TIMEOUT_SECONDS",
        "MAX_REQUEST_BODY_BYTES",
        "USERS_SERVICE_URL",
        "ORDERS_SERVICE_URL",
    ]

    for variable in variables:
        monkeypatch.delenv(variable, raising=False)

    monkeypatch.setenv("API_KEYS", "test-only-key")
    settings = load_settings()

    assert settings.api_keys == ("test-only-key",)
    assert settings.request_limit == 60
    assert settings.rate_window_seconds == 60
    assert settings.upstream_timeout_seconds == 10.0
    assert settings.max_request_body_bytes == 1048576
    assert settings.backend_services == {
        "users": "http://127.0.0.1:8101",
        "orders": "http://127.0.0.1:8102",
    }


def test_load_settings_rejects_missing_api_keys(monkeypatch):
    monkeypatch.delenv("API_KEYS", raising=False)

    with pytest.raises(
        ValueError,
        match="At least one non-empty API key is required.",
    ):
        load_settings()


def test_load_settings_reads_environment_overrides(monkeypatch):
    monkeypatch.setenv("API_KEYS", " first-key, second-key ")
    monkeypatch.setenv("REQUEST_LIMIT", "25")
    monkeypatch.setenv("RATE_WINDOW_SECONDS", "30")
    monkeypatch.setenv("UPSTREAM_TIMEOUT_SECONDS", "5.5")
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "2048")
    monkeypatch.setenv("USERS_SERVICE_URL", "http://localhost:8101/")
    monkeypatch.setenv("ORDERS_SERVICE_URL", "https://localhost:8102/")

    settings = load_settings()

    assert settings.api_keys == ("first-key", "second-key")
    assert settings.request_limit == 25
    assert settings.rate_window_seconds == 30
    assert settings.upstream_timeout_seconds == 5.5
    assert settings.max_request_body_bytes == 2048
    assert settings.backend_services == {
        "users": "http://localhost:8101",
        "orders": "https://localhost:8102",
    }


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("REQUEST_LIMIT", "invalid"),
        ("RATE_WINDOW_SECONDS", "invalid"),
        ("UPSTREAM_TIMEOUT_SECONDS", "invalid"),
        ("MAX_REQUEST_BODY_BYTES", "invalid"),
    ],
)
def test_load_settings_rejects_invalid_numeric_values(monkeypatch, variable, value):
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValueError):
        load_settings()


def test_load_settings_rejects_empty_api_keys(monkeypatch):
    monkeypatch.setenv("API_KEYS", " , ")

    with pytest.raises(ValueError):
        load_settings()
