"""One order = one durable reservation, one scoped sandbox receipt and one split set."""

import asyncio
import hashlib
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from backend.models.schemas import (
    SLUGS,
    Agent,
    Event,
    Mandate,
    MandatePatch,
    Order,
    OrderResult,
    Room,
    RoomState,
    Slug,
    Split,
    Transaction,
)
from backend.services import ledger, sarvam
from backend.services.a2a import Delegate, Mesh, MoneyAgent, Target, Verify
from backend.services.mcp_client import commerce_for
from backend.services.store import CARD_FIELDS, Conflict, NotFound, Store, one
from backend.services.vault import Vault

PERSONAS = {
    "you": ("You", "en-IN", 200000, "SBI", "SBI_SIMPLYCLICK", "SBI SimplyCLICK"),
    "bobby": ("Bobby", "hi-IN", 250000, "HDFC", "HDFC_SWIGGY", "Swiggy HDFC"),
    "priya": ("Priya", "te-IN", 150000, "AXIS", "AXIS_ACE", "Axis ACE"),
    "arjun": ("Arjun", "en-IN", 50000, "KIWI", "KIWI_UPI", "Kiwi UPI"),
}
IST = ZoneInfo("Asia/Kolkata")
# Bound memory even as new rooms are created. The demo runs one API worker.
_LOCKS = [threading.RLock() for _ in range(128)]


def room_lock(room: str):
    return _LOCKS[UUID(room).int % len(_LOCKS)]


def seed(store: Store) -> RoomState:
    room = str(uuid4())
    agents, cards = [], []
    vault = Vault()
    for slug, (name, language, limit, bank, code, label) in PERSONAS.items():
        agent_id = str(uuid4())
        agents.append(
            {
                "id": agent_id,
                "room_id": room,
                "slug": slug,
                "display_name": name,
                "language": language,
                "ap2_mandate": Mandate(max_auto_paise=limit).model_dump(),
            }
        )
        cards.append(
            vault.provision(
                {
                    "id": str(uuid4()),
                    "agent_id": agent_id,
                    "bank_code": bank,
                    "card_code": code,
                    "card_label": label,
                }
            )
        )
    store.insert("rooms", [{"id": room}])
    try:
        store.insert("agents", agents)
        store.insert("vault_cards", cards)
        return state(store, room)
    except Exception:
        store.delete_room(room)
        raise


def mesh_for(
    store: Store, room: str, transactions: list[Transaction] | None = None
) -> Mesh:
    rows = store.rows("agents", room_id=room)
    if not rows:
        raise NotFound("Room not found.")
    cards = {
        row["agent_id"]: row
        for row in store.rows(
            "vault_cards", CARD_FIELDS, agent_id=[a["id"] for a in rows]
        )
    }
    if transactions is None:
        transactions = [
            Transaction.model_validate(t)
            for t in store.rows("transactions", room_id=room)
        ]
    today = datetime.now(IST).date()
    agents = {}
    for row in rows:
        card = cards[row["id"]]
        paid = [
            t
            for t in transactions
            if t.status == "PAID" and str(t.payer_agent_id) == row["id"]
        ]
        if paid and max(
            t.created_at.astimezone(IST).date() for t in paid
        ) < today.replace(day=1):
            card["cap_used_paise"] = 0
        spent = sum(
            t.net_paise for t in paid if t.created_at.astimezone(IST).date() == today
        )
        profile = Agent(
            **row,
            perks=Vault.perks(card),
            is_frozen=card["is_frozen"],
            is_shared_with_group=card["is_shared_with_group"],
        )
        agents[profile.slug] = MoneyAgent(profile, card, spent, store)
    return Mesh(agents)


def state(store: Store, room: str) -> RoomState:
    with room_lock(room):
        details = Room.model_validate(one(store, "rooms", id=room))
        transactions = [
            Transaction.model_validate(t)
            for t in store.rows("transactions", room_id=room)
        ]
        agents = mesh_for(store, room, transactions).agents
        paid = {t.id for t in transactions if t.status == "PAID"}
        splits = [
            Split.model_validate(s)
            for s in store.rows("splits", room_id=room)
            if UUID(s["transaction_id"]) in paid
        ]
        return RoomState(
            room=details,
            agents=[agents[s].profile for s in SLUGS],
            transactions=transactions,
            splits=splits,
            agent_events=store.rows("agent_events", room_id=room),
            balances=ledger.balances(
                transactions, splits, {a.profile.id: s for s, a in agents.items()}
            ),
        )


def patch(store: Store, room: str, agent_id: str, changes: MandatePatch) -> RoomState:
    with room_lock(room):
        row = one(store, "agents", room_id=room, id=agent_id)
        if store.rows("transactions", room_id=room, status="PENDING"):
            raise Conflict("Complete the reserved checkout before changing mandates.")
        fields = changes.model_dump(exclude_none=True)
        card = {
            k: fields.pop(k)
            for k in ("is_frozen", "is_shared_with_group")
            if k in fields
        }
        if fields:
            mandate = Mandate.model_validate({**row["ap2_mandate"], **fields})
            store.update(
                "agents",
                {"ap2_mandate": mandate.model_dump()},
                room_id=room,
                id=agent_id,
            )
        if card:
            store.update("vault_cards", card, agent_id=agent_id)
        return state(store, room)


def confirm(store: Store, room: str, split_id: str, settle: bool) -> RoomState:
    with room_lock(room):
        row = one(store, "splits", room_id=room, id=split_id)
        one(
            store, "transactions", id=row["transaction_id"], room_id=room, status="PAID"
        )
        if row["status"] != "SETTLED":
            store.update(
                "splits",
                {"status": "SETTLED" if settle else "CONFIRMED"},
                room_id=room,
                id=split_id,
            )
        return state(store, room)


def rupees(paise: int) -> str:
    whole, part = divmod(paise, 100)
    return f"{whole}.{part:02}" if part else str(whole)


@dataclass(frozen=True)
class Upload:
    kind: str
    data: bytes
    name: str
    mime: str


class Pipeline:
    def __init__(
        self,
        store: Store,
        room: str,
        order: Order,
        upload: Upload | None,
        target: Slug | None,
    ):
        self.store = store
        self.room = room
        self.order = order
        self.requester = order.requested_by_slug
        self.target = target
        self.upload = upload
        fingerprint = order.model_dump_json(exclude={"include_audio"})
        if upload:
            fingerprint += hashlib.sha256(upload.data).hexdigest()
        self.tx_id = str(uuid5(UUID(room), f"{target}:{fingerprint}"))
        self.trace: list[Event] = []
        self.mesh = mesh_for(store, room)

    def log(self, actor, event, latency, **payload):
        self.trace.append(
            Event(
                step_order=len(self.trace) + 1,
                actor=actor,
                event_type=event,
                latency_ms=latency,
                payload=payload,
            )
        )

    def save_events(self, paid: bool):
        rows = []
        for event in self.trace:
            event.transaction_id = UUID(self.tx_id) if paid else None
            event_id = (
                uuid5(UUID(self.tx_id), str(event.step_order)) if paid else uuid4()
            )
            rows.append(
                {
                    "id": str(event_id),
                    "room_id": self.room,
                    **event.model_dump(mode="json"),
                }
            )
        self.store.insert("agent_events", rows, unique="id")

    def parse(self):
        prompt = self.order.prompt
        bill = None
        if upload := self.upload:
            start = time.perf_counter()
            if upload.kind == "voice":
                prompt = sarvam.dictate(upload.data, upload.name, upload.mime)
                self.log(self.requester, "DICTATE", sarvam.elapsed(start))
            else:
                bill = sarvam.vision(upload.data, upload.name, upload.mime, self.tx_id)
                self.log(
                    self.requester,
                    "VISION",
                    sarvam.elapsed(start),
                    items=len(bill.line_items),
                    service_charge_paise=bill.service_charge_paise,
                )
                prompt = f"{bill.merchant} ₹{rupees(bill.gross_paise)} for all 4"
        parsed = sarvam.parse_order(prompt, self.requester)
        intent = parsed.intent
        if bill:
            intent.merchant = bill.merchant
            intent.gross_paise = bill.gross_paise
            intent.item_notes = bill.line_items
            if sarvam.ALCOHOL.search(" ".join(bill.line_items)):
                intent.category = "alcohol"
        if self.order.participant_slugs:
            intent.participant_slugs = self.order.participant_slugs
        self.log(
            self.requester,
            "INTENT",
            parsed.latency_ms,
            source=parsed.source,
            merchant=intent.merchant,
            gross_paise=intent.gross_paise,
            category=intent.category,
            participants=",".join(intent.participant_slugs),
        )
        return intent

    def reserve(self, agent: MoneyAgent, request: Delegate, decision: sarvam.Decision):
        self.log(
            request.slug,
            "DELEGATE_CHECKOUT",
            decision.latency_ms,
            **decision.model_dump(exclude={"latency_ms"}),
        )
        tx = {
            "id": self.tx_id,
            "room_id": self.room,
            "merchant": self.intent.merchant,
            "requested_by_agent_id": str(self.mesh.agents[self.requester].profile.id),
            "payer_agent_id": str(agent.profile.id),
            "payer_card_id": agent.card["id"],
            "gross_paise": request.gross_paise,
            "discount_paise": request.discount_paise,
            "net_paise": request.gross_paise - request.discount_paise,
            "offer_applied": request.card_code,
            "idempotency_key": self.order.idempotency_key,
            "status": "PENDING",
        }
        start = time.perf_counter()
        self.store.insert("transactions", [tx])
        self.log(
            request.slug,
            "RESERVED",
            sarvam.elapsed(start),
            cap_before=agent.card["cap_used_paise"],
        )
        self.save_events(True)
        self.tx = tx
        return tx

    def run(self) -> OrderResult:
        pending = self.store.rows("transactions", room_id=self.room, status="PENDING")
        prior = self.store.rows(
            "transactions",
            room_id=self.room,
            idempotency_key=self.order.idempotency_key,
        )
        if prior:
            tx = prior[0]
            if tx["id"] != self.tx_id:
                raise Conflict("Key already used for a different order.")
            if tx["status"] == "PAID":
                return self.result()
            if tx["status"] != "PENDING":
                raise Conflict("This order failed. Use a new key.")
            return self.recover(tx)
        if pending:
            raise Conflict(
                "Finish the pending order with its original key before ordering again."
            )
        self.intent = intent = self.parse()
        adapter = commerce_for(intent.merchant)
        start = time.perf_counter()
        offers = asyncio.run(adapter.get_offers(intent.gross_paise))
        self.log(self.requester, "GET_OFFERS", sarvam.elapsed(start), count=len(offers))
        candidates = []
        for slug, reply, latency in self.mesh.fanout(
            "query_perks", [Target(slug=s) for s in SLUGS]
        ):
            self.log(slug, "QUERY_PERKS", latency, count=len(reply["perks"]))
            for perk in reply["perks"]:
                code = perk["card_code"]
                if code in offers and self.target in (None, slug):
                    candidates.append(
                        Delegate(
                            slug=slug,
                            category=intent.category,
                            card_code=code,
                            gross_paise=intent.gross_paise,
                            discount_paise=offers[code],
                        )
                    )
        for request in sorted(candidates, key=lambda r: -r.discount_paise):
            start = time.perf_counter()
            reply = self.mesh.call(
                "delegate_checkout", request, reserve=self.reserve, adapter=adapter
            )
            decision = sarvam.Decision.model_validate(reply["decision"])
            if decision.verdict != "AUTO_APPROVED":
                self.log(
                    request.slug,
                    "DELEGATE_CHECKOUT",
                    decision.latency_ms,
                    **decision.model_dump(exclude={"latency_ms"}),
                )
                self.log(
                    self.requester,
                    "FALLBACK",
                    sarvam.elapsed(start),
                    skipped=request.slug,
                    reason=decision.reason,
                )
                continue
            return self.finish(self.tx, reply["receipt_ref"], reply["latency_ms"])
        self.save_events(False)
        return OrderResult(
            status="REFUSED",
            reason="No payer approved. Review the trace, card sharing and AP2 limits.",
            balances=state(self.store, self.room).balances,
            agent_events=self.trace,
        )

    def recover(self, tx: dict) -> OrderResult:
        self.trace = [
            Event.model_validate(e)
            for e in self.store.rows(
                "agent_events", room_id=self.room, transaction_id=self.tx_id
            )
        ]
        if not self.trace and not tx["receipt_ref"]:
            # A reservation without a persisted plan never reached the merchant.
            self.store.release_unplanned(self.room, self.tx_id)
            return self.run()
        reservation = next(e for e in self.trace if e.event_type == "RESERVED")
        agent = self.mesh.agents[reservation.actor]
        receipt = tx["receipt_ref"]
        start = time.perf_counter()
        if not receipt:
            receipt = agent.checkout(tx, commerce_for(tx["merchant"]))
        return self.finish(tx, receipt, sarvam.elapsed(start))

    def finish(self, tx: dict, receipt: str, latency: int) -> OrderResult:
        plan = next(e.payload for e in self.trace if e.event_type == "INTENT")
        reservation = next(e for e in self.trace if e.event_type == "RESERVED")
        payer = reservation.actor
        if not tx.get("receipt_ref"):
            self.store.update(
                "transactions",
                {"receipt_ref": receipt},
                room_id=self.room,
                id=self.tx_id,
            )
        if not any(e.event_type == "SANDBOX_CHECKOUT" for e in self.trace):
            self.log(payer, "SANDBOX_CHECKOUT", latency, net_paise=tx["net_paise"])
            shares = ledger.split_paise(
                tx["net_paise"], plan["participants"].split(",")
            )
            splits = []
            requests = [
                Verify(slug=s, category=plan["category"], share_paise=amount)
                for s, amount in shares.items()
            ]
            for slug, verdict, ms in self.mesh.fanout("verify_split", requests):
                decision = sarvam.Decision.model_validate(verdict)
                self.log(
                    slug,
                    "VERIFY_SPLIT",
                    ms,
                    share_paise=shares[slug],
                    **decision.model_dump(exclude={"latency_ms"}),
                )
                splits.append(
                    {
                        "transaction_id": self.tx_id,
                        "room_id": self.room,
                        "agent_id": str(self.mesh.agents[slug].profile.id),
                        "share_paise": shares[slug],
                        "is_payer": slug == payer,
                        "prism_verdict": decision.verdict,
                        "prism_confidence": decision.confidence,
                        "prism_reason": decision.reason,
                        "status": "CONFIRMED"
                        if decision.verdict == "AUTO_APPROVED"
                        else "PENDING",
                    }
                )
            self.store.insert("splits", splits, unique="transaction_id,agent_id")
            self.save_events(True)
        # Assign the reserved final cap instead of incrementing again after a lost response.
        self.store.update(
            "vault_cards",
            {"cap_used_paise": reservation.payload["cap_before"] + tx["net_paise"]},
            id=tx["payer_card_id"],
            agent_id=tx["payer_agent_id"],
        )
        self.store.update(
            "transactions",
            {"status": "PAID"},
            id=self.tx_id,
            room_id=self.room,
            status="PENDING",
        )
        return self.result()

    def result(self) -> OrderResult:
        current = state(self.store, self.room)
        tx = next(t for t in current.transactions if str(t.id) == self.tx_id)
        payer = next(
            a.display_name for a in current.agents if a.id == tx.payer_agent_id
        )
        summary = f"{payer} paid {rupees(tx.net_paise)} rupees on {tx.merchant.title()}, saving {rupees(tx.discount_paise)} rupees."
        audio = None
        if self.order.include_audio:
            audio = sarvam.speak(
                summary, self.mesh.agents[self.requester].profile.language
            )
        return OrderResult(
            status="PAID",
            transaction=tx,
            summary=summary,
            audio_base64=audio,
            splits=[s for s in current.splits if s.transaction_id == tx.id],
            balances=current.balances,
            agent_events=[e for e in current.agent_events if e.transaction_id == tx.id],
        )


def run_order(
    store: Store,
    room: str,
    order: Order,
    upload: Upload | None = None,
    target: Slug | None = None,
) -> OrderResult:
    with room_lock(room):
        return Pipeline(store, room, order, upload, target).run()
