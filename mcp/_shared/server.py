"""One sandbox commerce contract, exposed via stdio, Streamable HTTP or memory."""

import argparse
import hashlib
import hmac
import json
import os
import re
from contextvars import ContextVar
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from .catalog import catalog
from .offers import DEALS, quote

# Internal MCP sessions inherit this one-call key. Public HTTP requests cannot
# provide it via headers or tool arguments. Standalone CLI servers use the env.
session_key: ContextVar[bytes | None] = ContextVar("commerce_session_key", default=None)

WIDGETS = {
    "zomato": ("cart", "Food & Gold dining", "#bb2041"),
    "swiggy": ("cart", "Delivery & Dineout", "#b04400"),
    "blinkit": ("basket", "Quick commerce", "#28703e"),
    "district": ("tickets", "Movies & events", "#5f41b8"),
    "travel": ("booking", "Cabs, flights & stays", "#135e91"),
}
MIME = "text/html;profile=mcp-app"


def create(name: str, *, hosted: bool = False) -> MCPServer:
    server = MCPServer(name + "-offers", log_level="WARNING")
    widget, title, color = WIDGETS[name]
    products = {p["sku"]: p for p in catalog(name)}
    deals = [d.description() for d in DEALS[name]]

    def ui(resource):
        return {"ui": {"resourceUri": f"ui://{name}/{resource}"}}

    @server.tool(structured_output=True, meta=ui(widget))
    def search_catalog(query: str = "", category: str = "") -> dict:
        """Find products, price tiers, seats and coupons. Prices are integer paise."""
        items = [
            p
            for p in products.values()
            if (not category or p["category"] == category)
            and query.casefold()
            in " ".join([p["name"], p["detail"], *p["aliases"]]).casefold()
        ]
        return {"merchant": name, "title": title, "items": items, "deals": deals}

    def validate(gross_paise, category, items):
        if not 0 < gross_paise <= 2147483647 or len(items) > 30:
            raise ValueError("Invalid order")
        lines, seen = [], set()
        for item in items:
            sku = item["sku"]
            product = products[sku]
            count, seats = item["quantity"], item.get("seats", [])
            if sku in seen or type(count) is not int or not 1 <= count <= 999:
                raise ValueError("Invalid quantity")
            seen.add(sku)
            if (product["seats"] or seats) and (
                len(set(seats)) != count
                or len(seats) != count
                or not set(seats).issubset(product["seats"])
            ):
                raise ValueError("Invalid seats")
            lines.append({**product, "quantity": count, "seats": seats})
        if lines and (
            sum(p["quantity"] * p["price_paise"] for p in lines) != gross_paise
            or category not in {p["category"] for p in lines}
        ):
            raise ValueError("Basket mismatch")
        return lines

    @server.tool(structured_output=True, meta=ui("offer-card"))
    def get_offers(
        gross_paise: int,
        category: str = "food",
        items: list[dict] | None = None,
        merchant: str = name,
    ) -> dict:
        """Compare exclusive card coupons on a bill or a list of {sku, quantity, seats}."""
        if merchant != name:
            raise ValueError("Wrong merchant")
        lines = validate(gross_paise, category, items or [])
        return {
            "gross_paise": gross_paise,
            "items": lines,
            **quote(name, gross_paise, category, lines),
        }

    @server.tool(structured_output=True, meta=ui("receipt-card"))
    def sandbox_checkout(
        gross_paise: int,
        discount_paise: int,
        card_code: str,
        vault_token: str,
        category: str = "food",
        items: list[dict] | None = None,
        coupon: str | None = None,
        merchant: str = name,
    ) -> dict:
        """Re-price and verify the room agent's single-order capability before issuing a receipt."""
        result = get_offers(gross_paise, category, items, merchant)
        if result["offers"].get(card_code) != discount_paise or (
            coupon and coupon != result["coupons"][card_code]
        ):
            raise ValueError("Invalid offer")
        token, _, proof = vault_token.partition(".")
        scope = [
            merchant,
            gross_paise,
            discount_paise,
            card_code,
            token,
            category,
            items or [],
            coupon,
        ]
        message = json.dumps(scope, sort_keys=True).encode()
        key = (
            session_key.get()
            if hosted
            else bytes.fromhex(os.getenv("COMMERCE_SESSION_KEY", ""))
        )
        if not key:
            raise ValueError("Missing checkout authorization")
        expected = hmac.digest(key, message, "sha256").hex()
        if not re.fullmatch("[0-9a-f]{64}", token) or not hmac.compare_digest(
            expected, proof
        ):
            raise ValueError("Invalid checkout authorization")
        return {
            "receipt_ref": name[:3].upper()
            + "-"
            + hashlib.sha256(message).hexdigest()[:32],
            "net_paise": gross_paise - discount_paise,
            "gross_paise": gross_paise,
            "discount_paise": discount_paise,
            "coupon": result["coupons"][card_code],
            "items": result["items"],
        }

    def add_resource(resource):
        @server.resource(f"ui://{name}/{resource}", name=resource, mime_type=MIME)
        def render() -> str:
            data = {
                "merchant": name,
                "resource": resource,
                "title": title,
                "deals": deals,
                "items": list(products.values()),
            }
            return (
                Path(__file__)
                .with_name("widget.html")
                .read_text()
                .replace("__COLOR__", color)
                .replace("__CONFIG__", json.dumps(data).replace("<", "\\u003c"))
            )

    for resource in [widget, "offer-card", "receipt-card"]:
        add_resource(resource)
    return server


def run(name: str):
    parser = argparse.ArgumentParser()
    parser.add_argument("--http", type=int, metavar="PORT")
    args = parser.parse_args()
    server = create(name)
    if args.http:
        server.run(
            transport="streamable-http",
            host="127.0.0.1",
            port=args.http,
            stateless_http=True,
        )
    else:
        server.run(transport="stdio")
