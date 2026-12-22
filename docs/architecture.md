# Architecture

## Overview

The API Gateway provides a central entry point for configured backend services. It applies authentication, service routing, request body size validation, rate limiting, resilience controls, and request tracking before forwarding requests.

## Request Flow

Client Request
    |
Request ID Middleware
    |
API Key Authentication
    |
Service Allowlist
    |
Request Body Size Check
    |
Rate Limiter
    |
Circuit Breaker
    |
HTTPX Upstream Client
    |
Users Backend or Orders Backend
    |
Gateway Response

## Components

- `app/main.py`: Gateway application, middleware, service routing, upstream communication, and lifecycle management.
- `app/config.py`: Environment-based configuration and validation.
- `app/gateway/authentication.py`: API key validation.
- `app/gateway/rate_limiter.py`: Process-local sliding-window rate limiter.
- `app/gateway/circuit_breaker.py`: Closed, open, and half-open circuit breaker.
- `app/backends/users.py`: Demonstration users backend.
- `app/backends/orders.py`: Demonstration orders backend.

## Resilience

- Upstream requests use a configured timeout.
- Selected safe HTTP methods can be retried.
- Circuit breakers maintain independent state per configured service.
- Oversized incoming request bodies are rejected before rate-limit and circuit-breaker admission.
- Hop-by-hop and selected untrusted forwarding headers are filtered.

## Limitations

Rate limiting, circuit breaker state, and backend data are held in process memory. Request and response bodies are buffered. Incoming request bodies are limited, but upstream response bodies do not have an equivalent configured size limit. This implementation is intended as a local demonstration, not a distributed or production-ready gateway.