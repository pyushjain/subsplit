import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from backend.models.schemas import MandatePatch, Order
from backend.services import orchestrator as core
from backend.services import sarvam
from backend.services.ledger import split_paise
from backend.services.store import Conflict, NotFound


def order(prompt="Zomato ₹2,000 for all 4", key="key"):
    return Order(prompt=prompt, idempotency_key=key)


def test_seed_and_payment(store, squad, merchant):
    room = str(squad.room.id)
    result = core.run_order(store, room, order())
    tx = result.transaction
    assert tx.payer_agent_id == squad.agents[1].id
    assert (tx.gross_paise, tx.net_paise, tx.discount_paise) == (200000, 170000, 30000)
    assert [s.share_paise for s in result.splits] == [42500] * 4
    assert len(result.balances) == 3
    assert all(
        b.creditor == "bobby" and b.amount_paise == 42500 for b in result.balances
    )
    current = core.state(store, room)
    assert [a.perks[0].remaining_cap_paise for a in current.agents] == [
        500000,
        330000,
        500000,
        500000,
    ]
    assert sum(e.event_type == "QUERY_PERKS" for e in current.agent_events) == 4
    assert all(e.latency_ms >= 0 for e in current.agent_events)
    assert len(merchant.checkouts) == 1
    public = (
        result.model_dump_json()
        + current.model_dump_json()
        + json.dumps(store.tables["agent_events"])
    )
    assert "encrypted_secret" not in public and merchant.checkouts[0][1] not in public
    for card in store.tables["vault_cards"]:
        assert card["encrypted_secret"] not in public


@pytest.mark.parametrize(
    "block",
    [
        {"frozen": True},
        {"is_frozen": True},
        {"max_auto_paise": 169999},
        {"daily_cap_paise": 150000},
    ],
)
def test_fallback_respects_priya_cap(store, squad, block):
    room = str(squad.room.id)
    _, bobby, priya, _ = squad.agents
    core.patch(store, room, str(bobby.id), MandatePatch(**block))
    core.patch(store, room, str(priya.id), MandatePatch(max_auto_paise=180000))
    result = core.run_order(store, room, order())
    assert result.transaction.payer_agent_id == priya.id
    assert result.transaction.net_paise == 180000
    assert [
        e.payload["skipped"] for e in result.agent_events if e.event_type == "FALLBACK"
    ] == ["bobby"]


def test_default_waterfall_and_refusal(store, squad, merchant):
    room = str(squad.room.id)
    core.patch(store, room, str(squad.agents[1].id), MandatePatch(frozen=True))
    result = core.run_order(store, room, order())
    assert result.transaction.payer_agent_id == squad.agents[0].id
    assert [
        e.payload["skipped"] for e in result.agent_events if e.event_type == "FALLBACK"
    ] == ["bobby", "priya"]
    for prompt in ("Zomato ₹3400 for all 4", "Zomato ₹300 beer"):
        assert core.run_order(store, room, order(prompt, "new")).status == "REFUSED"
    assert len(merchant.checkouts) == 1


def test_prism_rejection_parallel_verification(store, squad, monkeypatch):
    gate = Barrier(4, timeout=3)

    def decide(amount, category, mandate, *, purpose, **kwargs):
        if purpose == "split":
            gate.wait()
        return sarvam.Decision(
            verdict="FLAGGED" if mandate.max_auto_paise == 250000 else "AUTO_APPROVED",
            confidence=0.955,
            reason="review",
        )

    monkeypatch.setattr(sarvam, "decide", decide)
    room = str(squad.room.id)
    result = core.run_order(store, room, order("Zomato ₹1200"))
    assert result.transaction.payer_agent_id == squad.agents[2].id
    assert (
        result.splits[1].status == "PENDING"
        and result.splits[1].prism_confidence == 0.955
    )


def test_remainders_and_nonparticipating_payer(store, squad):
    assert split_paise(100, ["priya", "bobby", "you"]) == {
        "you": 34,
        "bobby": 33,
        "priya": 33,
    }
    with pytest.raises(ValueError):
        split_paise(1, [])
    result = core.run_order(
        store, str(squad.room.id), order("Zomato ₹1200.01 for You, Priya, Arjun")
    )
    assert [s.share_paise for s in result.splits] == [34001, 34000, 34000]
    assert sum(b.amount_paise for b in result.balances) == result.transaction.net_paise


def test_concurrent_retry_and_room_isolation(store, squad, merchant):
    room = str(squad.room.id)
    with ThreadPoolExecutor(max_workers=3) as pool:
        replies = list(
            pool.map(lambda _: core.run_order(store, room, order()), range(3))
        )
    assert len(merchant.checkouts) == 1
    assert len({r.transaction.id for r in replies}) == 1
    assert len(store.tables["splits"]) == 4
    with pytest.raises(Conflict):
        core.run_order(store, room, order("Zomato ₹500"))
    other = str(core.seed(store).room.id)
    with pytest.raises(NotFound):
        core.patch(store, other, str(squad.agents[1].id), MandatePatch(frozen=True))
    assert (
        core.run_order(store, other, order()).transaction.id
        != replies[0].transaction.id
    )


@pytest.mark.parametrize("failed_table", ["splits", "vault_cards", "transactions"])
def test_recover_interrupted_write(store, squad, merchant, monkeypatch, failed_table):
    room = str(squad.room.id)
    method = "insert" if failed_table == "splits" else "update"
    original = getattr(store, method)

    def interrupt(table, values, **kwargs):
        original(table, values, **kwargs)
        if table == failed_table:
            raise TimeoutError

    with monkeypatch.context() as context:
        context.setattr(store, method, interrupt)
        with pytest.raises(TimeoutError):
            core.run_order(store, room, order())
    result = core.run_order(store, room, order())
    assert len(merchant.checkouts) == 1
    assert len(result.splits) == 4
    assert core.state(store, room).agents[1].perks[0].remaining_cap_paise == 330000


def test_room_netting_and_settlement(store, squad):
    room = str(squad.room.id)
    core.run_order(store, room, order("Zomato ₹200 for You"))
    core.patch(
        store, room, str(squad.agents[1].id), MandatePatch(is_shared_with_group=False)
    )
    core.patch(
        store, room, str(squad.agents[2].id), MandatePatch(is_shared_with_group=False)
    )
    result = core.run_order(store, room, order("Zomato ₹100 for Bobby", "second"))
    assert len(result.balances) == 1 and result.balances[0].amount_paise == 7500
    assert (
        core.confirm(store, room, str(result.splits[0].id), True)
        .balances[0]
        .amount_paise
        == 17000
    )


def test_monthly_limit(store, squad):
    store.tables["vault_cards"][1]["cap_used_paise"] = 499999
    result = core.run_order(store, str(squad.room.id), order("Zomato ₹1000"))
    assert result.transaction.payer_agent_id == squad.agents[2].id


def test_retry_reservation_before_merchant(store, squad, merchant, monkeypatch):
    room = str(squad.room.id)
    insert = store.insert

    def fail_before_plan(table, *args, **kwargs):
        if table == "agent_events":
            raise TimeoutError
        insert(table, *args, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(store, "insert", fail_before_plan)
        with pytest.raises(TimeoutError):
            core.run_order(store, room, order())
    assert not merchant.checkouts
    assert core.run_order(store, room, order()).status == "PAID"
    assert len(merchant.checkouts) == 1
