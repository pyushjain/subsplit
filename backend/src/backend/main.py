from contextlib import AsyncExitStack, asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Route, Router

from backend.api.errors import register_errors
from backend.api.routes import a2a, marketplace, rooms, stream
from backend.api.routes.health import router as health_router
from backend.core.config import get_settings
from backend.services.mcp_client import registry


def create_app() -> FastAPI:
    settings = get_settings()
    public = urlsplit(settings.public_api_url)
    security = TransportSecuritySettings(
        allowed_hosts=[
            public.netloc,
            "localhost:*",
            "127.0.0.1:*",
            "[::1]:*",
            "testserver",
        ],
        allowed_origins=[*settings.cors_origins, f"{public.scheme}://{public.netloc}"],
    )
    merchants = {
        name: adapter.server.streamable_http_app(
            streamable_http_path=f"/{name}",
            stateless_http=True,
            json_response=True,
            transport_security=security,
        )
        for name, adapter in registry().items()
    }

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncExitStack() as stack:
            for merchant in merchants.values():
                await stack.enter_async_context(
                    merchant.router.lifespan_context(merchant)
                )
            yield

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    # Exact paths avoid redirecting POSTs to trailing slashes.
    app.mount(
        "/mcp",
        Router(
            routes=[
                Route(f"/{name}", endpoint=merchant)
                for name, merchant in merchants.items()
            ]
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(rooms.router, prefix=settings.api_prefix)
    app.include_router(stream.router, prefix=settings.api_prefix)
    app.include_router(marketplace.router, prefix=settings.api_prefix)
    app.include_router(a2a.router, prefix=settings.api_prefix)
    register_errors(app)
    return app


app = create_app()


def main() -> None:
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
