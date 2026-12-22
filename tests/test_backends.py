import asyncio

import httpx
import pytest

from app.backends import orders, users


def run_request(application, method, path, **kwargs):
    async def execute():
        transport = httpx.ASGITransport(app=application)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(execute())


def test_users_backend_returns_existing_user():
    response = run_request(users.app, "GET", "/users/1")

    assert response.status_code == 200
    assert response.json()["id"] == "1"
    assert response.json()["name"] == "Alex"


def test_users_backend_creates_user(monkeypatch):
    monkeypatch.setattr(users, "USERS", dict(users.USERS))

    response = run_request(
        users.app,
        "POST",
        "/users",
        json={"name": "Jordan", "email": "jordan@example.test"},
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": "3",
        "name": "Jordan",
        "email": "jordan@example.test",
    }
    assert users.USERS["3"] == response.json()


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "email": "jordan@example.test"},
        {"name": "Jordan", "email": "x"},
        {"name": "J" * 101, "email": "jordan@example.test"},
        {"name": "Jordan", "email": "j" * 252 + "@example.test"},
    ],
)
def test_users_backend_rejects_invalid_input(payload):
    response = run_request(
        users.app,
        "POST",
        "/users",
        json=payload,
    )

    assert response.status_code == 422


def test_orders_backend_returns_existing_order():
    response = run_request(orders.app, "GET", "/orders/101")

    assert response.status_code == 200
    assert response.json()["id"] == "101"
    assert response.json()["product"] == "Laptop"


def test_orders_backend_creates_order(monkeypatch):
    monkeypatch.setattr(orders, "ORDERS", dict(orders.ORDERS))

    response = run_request(
        orders.app,
        "POST",
        "/orders",
        json={"user_id": "1", "product": "Mouse", "quantity": 2},
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": "103",
        "user_id": "1",
        "product": "Mouse",
        "quantity": 2,
        "status": "confirmed",
    }
    assert orders.ORDERS["103"] == response.json()


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": "", "product": "Mouse", "quantity": 1},
        {"user_id": "1", "product": "", "quantity": 1},
        {"user_id": "1", "product": "Mouse", "quantity": 0},
        {"user_id": "1", "product": "Mouse", "quantity": 101},
        {"user_id": "1", "product": "Mouse"},
    ],
)
def test_orders_backend_rejects_invalid_input(payload):
    response = run_request(
        orders.app,
        "POST",
        "/orders",
        json=payload,
    )

    assert response.status_code == 422


def test_orders_backend_returns_404_for_unknown_order():
    response = run_request(orders.app, "GET", "/orders/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found."
