"""Public MCP and streamed room turns with real local merchants and a disposable ledger."""

import asyncio
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.api.routes.rooms import get_store
from backend.api.routes.stream import stream
from backend.core.config import get_settings
from backend.main import create_app
from backend.models.schemas import SLUGS, Order
from backend.services import ledger, mcp_client, orchestrator, sarvam
from backend.services.a2a import MoneyAgent

BIRYANI = "Order ₹2,000 biryani for all 4"
CUSTOM = {"you": 1, "bobby": 40000, "priya": 57999, "arjun": 60000}


@pytest.fixture
def api(store, squad, monkeypatch):
    monkeypatch.setattr(orchestrator, "commerce_for", mcp_client.commerce_for)
    monkeypatch.setattr(get_settings(), "public_api_url", "https://api.example.com/")
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    with TestClient(app, base_url="https://api.example.com") as client:
        yield client


@pytest.fixture
def room(squad):
    return f"/api/rooms/{squad.room.id}"


def events(response):
    assert response.status_code == 200, response.text[:200]
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert "encrypted_secret" not in response.text
    assert "vault_token" not in response.text
    result = []
    for frame in response.text.strip().split("\n\n"):
        if frame.startswith(":"):
            continue
        name, data = frame.split("\n")
        assert name.startswith("event: ") and data.startswith("data: ")
        result.append((name[7:], json.loads(data[6:])))
    assert result[-1][0] == "done"
    assert len([k for k, _ in result if k == "done"]) == 1
    return result


def steps(stream):
    started = {}
    finished = []
    for kind, step in stream:
        if kind != "step":
            continue
        if step["status"] == "running":
            assert step["id"] not in started
            started[step["id"]] = step
        else:
            assert step["status"] in {"done", "error"}
            assert step["latency_ms"] >= 0
            assert started.pop(step["id"])["phase"] == step["phase"]
            finished.append(step)
    assert not started
    return finished


def blocks(stream):
    return {d["type"]: d for k, d in stream if k == "ui_block"}


@pytest.mark.parametrize(
    "merchant", ["zomato", "swiggy", "blinkit", "district", "travel"]
)
def test_public_mcp(api, room, merchant):
    url = f"https://api.example.com/mcp/{merchant}"
    server = next(s for s in api.get(room + "/mcp").json() if s["merchant"] == merchant)
    assert server["url"] == url
    assert server["transport"] == "streamable-http"
    headers = {
        "accept": "application/json, text/event-stream",
        "mcp-protocol-version": "2025-11-25",
    }

    def rpc(method, params):
        response = api.post(
            url,
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            follow_redirects=False,
        )
        assert response.status_code == 200, response.text
        assert "mcp-session-id" not in response.headers
        return response.json()["result"]

    info = rpc(
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "judge", "version": "1.0"},
        },
    )
    assert info["serverInfo"]["name"] == merchant + "-offers"
    assert {t["name"] for t in rpc("tools/list", {})["tools"]} == {
        "get_offers",
        "search_catalog",
        "sandbox_checkout",
    }
    resources = rpc("resources/list", {})["resources"]
    assert len(resources) == 3 and all(
        r["uri"].startswith("ui://" + merchant + "/") for r in resources
    )
    widget = rpc("resources/read", {"uri": resources[0]["uri"]})["contents"][0]
    assert widget["mimeType"] == mcp_client.MIME and "postMessage" in widget["text"]
    args = {"merchant": merchant, "gross_paise": 200000}
    result = rpc("tools/call", {"name": "get_offers", "arguments": args})[
        "structuredContent"
    ]
    assert result["offers"].keys() == result["coupons"].keys()
    code = "HDFC_SWIGGY"
    forged = rpc(
        "tools/call",
        {
            "name": "sandbox_checkout",
            "arguments": {
                **args,
                "discount_paise": result["offers"][code],
                "card_code": code,
                "vault_token": "a" * 64 + "." + "b" * 64,
            },
        },
    )
    assert forged["isError"]
    assert (
        api.post(
            url, headers={**headers, "origin": "https://untrusted.example"}, json={}
        ).status_code
        == 403
    )


def test_cli_stdio_is_still_usable():
    adapter = mcp_client.StdioCommerce(
        "zomato", mcp_client.ROOT / "zomato_offers/server.py"
    )
    assert asyncio.run(adapter.get_offers(200000))["HDFC_SWIGGY"] == 30000


def test_chat_preview_events_and_comparison(api, room, store):
    stream = events(
        api.post(
            room + "/chat/stream", json={"message": BIRYANI, "requested_by_slug": "you"}
        )
    )
    assert stream[0][0] == "step" and stream[0][1]["phase"] == "INTENT"
    complete = steps(stream)
    assert {
        s["actor"] for s in complete if s["phase"] == "MCP_DISCOVERY"
    } == mcp_client.registry().keys()
    assert {s["actor"] for s in complete if s["phase"] == "GET_OFFERS"} == {
        "zomato",
        "swiggy",
    }
    assert {s["actor"] for s in complete if s["phase"] == "A2A_QUERY_PERKS"} == set(
        SLUGS
    )
    assert complete[-1]["phase"] == "ARBITRAGE" and "₹120" in complete[-1]["detail"]
    panel = next(d for k, d in stream if k == "side_panel")
    assert panel["best_quote"]["net_paise"] == 158000
    assert panel["active_merchant"] == "best"
    assert len(panel["agents"]) == 4 and panel["balances"] == []
    cards = blocks(stream)
    assert len(cards["offer_comparison"]["preview"]["comparisons"]) == 8
    assert cards["split_editor"]["shares"] == dict.fromkeys(SLUGS, 39500)
    assert any(k == "mcp_widget" and d["resource"] == "offer-card" for k, d in stream)
    copy = "".join(d["text"] for k, d in stream if k == "assistant_delta")
    assert "₹420" in copy and "₹120" in copy
    assert stream[-1][1]["status"] == "PREVIEW" and not store.tables["transactions"]


def test_step_arrives_before_quote_returns(store, squad, merchant, monkeypatch):
    gate = Event()
    original = merchant.quote

    async def slow_quote(*args):
        assert gate.wait(timeout=5)
        return await original(*args)

    monkeypatch.setattr(merchant, "quote", slow_quote)

    async def consume():
        response = stream(store, squad.room.id, Order(prompt="Zomato ₹1000"), "preview")
        async for frame in response.body_iterator:
            if '"phase":"GET_OFFERS"' in frame and '"status":"running"' in frame:
                gate.set()
        assert gate.is_set()

    asyncio.run(consume())


def test_movie_and_widget_browse(api, room):
    browse = events(
        api.post(room + "/chat/stream", json={"message": "Browse District"})
    )
    assert all(s["status"] == "done" for s in steps(browse))
    assert blocks(browse)["catalog_picker"]["catalogs"]["district"]
    assert next(d for k, d in browse if k == "mcp_widget")["data"]["editable"]
    stream = events(
        api.post(room + "/chat/stream", json={"message": "Book Dune for 3 members"})
    )
    seat = blocks(stream)["seat_selector"]
    assert (
        seat["selected"] == ["A1", "A2", "A3"] and len(seat["product"]["seats"]) == 30
    )
    edited = events(
        api.post(
            room + "/chat/stream",
            json={
                "message": "Change seats",
                "active_merchant": "district",
                "mode": "preview",
                "participant_slugs": ["you", "priya"],
                "cart": [
                    {
                        "sku": seat["product"]["sku"],
                        "quantity": 2,
                        "seats": ["B1", "B2"],
                    }
                ],
            },
        )
    )
    assert blocks(edited)["seat_selector"]["selected"] == ["B1", "B2"]


def test_stream_checkout_actual_shares_retry_and_audio(api, room, store, monkeypatch):
    verified = {}
    verify = MoneyAgent.verify_split

    def capture(agent, request):
        verified[request.slug] = request.share_paise
        return verify(agent, request)

    monkeypatch.setattr(MoneyAgent, "verify_split", capture)
    monkeypatch.setattr(sarvam, "speak", lambda *_: "UklGRg==")
    order = {
        "prompt": BIRYANI,
        "participant_slugs": list(SLUGS),
        "custom_shares_paise": CUSTOM,
        "idempotency_key": "uneven",
    }
    preview = api.post(room + "/orders/preview", json=order).json()
    assert preview["shares"] == preview["custom_shares_paise"] == CUSTOM
    stream = events(api.post(room + "/orders/stream", json=order))
    phases = [s["phase"] for s in steps(stream)]
    assert (
        phases.index("ARBITRAGE")
        < phases.index("PRISM_DELEGATE")
        < phases.index("MCP_CHECKOUT")
        < phases.index("PRISM_VERIFY")
    )
    assert phases.count("PRISM_VERIFY") == 4 and phases[-1] == "AUDIO_READY"
    result = blocks(stream)["receipt_card"]["result"]
    assert verified == CUSTOM and result["audio_base64"] == "UklGRg=="
    assert [s["share_paise"] for s in result["splits"]] == list(CUSTOM.values())
    assert result["splits"][-1]["prism_verdict"] == "DISPUTED"
    assert stream[-1][1]["status"] == "PAID"
    assert [d for k, d in stream if k == "side_panel"][-1]["balances"] == result[
        "balances"
    ]
    assert (
        next(d for k, d in stream if k == "mcp_widget")["data"]["receipt_ref"]
        == result["transaction"]["receipt_ref"]
    )
    order["custom_shares_paise"] = dict(reversed(CUSTOM.items()))
    retry = events(
        api.post(
            room + "/chat/stream",
            json={"message": order.pop("prompt"), "mode": "checkout", **order},
        )
    )
    assert (
        blocks(retry)["receipt_card"]["result"]["transaction"] == result["transaction"]
    )
    assert len(store.tables["transactions"]) == 1 and len(store.tables["splits"]) == 4


@pytest.mark.parametrize("bad", [True, -1, 1.0, "1", None])
def test_strict_paise(bad):
    with pytest.raises(ValidationError):
        Order(prompt=BIRYANI, custom_shares_paise={**CUSTOM, "you": bad})


def test_invalid_shares_no_reservation(api, room, store):
    with pytest.raises(sarvam.InputError):
        ledger.allocate_shares(20, ["you"], {"priya": 20})
    order = {"prompt": BIRYANI, "custom_shares_paise": {**CUSTOM, "you": 0}}
    for path in ("/orders/run", "/orders/preview"):
        assert api.post(room + path, json=order).status_code == 422
    for shares in ({"you": 158000}, order["custom_shares_paise"]):
        stream = events(
            api.post(
                room + "/orders/stream", json={**order, "custom_shares_paise": shares}
            )
        )
        assert stream[-2][0] == "error" and stream[-1][1]["status"] == "ERROR"
        assert steps(stream)[-1]["status"] == "error"
    assert not store.tables["transactions"]


def test_fallback_revalidates_custom_total_before_checkout(
    api, room, store, monkeypatch
):
    original = sarvam.decide

    def decline(amount, *args, **kwargs):
        if amount == 158000:
            return sarvam.Decision(verdict="FLAGGED", reason="Review")
        return original(amount, *args, **kwargs)

    monkeypatch.setattr(sarvam, "decide", decline)
    stream = events(
        api.post(
            room + "/chat/stream",
            json={
                "mode": "checkout",
                "message": BIRYANI,
                "custom_shares_paise": CUSTOM,
            },
        )
    )
    assert any(s["phase"] == "FALLBACK" for s in steps(stream))
    assert stream[-2][0] == "error" and not store.tables["transactions"]


def test_sanitized_error_and_unknown_room(api, room, store, monkeypatch):
    unknown = events(
        api.post(
            "/api/rooms/00000000-0000-0000-0000-000000000000/chat/stream",
            json={"message": BIRYANI},
        )
    )
    assert unknown[-2][0] == "error" and unknown[-2][1]["message"] == "Room not found."
    stream = events(
        api.post(room + "/chat/stream", json={"message": "Book Dune for 7 members"})
    )
    assert stream[-2][0] == "error" and stream[-1][1]["status"] == "ERROR"
    monkeypatch.setattr(
        store, "rows", Mock(side_effect=RuntimeError("private details"))
    )
    result = events(api.post(room + "/orders/stream", json={"prompt": BIRYANI}))
    assert result[-2][1]["retryable"] and "private details" not in str(result)


def test_media_preview_and_provider_stream(api, room, store, monkeypatch):
    monkeypatch.setattr(sarvam, "dictate", lambda *_: "Book Dune for 2")
    monkeypatch.setattr(
        sarvam,
        "vision",
        lambda *_: sarvam.Bill(
            merchant="zomato",
            gross_paise=200000,
            line_items=["food"],
            service_charge_paise=5000,
        ),
    )
    for kind, mime, actor in (
        ("voice", "audio/webm", "dictate"),
        ("receipt", "application/pdf", "sarvam-vision-v1"),
    ):
        stream = events(
            api.post(
                room + "/chat/stream/" + kind, files={"file": ("sample", b"test", mime)}
            )
        )
        assert any(s["actor"] == actor for s in steps(stream))
        assert "offer_comparison" in blocks(stream) and not store.tables["transactions"]
    chunks = [
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=word))])
        for word in ("Try ", "these.")
    ]
    chat = Mock()
    chat.completions_v2.return_value = iter(chunks)
    monkeypatch.setattr(sarvam, "get_sarvam", lambda: SimpleNamespace(chat=chat))
    reply = events(api.post(room + "/chat/stream", json={"message": BIRYANI}))
    assert [d["text"] for k, d in reply if k == "assistant_delta"] == ["Try ", "these."]
    assert chat.completions_v2.call_args.kwargs["stream"]


def test_stream_resume_custom_split_after_receipt(api, room, store, monkeypatch):
    order = {
        "message": BIRYANI,
        "custom_shares_paise": CUSTOM,
        "mode": "checkout",
        "idempotency_key": "interrupted",
        "include_audio": False,
    }
    insert = store.insert

    def interrupt(table, *args, **kwargs):
        if table == "splits":
            raise TimeoutError
        insert(table, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(store, "insert", interrupt)
        failed = events(api.post(room + "/chat/stream", json=order))
    assert failed[-2][1]["retryable"]
    (tx,) = store.tables["transactions"]
    receipt = tx["receipt_ref"]
    assert receipt and tx["status"] == "PENDING"
    changed = events(
        api.post(
            room + "/chat/stream",
            json={**order, "custom_shares_paise": {**CUSTOM, "you": 2, "bobby": 39999}},
        )
    )
    assert changed[-2][0] == "error" and not store.tables["splits"]
    resumed = events(api.post(room + "/chat/stream", json=order))
    assert not any(s["phase"] == "MCP_CHECKOUT" for s in steps(resumed))
    assert (
        blocks(resumed)["receipt_card"]["result"]["transaction"]["receipt_ref"]
        == receipt
    )
    assert [s["share_paise"] for s in store.tables["splits"]] == list(CUSTOM.values())
    assert len(store.tables["transactions"]) == 1
