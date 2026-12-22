# Architecture

## Overview

The API gateway provides a single entry point for the configured Users and Orders services. It handles authentication, routing, traffic limits, and upstream communication.

## Request Flow

1. Request ID middleware validates the incoming request ID or generates one.
2. API key authentication checks the `X-API-Key` header.
3. The gateway identifies the configured backend service.
4. The request body is checked against the configured size limit.
5. The rate limiter checks the API key's request history.
6. The circuit breaker checks whether the backend can receive requests.
7. The HTTPX client forwards the request to the backend.
8. The gateway returns the backend response and its trusted request ID.

## Components

| File | Responsibility |
|---|---|
| `app/main.py` | Gateway routes, middleware, request forwarding, and application lifecycle |
| `app/config.py` | Environment configuration and validation |
| `app/gateway/authentication.py` | API key authentication |
| `app/gateway/rate_limiter.py` | Per-key sliding-window rate limiting |
| `app/gateway/circuit_breaker.py` | Backend failure protection |
| `app/backends/users.py` | Users service |
| `app/backends/orders.py` | Orders service |

## Routing

Requests use the following route format:

```text
/api/{service}/{path}
```

The service name is matched against the configured backend services. The remaining path and query parameters are forwarded to the selected backend.

The gateway supports `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`, and `HEAD`.

## Authentication and Traffic Control

API keys are supplied through the `X-API-Key` header and checked using constant-time comparison.

The rate limiter maintains a separate sliding request window for each API key. Requests over the configured limit are rejected with `429`.

Each backend has its own circuit breaker:

- **Closed:** Requests can pass through.
- **Open:** Requests are blocked after repeated failures.
- **Half-open:** A single recovery probe is allowed.

The default circuit breaker opens after three failures and uses a 15-second recovery timeout.

## Upstream Communication

The gateway uses a shared asynchronous HTTPX client with a configured timeout.

`GET`, `HEAD`, and `OPTIONS` requests can be retried once after a connection error or an HTTP 5xx response. Other methods are sent once.

Hop-by-hop headers and untrusted forwarding headers are filtered before forwarding. The gateway also removes upstream request IDs and sets its own trusted `X-Request-ID` on the response.

## Observability

The gateway generates or validates a request ID for each request, forwards it to the backend, and includes it in the response.

Request logs record the request ID, method, path, response status, and duration.

The `/health` endpoint reports gateway health. The protected `/gateway/status` endpoint reports each backend circuit breaker's state and failure count.

## Limitations

Rate limiter state, circuit breaker state, and backend records are stored in process memory. They are not shared across instances, and backend records do not persist after a restart.

Request and response bodies are buffered. Incoming request bodies have a configured size limit, but upstream response bodies do not have an equivalent limit.
