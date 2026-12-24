from functools import lru_cache

import httpx
from supabase.httpx import create_client

from backend.core.config import get_settings
from supabase import Client


@lru_cache
def get_supabase() -> Client:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set")
    return create_client(
        settings.supabase_url,
        settings.supabase_service_key,
        http_client=httpx.Client(timeout=15.0, verify=True),
    )


def check_supabase() -> bool:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_key:
        return False
    try:
        response = httpx.get(
            f"{settings.supabase_url.rstrip('/')}/rest/v1/",
            headers={
                "apikey": settings.supabase_service_key,
                "Authorization": f"Bearer {settings.supabase_service_key}",
            },
            timeout=10.0,
        )
    except httpx.HTTPError:
        return False
    return response.is_success
