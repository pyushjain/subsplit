"""Commerce adapters are trusted local mcp/<merchant>_offers/server.py programs."""

import asyncio
import hmac
import re
import secrets
import sys
from pathlib import Path
from typing import Protocol

from mcp import ClientSession, MCPError
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import CallToolResult
from pydantic import BaseModel, Field

from backend.models.schemas import Paise

ROOT = Path(__file__).resolve().parents[4] / "mcp"


class CommerceError(Exception):
    pass


class Receipt(BaseModel):
    receipt_ref: str = Field(pattern=r"^[A-Za-z0-9_-]{1,48}$")
    net_paise: Paise


class Quote(BaseModel):
    offers: dict[str, Paise]


class CommerceMCPAdapter(Protocol):
    async def get_offers(self, gross_paise: int) -> dict[str, int]: ...
    async def sandbox_checkout(
        self, gross_paise: int, discount_paise: int, card_code: str, vault_token: str
    ) -> Receipt: ...


class StdioCommerce:
    def __init__(self, merchant: str, script: Path, timeout: float = 12):
        self.merchant = merchant
        self.script = script
        self.timeout = timeout

    async def _call(self, tool: str, args: dict) -> dict:
        key = secrets.token_bytes(32)
        if tool == "sandbox_checkout":
            scope = ":".join(
                str(args[k])
                for k in ("gross_paise", "discount_paise", "card_code", "vault_token")
            )
            proof = hmac.digest(
                key, f"{self.merchant}:{scope}".encode(), "sha256"
            ).hex()
            args["vault_token"] += "." + proof
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(self.script)],
            env={"COMMERCE_SESSION_KEY": key.hex()},
        )
        try:
            async with (
                asyncio.timeout(self.timeout),
                stdio_client(params) as streams,
                ClientSession(*streams, read_timeout_seconds=self.timeout) as client,
            ):
                await client.initialize()
                result = await client.call_tool(
                    tool, {"merchant": self.merchant, **args}
                )
                if (
                    isinstance(result, CallToolResult)
                    and not result.is_error
                    and result.structured_content
                ):
                    return result.structured_content
        except TimeoutError:
            raise CommerceError("Merchant timed out") from None
        except (MCPError, ExceptionGroup, OSError, ValueError, RuntimeError):
            raise CommerceError("Merchant connection failed") from None
        raise CommerceError("Merchant unavailable or rejected the request")

    async def get_offers(self, gross_paise: int) -> dict[str, int]:
        data = await self._call("get_offers", {"gross_paise": gross_paise})
        try:
            offers = Quote.model_validate(data).offers
        except ValueError:
            raise CommerceError("Invalid offer response") from None
        if any(d > gross_paise for d in offers.values()):
            raise CommerceError("Invalid discount")
        return offers

    async def sandbox_checkout(
        self, gross_paise: int, discount_paise: int, card_code: str, vault_token: str
    ) -> Receipt:
        data = await self._call(
            "sandbox_checkout",
            {
                "gross_paise": gross_paise,
                "discount_paise": discount_paise,
                "card_code": card_code,
                "vault_token": vault_token,
            },
        )
        try:
            receipt = Receipt.model_validate(data)
        except ValueError:
            raise CommerceError("Invalid checkout response") from None
        if receipt.net_paise != gross_paise - discount_paise:
            raise CommerceError("Checkout amount mismatch")
        return receipt


def registry() -> dict[str, CommerceMCPAdapter]:
    return {
        name: StdioCommerce(name, path)
        for path in ROOT.glob("*_offers/server.py")
        if re.fullmatch(
            r"[a-z][a-z0-9_]*", name := path.parent.name.removesuffix("_offers")
        )
    }


def commerce_for(merchant: str) -> CommerceMCPAdapter:
    if adapter := registry().get(merchant):
        return adapter
    raise CommerceError("Unsupported merchant")
