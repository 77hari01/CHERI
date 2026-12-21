import os
import secrets

from fastapi import Header, HTTPException

TOKEN = os.environ.get("CHERI_TOKEN", "dev-token")


async def require_token(x_cheri_token: str = Header(default="")):
    if not secrets.compare_digest(x_cheri_token, TOKEN):
        raise HTTPException(status_code=401, detail="bad token")