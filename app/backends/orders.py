from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Orders Backend", version="1.0.0")


class OrderCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=50)
    product: str = Field(min_length=1, max_length=100)
    quantity: int = Field(ge=1, le=100)


ORDERS = {
    "101": {
        "id": "101",
        "user_id": "1",
        "product": "Laptop",
        "quantity": 1,
        "status": "confirmed",
    },
    "102": {
        "id": "102",
        "user_id": "2",
        "product": "Keyboard",
        "quantity": 2,
        "status": "processing",
    },
}


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "orders"}


@app.get("/orders")
async def list_orders():
    return {"orders": list(ORDERS.values())}


@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    order = ORDERS.get(order_id)

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")

    return order


@app.post("/orders", status_code=201)
async def create_order(order: OrderCreate):
    order_id = str(max(map(int, ORDERS), default=100) + 1)

    record = {
        "id": order_id,
        "user_id": order.user_id,
        "product": order.product,
        "quantity": order.quantity,
        "status": "confirmed",
    }

    ORDERS[order_id] = record
    return record
