from fastapi import Security, HTTPException, status
from fastapi.security.api_key import APIKeyHeader
import os

API_KEY_NAME = "x-api-key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)

# In production, you'd check this against Supabase table of user API keys.
# For now, we support an environment variable fallback or a default dev key.
VALID_API_KEY = os.getenv("GUARDIANS_API_KEY", "guardians_live_dev_key_12345")

async def verify_api_key(api_key: str = Security(api_key_header)):
    if not api_key or api_key != VALID_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing x-api-key header. Unauthorized agent execution attempt."
        )
    return api_key