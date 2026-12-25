"""The same JSON-RPC methods power the local agent mesh and the HTTP gateway."""

import asyncio
import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Literal
from uuid import uuid4

from backend.models.schemas import Agent, Category, Input, Paise, Slug
from backend.services import sarvam
from backend.services.mcp_client import Commerce
from backend.services.progress import Progress
from backend.services.store import Store
from backend.services.vault import Vault


class RpcRequest(Input):
    jsonrpc: Literal["2.0"]
    id: str | int | None
    method: str
    params: dict


class Target(Input):
    slug: Slug


class Verify(Target):
    share_paise: Paise
    category: Category = "food"
    categories: tuple[Category, ...] = ()


class Delegate(Target):
    gross_paise: Paise
    discount_paise: Paise
    category: Category
    card_code: str
    categories: tuple[Category, ...] = ()


class MoneyAgent:
    def __init__(self, profile: Agent, card: dict, spent_today: int, store: Store):
        self.profile = profile
        self.card = card
        self.spent_today = spent_today
        self.store = store

    def category(self, request):
        return next(
            (
                c
                for c in request.categories
                if c in self.profile.ap2_mandate.blocked_categories
            ),
            request.category,
        )

    def verify_split(self, request: Verify) -> sarvam.Decision:
        return sarvam.decide(
            request.share_paise,
            self.category(request),
            self.profile.ap2_mandate,
            purpose="split",
            spent_today=self.spent_today,
        )

    def card_block(self, request):
        profile = self.profile
        card = self.card
        amount = request.gross_paise - request.discount_paise
        block = None
        if not profile.is_shared_with_group or request.card_code != card["card_code"]:
            block = "Card unavailable"
        elif profile.is_frozen:
            block = "Card frozen"
        elif (
            not profile.perks[0].remaining_cap_paise
            or amount > profile.perks[0].remaining_cap_paise
        ):
            block = "Monthly card limit reached"
        return block

    def policy_block(self, request):
        return sarvam.policy_block(
            request.gross_paise - request.discount_paise,
            self.category(request),
            self.profile.ap2_mandate,
            self.spent_today,
            self.card_block(request),
        )

    def delegate_checkout(
        self,
        request: Delegate,
        reserve: Callable,
        adapter: Commerce,
        progress: Progress,
    ) -> dict:
        profile = self.profile
        amount = request.gross_paise - request.discount_paise
        block = self.card_block(request)
        with progress.step(
            "PRISM_DELEGATE",
            profile.slug,
            f"Check {profile.display_name}’s AP2 mandate & Prism",
        ) as step:
            decision = sarvam.decide(
                amount,
                self.category(request),
                profile.ap2_mandate,
                purpose="checkout",
                spent_today=self.spent_today,
                card_block=block,
            )
            step.detail = f"{decision.source} · {decision.verdict} · {decision.reason}"
        result = {"decision": decision.model_dump()}
        if decision.verdict == "AUTO_APPROVED":
            tx = reserve(self, request, decision)
            start = time.perf_counter()
            with progress.step(
                "MCP_CHECKOUT", tx["merchant"], "Sandbox checkout"
            ) as step:
                result["receipt_ref"] = self.checkout(tx, adapter)
                step.detail = result["receipt_ref"]
            result["latency_ms"] = sarvam.elapsed(start)
        return result

    def checkout(self, tx: dict, adapter: Commerce) -> str:
        scope = f"{tx['room_id']}:{tx['id']}:{tx['merchant']}:{tx['net_paise']}"
        token = Vault().authorize(
            self.store, str(self.profile.id), self.card["id"], scope
        )
        purchase = tx.get("purchase")
        details = {}
        if purchase:
            details = {
                "category": purchase["category"],
                "coupon": purchase["coupon"],
                "items": [
                    {key: item[key] for key in ("sku", "quantity", "seats")}
                    for item in purchase["items"]
                ],
            }
        receipt = asyncio.run(
            adapter.sandbox_checkout(
                tx["gross_paise"],
                tx["discount_paise"],
                self.card["card_code"],
                token,
                **details,
            )
        )
        return receipt.receipt_ref


class Mesh:
    """In-process JSON-RPC transport. Capabilities stay on the receiving side."""

    def __init__(self, agents: dict[Slug, MoneyAgent]):
        self.agents = agents

    def dispatch(
        self, request: RpcRequest, *, reserve=None, adapter=None, progress=None
    ) -> dict:
        match request.method:
            case "query_perks":
                target = Target.model_validate(request.params)
                result = {
                    "perks": [
                        p.model_dump() for p in self.agents[target.slug].profile.perks
                    ]
                }
            case "verify_split":
                verify = Verify.model_validate(request.params)
                result = self.agents[verify.slug].verify_split(verify).model_dump()
            case "delegate_checkout" if reserve and adapter:
                delegation = Delegate.model_validate(request.params)
                result = self.agents[delegation.slug].delegate_checkout(
                    delegation, reserve, adapter, progress or Progress()
                )
            case _:
                raise LookupError("Method not found")
        return {"jsonrpc": "2.0", "id": request.id, "result": result}

    def call(self, method: str, params: Target, **context) -> dict:
        packet = RpcRequest(
            jsonrpc="2.0", id=str(uuid4()), method=method, params=params.model_dump()
        )
        received = RpcRequest.model_validate_json(packet.model_dump_json())
        reply = json.loads(json.dumps(self.dispatch(received, **context)))
        if reply["id"] != packet.id:
            raise RuntimeError("Wrong agent response")
        return reply["result"]

    def fanout(
        self, method: str, requests: list[Target], progress: Progress
    ) -> list[tuple[Slug, dict, int]]:
        def send(params):
            start = time.perf_counter()
            verify = method == "verify_split"
            name = self.agents[params.slug].profile.display_name
            with progress.step(
                "PRISM_VERIFY" if verify else "A2A_QUERY_PERKS",
                params.slug,
                f"Verify split for {name}"
                if verify
                else f"Check card perks for {name}",
            ) as step:
                result = self.call(method, params)
                if verify:
                    step.detail = f"{params.share_paise} paise · {result['source']} · {result['verdict']}"
                else:
                    step.detail = (
                        ", ".join(p["card_label"] for p in result["perks"])
                        or "Private card"
                    )
            return params.slug, result, sarvam.elapsed(start)

        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(send, requests))
