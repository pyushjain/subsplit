from fastapi import APIRouter
from fastapi.responses import JSONResponse

from backend.db import check_supabase
from backend.services.sarvam import check_sarvam

router = APIRouter(tags=["health"])


@router.api_route("/healthz", methods=["GET", "HEAD"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/api/health/stack")
def health_stack() -> JSONResponse:
    checks = {
        "api": "ok",
        "supabase": "ok" if check_supabase() else "error",
        "sarvam": "ok" if check_sarvam() else "error",
    }
    status_code = 200 if all(value == "ok" for value in checks.values()) else 503
    return JSONResponse(content=checks, status_code=status_code)
