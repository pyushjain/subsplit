"""Room marketplace. Remote tools never enter the payment path."""

import asyncio
from typing import Self
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import Field, model_validator

from backend.api.routes.rooms import Database
from backend.models.schemas import Input, Merchant, Order, Preview, Sku
from backend.services.marketplace import Marketplace
from backend.services.orchestrator import Pipeline, room_lock

router = APIRouter(prefix="/rooms/{room_id}", tags=["marketplace"])


class Connection(Input):
    merchant: str | None = Field(default=None, pattern=r"^[a-z0-9_]{1,60}$")
    url: str | None = Field(default=None, min_length=1, max_length=1024)
    enabled: bool = True

    @model_validator(mode="after")
    def select(self) -> Self:
        if bool(self.merchant) == bool(self.url):
            raise ValueError("Provide a merchant or endpoint")
        return self


class Stock(Input):
    stock: int = Field(strict=True, ge=0, le=999)


@router.get("/mcp")
def marketplace(room_id: UUID, db: Database):
    room = str(room_id)
    with room_lock(room):
        market = Marketplace(db, room)
    return asyncio.run(market.describe())


@router.post("/mcp")
def configure(room_id: UUID, change: Connection, db: Database):
    room = str(room_id)
    with room_lock(room):
        return asyncio.run(
            Marketplace(db, room).configure(change.merchant, change.url, change.enabled)
        )


@router.patch("/mcp/{merchant}/stock/{sku}")
def inventory(room_id: UUID, merchant: Merchant, sku: Sku, change: Stock, db: Database):
    room = str(room_id)
    with room_lock(room):
        return asyncio.run(Marketplace(db, room).adjust(merchant, sku, change.stock))


@router.get("/mcp/{merchant}/widget/{resource_name}")
def widget(room_id: UUID, merchant: str, resource_name: str, db: Database):
    room = str(room_id)
    with room_lock(room):
        server = Marketplace(db, room).require(merchant)
    html = asyncio.run(server.widget(resource_name))
    policy = (
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "img-src data:; font-src data:; base-uri 'none'; form-action 'none'"
    )
    # Also embed the policy for hosts rendering the returned text through srcdoc.
    return Response(
        f'<!doctype html><meta http-equiv="Content-Security-Policy" content="{policy}">{html}',
        media_type="text/html",
        headers={
            "Content-Security-Policy": policy + "; sandbox allow-scripts",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        },
    )


@router.post("/orders/preview")
def preview(room_id: UUID, order: Order, db: Database) -> Preview:
    room = str(room_id)
    with room_lock(room):
        return Pipeline(db, room, order, None, None).preview()
