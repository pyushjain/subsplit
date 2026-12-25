"""Prevent validation inputs, provider responses and database errors reaching clients."""

import httpx
from cryptography.exceptions import InvalidTag
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from postgrest.exceptions import APIError

from backend.services.mcp_client import CommerceError
from backend.services.sarvam import InputError, MediaError
from backend.services.shopping import NoMatch
from backend.services.store import Conflict, NotFound


def register_errors(app: FastAPI):
    public = {
        NotFound: 404,
        Conflict: 409,
        CommerceError: 502,
        InputError: 422,
        NoMatch: 422,
        MediaError: 502,
    }

    def handler(request: Request, exc: Exception):
        if type(exc) in public:
            return JSONResponse({"detail": str(exc)}, status_code=public[type(exc)])
        if isinstance(exc, RequestValidationError):
            return JSONResponse(
                {"detail": "Invalid request. Check fields, values and participants."},
                status_code=422,
            )
        return JSONResponse(
            {"detail": "Service unavailable. Retry the same order with the same key."},
            status_code=503,
        )

    for error in (
        *public,
        RequestValidationError,
        APIError,
        httpx.HTTPError,
        InvalidTag,
        PermissionError,
        TimeoutError,
    ):
        app.add_exception_handler(error, handler)
