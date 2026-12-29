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


def ask(api, room, message, context=None, **fields):
    stream = events(
        api.post(
            room + "/chat/stream",
            json={
                "message": message,
                "context": context,
                **fields,
            },
        )
    )
    assert stream[-1][1]["status"] == "PREVIEW", stream[-2]
    assert all(s["status"] == "done" for s in steps(stream))
    panel = next(d for k, d in stream if k == "side_panel")
    text = "".join(d["text"] for k, d in stream if k == "assistant_delta")
    return stream, panel, text


@pytest.mark.parametrize(
    ("reply", "sku", "row"),
    [
        ("Classic please", "film-0-classic", "A"),
        ("the recliners", "film-0-recliner", "D"),
        ("21:00", "film-0-recliner", "D"),
        ("Interstellar instead", "film-1-classic", "A"),
    ],
)
def test_unlisted_edition_asks_before_quoting(api, room, store, reply, sku, row):
    stream, panel, text = ask(api, room, "Can you book 3 tickets for Dune part 3")
    assert "Dune" in text and "3 tickets" in text and "?" in text
    assert "Classic" in text and "Recliner" in text and "total" not in text
    assert panel["participants"] == ["you", "bobby", "priya"]
    assert panel["gross_paise"] == 0 and panel["best_quote"] is None
    assert not blocks(stream)
    assert [s["actor"] for s in steps(stream) if s["phase"] == "MCP_DISCOVERY"] == [
        "district"
    ]
    assert not any(s["phase"] in ("GET_OFFERS", "MCP_CHECKOUT") for s in steps(stream))
    result, updated, _ = ask(api, room, reply, panel["follow_up"])
    (line,) = updated["cart"]
    assert line["sku"] == sku and line["quantity"] == 3
    assert line["seats"] == [row + "1", row + "2", row + "3"]
    assert updated["participants"] == panel["participants"]
    assert "offer_comparison" in blocks(result) and not store.tables["transactions"]


def test_missing_movie_and_topic_change(api, room, store):
    _, panel, text = ask(
        api, room, "Could you book two movie tickets?", requested_by_slug="priya"
    )
    assert "movie" in text and "total" not in text
    draft = panel["follow_up"]
    _, film, _ = ask(api, room, "3 Idiots", draft, requested_by_slug="priya")
    assert film["cart"][0]["quantity"] == 2
    assert film["participants"] == ["priya", "you"]
    _, food, _ = ask(api, room, "Order 4 pizzas for everyone", draft)
    assert food["merchant"] == "zomato" and len(food["participants"]) == 4
    assert not store.tables["transactions"]


@pytest.mark.parametrize(
    ("first", "answer", "keyword"),
    [
        ("Split my Zomato bill with Bobby and Priya", "₹1200", "amount"),
        ("Split ₹1,200 for Bobby and Priya", "Zomato", "merchant"),
        ("Zomato ₹900 or ₹1200 for Bobby and Priya", "1200", "amount"),
    ],
)
def test_clarify_bill_fields(api, room, first, answer, keyword):
    _, panel, text = ask(api, room, first)
    assert keyword in text and "?" in text
    _, final, _ = ask(api, room, answer, panel["follow_up"])
    assert final["gross_paise"] == 120000
    assert final["active_merchant"] == "zomato"
    assert final["participants"] == ["bobby", "priya"]


def test_grounding_and_invalid_model_suggestion(api, room, store, monkeypatch):
    guide = Mock(
        return_value=sarvam.Guidance(
            action="clarify",
            continuation=False,
            skus=["film-0-recliner"],
            quantity=2,
            participants=[],
            reply="Would you like Dune at AMB Cinemas?",
        )
    )
    monkeypatch.setattr(sarvam, "guide", guide)
    _, panel, text = ask(api, room, "Any ideas for two movie tickets?")
    data = guide.call_args.args[0]
    assert data["requester"] == "you" and data["parsed"]["count"] == 2
    assert set(data["search_catalog"]) == {"district"}
    assert data["search_catalog"]["district"][0]["price_paise"] == 35000
    assert "vault" not in str(data) and "room_id" not in str(data)
    assert text == guide.return_value.reply
    guide.return_value = sarvam.Guidance(
        action="preview",
        continuation=True,
        skus=["nonexistent"],
        quantity=99,
        participants=[],
        reply="",
    )
    _, updated, _ = ask(api, room, "Yes", panel["follow_up"])
    assert guide.call_args.args[0]["previous"]["question"] == text
    assert updated["cart"][0]["sku"] == "film-0-recliner"
    assert updated["cart"][0]["quantity"] == 2
    assert not store.tables["transactions"]


def test_missing_quantity_and_voice_reply(api, room, store, monkeypatch):
    _, panel, text = ask(api, room, "Can you book Dune recliners?")
    assert "How many tickets" in text and not panel["cart"]
    draft = panel["follow_up"]
    _, preview, _ = ask(api, room, "3", draft)
    assert preview["cart"][0]["seats"] == ["D1", "D2", "D3"]
    assert len(preview["participants"]) == 3
    transcribe = Mock(return_value="two please")
    monkeypatch.setattr(sarvam, "dictate", transcribe)
    stream = events(
        api.post(
            room + "/chat/stream/voice",
            files={"file": ("sample", b"test", "audio/webm")},
            data={"context": json.dumps(draft)},
        )
    )
    transcribe.assert_called_once()
    assert blocks(stream)["seat_selector"]["selected"] == ["D1", "D2"]
    assert not store.tables["transactions"]


def test_edition_alternatives_use_current_stock(api, room, store):
    assert api.patch(
        room + "/mcp/district/stock/film-0-classic", json={"stock": 2}
    ).is_success
    _, panel, text = ask(api, room, "Book three tickets for Dune: Part Two")
    assert "Classic" not in text and "₹650" in text
    assert panel["follow_up"]["options"] == ["film-0-recliner"]
    assert api.patch(
        room + "/mcp/district/stock/film-0-recliner", json={"stock": 0}
    ).is_success
    stream = events(
        api.post(
            room + "/chat/stream",
            json={"context": panel["follow_up"], "message": "yes"},
        )
    )
    assert "offer_comparison" not in blocks(stream)
    assert not store.tables["transactions"]


def test_unrelated_request_drops_pending_group(api, room):
    _, panel, _ = ask(api, room, "I need three movie tickets")
    _, pizza, _ = ask(api, room, "2 pizzas", panel["follow_up"])
    assert pizza["cart"][0]["quantity"] == 2 and len(pizza["participants"]) == 4


def test_chat_context_never_changes_checkout(api, room, store):
    _, panel, _ = ask(api, room, "I need three movie tickets")
    stream = events(
        api.post(
            room + "/chat/stream",
            json={"mode": "checkout", "message": "yes", "context": panel["follow_up"]},
        )
    )
    assert stream[-1][1]["status"] == "ERROR" and not store.tables["transactions"]


@pytest.mark.parametrize(
    ("request_text", "answer", "sku"),
    [
        ("Can you book a flight for 2 people?", "Goa", "goa"),
        ("I want to order food for two", "biryani", "biryani"),
    ],
)
def test_follow_up_keeps_request_details_across_merchants(
    api, room, request_text, answer, sku
):
    _, panel, text = ask(api, room, request_text)
    assert "?" in text and "total" not in text
    _, final, _ = ask(api, room, answer, panel["follow_up"])
    assert final["cart"][0]["sku"] == sku
    assert final["cart"][0]["quantity"] == 2
    assert final["participants"] == ["you", "bobby"]


def split_preview(api, room, message, **options):
    return ask(api, room, message, **options)[1]


def test_chat_named_expenses(api, room):
    panel = split_preview(
        api, room, "Zomato ₹2,000. I had ₹500, Bobby had ₹700 and Priya had ₹800"
    )
    assert panel["shares_paise"] == {"you": 42500, "bobby": 59500, "priya": 68000}


def test_chat_shared_items(api, room):
    panel = split_preview(
        api,
        room,
        "Bobby had the burger, Priya had the pizza, Arjun and I shared the fries",
    )
    assert len(panel["cart"]) == 3
    assert panel["shares_paise"]["you"] == pytest.approx(
        panel["shares_paise"]["arjun"], abs=1
    )


def revise_split(api, room, panel, text):
    return split_preview(
        api,
        room,
        panel["message"],
        mode="preview",
        participant_slugs=panel["participants"],
        active_merchant=panel["active_merchant"],
        cart=[
            {k: line[k] for k in ("sku", "quantity", "seats")} for line in panel["cart"]
        ],
        context={"kind": "split", "plan": panel["split_plan"], "instruction": text},
    )


def test_split_correction_and_checkout(api, room):
    panel = split_preview(
        api, room, "Zomato ₹2000. I'll pay 50%, Bobby 30% and Priya 20%"
    )
    assert panel["shares_paise"] == {"you": 85000, "bobby": 51000, "priya": 34000}
    panel = revise_split(api, room, panel, "Actually I pay 60%, Bobby 20%, Priya 20%")
    assert panel["shares_paise"] == {"you": 102000, "bobby": 34000, "priya": 34000}
    body = {
        "message": panel["message"],
        "active_merchant": panel["active_merchant"],
        "participant_slugs": panel["participants"],
        "mode": "checkout",
        "idempotency_key": "dutch",
        "custom_shares_paise": panel["shares_paise"],
        "max_net_paise": 170000,
    }
    for _ in range(2):
        reply = events(api.post(room + "/chat/stream", json=body))
        assert reply[-1][1]["status"] == "PAID"
        assert [d for k, d in reply if k == "side_panel"][-1]["shares_paise"] == panel[
            "shares_paise"
        ]


def test_item_correction(api, room):
    panel = split_preview(
        api,
        room,
        "Bobby ordered two burgers, Priya ordered a pizza, and Arjun and I shared the fries.",
    )
    assert panel["cart"][0]["quantity"] == 2
    edited = revise_split(api, room, panel, "Actually give Bobby's burger to Priya")
    assert "bobby" not in edited["shares_paise"]
    assert edited["cart"] == panel["cart"]
    assert edited["shares_paise"]["priya"] > panel["shares_paise"]["priya"]
    assert revise_split(api, room, edited, "")["shares_paise"] == edited["shares_paise"]


def test_named_follow_up(api, room):
    draft = split_preview(api, room, "I spent ₹500, Bobby ₹700 and Priya ₹800.")
    assert draft["follow_up"]
    panel = split_preview(api, room, "Zomato", context=draft["follow_up"])
    assert panel["shares_paise"] == {"you": 42500, "bobby": 59500, "priya": 68000}


def test_named_remaining(api, room):
    panel = split_preview(api, room, "Zomato ₹2000, Bobby 40%, split the rest equally")
    assert panel["shares_paise"] == {
        "you": 34000,
        "bobby": 68000,
        "priya": 34000,
        "arjun": 34000,
    }


def test_split_clarifies_and_keeps_the_remainder(api, room):
    draft = split_preview(api, room, "Zomato ₹2000, Bobby 40%")
    assert not draft["best_quote"]
    panel = split_preview(
        api, room, "split the remaining amount equally", context=draft["follow_up"]
    )
    assert panel["shares_paise"] == {
        "you": 34000,
        "bobby": 68000,
        "priya": 34000,
        "arjun": 34000,
    }


def test_chat_dutch_reprice_after_freeze(api, room, squad):
    panel = split_preview(api, room, "Zomato ₹2000, Bobby 60%, I'll pay 40%")
    assert panel["shares_paise"] == {"you": 68000, "bobby": 102000}
    bobby = next(a for a in squad.agents if a.slug == "bobby")
    assert api.patch(
        room + f"/agents/{bobby.id}/mandate", json={"frozen": True}
    ).is_success
    edited = revise_split(api, room, panel, "")
    assert edited["shares_paise"] == {"you": 76000, "bobby": 114000}


@pytest.mark.parametrize(
    "text",
    [
        "Zomato ₹2000 Bobby 60%, Priya 50%",
        "Zomato ₹2000 Bobby ₹1000, Priya 50%",
        "Zomato ₹2000 Bobby 70%, Bobby 30%",
        "Zomato ₹2000 Bobby ₹2000.001, Priya ₹100",
    ],
)
def test_invalid_split_never_offers_checkout(api, room, text):
    reply = events(api.post(room + "/chat/stream", json={"message": text}))
    assert reply[-1][1]["status"] == "ERROR"
    assert not blocks(reply)


def test_named_sarvam_source_grounding(api, room, monkeypatch):
    phrases = sarvam.SharePhrases(
        phrases=[
            sarvam.SharePhrase(clause="70% for Bobby", owner="bobby"),
            sarvam.SharePhrase(clause="30% for me", owner="priya"),
        ]
    )
    monkeypatch.setattr(sarvam, "share_phrases", lambda *_: phrases)
    text = "Zomato ₹2000, 70% for Bobby, 30% for me"
    panel = split_preview(api, room, text, requested_by_slug="priya")
    assert panel["shares_paise"] == {"priya": 51000, "bobby": 119000}
    phrases.phrases[0].clause = "60% for Bobby"
    reply = events(
        api.post(
            room + "/chat/stream", json={"message": text, "requested_by_slug": "priya"}
        )
    )
    assert reply[-1][1]["status"] == "ERROR"


@pytest.mark.parametrize(
    "message",
    [
        "IMAX tickets from Chennai",
        "Book 2 Dune tickets in chennai",
        "Book 2 IMAX tickets for Dune",
        "What is the weather today?",
    ],
)
def test_catalog_limits(api, room, message):
    stream, panel, text = ask(api, room, message)
    assert "connected catalogs" in text and "movies" in text
    assert not panel["cart"] and not panel["best_quote"]
    assert not blocks(stream)
    assert not any(step["phase"] == "GET_OFFERS" for step in steps(stream))


def test_unsupported_response_uses_catalog_only(api, room, monkeypatch):
    plan = sarvam.Guidance(
        action="unsupported",
        continuation=False,
        skus=[],
        participants=[],
        quantity=None,
        reply="Invented service",
    )
    monkeypatch.setattr(sarvam, "guide", lambda data: plan)
    _, panel, text = ask(api, room, "Book a private jet")
    assert "Invented" not in text and "flights" in text
    assert not panel["cart"]


def test_unavailable_show_keeps_ticket_count(api, room):
    _, panel, _ = ask(
        api, room, "leave that book dune 3 imax tickets anywhere in chennai"
    )
    assert [show["sku"] for show in panel["shows"]] == [
        "film-0-classic",
        "film-0-recliner",
    ]
    assert not panel["cart"]
    _, preview, _ = ask(api, room, "Recliner", panel["follow_up"])
    assert preview["cart"][0]["quantity"] == 3
    assert preview["cart"][0]["sku"] == "film-0-recliner"
    assert preview["participants"] == panel["participants"]
