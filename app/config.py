import math
import os
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    api_keys: tuple[str, ...]
    request_limit: int
    rate_window_seconds: int
    upstream_timeout_seconds: float
    max_request_body_bytes: int
    backend_services: dict[str, str]

    def __post_init__(self):
        if not self.api_keys or any(not key.strip() for key in self.api_keys):
            raise ValueError("At least one non-empty API key is required.")

        if self.request_limit < 1:
            raise ValueError("Request limit must be positive.")

        if self.rate_window_seconds < 1:
            raise ValueError("Rate window must be positive.")

        if not math.isfinite(self.upstream_timeout_seconds):
            raise ValueError("Upstream timeout must be finite.")

        if self.upstream_timeout_seconds <= 0:
            raise ValueError("Upstream timeout must be positive.")

        if self.max_request_body_bytes < 1:
            raise ValueError("Maximum request body size must be positive.")

        if not self.backend_services:
            raise ValueError("At least one backend service is required.")

        for name, url in self.backend_services.items():
            if not name.strip():
                raise ValueError("Backend service names cannot be empty.")

            try:
                parsed = urlsplit(url)
                valid_port = parsed.port is None or 1 <= parsed.port <= 65535
            except ValueError:
                valid_port = False
                parsed = None

            if (
                parsed is None
                or parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or not valid_port
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    f"Invalid backend URL configured for service '{name}'."
                )


def load_settings() -> Settings:
    keys = tuple(
        key.strip()
        for key in os.getenv("API_KEYS", "local-demo-key").split(",")
        if key.strip()
    )

    return Settings(
        api_keys=keys,
        request_limit=int(os.getenv("REQUEST_LIMIT", "60")),
        rate_window_seconds=int(os.getenv("RATE_WINDOW_SECONDS", "60")),
        upstream_timeout_seconds=float(os.getenv("UPSTREAM_TIMEOUT_SECONDS", "10")),
        max_request_body_bytes=int(os.getenv("MAX_REQUEST_BODY_BYTES", "1048576")),
        backend_services={
            "users": os.getenv(
                "USERS_SERVICE_URL",
                "http://127.0.0.1:8101",
            ).rstrip("/"),
            "orders": os.getenv(
                "ORDERS_SERVICE_URL",
                "http://127.0.0.1:8102",
            ).rstrip("/"),
        },
    )


settings = load_settings()
