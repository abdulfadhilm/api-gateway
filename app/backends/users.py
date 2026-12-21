from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Users Backend", version="1.0.0")


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)


USERS = {
    "1": {"id": "1", "name": "Alex", "email": "alex@example.test"},
    "2": {"id": "2", "name": "Sam", "email": "sam@example.test"},
}


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "users"}


@app.get("/profile")
async def profile():
    return {"service": "users", "message": "User profile endpoint"}


@app.get("/users")
async def list_users():
    return {"users": list(USERS.values())}


@app.get("/users/{user_id}")
async def get_user(user_id: str):
    user = USERS.get(user_id)

    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    return user


@app.post("/users", status_code=201)
async def create_user(user: UserCreate):
    user_id = str(max(map(int, USERS), default=0) + 1)

    record = {
        "id": user_id,
        "name": user.name,
        "email": user.email,
    }

    USERS[user_id] = record
    return record
