# API Gateway

A lightweight API gateway built with Python and FastAPI. It provides centralized routing to backend services with API key authentication, rate limiting, request body size validation, request tracking, and circuit breaker protection.

## Features

- Centralized routing to configured backend services.
- API key authentication.
- Per-key sliding-window rate limiting.
- Independent circuit breakers for backend services.
- Limited retries for safe HTTP methods.
- Incoming request body size validation.
- Request ID generation and propagation.
- Request logging with status and duration.
- Upstream timeout handling.
- Hop-by-hop header filtering.
- Health and gateway status endpoints.
- Automated tests and continuous integration.

## Architecture

The client sends requests to the gateway. The gateway validates credentials, checks the configured service, applies request body size validation and rate limiting, and uses a circuit breaker before forwarding requests to the appropriate backend.

Main components:

- Gateway application: `app/main.py`
- Configuration: `app/config.py`
- Authentication: `app/gateway/authentication.py`
- Rate limiter: `app/gateway/rate_limiter.py`
- Circuit breaker: `app/gateway/circuit_breaker.py`
- Users backend: `app/backends/users.py`
- Orders backend: `app/backends/orders.py`

## Technology

- Python - application development.
- FastAPI - HTTP APIs and gateway.
- HTTPX - asynchronous HTTP communication.
- Pydantic - request validation.
- Uvicorn - ASGI server.
- Pytest - automated testing.
- Ruff - linting and formatting.
- GitHub Actions - continuous integration.

## Project Structure

    API Gateway/
    |-- app/
    |   |-- backends/
    |   |   |-- __init__.py
    |   |   |-- orders.py
    |   |   |-- users.py
    |   |-- gateway/
    |   |   |-- __init__.py
    |   |   |-- authentication.py
    |   |   |-- circuit_breaker.py
    |   |   |-- rate_limiter.py
    |   |-- __init__.py
    |   |-- config.py
    |   |-- main.py
    |-- docs/
    |   |-- architecture.md
    |-- tests/
    |   |-- conftest.py
    |   |-- test_backends.py
    |   |-- test_circuit_breaker.py
    |   |-- test_config.py
    |   |-- test_gateway.py
    |   |-- test_rate_limiter.py
    |-- .github/
    |   |-- workflows/
    |       |-- ci.yml
    |-- .env.example
    |-- .gitignore
    |-- pyproject.toml
    |-- requirements.txt
    |-- README.md
    |-- LICENSE
## Requirements

- Python 3.13
- pip
- Windows, Linux, or macOS

## Installation

Create a virtual environment and activate it using PowerShell:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

Install dependencies:

    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt

## Configuration

The application reads configuration from environment variables.

| Variable | Default | Description |
|---|---|---|
| API_KEYS | Required | Comma-separated API keys; no built-in default |
| REQUEST_LIMIT | 60 | Requests allowed per API key |
| RATE_WINDOW_SECONDS | 60 | Rate limiting window |
| UPSTREAM_TIMEOUT_SECONDS | 10 | Backend request timeout |
| MAX_REQUEST_BODY_BYTES | 1048576 | Maximum incoming request body size |
| USERS_SERVICE_URL | http://127.0.0.1:8101 | Users backend URL |
| ORDERS_SERVICE_URL | http://127.0.0.1:8102 | Orders backend URL |

The `.env.example` file is a reference template. The application reads environment variables directly and does not automatically load `.env` files.

Example PowerShell configuration:

    $env:API_KEYS = "replace-with-a-long-random-api-key"
    $env:REQUEST_LIMIT = "60"
    $env:RATE_WINDOW_SECONDS = "60"
    $env:UPSTREAM_TIMEOUT_SECONDS = "10"
    $env:MAX_REQUEST_BODY_BYTES = "1048576"

## Running the Application

Start the users backend in a separate PowerShell terminal:

    python -m uvicorn app.backends.users:app --host 127.0.0.1 --port 8101

Start the orders backend in another terminal:

    python -m uvicorn app.backends.orders:app --host 127.0.0.1 --port 8102

Start the API gateway:

    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Gateway address: `http://127.0.0.1:8000`

Interactive API documentation: `http://127.0.0.1:8000/docs`

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Gateway health check |
| GET | `/services` | List configured backend services |
| GET | `/gateway/status` | Circuit breaker status |
| GET | `/api/users` | Forward request to users service |
| GET | `/api/orders` | Forward request to orders service |
| GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD | `/api/{service}/{path}` | Forward request to a configured service |

Protected endpoints require the `X-API-Key` request header.

Example PowerShell request:

    $headers = @{
        "X-API-Key" = $env:API_KEYS
    }

    Invoke-RestMethod -Uri "http://127.0.0.1:8000/services" -Headers $headers

Example backend request:

    Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/users" -Headers $headers

## Gateway Behaviour

### Authentication

The gateway validates API keys supplied through the `X-API-Key` header. Missing and invalid credentials are rejected.

### Rate Limiting

A sliding-window rate limiter tracks requests separately for each API key. Requests exceeding the configured limit are rejected.

### Circuit Breaker

Each configured backend service has an independent circuit breaker.

- Closed: requests are allowed.
- Open: requests are blocked after repeated failures.
- Half-open: a recovery probe is allowed.

### Retry Handling

Selected safe HTTP methods are retried when upstream communication fails or returns a server error. Other methods are not automatically retried.

### Request Body Size Validation

Incoming request bodies are checked against the configured size limit before forwarding.

### Request Tracking

The gateway preserves valid incoming request IDs and generates a UUID when the supplied ID is missing or invalid. It forwards the ID to backend services and logs request method, path, status, and duration.

## Testing

Run the complete test suite:

    python -m pytest -v

Run Ruff:

    ruff check app tests
    ruff format --check app tests

Check dependencies:

    python -m pip check

## Current Limitations

- Rate limiter and circuit breaker state are stored in process memory.
- The gateway is not a distributed gateway.
- Backend service data is stored in memory and does not persist after restart.
- API key authentication is a shared-key demonstration, not a complete identity management system.
- Request and response bodies are buffered rather than streamed.
- Incoming request bodies have a configured size limit. Upstream response bodies do not have an equivalent size limit.
- Distributed rate limiting, persistent gateway state, and production-grade secret management are not implemented.

## Security Note

The default API key is intended only for local development. Replace it with a strong secret before exposing the application to other users or networks.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
