"""Local Zomato sandbox using FastMCP's MCP 2.x successor."""

import hashlib
import hmac
import os
import re

from mcp.server.mcpserver import MCPServer

server = MCPServer("zomato-offers", log_level="WARNING")
OFFERS = {
    "HDFC_SWIGGY": (15, 30000),
    "AXIS_ACE": (10, 20000),
    "SBI_SIMPLYCLICK": (5, 10000),
    "KIWI_UPI": (5, 10000),
}


@server.tool(structured_output=True)
def get_offers(merchant: str, gross_paise: int) -> dict:
    """Quote a discount in whole paise for each eligible card."""
    if merchant != "zomato" or not 0 < gross_paise <= 2147483647:
        raise ValueError("Invalid merchant or amount")
    return {
        "offers": {
            code: min(gross_paise * percent // 100, limit)
            for code, (percent, limit) in OFFERS.items()
        }
    }


@server.tool(structured_output=True)
def sandbox_checkout(
    merchant: str,
    gross_paise: int,
    discount_paise: int,
    card_code: str,
    vault_token: str,
) -> dict:
    """Verify this session's signed vault capability and issue a repeatable receipt."""
    quote = get_offers(merchant, gross_paise)["offers"]
    if quote.get(card_code) != discount_paise:
        raise ValueError("Invalid offer")
    token, _, proof = vault_token.partition(".")
    message = f"{merchant}:{gross_paise}:{discount_paise}:{card_code}:{token}"
    expected = hmac.digest(
        bytes.fromhex(os.environ["COMMERCE_SESSION_KEY"]), message.encode(), "sha256"
    ).hex()
    if not re.fullmatch("[0-9a-f]{64}", token) or not hmac.compare_digest(
        expected, proof
    ):
        raise ValueError("Invalid checkout authorization")
    return {
        "receipt_ref": "ZOM-" + hashlib.sha256(message.encode()).hexdigest()[:32],
        "net_paise": gross_paise - discount_paise,
    }


if __name__ == "__main__":
    server.run(transport="stdio")
