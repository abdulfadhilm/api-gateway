import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.config import settings
from app.gateway.authentication import authenticate
from app.gateway.circuit_breaker import CircuitBreaker
from app.gateway.rate_limiter import RateLimiter

logger = logging.getLogger("api_gateway")

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
}

UNTRUSTED_FORWARDING_HEADERS = {
    "forwarded",
    "x-forwarded-for",
    "x-forwarded-host",
    "x-forwarded-proto",
}


def filter_proxy_headers(headers, strip_forwarding=False):
    connection_tokens = {
        token.strip().lower()
        for token in headers.get("connection", "").split(",")
        if token.strip()
    }

    blocked_headers = HOP_BY_HOP_HEADERS | connection_tokens

    if strip_forwarding:
        blocked_headers |= UNTRUSTED_FORWARDING_HEADERS

    return [
        (name.decode("latin-1"), value.decode("latin-1"))
        for name, value in headers.raw
        if name.decode("latin-1").lower() not in blocked_headers
    ]


def build_proxy_response(upstream_response, request_id):
    response = Response(
        content=upstream_response.content,
        status_code=upstream_response.status_code,
    )

    forwarded_headers = filter_proxy_headers(upstream_response.headers)
    response.raw_headers.extend(
        (name.encode("latin-1"), value.encode("latin-1"))
        for name, value in forwarded_headers
        if name.lower() not in {"content-length", "content-encoding"}
    )
    response.raw_headers.append((b"x-request-id", request_id.encode("latin-1")))

    return response


RETRYABLE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_RETRIES = 1


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.http_client = httpx.AsyncClient(
        timeout=settings.upstream_timeout_seconds,
        follow_redirects=False,
    )
    application.state.rate_limiter = RateLimiter(
        settings.request_limit,
        settings.rate_window_seconds,
    )
    application.state.circuit_breakers = {
        name: CircuitBreaker() for name in settings.backend_services
    }

    yield

    await application.state.http_client.aclose()


app = FastAPI(
    title="API Gateway",
    description="A lightweight API gateway with authentication and traffic controls.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_tracking(request: Request, call_next):
    supplied_id = request.headers.get("X-Request-ID", "")
    request_id = (
        supplied_id
        if re.fullmatch(r"[A-Za-z0-9._-]{1,128}", supplied_id)
        else str(uuid.uuid4())
    )

    request.state.request_id = request_id
    started_at = time.perf_counter()

    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id

    logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%.2f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started_at) * 1000,
    )

    return response


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "api-gateway"}


@app.get("/services")
async def list_services(api_key: str = Depends(authenticate)):
    return {
        "services": {name: {"configured": True} for name in settings.backend_services}
    }


@app.get("/gateway/status")
async def gateway_status(api_key: str = Depends(authenticate)):
    return {
        "services": {
            name: {
                "circuit_breaker": breaker.state,
                "failure_count": breaker.failure_count,
            }
            for name, breaker in app.state.circuit_breakers.items()
        }
    }


async def read_limited_body(request: Request, max_bytes: int) -> bytes:
    content_length = request.headers.get("content-length")

    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length header.",
            ) from None

        if declared_length < 0:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length header.",
            )

        if declared_length > max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Request body exceeds the configured size limit.",
            )

    chunks = []
    total_bytes = 0

    async for chunk in request.stream():
        total_bytes += len(chunk)

        if total_bytes > max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Request body exceeds the configured size limit.",
            )

        chunks.append(chunk)

    return b"".join(chunks)


async def forward_request(
    request: Request,
    service: str,
    path: str,
    api_key: str,
):
    base_url = settings.backend_services.get(service)

    if base_url is None:
        raise HTTPException(status_code=404, detail="Unknown backend service.")

    body = await read_limited_body(request, settings.max_request_body_bytes)

    limiter = request.app.state.rate_limiter
    allowed, retry_after = limiter.check(api_key)

    if not allowed:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded."},
            headers={"Retry-After": str(retry_after)},
        )

    breaker = request.app.state.circuit_breakers[service]

    permit = breaker.try_acquire()
    if permit is None:
        raise HTTPException(
            status_code=503,
            detail="Backend circuit is open.",
            headers={"Retry-After": "15"},
        )

    target_url = f"{base_url}/{path.lstrip('/')}"

    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    headers = [
        (name, value)
        for name, value in filter_proxy_headers(
            request.headers,
            strip_forwarding=True,
        )
        if name.lower() not in {"x-api-key", "x-request-id"}
    ]
    headers.append(("X-Request-ID", request.state.request_id))

    attempts = MAX_RETRIES + 1 if request.method in RETRYABLE_METHODS else 1
    upstream_response = None
    last_error = None

    for attempt in range(attempts):
        try:
            upstream_response = await request.app.state.http_client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body,
            )

            if upstream_response.status_code < 500:
                break

            if attempt + 1 < attempts:
                continue

            breaker.record_failure(permit)

            return build_proxy_response(
                upstream_response,
                request.state.request_id,
            )

        except httpx.RequestError as exc:
            last_error = exc

            if attempt + 1 < attempts:
                continue

            breaker.record_failure(permit)

    if last_error is not None:
        if isinstance(last_error, httpx.TimeoutException):
            raise HTTPException(
                status_code=504,
                detail="Backend service timed out.",
            ) from None

        raise HTTPException(
            status_code=502,
            detail="Backend service is unavailable.",
        ) from None

    if upstream_response is None:
        breaker.record_failure(permit)
        raise HTTPException(
            status_code=502,
            detail="Backend service returned no response.",
        )

    breaker.record_success(permit)

    return build_proxy_response(
        upstream_response,
        request.state.request_id,
    )


@app.api_route(
    "/api/{service}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def proxy_service_root(
    request: Request,
    service: str,
    api_key: str = Depends(authenticate),
):
    return await forward_request(request, service, "", api_key)


@app.api_route(
    "/api/{service}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def proxy_service_path(
    request: Request,
    service: str,
    path: str,
    api_key: str = Depends(authenticate),
):
    return await forward_request(request, service, path, api_key)
