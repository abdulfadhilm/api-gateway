import hmac

from fastapi import Header, HTTPException, status

from app.config import settings


async def authenticate(api_key: str | None = Header(default=None, alias="X-API-Key")):
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key is required.",
        )

    valid = any(
        hmac.compare_digest(api_key, configured_key)
        for configured_key in settings.api_keys
    )

    if not valid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key.",
        )

    return api_key
