import asyncio
import gzip

import httpx

from app.backends.orders import app as orders_app
from app.backends.users import app as users_app
from app.gateway.rate_limiter import RateLimiter
from app.main import app

API_KEY = "test-only-key-do-not-use"


def run_request(application, method, path, **kwargs):
    async def execute():
        async with application.router.lifespan_context(application):
            transport = httpx.ASGITransport(app=application)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
            ) as client:
                return await client.request(method, path, **kwargs)

    return asyncio.run(execute())


def run_gateway_request(method, path, handler, **kwargs):
    async def execute():
        async with app.router.lifespan_context(app):
            await app.state.http_client.aclose()
            app.state.http_client = httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            )

            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://gateway.test",
            ) as client:
                headers = kwargs.pop("headers", {})
                headers["X-API-Key"] = API_KEY

                return await client.request(
                    method,
                    path,
                    headers=headers,
                    **kwargs,
                )

    return asyncio.run(execute())


def test_health_endpoint():
    response = run_request(app, "GET", "/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_services_endpoint():
    response = run_request(
        app,
        "GET",
        "/services",
        headers={"X-API-Key": API_KEY},
    )

    assert response.status_code == 200
    assert "users" in response.json()["services"]
    assert "orders" in response.json()["services"]
    assert "base_url" not in response.json()["services"]["users"]


def test_services_endpoint_requires_api_key():
    response = run_request(app, "GET", "/services")

    assert response.status_code == 401


def test_gateway_status_requires_api_key():
    response = run_request(app, "GET", "/gateway/status")

    assert response.status_code == 401


def test_gateway_status_returns_circuit_information():
    response = run_request(
        app,
        "GET",
        "/gateway/status",
        headers={"X-API-Key": API_KEY},
    )

    assert response.status_code == 200
    assert response.json()["services"]["users"]["circuit_breaker"] == "closed"
    assert response.json()["services"]["orders"]["circuit_breaker"] == "closed"


def test_missing_api_key_is_rejected():
    response = run_request(app, "GET", "/api/users/profile")

    assert response.status_code == 401


def test_invalid_api_key_is_rejected():
    response = run_request(
        app,
        "GET",
        "/api/users/profile",
        headers={"X-API-Key": "invalid-key"},
    )

    assert response.status_code == 403


def test_request_id_is_returned():
    response = run_request(
        app,
        "GET",
        "/health",
        headers={"X-Request-ID": "gateway-test-123"},
    )

    assert response.headers["X-Request-ID"] == "gateway-test-123"


def test_users_backend_health():
    response = run_request(users_app, "GET", "/health")

    assert response.status_code == 200
    assert response.json()["service"] == "users"


def test_orders_backend_health():
    response = run_request(orders_app, "GET", "/health")

    assert response.status_code == 200
    assert response.json()["service"] == "orders"


def test_users_backend_returns_users():
    response = run_request(users_app, "GET", "/users")

    assert response.status_code == 200
    assert len(response.json()["users"]) >= 2


def test_orders_backend_returns_orders():
    response = run_request(orders_app, "GET", "/orders")

    assert response.status_code == 200
    assert len(response.json()["orders"]) >= 2


def test_users_backend_returns_404_for_unknown_user():
    response = run_request(users_app, "GET", "/users/999")

    assert response.status_code == 404


def test_gateway_forwards_get_request_and_query_parameters():
    received = []

    def handler(request):
        received.append(request)

        return httpx.Response(
            200,
            json={
                "path": request.url.path,
                "search": request.url.params["search"],
            },
        )

    response = run_gateway_request(
        "GET",
        "/api/users/users?search=alex",
        handler,
        headers={"X-Request-ID": "integration-test-1"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "path": "/users",
        "search": "alex",
    }
    assert len(received) == 1
    assert received[0].headers["X-Request-ID"] == "integration-test-1"
    assert "X-API-Key" not in received[0].headers


def test_gateway_replaces_upstream_request_id():
    def handler(request):
        return httpx.Response(
            200,
            json={"status": "ok"},
            headers=[
                ("X-Request-ID", "untrusted-upstream-id"),
                ("X-Request-ID", "another-untrusted-id"),
            ],
        )

    response = run_gateway_request(
        "GET",
        "/api/users/profile",
        handler,
        headers={"X-Request-ID": "trusted-client-id"},
    )

    assert response.status_code == 200
    assert response.headers.get_list("X-Request-ID") == ["trusted-client-id"]


def test_gateway_forwards_post_body():
    received = []

    def handler(request):
        received.append(request)

        return httpx.Response(
            201,
            json={"created": True},
        )

    response = run_gateway_request(
        "POST",
        "/api/users/users",
        handler,
        json={"name": "Jordan", "email": "jordan@example.test"},
    )

    assert response.status_code == 201
    assert response.json()["created"] is True
    assert len(received) == 1
    assert received[0].read() == (b'{"name":"Jordan","email":"jordan@example.test"}')
    assert "X-API-Key" not in received[0].headers


def test_gateway_preserves_upstream_404():
    def handler(request):
        return httpx.Response(
            404,
            json={"detail": "User not found."},
        )

    response = run_gateway_request(
        "GET",
        "/api/users/users/999",
        handler,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "User not found."


def test_gateway_rejects_unknown_service():
    called = []

    def handler(request):
        called.append(request)
        return httpx.Response(200)

    response = run_gateway_request(
        "GET",
        "/api/payments/transactions",
        handler,
    )

    assert response.status_code == 404
    assert called == []


def test_gateway_retries_get_after_upstream_503():
    attempts = []

    def handler(request):
        attempts.append(request)

        if len(attempts) == 1:
            return httpx.Response(503, json={"detail": "Temporarily unavailable"})

        return httpx.Response(200, json={"status": "recovered"})

    response = run_gateway_request(
        "GET",
        "/api/users/profile",
        handler,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "recovered"
    assert len(attempts) == 2


def test_gateway_does_not_retry_post_after_connection_error():
    attempts = []

    def handler(request):
        attempts.append(request)
        raise httpx.ConnectError("Connection failed", request=request)

    response = run_gateway_request(
        "POST",
        "/api/users/users",
        handler,
        json={"name": "Jordan", "email": "jordan@example.test"},
    )

    assert response.status_code == 502
    assert len(attempts) == 1


def test_gateway_maps_upstream_timeout_to_504():
    attempts = []

    def handler(request):
        attempts.append(request)
        raise httpx.ReadTimeout("Upstream timed out", request=request)

    response = run_gateway_request(
        "GET",
        "/api/users/profile",
        handler,
    )

    assert response.status_code == 504
    assert len(attempts) == 2


def test_gateway_opens_circuit_after_repeated_failures():
    async def execute():
        attempts = []

        def handler(request):
            attempts.append(request)
            raise httpx.ConnectError("Connection failed", request=request)

        async with app.router.lifespan_context(app):
            await app.state.http_client.aclose()
            app.state.http_client = httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            )

            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://gateway.test",
            ) as client:
                headers = {"X-API-Key": API_KEY}

                for _ in range(3):
                    response = await client.get(
                        "/api/users/profile",
                        headers=headers,
                    )
                    assert response.status_code == 502

                assert app.state.circuit_breakers["users"].state == "open"

                attempts_before_block = len(attempts)

                response = await client.get(
                    "/api/users/profile",
                    headers=headers,
                )

                assert response.status_code == 503
                assert len(attempts) == attempts_before_block

    asyncio.run(execute())


def test_gateway_rate_limit_blocks_excess_requests():
    async def execute():
        def handler(request):
            return httpx.Response(200, json={"status": "ok"})

        async with app.router.lifespan_context(app):
            await app.state.http_client.aclose()
            app.state.http_client = httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            )
            app.state.rate_limiter = RateLimiter(1, 60)

            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://gateway.test",
            ) as client:
                headers = {"X-API-Key": API_KEY}

                first = await client.get(
                    "/api/users/profile",
                    headers=headers,
                )
                second = await client.get(
                    "/api/users/profile",
                    headers=headers,
                )

                assert first.status_code == 200
                assert second.status_code == 429
                assert "Retry-After" in second.headers

    asyncio.run(execute())


def test_gateway_removes_untrusted_request_headers():
    received = []

    def handler(request):
        received.append(request)
        return httpx.Response(200, json={"status": "ok"})

    response = run_gateway_request(
        "GET",
        "/api/users/profile",
        handler,
        headers={
            "Connection": "Authorization, X-Private",
            "Authorization": "untrusted-value",
            "X-Private": "internal-value",
            "X-Forwarded-For": "203.0.113.10",
            "Forwarded": "for=203.0.113.10",
        },
    )

    assert response.status_code == 200
    assert len(received) == 1
    assert "authorization" not in received[0].headers
    assert "x-private" not in received[0].headers
    assert "x-forwarded-for" not in received[0].headers
    assert "forwarded" not in received[0].headers


def test_gateway_removes_connection_nominated_response_headers():
    def handler(request):
        return httpx.Response(
            200,
            json={"status": "ok"},
            headers={
                "Connection": "X-Private",
                "X-Private": "internal-value",
                "X-Visible": "public-value",
            },
        )

    response = run_gateway_request(
        "GET",
        "/api/users/profile",
        handler,
    )

    assert response.status_code == 200
    assert "x-private" not in response.headers
    assert response.headers["x-visible"] == "public-value"


def test_gateway_rejects_oversized_request_body():
    received = []

    def handler(request):
        received.append(request)
        return httpx.Response(200)

    oversized_body = b"x" * (1024 * 1024 + 1)

    response = run_gateway_request(
        "POST",
        "/api/users/users",
        handler,
        content=oversized_body,
        headers={"Content-Type": "application/octet-stream"},
    )

    assert response.status_code == 413
    assert received == []


def test_gateway_accepts_request_within_body_limit():
    received = []

    def handler(request):
        received.append(request)
        return httpx.Response(201, json={"created": True})

    response = run_gateway_request(
        "POST",
        "/api/users/users",
        handler,
        content=b"small request",
        headers={"Content-Type": "application/octet-stream"},
    )

    assert response.status_code == 201
    assert len(received) == 1
    assert received[0].content == b"small request"


def test_oversized_request_does_not_consume_rate_limit():
    async def execute():
        received = []

        def handler(request):
            received.append(request)
            return httpx.Response(200, json={"status": "ok"})

        async with app.router.lifespan_context(app):
            await app.state.http_client.aclose()
            app.state.http_client = httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            )
            app.state.rate_limiter = RateLimiter(1, 60)

            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://gateway.test",
            ) as client:
                headers = {"X-API-Key": API_KEY}

                oversized = await client.post(
                    "/api/users/users",
                    headers=headers,
                    content=b"x" * (1024 * 1024 + 1),
                )

                valid = await client.get(
                    "/api/users/profile",
                    headers=headers,
                )

                assert oversized.status_code == 413
                assert valid.status_code == 200
                assert len(received) == 1

    asyncio.run(execute())


def test_oversized_request_does_not_consume_half_open_probe():
    async def execute():
        received = []

        def handler(request):
            received.append(request)
            return httpx.Response(200)

        async with app.router.lifespan_context(app):
            await app.state.http_client.aclose()
            app.state.http_client = httpx.AsyncClient(
                transport=httpx.MockTransport(handler)
            )

            breaker = app.state.circuit_breakers["users"]
            breaker.state = "open"
            breaker.opened_at = 0.0
            breaker.probe_in_progress = False

            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://gateway.test",
            ) as client:
                response = await client.post(
                    "/api/users/users",
                    headers={"X-API-Key": API_KEY},
                    content=b"x" * (1024 * 1024 + 1),
                )

                assert response.status_code == 413
                assert breaker.state == "open"
                assert breaker.probe_in_progress is False
                assert received == []

    asyncio.run(execute())


def test_gateway_preserves_multiple_set_cookie_headers():
    def handler(request):
        return httpx.Response(
            200,
            content=b"ok",
            headers=[
                ("Set-Cookie", "session=first; Path=/; HttpOnly"),
                ("Set-Cookie", "preference=second; Path=/"),
            ],
        )

    response = run_gateway_request(
        "GET",
        "/api/users/profile",
        handler,
    )

    cookies = response.headers.get_list("set-cookie")

    assert response.status_code == 200
    assert len(cookies) == 2
    assert "session=first" in cookies[0]
    assert "preference=second" in cookies[1]


def test_gateway_removes_stale_compression_metadata():
    original_body = b'{"status":"compressed response"}'
    compressed_body = gzip.compress(original_body)

    def handler(request):
        return httpx.Response(
            200,
            content=compressed_body,
            headers={
                "Content-Type": "application/json",
                "Content-Encoding": "gzip",
                "Content-Length": str(len(compressed_body)),
            },
        )

    response = run_gateway_request(
        "GET",
        "/api/users/profile",
        handler,
    )

    assert response.status_code == 200
    assert response.content == original_body
    assert "content-encoding" not in response.headers
    assert response.json()["status"] == "compressed response"
