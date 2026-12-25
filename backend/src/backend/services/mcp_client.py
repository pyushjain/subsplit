"""Trusted local commerce adapters and room-scoped, read-only remote MCP apps."""

import asyncio
import base64
import hashlib
import hmac
import json
import re
import secrets
import sys
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from mcp import ClientSession, MCPError
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.shared.memory import create_client_server_memory_streams
from mcp.types import CallToolResult, PaginatedRequestParams
from pydantic import BaseModel, Field

from backend.models.schemas import Paise
from backend.services.remote import remote_streams
from backend.services.sarvam import InputError

ROOT = Path(__file__).resolve().parents[4] / "mcp"
sys.path.append(str(ROOT))
from _shared.server import WIDGETS, create, session_key

MIME = "text/html;profile=mcp-app"


class CommerceError(Exception):
    pass


class Receipt(BaseModel):
    receipt_ref: str = Field(pattern=r"^[A-Za-z0-9_-]{1,48}$")
    net_paise: Paise


class Quote(BaseModel):
    offers: dict[str, Paise]
    coupons: dict[str, str]


async def call(client, tool, args):
    result = await client.call_tool(tool, args)
    if (
        isinstance(result, CallToolResult)
        and not result.is_error
        and result.structured_content
    ):
        return result.structured_content
    raise CommerceError("Merchant rejected the request")


async def listing(method, field):
    cursor, entries = None, []
    for _ in range(10):
        page = await method(params=PaginatedRequestParams(cursor=cursor))
        entries.extend(getattr(page, field))
        cursor = page.next_cursor
        if not cursor:
            return entries
    raise CommerceError("MCP listing too large")


def resource_id(uri):
    if re.fullmatch(r"ui://[^/]+/[a-zA-Z0-9_-]{1,60}", uri):
        return uri.split("/")[-1]
    return "app-" + hashlib.sha256(uri.encode()).hexdigest()[:16]


def tool_info(tool):
    meta = (tool.meta or {}).get("ui")
    uri = meta.get("resourceUri") if isinstance(meta, dict) else None
    return {
        "name": tool.name,
        "description": (tool.description or "")[:500],
        "resource_uri": uri
        if isinstance(uri, str) and uri.startswith("ui://")
        else None,
    }


class Server:
    def __init__(self, merchant, timeout=12):
        self.merchant, self.timeout = merchant, timeout

    @asynccontextmanager
    async def session(self, key=None):
        try:
            async with (
                asyncio.timeout(self.timeout),
                self.streams(key) as streams,
                ClientSession(
                    *streams,
                    read_timeout_seconds=self.timeout,
                    extensions={"io.modelcontextprotocol/ui": {"mimeTypes": [MIME]}},
                ) as client,
            ):
                info = await client.initialize()
                yield client, info
        except TimeoutError:
            raise CommerceError("Merchant timed out") from None
        except InputError:
            raise
        except (MCPError, ExceptionGroup, OSError, ValueError, RuntimeError, TypeError):
            raise CommerceError("Merchant connection failed") from None

    async def inspect(self, client, info):
        tools = (
            await listing(client.list_tools, "tools") if info.capabilities.tools else []
        )
        resources = (
            await listing(client.list_resources, "resources")
            if info.capabilities.resources
            else []
        )
        widgets = {}
        for resource in resources:
            uri = str(resource.uri)
            if (
                not uri.startswith("ui://")
                or (resource.mime_type or "").split(";")[0] != "text/html"
            ):
                continue
            key = resource_id(uri)
            if key in widgets:
                key = "app-" + hashlib.sha256(uri.encode()).hexdigest()[:16]
            widgets[key] = uri
        return {
            "name": info.server_info.name,
            "tools": [tool_info(t) for t in tools],
            "resources": widgets,
            "has_ui_widgets": bool(widgets),
        }

    async def describe(self):
        async with self.session() as (client, info):
            return await self.inspect(client, info)

    async def widget(self, resource):
        async with self.session() as (client, info):
            listing = await self.inspect(client, info)
            uri = listing["resources"].get(resource)
            if uri:
                result = await client.read_resource(uri)
                if len(result.contents) == 1:
                    item = result.contents[0]
                    if (
                        str(item.uri) == uri
                        and (item.mime_type or "").split(";")[0] == "text/html"
                    ):
                        html = (
                            item.text
                            if hasattr(item, "text")
                            else base64.b64decode(item.blob).decode()
                        )
                        if len(html.encode()) <= 512 * 1024:
                            return html
        raise CommerceError("Widget unavailable")


class RemoteServer(Server):
    def __init__(self, merchant, url):
        super().__init__(merchant, 8)
        self.url = url

    def streams(self, key):
        return remote_streams(self.url)


class Commerce(Server):
    _manifest = None
    _expires = 0

    async def describe(self):
        # Only cache public catalog data, never room stock, authorizations or quotes.
        if self._manifest and time.monotonic() < self._expires:
            return self._manifest
        async with self.session() as (client, info):
            manifest = await self.inspect(client, info)
            manifest.update(await call(client, "search_catalog", {}))
        self._manifest = manifest
        self._expires = time.monotonic() + 300
        return manifest

    async def _call(self, tool: str, args: dict) -> dict:
        key = secrets.token_bytes(32)
        if tool == "sandbox_checkout":
            scope = [
                self.merchant,
                args["gross_paise"],
                args["discount_paise"],
                args["card_code"],
                args["vault_token"],
                args["category"],
                args["items"],
                args["coupon"],
            ]
            proof = hmac.digest(
                key, json.dumps(scope, sort_keys=True).encode(), "sha256"
            ).hex()
            args["vault_token"] += "." + proof
        async with self.session(key) as (client, _):
            return await call(client, tool, {"merchant": self.merchant, **args})

    async def quote(self, gross_paise: int, category: str, items: list[dict]) -> Quote:
        data = await self._call(
            "get_offers",
            {"gross_paise": gross_paise, "category": category, "items": items},
        )
        try:
            quote = Quote.model_validate(data)
        except ValueError:
            raise CommerceError("Invalid offer response") from None
        if (
            any(d > gross_paise for d in quote.offers.values())
            or quote.offers.keys() != quote.coupons.keys()
        ):
            raise CommerceError("Invalid discount")
        return quote

    async def get_offers(
        self, gross_paise: int, category="food", items=None
    ) -> dict[str, int]:
        return (await self.quote(gross_paise, category, items or [])).offers

    async def sandbox_checkout(
        self,
        gross_paise: int,
        discount_paise: int,
        card_code: str,
        vault_token: str,
        *,
        category="food",
        items=None,
        coupon=None,
    ) -> Receipt:
        data = await self._call(
            "sandbox_checkout",
            {
                "gross_paise": gross_paise,
                "discount_paise": discount_paise,
                "card_code": card_code,
                "vault_token": vault_token,
                "category": category,
                "items": items or [],
                "coupon": coupon,
            },
        )
        try:
            receipt = Receipt.model_validate(data)
        except ValueError:
            raise CommerceError("Invalid checkout response") from None
        if receipt.net_paise != gross_paise - discount_paise:
            raise CommerceError("Checkout amount mismatch")
        return receipt


class StdioCommerce(Commerce):
    def __init__(self, merchant: str, script: Path, timeout: float = 12):
        super().__init__(merchant, timeout)
        self.script = script

    def streams(self, key):
        return stdio_client(
            StdioServerParameters(
                command=sys.executable,
                args=[str(self.script)],
                env={"COMMERCE_SESSION_KEY": (key or secrets.token_bytes(32)).hex()},
            )
        )


class HostedCommerce(Commerce):
    def __init__(self, merchant: str):
        super().__init__(merchant)
        self.server = create(merchant, hosted=True)

    @asynccontextmanager
    async def streams(self, key):
        # Each worker thread owns its own asyncio loop. Open a fresh protocol
        # session over memory, sharing the long-lived server and tool registry.
        server = self.server._lowlevel_server
        token = session_key.set(key)
        try:
            async with (
                create_client_server_memory_streams() as (client, transport),
                asyncio.TaskGroup() as tasks,
            ):
                task = tasks.create_task(
                    server.run(*transport, server.create_initialization_options())
                )
                try:
                    yield client
                finally:
                    task.cancel()
        finally:
            session_key.reset(token)


@lru_cache
def registry() -> dict[str, HostedCommerce]:
    return {name: HostedCommerce(name) for name in WIDGETS}


def commerce_for(merchant: str) -> HostedCommerce:
    if adapter := registry().get(merchant):
        return adapter
    raise CommerceError("Unsupported merchant")


def room_registry(config: dict) -> dict[str, Server]:
    return {
        **registry(),
        **{
            key: RemoteServer(key, url)
            for key, url in config.get("remote", {}).items()
            if key.startswith("remote_")
        },
    }
