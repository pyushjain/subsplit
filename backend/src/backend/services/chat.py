"""Render a single order pipeline into public events. No model output executes a tool."""

import asyncio
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel

from backend.models.schemas import (
    SLUGS,
    Order,
    OrderResult,
    Preview,
    Split,
    Transaction,
)
from backend.models.stream import (
    CatalogPicker,
    FollowUp,
    OfferComparison,
    ReceiptCard,
    SeatSelector,
    SidePanel,
    SplitEdit,
    SplitEditor,
    Widget,
)
from backend.services import dialogue, dutch, ledger, sarvam, shopping
from backend.services.mcp_client import CommerceError, registry
from backend.services.orchestrator import Pipeline, Upload, offer_summary, room_lock
from backend.services.progress import Progress
from backend.services.store import Conflict, NotFound, Store

EventName = Literal[
    "step", "ui_block", "assistant_delta", "side_panel", "mcp_widget", "error", "done"
]
Send = Callable[[EventName, BaseModel | dict], None]


class Turn:
    def __init__(
        self, db: Store, room: str, order: Order, send: Send, upload: Upload | None
    ):
        self.send = send
        self.split_plan = None
        progress = Progress(lambda event: send("step", event))
        with progress.step("INTENT", "subsplit", "Load group & card settings"):
            self.pipeline = Pipeline(db, room, order, upload, None, progress)
        self.agents = [self.pipeline.mesh.agents[s].profile for s in SLUGS]

    def panel(self, people, merchant, cart, shares, best, current=None, follow_up=None):
        pipe = self.pipeline
        if current:
            balances = current.balances
        elif not any(t["status"] == "PAID" for t in pipe.market.transactions):
            balances = []
        else:
            transactions = [
                Transaction.model_validate(t) for t in pipe.market.transactions
            ]
            splits = [
                Split.model_validate(s)
                for s in pipe.store.rows("splits", room_id=pipe.room)
            ]
            balances = ledger.balances(
                transactions, splits, {a.id: a.slug for a in self.agents}
            )
        district = (pipe.catalogs or {}).get("district")
        shows = []
        if follow_up and isinstance(district, dict):
            shows = [
                district[sku]
                for sku in follow_up.options
                if sku in district and district[sku]["category"] == "movie"
            ]
        self.send(
            "side_panel",
            SidePanel(
                message=pipe.prompt,
                split_plan=self.split_plan,
                participants=people,
                merchant=None if merchant == "best" else merchant,
                follow_up=follow_up,
                shows=shows,
                cart=cart,
                active_merchant=next(
                    (
                        e.payload["merchant"]
                        for e in pipe.trace
                        if e.event_type == "INTENT"
                    ),
                    merchant,
                ),
                gross_paise=best.gross_paise
                if best
                else sum(i.quantity * i.price_paise for i in cart),
                best_quote=best,
                shares_paise=shares,
                balances=balances,
                agents=current.agents if current else self.agents,
            ),
        )

    def widget(self, merchant, resource, data):
        self.send(
            "mcp_widget",
            Widget(
                merchant=merchant,
                resource=resource,
                title=f"{merchant.title()} · {resource.replace('-', ' ')}",
                data=data,
            ),
        )

    def browse(self):
        pipe = self.pipeline
        named = pipe.order.merchant or sarvam.named_merchant(pipe.prompt)
        catalogs = pipe.catalogs or asyncio.run(
            shopping.discover(pipe.market, named, pipe.progress)
        )
        keys = [k for k, items in catalogs.items() if isinstance(items, dict)]
        if not keys:
            if catalogs:
                raise CommerceError("No merchant catalog is available right now.")
            raise sarvam.InputError(
                "Enable a merchant in MCP Servers to start shopping."
            )
        picker = CatalogPicker(
            catalogs={key: list(catalogs[key].values()) for key in keys}
        )
        people, _, _ = shopping.group(pipe.prompt, pipe.order)
        self.panel(people, keys[0] if len(keys) == 1 else None, [], {}, None)
        self.send("ui_block", picker)
        if len(keys) == 1:
            merchant = keys[0]
            manifest = asyncio.run(registry()[merchant].describe())
            resource = next(
                k
                for k in manifest["resources"]
                if k not in {"offer-card", "receipt-card"}
            )
            self.widget(
                merchant,
                resource,
                {"items": picker.catalogs[merchant], "editable": True},
            )
        return "What would you like to add, and who’s sharing?"

    def proposal(self, preview: Preview):
        best = next((c for c in preview.comparisons if not c.blocked), None)
        first = best or next(iter(preview.comparisons), None)
        merchant = first.merchant if first else None
        self.panel(preview.participants, merchant, preview.items, preview.shares, best)
        return best

    def preview(self, browse, context):
        pipe = self.pipeline
        if isinstance(context, SplitEdit):
            self.split_plan = context.plan
            if context.instruction:
                plan, _ = dutch.parse(context.instruction, pipe.requester, context.plan)
                if not plan:
                    raise sarvam.InputError(
                        "Name each share or item, for example Bobby 60% and Priya 40%."
                    )
                self.split_plan = plan
                if not plan.remaining:
                    pipe.order = pipe.order.model_copy(
                        update={"participant_slugs": dutch.participants(plan)}
                    )
        elif browse and not pipe.order.items and pipe.order.custom_shares_paise is None:
            pipe.transcribe()
            if not pipe.upload and dialogue.BROWSE.search(pipe.prompt):
                return self.browse()
            draft = None
            if not pipe.upload:
                self.split_plan, draft = dutch.prepare(pipe, context)
                if not draft and not self.split_plan:
                    draft = dialogue.prepare(pipe, context)
            if draft:
                self.panel(
                    draft.participants, draft.merchant, [], {}, None, follow_up=draft
                )
                self.send("assistant_delta", {"text": draft.question})
                return None
        try:
            preview = pipe.preview()
        except shopping.NoMatch:
            if (
                self.split_plan
                or not browse
                or pipe.order.items
                or pipe.order.custom_shares_paise is not None
            ):
                raise
            return self.browse()
        if self.split_plan and (
            quote := next((c for c in preview.comparisons if not c.blocked), None)
        ):
            shares = dutch.shares(
                self.split_plan,
                preview.participants,
                preview.items,
                quote.gross_paise,
                quote.net_paise,
            )
            preview = preview.model_copy(
                update={"shares": shares, "custom_shares_paise": shares}
            )
        best = self.proposal(preview)
        for item in preview.items:
            if item.seats:
                inventory = (pipe.catalogs or {}).get("district") or asyncio.run(
                    pipe.market.inventory("district")
                )
                self.send(
                    "ui_block",
                    SeatSelector(product=inventory[item.sku], selected=item.seats),
                )
        self.send("ui_block", OfferComparison(preview=preview))
        summary = offer_summary(best, preview.comparisons)
        if best:
            self.send(
                "ui_block",
                SplitEditor(
                    shares=preview.shares,
                    custom=preview.custom_shares_paise is not None,
                ),
            )
            self.widget(
                best.merchant,
                "offer-card",
                {
                    "items": preview.items,
                    "gross_paise": best.gross_paise,
                    "comparisons": [
                        c for c in preview.comparisons if c.merchant == best.merchant
                    ],
                    "checkout": True,
                },
            )
            summary += (
                " Do these seats work for you?"
                if any(i.seats for i in preview.items)
                else " Ready to check out?"
                if len(preview.participants) == 1
                else f" Split it among {len(preview.participants)} people?"
            )
        return summary

    def checkout(self):
        pipe = self.pipeline
        pipe.on_plan = self.proposal
        result: OrderResult = pipe.run()
        if result.transaction:
            tx = result.transaction
            slugs = {a.id: a.slug for a in self.agents}
            shares = {slugs[s.agent_id]: s.share_paise for s in result.splits}
            items = tx.purchase.items if tx.purchase else []
            best = (
                next(
                    (
                        c
                        for c in tx.purchase.comparisons
                        if c.merchant == tx.merchant
                        and c.payer == slugs[tx.payer_agent_id]
                    ),
                    None,
                )
                if tx.purchase
                else None
            )
            self.panel(list(shares), tx.merchant, items, shares, best, pipe.current)
            self.send("ui_block", ReceiptCard(result=result))
            self.widget(
                tx.merchant,
                "receipt-card",
                {
                    "items": items,
                    "coupon": tx.purchase.coupon if tx.purchase else tx.offer_applied,
                    **tx.model_dump(
                        include={
                            "receipt_ref",
                            "net_paise",
                            "gross_paise",
                            "discount_paise",
                        }
                    ),
                },
            )
        return result.status, result.summary or result.reason


def execute(
    db: Store,
    room: str,
    order: Order,
    mode: str,
    send: Send,
    upload: Upload | None = None,
    context: FollowUp | SplitEdit | None = None,
):
    status = "ERROR"
    try:
        # Keep the entire synchronous reservation and recovery path on one
        # thread. Release the room before waiting for model commentary.
        with room_lock(room):
            turn = Turn(db, room, order, send, upload)
            if mode == "checkout":
                status, summary = turn.checkout()
            else:
                summary = turn.preview(browse=mode == "chat", context=context)
                status = "PREVIEW"
        if summary:
            for text in sarvam.commentary(summary):
                send("assistant_delta", {"text": text})
    except (
        sarvam.InputError,
        sarvam.MediaError,
        CommerceError,
        NotFound,
        Conflict,
    ) as exc:
        send("error", {"message": str(exc), "retryable": False})
    except Exception:  # noqa: BLE001 - never expose raw SDK or database errors over SSE
        send(
            "error",
            {
                "message": "Service unavailable. Retry the same order with the same key.",
                "retryable": True,
            },
        )
    finally:
        send("done", {"status": status, "idempotency_key": order.idempotency_key})
