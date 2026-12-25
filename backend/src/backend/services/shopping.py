"""Ground product requests in MCP inventory before comparing quotes."""

import asyncio
import re
from dataclasses import dataclass

from backend.models.schemas import SLUGS, Line, Order, Selection
from backend.services import sarvam
from backend.services.marketplace import Marketplace, allocate
from backend.services.mcp_client import CommerceError, registry
from backend.services.progress import Progress
from backend.services.sarvam import InputError

PRICE = re.compile(r"(?:₹|\brs\.?|\binr)\s*[\d,.]+|[\d,.]+\s*rupees\b", re.IGNORECASE)
PURCHASE = re.compile(r"\b(order|book|buy|reserve|get)\b", re.IGNORECASE)
BILL = re.compile(
    r"\b\d[\d,.]*(?:\s+(?:for|with|split|all|each|bill)\b|\s*$)", re.IGNORECASE
)
WORDS = {"one": "1", "two": "2", "three": "3", "four": "4"}
COUNT = re.compile(
    r"\b(?:for\s+(?:all\s+)?(\d+)(?:\s+(?:members?|friends?|people|guests?))?\b|(\d+)\s+(?:members?|friends?|people|guests?|seats?|tickets?)\b)",
    re.IGNORECASE,
)
SEAT = re.compile(r"\b[A-I]\d{1,2}\b", re.IGNORECASE)
PER_PERSON = {"movie", "event", "dining", "flight", "bus"}


def catalog_request(prompt):
    """Keep bare merchant totals in the legacy bill path, including two-digit amounts."""
    if PRICE.search(prompt):
        return bool(PURCHASE.search(prompt))
    without_people = COUNT.sub("", prompt)
    return not BILL.search(without_people) or bool(SEAT.search(prompt))


@dataclass
class Basket:
    merchant: str
    category: str
    gross: int
    lines: list[Line]

    @property
    def items(self):
        return [line.selection() for line in self.lines]


def group(prompt, order):
    requester = order.requested_by_slug
    addressed = re.sub(
        r"\b(?:can|could|would|will) you\b", "", prompt, flags=re.IGNORECASE
    )
    names = [s for s in SLUGS if re.search(rf"\b{s}\b", addressed, re.IGNORECASE)]
    if re.search(r"\b(me|myself)\b", prompt, re.IGNORECASE) and requester not in names:
        names.append(requester)
    match = COUNT.search(re.sub(r"\b3 idiots\b", "", prompt, flags=re.IGNORECASE))
    count = int(match[1] or match[2]) if match else None
    if count is None and (
        ticket_count := re.search(
            r"\b([1-9]\d*)\s+[a-z][\w ]{0,45}\s+(?:tickets?|seats?)\b",
            re.sub(r"\b3 idiots\b", "movie", prompt, flags=re.IGNORECASE),
            re.IGNORECASE,
        )
    ):
        count = int(ticket_count[1])
    seats = [s.upper() for s in SEAT.findall(prompt)]
    if (
        count is None
        and not seats
        and not names
        and re.search(r"\ba (?:ticket|seat)\b", prompt, re.IGNORECASE)
    ):
        count = 1
    if seats and count and len(seats) != count:
        raise InputError("Give one seat per ticket.")
    count = count if count is not None else len(seats) or None
    if count is not None and not 1 <= count <= 4 and not order.participant_slugs:
        raise InputError("Choose one to four group members.")
    people = (
        order.participant_slugs
        or names
        or [requester, *[s for s in SLUGS if s != requester]][:count]
    )
    return people, count, seats


def match_product(text, inventory, seats):
    matches = []
    for product in inventory.values():
        if seats and product["seats"] and not set(seats).issubset(product["seats"]):
            continue
        aliases = [product["name"], *product["aliases"]]
        for alias in aliases:
            if alias in ("classic", "recliner") or not re.search(
                r"\b" + re.escape(alias) + r"\b", text, re.IGNORECASE
            ):
                continue
            tier = (
                "recliner"
                if re.search(r"\brecliners?\b", text, re.IGNORECASE)
                else "classic"
            )
            matches.append((len(alias), tier in product["detail"].lower(), product))
    return max(matches, key=lambda item: item[:2])[2] if matches else None


def selections(prompt, inventory, count, people, seats):
    selected = []
    for part in re.split(
        r"\s+(?:and|plus)\s+|\s*\+\s*|,\s*(?!\d{3}\b)", prompt, flags=re.IGNORECASE
    ):
        if not part or re.fullmatch(
            r"(?:you|me|bobby|arjun|priya|[a-i]\d{1,2})[.!]?",
            part.strip(),
            re.IGNORECASE,
        ):
            continue
        product = match_product(part, inventory, seats)
        if not product:
            return []
        remaining = COUNT.sub("", part).replace(product["name"], "")
        quantity = re.search(
            r"\b(\d{1,3})\s*(?:x\s*|(?=[a-z]))", remaining, re.IGNORECASE
        )
        category = product["category"]
        if quantity:
            units = int(quantity[1])
        elif category in PER_PERSON:
            units = count or len(people)
        elif category == "food":
            units = count or 1
        else:
            units = 1
        if not 1 <= units <= 999:
            raise InputError("Choose a positive quantity.")
        selected.append(
            Selection(
                sku=product["sku"],
                quantity=units,
                seats=seats if product["seats"] else [],
            )
        )
    if len({s.sku for s in selected}) != len(selected) or len(selected) > 30:
        raise InputError("Specify each product once with a quantity.")
    return selected


class NoMatch(InputError):
    pass


async def baskets(market: Marketplace, order: Order, prompt: str, progress: Progress):
    budget = None
    if not order.items and PRICE.search(prompt):
        # An explicit amount in an ordering request caps the catalog subtotal.
        budget = sarvam.explicit_amount(prompt)
        prompt = PRICE.sub("", prompt)
    prompt = re.sub(
        r"\b(one|two|three|four)\b",
        lambda m: WORDS[m[0].lower()],
        prompt,
        flags=re.IGNORECASE,
    )
    people, count, seats = group(prompt, order)
    merchant = order.merchant or sarvam.named_merchant(prompt)
    if merchant and merchant != "best":
        market.require(merchant)
        names = [merchant]
    else:
        names = [
            k
            for k in registry()
            if k not in market.disabled
            and (merchant != "best" or k in ("zomato", "swiggy"))
        ]

    async def build(key):
        with progress.step(
            "MCP_DISCOVERY", key, f"Search {key.title()} catalog"
        ) as step:
            inventory = await market.inventory(key)
            step.detail = f"{len(inventory)} listings"
        choices = order.items or selections(prompt, inventory, count, people, seats)
        if not choices or not all(i.sku in inventory for i in choices):
            return None
        lines = [allocate(inventory.get(i.sku), i) for i in choices]
        categories = {p.category for p in lines}
        if key != "blinkit" and (
            len(categories) > 1 or len(lines) > 1 and lines[0].category != "food"
        ):
            raise InputError("Choose one show, table or trip per checkout.")
        category = next(
            (c for c in ("alcohol", "tobacco") if c in categories), lines[0].category
        )
        if (
            not order.items
            and sarvam.restricted(prompt)
            and sarvam.restricted(prompt) not in categories
        ):
            raise InputError("Choose the restricted item explicitly in Marketplace.")
        gross = sum(p.quantity * p.price_paise for p in lines)
        if budget is not None and gross > budget:
            raise InputError("The basket exceeds the stated budget.")
        return Basket(key, category, gross, lines)

    results = await asyncio.gather(*(build(k) for k in names), return_exceptions=True)
    found = [b for b in results if isinstance(b, Basket)]
    unavailable = [
        k for k, r in zip(names, results, strict=True) if isinstance(r, Exception)
    ]
    for result in results:
        if isinstance(result, Exception) and (
            not found or not isinstance(result, (CommerceError, InputError))
        ):
            raise result
    if not found:
        raise NoMatch(
            "No matching item. Search the marketplace or give a merchant and bill total."
        )
    if len({tuple(i.sku for i in b.lines) for b in found}) != 1:
        raise NoMatch("Multiple products matched. Select a listing in Marketplace.")
    return found, people, unavailable
