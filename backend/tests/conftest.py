from collections import defaultdict
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from backend.services import orchestrator as core
from backend.services import sarvam, vault
from backend.services.mcp_client import Quote, Receipt


class MemoryStore:
    def __init__(self):
        self.tables = defaultdict(list)

    def rows(self, table, columns="*", **filters):
        return [
            deepcopy(r) if columns == "*" else {k: r[k] for k in columns.split(",")}
            for r in self.tables[table]
            if all(
                r[k] in v if isinstance(v, list) else r[k] == v
                for k, v in filters.items()
            )
        ]

    def insert(self, table, rows, *, unique=None):
        defaults = {
            "rooms": {"name": "Hyderabad Squad"},
            "vault_cards": {
                "monthly_cap_paise": 500000,
                "cap_used_paise": 0,
                "is_shared_with_group": True,
                "is_frozen": False,
            },
            "transactions": {"receipt_ref": None},
        }
        for row in rows:
            if unique and self.rows(table, **{k: row[k] for k in unique.split(",")}):
                continue
            if table == "transactions":
                assert not self.rows(
                    table,
                    room_id=row["room_id"],
                    idempotency_key=row["idempotency_key"],
                )
            self.tables[table].append(
                {
                    "id": str(uuid4()),
                    "created_at": datetime.now(UTC).isoformat(),
                    **defaults.get(table, {}),
                    **deepcopy(row),
                }
            )

    def update(self, table, values, **filters):
        matches = self.rows(table, **filters)
        assert len(matches) == 1
        next(r for r in self.tables[table] if r["id"] == matches[0]["id"]).update(
            values
        )

    def release_unplanned(self, room, tx_id):
        self.tables["transactions"].remove(
            self.rows(
                "transactions",
                room_id=room,
                id=tx_id,
                status="PENDING",
                receipt_ref=None,
            )[0]
        )

    def delete_room(self, room_id):
        self.tables["rooms"] = [r for r in self.tables["rooms"] if r["id"] != room_id]
        for table in ("agents", "transactions", "splits", "agent_events"):
            self.tables[table] = [
                r for r in self.tables[table] if r["room_id"] != room_id
            ]
        self.tables["vault_cards"] = [
            r
            for r in self.tables["vault_cards"]
            if self.rows("agents", id=r["agent_id"])
        ]


class Merchant:
    def __init__(self):
        self.checkouts = []

    async def get_offers(self, gross_paise):
        return {
            card: min(gross_paise, 200000) * rate // 100
            for card, rate in zip(
                ("HDFC_SWIGGY", "AXIS_ACE", "SBI_SIMPLYCLICK", "KIWI_UPI"),
                (15, 10, 5, 5),
                strict=True,
            )
        }

    async def quote(self, gross_paise, category, items):
        offers = await self.get_offers(gross_paise)
        return Quote(offers=offers, coupons=dict.fromkeys(offers, "TEST"))

    async def sandbox_checkout(
        self, gross_paise, discount_paise, card_code, vault_token, **kwargs
    ):
        self.checkouts.append((card_code, vault_token))
        return Receipt(net_paise=gross_paise - discount_paise, receipt_ref="ZOM-123")


@pytest.fixture
def merchant(monkeypatch):
    merchant = Merchant()
    monkeypatch.setattr(core, "commerce_for", lambda name: merchant)
    return merchant


@pytest.fixture
def store(monkeypatch, merchant):
    monkeypatch.setattr(sarvam, "get_sarvam", Mock(side_effect=RuntimeError("offline")))
    monkeypatch.setattr(
        vault, "get_settings", lambda: SimpleNamespace(vault_master_key="test")
    )
    return MemoryStore()


@pytest.fixture
def squad(store):
    return core.seed(store)
