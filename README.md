# API Gateway

A lightweight API gateway built with Python and FastAPI. It routes requests to backend services and handles authentication, rate limiting, retries, and failure protection.

## Features

- API key authentication
- Service-based request routing
- Per-key sliding-window rate limiting
- Independent circuit breakers for backend services
- Retry handling for selected HTTP methods
- Request body size validation
- Request ID generation and propagation
- Upstream timeout handling
- Proxy header filtering
- Request logging
- Health and gateway status endpoints

## Tech Stack

- **Python 3.13** - Programming language
- **FastAPI** - API framework
- **HTTPX** - HTTP client for backend communication
- **Uvicorn** - ASGI server

## Architecture

### Request Flow Diagram

```mermaid
flowchart TD
    A[Client] --> B[Request ID Middleware]
    B --> C[API Key Authentication]
    C --> D[Backend Service Lookup]
    D --> E[Request Body Validation]
    E --> F[Rate Limiter]
    F --> G[Circuit Breaker]
    G --> H[Build Upstream Request]
    H --> I[HTTPX Client]

    I --> J{Selected Backend}
    J --> K[Users Service]
    J --> L[Orders Service]

    K --> M[Upstream Result]
    L --> M

    M --> N{Retryable failure?}
    N -->|Yes, eligible method and retry available| I
    N -->|No or retries exhausted| O[Response Handling]

    O --> P[Request Logging]
    P --> Q[Client]
```

The gateway retries eligible requests once after connection errors or HTTP 5xx responses. Transport errors return 502 or 504 responses.

The gateway acts as the entry point for backend services. It authenticates requests, checks the target service, applies traffic controls, and forwards requests through an asynchronous HTTP client.

The project includes two example backend services: Users and Orders.

See [Architecture](docs/architecture.md) for the request flow and component details.

## Requirements

- Python 3.13
- pip

## Installation

Create a virtual environment:

```bash
python -m venv .venv
```

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

## Configuration

Set the following environment variables before starting the gateway.

| Variable | Default | Description |
|---|---:|---|
| `API_KEYS` | Required | Comma-separated API keys |
| `REQUEST_LIMIT` | `60` | Requests allowed per key |
| `RATE_WINDOW_SECONDS` | `60` | Rate limit window in seconds |
| `UPSTREAM_TIMEOUT_SECONDS` | `10` | Backend request timeout |
| `MAX_REQUEST_BODY_BYTES` | `1048576` | Maximum incoming request body size |
| `USERS_SERVICE_URL` | `http://127.0.0.1:8101` | Users backend URL |
| `ORDERS_SERVICE_URL` | `http://127.0.0.1:8102` | Orders backend URL |

`API_KEYS` must contain at least one non-empty key. There is no built-in API key.

The `.env.example` file provides a configuration template. The application reads environment variables directly and does not automatically load `.env` files.

## Running the Services

Start the Users backend:

```bash
python -m uvicorn app.backends.users:app --host 127.0.0.1 --port 8101
```

Start the Orders backend:

```bash
python -m uvicorn app.backends.orders:app --host 127.0.0.1 --port 8102
```

Start the gateway:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Gateway URL: `http://127.0.0.1:8000`

API documentation: `http://127.0.0.1:8000/docs`

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Gateway health |
| GET | `/services` | Configured backend services |
| GET | `/gateway/status` | Circuit breaker status |
| GET | `/api/users/profile` | Users service profile |
| GET | `/api/users/users` | List users |
| GET | `/api/users/users/{user_id}` | Get a user |
| POST | `/api/users/users` | Create a user |
| GET | `/api/orders/orders` | List orders |
| GET | `/api/orders/orders/{order_id}` | Get an order |
| POST | `/api/orders/orders` | Create an order |

The gateway also supports forwarding other paths and the methods `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`, and `HEAD` for configured services.

Protected endpoints require the `X-API-Key` header. The `/health` endpoint is public.

Example request:

```bash
curl -H "X-API-Key: YOUR_API_KEY" \
  http://127.0.0.1:8000/api/users/users
```

## Request Handling

- Missing API keys return `401`; invalid keys return `403`.
- Requests exceeding the rate limit return `429` with a `Retry-After` header.
- Unknown services return `404`.
- Oversized request bodies return `413`.
- Upstream transport errors return `502`; timeouts return `504`.
- Requests blocked by an open circuit breaker return `503`.

The gateway retries `GET`, `HEAD`, and `OPTIONS` requests once after a connection error or an HTTP 5xx response. Other methods are not automatically retried.

## Testing

Run the test suite:

```bash
python -m pytest -v
```

Run lint checks:

```bash
ruff check app tests
```

Check formatting:

```bash
ruff format --check app tests
```

Check installed dependencies:

```bash
python -m pip check
```

## Limitations

- Rate limiter and circuit breaker state are stored in process memory.
- Backend records are stored in memory and are lost when the service restarts.
- The gateway does not share state across multiple instances.
- Request and response bodies are buffered.
- Incoming request bodies have a size limit; upstream response bodies do not have an equivalent configured limit.
- API key authentication uses shared keys and does not provide user identity management.

## License

Licensed under the MIT License. See [LICENSE](LICENSE).
