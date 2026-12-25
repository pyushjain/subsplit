import asyncio
import os
import socket
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

from backend.api.routes.rooms import get_store
from backend.core.config import get_settings
from backend.main import create_app
from backend.services import mcp_client, orchestrator, remote
from backend.services.marketplace import Marketplace
from backend.services.sarvam import InputError


@pytest.fixture
def shop(store, squad, monkeypatch):
    monkeypatch.setattr(orchestrator, "commerce_for", mcp_client.commerce_for)
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    with TestClient(
        app, base_url=f"http://testserver/api/rooms/{squad.room.id}/"
    ) as api:
        yield api


def paid(shop, **order):
    response = shop.post("orders/run", json={"include_audio": False, **order})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "PAID"
    return result


def test_list_stock_toggle_widget(shop, store):
    servers = {s["merchant"]: s for s in shop.get("mcp").json()}
    assert set(servers) == {"zomato", "swiggy", "blinkit", "district", "travel"}
    assert sum(len(s["items"]) for s in servers.values()) >= 140
    for s in servers.values():
        assert s["health"] == "online" and s["has_ui_widgets"] and len(s["deals"]) >= 6
        assert {t["resource_uri"] for t in s["tools"]} == set(s["resources"].values())
    widget = shop.get("mcp/district/widget/tickets")
    assert "sandbox allow-scripts" in widget.headers["content-security-policy"]
    assert "Dune" in widget.text and "__CONFIG__" not in widget.text
    assert shop.patch("mcp/blinkit/stock/chips", json={"stock": 1}).is_success
    assert (
        shop.post("orders/run", json={"prompt": "Blinkit 2 chips"}).status_code == 422
    )
    assert shop.post("mcp", json={"merchant": "blinkit", "enabled": False}).is_success
    assert shop.get("mcp/blinkit/widget/basket").status_code == 422
    assert shop.post("orders/run", json={"prompt": "Blinkit ₹200"}).status_code == 422
    other = orchestrator.seed(store)
    other_market = Marketplace(store, str(other.room.id))
    assert "blinkit" not in other_market.disabled
    assert asyncio.run(other_market.inventory("blinkit"))["chips"]["stock"] > 1


def test_movie_retry_seat_eligibility(shop, squad):
    order = {
        "prompt": "I want to book a ticket for Dune for 3 members.",
        "idempotency_key": "dune",
    }
    quote = shop.post("orders/preview", json=order).json()
    assert quote["items"][0]["seats"] == ["A1", "A2", "A3"]
    assert quote["participants"] == ["you", "bobby", "priya"]
    result = paid(shop, **order)
    tx = result["transaction"]
    assert tx == paid(shop, **order)["transaction"]
    assert tx["payer_agent_id"] == str(squad.agents[2].id)
    assert tx["purchase"]["coupon"] == "BOGO500" and tx["net_paise"] == 70000
    assert len(result["splits"]) == 3
    assert quote["shares"] == {"you": 23334, "bobby": 23333, "priya": 23333}
    assert sum(quote["shares"].values()) == tx["net_paise"]
    assert (
        shop.post("orders/run", json={"prompt": "Dune seats A1, A2"}).status_code == 422
    )
    second = paid(shop, prompt="Book Dune for 2 seats D1, D2")
    assert second["transaction"]["purchase"]["coupon"] == "LUXE500"
    assert second["transaction"]["discount_paise"] == 50000
    assert second["transaction"]["payer_agent_id"] == str(squad.agents[0].id)
    district = next(s for s in shop.get("mcp").json() if s["merchant"] == "district")
    assert district["items"][0]["stock"] == 27
    assert "A2" not in district["items"][0]["available_seats"]


def test_compare_locked_and_unlocked(shop):
    result = paid(shop, prompt="Order ₹2,000 biryani for all 4")
    tx = result["transaction"]
    assert tx["merchant"] == "swiggy" and tx["net_paise"] == 158000
    assert "120 rupees cheaper" in result["summary"]
    assert tx["purchase"]["items"][0]["quantity"] == 4
    stores = {s["merchant"]: s for s in shop.get("mcp").json()}
    assert stores["swiggy"]["items"][0]["stock"] == 21
    assert stores["zomato"]["items"][0]["stock"] == 25
    assert len(tx["purchase"]["comparisons"]) == 8
    assert shop.post("mcp", json={"merchant": "swiggy", "enabled": False}).is_success
    assert (
        paid(shop, prompt="Order ₹2,000 biryani for all 4")["transaction"]["merchant"]
        == "zomato"
    )


def test_basket_guardrails_and_repricing(shop, store):
    order = {
        "merchant": "blinkit",
        "prompt": "snacks",
        "items": [
            {"sku": "chips", "quantity": 2},
            {"sku": "cigarettes", "quantity": 1},
        ],
    }
    assert shop.post("orders/run", json=order).json()["status"] == "REFUSED"
    assert not store.tables["transactions"]
    order["items"][1] = {"sku": "salsa", "quantity": 1}
    assert (
        shop.post("orders/run", json={**order, "max_net_paise": 10}).status_code == 422
    )
    assert paid(shop, **order)["transaction"]["gross_paise"] == 22000
    result = paid(shop, prompt="Get an airport cab for all 4")
    assert result["transaction"]["purchase"]["coupon"] == "AIRPORT20"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org/mcp",
        "https://me@example.org/mcp",
        "https://example.org/?token=secret",
        "file:///etc/hosts",
    ],
)
def test_invalid_remote(url):
    with pytest.raises(InputError):
        remote.endpoint(url)


def test_nonpublic_dns():
    for host in (
        "127.0.0.1",
        "[::1]",
        "169.254.169.254",
        "10.1.2.3",
        "[::ffff:127.0.0.1]",
    ):
        with pytest.raises(InputError):
            asyncio.run(remote.resolve(remote.endpoint(f"https://{host}/mcp")))


def test_http_bridge(shop, monkeypatch):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/mcp"
    monkeypatch.setattr(get_settings(), "mcp_local_bridge", url)
    proc = subprocess.Popen(
        [
            sys.executable,
            str(mcp_client.ROOT / "swiggy_offers/server.py"),
            "--http",
            str(port),
        ],
        env={"PATH": os.environ["PATH"]},
    )
    try:
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        connection = shop.post("mcp", json={"url": url})
        assert connection.is_success, connection.text
        key = connection.json()["merchant"]
        assert key.startswith("remote_")
        server = next(s for s in shop.get("mcp").json() if s["merchant"] == key)
        assert server["transport"] == "streamable-http" and server["has_ui_widgets"]
        assert "swiggy" in shop.get(f"mcp/{key}/widget/cart").text
        assert shop.post("mcp", json={"merchant": key, "enabled": False}).is_success
        assert shop.get(f"mcp/{key}/widget/cart").status_code == 422
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_net_cost_outweighs_biggest_discount(shop):
    # Swiggy has the larger discount, but its higher menu price erases the saving.
    tx = paid(shop, prompt="Order 4 pizzas for everyone")["transaction"]
    assert tx["merchant"] == "zomato" and tx["net_paise"] == 132600
    assert any(
        c["discount_paise"] > tx["discount_paise"]
        for c in tx["purchase"]["comparisons"]
    )


def test_catalog_language_and_budget(shop, store):
    for prompt in ["Book 3 Dune tickets", "Can you book Dune for three members?"]:
        preview = shop.post("orders/preview", json={"prompt": prompt}).json()
        assert len(preview["participants"]) == preview["items"][0]["quantity"] == 3
    for prompt in (
        "Order ₹900 biryani for all 4",
        "Book a ticket for an unknown movie",
        "Book Dune for 7 people",
    ):
        assert shop.post("orders/run", json={"prompt": prompt}).status_code == 422
    assert not store.tables["transactions"]


def test_explicit_seats_survive_interruption(shop, store, monkeypatch):
    original = store.update

    def interrupted(table, values, **kwargs):
        if table == "transactions" and "receipt_ref" in values:
            raise TimeoutError
        original(table, values, **kwargs)

    order = {"prompt": "Book Dune seats C1, C2", "idempotency_key": "pending-seats"}
    with monkeypatch.context() as context:
        context.setattr(store, "update", interrupted)
        assert shop.post("orders/run", json=order).status_code == 503
    assert (
        shop.patch("mcp/district/stock/film-0-classic", json={"stock": 30}).status_code
        == 409
    )
    tx = paid(shop, **order)["transaction"]
    assert tx["purchase"]["items"][0]["seats"] == ["C1", "C2"]
    assert len(store.tables["transactions"]) == 1
    assert len(store.tables["splits"]) == 2
    # Once the checkout completes, capacity edits still cannot release sold seats.
    assert (
        shop.patch("mcp/district/stock/film-0-classic", json={"stock": 30}).status_code
        == 422
    )
