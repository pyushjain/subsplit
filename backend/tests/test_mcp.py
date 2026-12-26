import asyncio

import pytest

from backend.core.config import Settings
from backend.services.mcp_client import CommerceError, StdioCommerce, commerce_for


def test_public_mcp_origin(monkeypatch):
    monkeypatch.delenv("PUBLIC_API_URL", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert Settings(_env_file=None).public_api_url == "http://localhost:8000"

    render_url = "https://subsplit-test.onrender.com"
    monkeypatch.setenv("RENDER_EXTERNAL_URL", render_url)
    assert Settings(_env_file=None).public_api_url == render_url

    monkeypatch.setenv("PUBLIC_API_URL", "https://api.example.com")
    assert Settings(_env_file=None).public_api_url == "https://api.example.com"


def test_real_stdio_round_trip():
    adapter = commerce_for("zomato")
    assert asyncio.run(adapter.get_offers(200001)) == {
        "HDFC_SWIGGY": 30000,
        "AXIS_ACE": 20000,
        "SBI_SIMPLYCLICK": 10000,
        "KIWI_UPI": 10000,
    }
    assert asyncio.run(adapter.get_offers(999))["HDFC_SWIGGY"] == 149

    def checkout(discount=30000, token="a" * 64):
        return asyncio.run(
            adapter.sandbox_checkout(200000, discount, "HDFC_SWIGGY", token)
        )

    result = checkout()
    assert result.net_paise == 170000 and result.receipt_ref.startswith("ZOM-")
    assert result == checkout()
    with pytest.raises(CommerceError):
        checkout(30001)
    with pytest.raises(CommerceError):
        checkout(token="invalid")


def test_unknown_and_timeout(tmp_path):
    with pytest.raises(CommerceError, match="Unsupported"):
        commerce_for("../zomato")
    script = tmp_path / "slow.py"
    script.write_text("import time; time.sleep(10)")
    with pytest.raises(CommerceError, match="timed out"):
        asyncio.run(StdioCommerce("slow", script, timeout=0.15).get_offers(10))
