"""Room inventory is the catalog plus stock edits less paid and reserved lines."""

import asyncio
from collections import Counter, defaultdict
from hashlib import sha256

from backend.core.config import get_settings
from backend.models.schemas import Line, Selection
from backend.services.mcp_client import (
    CommerceError,
    RemoteServer,
    registry,
    room_registry,
)
from backend.services.remote import endpoint
from backend.services.sarvam import InputError
from backend.services.store import Conflict, NotFound, Store, one


class Marketplace:
    def __init__(self, db: Store, room: str):
        self.db, self.room = db, room
        self.config = one(db, "rooms", id=room).get("marketplace", {})
        self.servers = room_registry(self.config)
        self.disabled = set(self.config.get("disabled", []))
        self.used, self.taken = Counter(), defaultdict(set)
        self.pending = False
        self.transactions = db.rows("transactions", room_id=room)
        for tx in self.transactions:
            if tx["status"] == "FAILED":
                continue
            self.pending |= tx["status"] == "PENDING"
            for line in (tx.get("purchase") or {}).get("items", []):
                key = (tx["merchant"], line["sku"])
                self.used[key] += line["quantity"]
                self.taken[key].update(line["seats"])

    def require(self, merchant):
        if merchant not in self.servers:
            raise NotFound("Unknown MCP server.")
        if merchant in self.disabled:
            raise InputError("Enable this server in Marketplace first.")
        return self.servers[merchant]

    def check_editable(self):
        if self.pending:
            raise Conflict(
                "Complete the pending checkout before changing the marketplace."
            )

    def save(self):
        self.db.update("rooms", {"marketplace": self.config}, id=self.room)

    async def configure(self, merchant, url, enabled):
        self.check_editable()
        if url:
            url = str(endpoint(url))
            merchant = "remote_" + sha256(url.encode()).hexdigest()[:16]
            remote = self.config.setdefault("remote", {})
            if len(remote) >= 8 and merchant not in remote:
                raise InputError("The room already has eight remote servers.")
            server = RemoteServer(merchant, url)
            manifest = await server.describe()
            remote[merchant] = url
            self.config.setdefault("listings", {})[merchant] = manifest
        elif merchant not in self.servers:
            raise NotFound("Unknown MCP server.")
        if enabled:
            self.disabled.discard(merchant)
        else:
            self.disabled.add(merchant)
        self.config["disabled"] = sorted(self.disabled)
        self.save()
        return {"merchant": merchant, "enabled": enabled}

    def product(self, merchant, product):
        sku = product["sku"]
        key = (merchant, sku)
        capacity = (
            self.config.get("stock", {}).get(merchant, {}).get(sku, product["stock"])
        )
        return {
            **product,
            "stock": max(0, capacity - self.used[key]),
            "available_seats": [
                s for s in product["seats"] if s not in self.taken[key]
            ],
        }

    async def inventory(self, merchant):
        if merchant not in registry():
            raise InputError("Only local merchants have room inventory.")
        manifest = await self.require(merchant).describe()
        return {p["sku"]: self.product(merchant, p) for p in manifest["items"]}

    async def adjust(self, merchant, sku, stock):
        self.check_editable()
        product = (await self.inventory(merchant)).get(sku)
        if not product:
            raise NotFound("Unknown product.")
        if stock > len(product["available_seats"]) and product["seats"]:
            raise InputError("Stock cannot exceed the number of free seats.")
        capacity = self.used[merchant, sku] + stock
        self.config.setdefault("stock", {}).setdefault(merchant, {})[sku] = capacity
        self.save()
        return {"sku": sku, "stock": stock}

    async def describe(self):
        async def entry(key, server):
            remote = isinstance(server, RemoteServer)
            enabled = key not in self.disabled
            info = {"tools": [], "resources": {}, "has_ui_widgets": False}
            health = "disabled"
            if remote and not enabled:
                info.update(self.config.get("listings", {}).get(key, {}))
            else:
                try:
                    info.update(await server.describe())
                    if enabled:
                        health = "online"
                except (CommerceError, InputError):
                    health = "offline"
            if "items" in info:
                info["items"] = [self.product(key, p) for p in info["items"]]
            return {
                **info,
                "merchant": key,
                "enabled": enabled,
                "health": health,
                "transport": "streamable-http",
                "url": server.url
                if remote
                else f"{get_settings().public_api_url.rstrip('/')}/mcp/{key}",
            }

        return await asyncio.gather(*(entry(k, v) for k, v in self.servers.items()))


def allocate(product, item: Selection) -> Line:
    if not product or product["stock"] < item.quantity:
        raise InputError(
            "An item is out of stock. Choose a smaller quantity or another listing."
        )
    seats = item.seats
    if product["seats"] and not seats:
        free = product["available_seats"]
        for i in range(len(free)):
            row = free[i][0]
            run = [
                f"{row}{n}"
                for n in range(int(free[i][1:]), int(free[i][1:]) + item.quantity)
            ]
            if set(run).issubset(free):
                seats = run
                break
        if not seats:
            raise InputError("No adjacent seats available. Choose seats individually.")
    if (product["seats"] or seats) and (
        len(seats) != item.quantity
        or len(set(seats)) != item.quantity
        or not set(seats).issubset(product["available_seats"])
    ):
        raise InputError("Check the seats. One may have been booked already.")
    return Line(
        sku=item.sku,
        quantity=item.quantity,
        seats=seats,
        **{
            field: product[field]
            for field in ("name", "detail", "category", "price_paise")
        },
    )
