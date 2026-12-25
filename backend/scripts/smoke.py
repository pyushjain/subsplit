"""Run explicitly with uv run python scripts/smoke.py. Uses live services."""

from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app


def main():
    with TestClient(app, raise_server_exceptions=False) as client:
        room = client.post("/api/rooms")
        print("POST /api/rooms", room.status_code)
        room.raise_for_status()
        data = room.json()
        base = "/api/rooms/" + data["room"]["id"]
        try:
            print("agents", [a["slug"] for a in data["agents"]])
            payload = {
                "prompt": "Zomato ₹2,000 for all 4",
                "idempotency_key": str(uuid4()),
            }
            response = client.post(base + "/orders/run", json=payload)
            print("POST /orders/run", response.status_code)
            response.raise_for_status()
            result = response.json()
            print(
                "trace",
                [
                    (e["event_type"], e["payload"].get("source"), e["latency_ms"])
                    for e in result["agent_events"]
                ],
            )
            assert result["status"] == "PAID"
            tx = result["transaction"]
            payer = next(
                a["slug"] for a in data["agents"] if a["id"] == tx["payer_agent_id"]
            )
            print(
                "payer",
                payer,
                "discount_paise",
                tx["discount_paise"],
                "net_paise",
                tx["net_paise"],
            )
            shares = [s["share_paise"] for s in result["splits"]]
            print("shares", shares, "audio", bool(result["audio_base64"]))
            assert "encrypted_secret" not in response.text + room.text
            assert sum(shares) == tx["net_paise"] and tx["receipt_ref"]
            replay = client.post(
                base + "/orders/run", json={**payload, "include_audio": False}
            )
            assert replay.json()["transaction"]["id"] == tx["id"]
            snapshot = client.get(base).json()
            assert len(snapshot["transactions"]) == 1 and len(snapshot["splits"]) == 4
            print(
                "replay",
                replay.status_code,
                "transactions",
                len(snapshot["transactions"]),
            )
        finally:
            deleted = client.delete(base)
            print("DELETE smoke room", deleted.status_code)
            deleted.raise_for_status()


if __name__ == "__main__":
    main()
