"""One order = one durable reservation, one scoped sandbox receipt and one split set."""

import asyncio
import hashlib
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from backend.models.schemas import (
    SLUGS,
    Agent,
    Comparison,
    Event,
    Mandate,
    MandatePatch,
    Order,
    OrderResult,
    Preview,
    Purchase,
    Room,
    RoomState,
    Slug,
    Split,
    Transaction,
)
from backend.services import ledger, sarvam, shopping
from backend.services.a2a import Delegate, Mesh, MoneyAgent, Target, Verify
from backend.services.marketplace import Marketplace
from backend.services.mcp_client import CommerceError, commerce_for, registry
from backend.services.progress import Progress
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


def offer_summary(winner: Comparison | None, comparisons: list[Comparison]):
    if not winner:
        return "No eligible payer. Check card sharing and AP2 limits."
    owner = "your" if winner.payer == "you" else f"{winner.payer.title()}’s"
    summary = (
        f"{winner.merchant.title()} with {owner} {winner.card_label} "
        f"comes to ₹{rupees(winner.net_paise)}, saving ₹{rupees(winner.discount_paise)}."
    )
    other = next(
        (c for c in comparisons if c.merchant != winner.merchant and not c.blocked),
        None,
    )
    if other and other.net_paise > winner.net_paise:
        summary += f" That’s ₹{rupees(other.net_paise - winner.net_paise)} less than {other.merchant.title()}."
    return summary


class Pipeline:
    def __init__(
        self,
        store: Store,
        room: str,
        order: Order,
        upload: Upload | None,
        target: Slug | None,
        progress: Progress | None = None,
    ):
        self.store = store
        self.room = room
        self.order = order
        self.progress = progress or Progress()
        self.prompt = order.prompt
        self.on_plan = None
        self.requester = order.requested_by_slug
        self.target = target
        self.upload = upload
        exclude = {"include_audio"}
        if order.custom_shares_paise is None:
            exclude.add("custom_shares_paise")
        # Preserve idempotency keys for pre-marketplace submissions.
        if not order.items and order.merchant is None and order.max_net_paise is None:
            exclude.update(("items", "merchant", "max_net_paise"))
        fingerprint = order.model_dump_json(exclude=exclude)
        if upload:
            fingerprint += hashlib.sha256(upload.data).hexdigest()
        self.tx_id = str(uuid5(UUID(room), f"{target}:{fingerprint}"))
        self.trace: list[Event] = []
        self.mesh = mesh_for(store, room)
        self.catalogs = None

    @cached_property
    def market(self):
        return Marketplace(self.store, self.room)

    def transcribe(self):
        upload = self.upload
        if upload and upload.kind == "voice":
            start = time.perf_counter()
            with self.progress.step("INTENT", "dictate", "Transcribe voice order"):
                self.prompt = sarvam.dictate(upload.data, upload.name, upload.mime)
            self.log(self.requester, "DICTATE", sarvam.elapsed(start))
            self.upload = None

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
        self.transcribe()
        prompt = self.prompt
        bill = None
        if upload := self.upload:
            start = time.perf_counter()
            with self.progress.step(
                "INTENT", "sarvam-vision-v1", "Read receipt with Document AI"
            ):
                bill = sarvam.vision(upload.data, upload.name, upload.mime, self.tx_id)
            self.log(
                self.requester,
                "VISION",
                sarvam.elapsed(start),
                items=len(bill.line_items),
                service_charge_paise=bill.service_charge_paise,
            )
            prompt = f"{bill.merchant} ₹{rupees(bill.gross_paise)} for all 4"
            if restriction := sarvam.restricted(" ".join(bill.line_items)):
                prompt += f" {restriction}"
        self.prompt = prompt
        catalog = bool(
            self.order.items
            or self.catalogs is not None
            or not bill
            and shopping.catalog_request(prompt)
        )
        actor = "catalog" if catalog else sarvam.SARVAM_MODEL
        with self.progress.step(
            "INTENT",
            actor,
            "Match items & participants" if catalog else "Read the bill & participants",
        ) as step:
            try:
                baskets = self.resolve(prompt, bill, catalog)
            except shopping.NoMatch as exc:
                step.detail = "Choose a catalog listing"
                missing = exc
            else:
                step.detail = (
                    f"{self.trace[-1].payload['source']} · {len(self.people)} sharing"
                )
                return baskets
        raise missing

    def resolve(self, prompt, bill, catalog):
        market = self.market
        start = time.perf_counter()
        self.unavailable = []
        if catalog:
            baskets, self.people, self.unavailable = asyncio.run(
                shopping.baskets(
                    market, self.order, prompt, self.progress, self.catalogs
                )
            )
            source = "catalog"
        else:
            if self.order.merchant:
                prompt = self.order.merchant + " " + prompt
            parsed = sarvam.parse_order(prompt, self.requester)
            intent = parsed.intent
            source = parsed.source
            merchant = self.order.merchant or intent.merchant
            self.people = self.order.participant_slugs or intent.participant_slugs
            if bill:
                merchant = sarvam.MERCHANTS.get(bill.merchant, bill.merchant)
                intent.gross_paise = bill.gross_paise
                intent.category = (
                    sarvam.restricted(" ".join(bill.line_items)) or intent.category
                )
            if merchant == "best":
                merchants = [
                    k for k in ("zomato", "swiggy") if k not in market.disabled
                ]
                if not merchants:
                    raise sarvam.InputError("Enable a food merchant in Marketplace.")
            else:
                market.require(merchant)
                if merchant not in registry():
                    raise sarvam.InputError("Choose a local merchant for checkout.")
                merchants = [merchant]
            baskets = [
                shopping.Basket(m, intent.category, intent.gross_paise, [])
                for m in merchants
            ]
        self.log(
            self.requester,
            "INTENT",
            sarvam.elapsed(start),
            source=source,
            merchant=baskets[0].merchant if len(baskets) == 1 else "best",
            gross_paise=baskets[0].gross,
            category=baskets[0].category,
            participants=",".join(self.people),
        )
        return baskets

    async def quotes(self, baskets):
        async def fetch(basket):
            start = time.perf_counter()
            adapter = commerce_for(basket.merchant)
            try:
                name = basket.merchant
                if not basket.lines:
                    with self.progress.step(
                        "MCP_DISCOVERY", name, f"Discover {name.title()} tools"
                    ):
                        await self.market.require(name).describe()
                with self.progress.step(
                    "GET_OFFERS", name, f"Fetch {name.title()} offers"
                ) as step:
                    quote = await adapter.quote(
                        basket.gross, basket.category, basket.items
                    )
                    step.detail = f"{len(quote.offers)} card offers"
            except CommerceError:
                self.unavailable.append(basket.merchant)
                self.log(
                    self.requester,
                    "MERCHANT_UNAVAILABLE",
                    sarvam.elapsed(start),
                    merchant=basket.merchant,
                )
                return None
            self.log(
                self.requester,
                "GET_OFFERS",
                sarvam.elapsed(start),
                merchant=basket.merchant,
                count=len(quote.offers),
                gross_paise=basket.gross,
            )
            return basket, quote

        results = await asyncio.gather(*(fetch(b) for b in baskets))
        if not any(results):
            raise CommerceError("No merchant could quote this order.")
        return [r for r in results if r]

    def plan(self):
        quotes = asyncio.run(self.quotes(self.parse()))
        replies = self.mesh.fanout(
            "query_perks", [Target(slug=s) for s in SLUGS], self.progress
        )
        with self.progress.step(
            "ARBITRAGE", "subsplit", "Compare eligible card prices"
        ) as step:
            choices = self.rank(quotes, replies)
            self.proposal = self.make_preview(choices)
            winner = next((c for c in self.comparisons if not c.blocked), None)
            step.detail = offer_summary(winner, self.comparisons)
        if self.on_plan:
            self.on_plan(self.proposal)
        return choices

    def rank(self, quotes, replies):
        candidates = []
        for slug, reply, latency in replies:
            self.log(slug, "QUERY_PERKS", latency, count=len(reply["perks"]))
            for perk in reply["perks"]:
                code = perk["card_code"]
                for basket, quote in quotes:
                    if code not in quote.offers or self.target not in (None, slug):
                        continue
                    request = Delegate(
                        slug=slug,
                        category=basket.category,
                        categories=[line.category for line in basket.lines],
                        card_code=code,
                        gross_paise=basket.gross,
                        discount_paise=quote.offers[code],
                    )
                    option = Comparison(
                        merchant=basket.merchant,
                        payer=slug,
                        card_label=perk["card_label"],
                        coupon=quote.coupons[code],
                        gross_paise=basket.gross,
                        discount_paise=request.discount_paise,
                        net_paise=basket.gross - request.discount_paise,
                        blocked=self.mesh.agents[slug].policy_block(request),
                    )
                    candidates.append((option, request, basket))
        candidates.sort(key=lambda entry: entry[0].net_paise)
        self.comparisons = [c[0] for c in candidates]
        return candidates

    def preview(self):
        self.plan()
        return self.proposal

    def make_preview(self, choices):
        best = next(((c, b) for c, _, b in choices if not c.blocked), None)
        custom = self.order.custom_shares_paise
        if custom is not None and not best:
            raise sarvam.InputError("No eligible quote for this split.")
        return Preview(
            participants=self.people,
            shares=ledger.allocate_shares(best[0].net_paise, self.people, custom)
            if best
            else {},
            custom_shares_paise=custom,
            items=best[1].lines if best else (choices[0][2].lines if choices else []),
            comparisons=self.comparisons,
            unavailable=self.unavailable,
        )

    def reserve(self, agent: MoneyAgent, request: Delegate, decision: sarvam.Decision):
        # Prism may have declined a cheaper payer after the initial quote.
        ledger.allocate_shares(
            self.choice.net_paise, self.people, self.order.custom_shares_paise
        )
        self.log(
            request.slug,
            "DELEGATE_CHECKOUT",
            decision.latency_ms,
            **decision.model_dump(exclude={"latency_ms"}),
        )
        tx = {
            "id": self.tx_id,
            "room_id": self.room,
            "merchant": self.choice.merchant,
            "purchase": Purchase(
                category=request.category,
                items=self.basket.lines,
                coupon=self.choice.coupon,
                comparisons=self.comparisons,
            ).model_dump(mode="json"),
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
            merchant=self.choice.merchant,
            coupon=self.choice.coupon,
            discount_paise=request.discount_paise,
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
        for choice, request, basket in self.plan():
            self.choice, self.basket = choice, basket
            if (
                self.order.max_net_paise is not None
                and self.choice.net_paise > self.order.max_net_paise
            ):
                raise sarvam.InputError(
                    "The best available price changed. Preview the order again."
                )
            adapter = commerce_for(self.choice.merchant)
            start = time.perf_counter()
            reply = self.mesh.call(
                "delegate_checkout",
                request,
                reserve=self.reserve,
                adapter=adapter,
                progress=self.progress,
            )
            decision = sarvam.Decision.model_validate(reply["decision"])
            if decision.verdict != "AUTO_APPROVED":
                self.choice.blocked = decision.reason
                self.log(
                    request.slug,
                    "DELEGATE_CHECKOUT",
                    decision.latency_ms,
                    **decision.model_dump(exclude={"latency_ms"}),
                )
                with self.progress.step(
                    "FALLBACK", request.slug, "Try the next card"
                ) as step:
                    step.detail = decision.reason
                    self.log(
                        self.requester,
                        "FALLBACK",
                        sarvam.elapsed(start),
                        skipped=request.slug,
                        merchant=self.choice.merchant,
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
            with self.progress.step(
                "MCP_CHECKOUT", tx["merchant"], "Resume sandbox checkout"
            ) as step:
                receipt = agent.checkout(tx, commerce_for(tx["merchant"]))
                step.detail = receipt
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
            shares = ledger.allocate_shares(
                tx["net_paise"],
                plan["participants"].split(","),
                self.order.custom_shares_paise,
            )
            splits = []
            requests = [
                Verify(
                    slug=s,
                    category=plan["category"],
                    share_paise=amount,
                    categories=[
                        line["category"]
                        for line in (tx.get("purchase") or {}).get("items", [])
                    ],
                )
                for s, amount in shares.items()
            ]
            for slug, verdict, ms in self.mesh.fanout(
                "verify_split", requests, self.progress
            ):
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
        self.current = current = state(self.store, self.room)
        tx = next(t for t in current.transactions if str(t.id) == self.tx_id)
        payer = next(
            a.display_name for a in current.agents if a.id == tx.payer_agent_id
        )
        summary = f"{payer} paid {rupees(tx.net_paise)} rupees on {tx.merchant.title()}, saving {rupees(tx.discount_paise)} rupees."
        if tx.purchase:
            alternative = next(
                (
                    c
                    for c in tx.purchase.comparisons
                    if not c.blocked and c.merchant != tx.merchant
                ),
                None,
            )
            if alternative and alternative.net_paise > tx.net_paise:
                summary += f" That is {rupees(alternative.net_paise - tx.net_paise)} rupees cheaper than {alternative.merchant.title()}."
        audio = None
        if self.order.include_audio:
            with self.progress.step(
                "AUDIO_READY", "bulbul", "Prepare spoken receipt"
            ) as step:
                audio = sarvam.speak(
                    summary, self.mesh.agents[self.requester].profile.language
                )
                step.detail = "WAV ready" if audio else "Audio unavailable"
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
