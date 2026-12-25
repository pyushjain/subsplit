from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api.routes.rooms import get_store
from backend.main import create_app
from backend.services import sarvam


@pytest.fixture
def api(store):
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    with TestClient(app) as client:
        yield client


@pytest.fixture
def room(api):
    response = api.post("/api/rooms")
    assert response.status_code == 201 and "encrypted_secret" not in response.text
    return "/api/rooms/" + response.json()["room"]["id"]


def test_lifecycle(api, room, store):
    original = api.get(room).json()
    _, bobby, priya, _ = original["agents"]
    assert bobby["ap2_mandate"]["max_auto_paise"] == 250000
    assert (
        api.patch(
            room + "/agents/" + bobby["id"] + "/mandate", json={"is_frozen": True}
        ).status_code
        == 200
    )
    assert (
        api.patch(
            room + "/agents/" + priya["id"] + "/mandate",
            json={"max_auto_paise": 200000},
        ).status_code
        == 200
    )
    data = {"prompt": "Zomato ₹2,000 for all 4", "idempotency_key": "same"}
    response = api.post(room + "/orders/run", json=data)
    assert response.status_code == 200
    assert "encrypted_secret" not in response.text
    result = response.json()
    assert result["transaction"]["payer_agent_id"] == priya["id"]
    assert (
        api.post(room + "/orders/run", json=data).json()["transaction"]
        == result["transaction"]
    )
    assert (
        api.post(
            room + "/orders/run", json={**data, "prompt": "Zomato ₹100"}
        ).status_code
        == 409
    )
    path = room + "/splits/" + result["splits"][0]["id"] + "/confirm"
    assert api.post(path).json()["splits"][0]["status"] == "CONFIRMED"
    assert api.post(path + "?settle=true").json()["splits"][0]["status"] == "SETTLED"
    assert len(api.get(room).json()["balances"]) == 2
    assert api.delete(room).status_code == 204
    assert api.get(room).status_code == 404
    assert not store.tables["vault_cards"]


def test_agent_card_and_rpc(api, room, store):
    profile = api.get(room + "/agents/bobby/.well-known/agent.json").json()
    assert profile["url"].endswith(room + "/a2a")

    def rpc(method, **kwargs):
        body = {
            "jsonrpc": "2.0",
            "method": method,
            "params": {"slug": "bobby", **kwargs},
            "id": "abc",
        }
        response = api.post(room + "/a2a", json=body)
        assert response.json()["id"] == "abc"
        assert "encrypted_secret" not in response.text
        for card in store.tables["vault_cards"]:
            assert card["encrypted_secret"] not in response.text
        return response.json()

    (perk,) = rpc("query_perks")["result"]["perks"]
    assert set(perk) == {"bank_code", "card_code", "card_label", "remaining_cap_paise"}
    assert rpc("verify_split", share_paise=300001)["result"]["verdict"] == "DISPUTED"
    assert (
        rpc("delegate_checkout", prompt="Zomato ₹500", idempotency_key="a")["result"][
            "status"
        ]
        == "PAID"
    )
    assert (
        rpc("delegate_checkout", prompt="Zomato ₹500", discount_paise=50000)["error"][
            "code"
        ]
        == -32602
    )
    assert rpc("unknown")["error"]["code"] == -32601
    assert api.post(room + "/a2a", content="{").json()["error"]["code"] == -32700
    assert api.post(room + "/a2a", json={}).json()["error"]["code"] == -32600


def test_media_orders(api, room, monkeypatch):
    dictate = Mock(return_value="Zomato 1000")
    monkeypatch.setattr(sarvam, "dictate", dictate)
    payload = {
        "files": {"file": ("voice.webm", b"bytes", "audio/webm;codecs=opus")},
        "data": {
            "requested_by_slug": "priya",
            "idempotency_key": "voice",
            "include_audio": "false",
        },
    }
    for _ in range(2):
        assert (
            api.post(room + "/orders/voice", **payload).json()["transaction"][
                "net_paise"
            ]
            == 85000
        )
    dictate.assert_called_once()
    monkeypatch.setattr(
        sarvam,
        "vision",
        Mock(
            return_value=sarvam.Bill(
                merchant="zomato",
                gross_paise=100001,
                service_charge_paise=100,
                line_items=["biryani"],
            )
        ),
    )
    bill = api.post(
        room + "/orders/receipt",
        files={"file": ("bill.pdf", b"bytes", "application/pdf")},
    ).json()
    assert bill["agent_events"][0]["payload"]["service_charge_paise"] == 100
    assert bill["transaction"]["gross_paise"] == 100001


def test_invalid_input(api, room):
    assert api.get("/api/rooms/" + str(uuid4())).status_code == 404
    for data in (
        {"prompt": " "},
        {"prompt": "Zomato"},
        {"prompt": "Zomato ₹500", "participant_slugs": ["you", "you"]},
        {"prompt": "Zomato ₹500", "encrypted_secret": "should never echo"},
    ):
        response = api.post(room + "/orders/run", json=data)
        assert response.status_code == 422 and "encrypted_secret" not in response.text
    for mime, body, status in (
        ("audio/wav", b"", 422),
        ("text/plain", b"x", 415),
        ("audio/wav", b"x", 502),
    ):
        assert (
            api.post(
                room + "/orders/voice", files={"file": ("order", body, mime)}
            ).status_code
            == status
        )
    assert "encrypted_secret" not in api.get("/openapi.json").text


def test_room_response_allowlists_historical_event_fields(api, room, store):
    store.insert(
        "agent_events",
        [
            {
                "room_id": room.split("/")[-1],
                "actor": "you",
                "step_order": 1,
                "event_type": "OLD",
                "latency_ms": 0,
                "payload": {"private_debug": "hidden", "count": 2},
            }
        ],
    )
    assert api.get(room).json()["agent_events"][0]["payload"] == {"count": 2}
