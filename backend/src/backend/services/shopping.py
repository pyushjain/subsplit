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
    r"\b\d[\d,.]*(?:\s+(?:for|with|split|all|each|bill)\b|\s*[?!]?$)", re.IGNORECASE
)
BOOKING = re.compile(
    r"\b(?:book|reserve|tickets?|seats?|movie|film|showtime|part|chapter|episode)\b",
    re.IGNORECASE,
)
BILL_WORDS = re.compile(r"\b(?:bill|split|paid|spent|total|owe)\b", re.IGNORECASE)
BUDGET = re.compile(
    r"\b(?:budget|under|below|up to|at most|less than)\b", re.IGNORECASE
)
WORDS = {"one": "1", "two": "2", "three": "3", "four": "4"}
COUNT = re.compile(
    r"\b(?:for\s+(?:all\s+)?(\d+)(?:\s+(?:members?|friends?|people|guests?))?\b|(\d+)\s+(?:members?|friends?|people|guests?|seats?|tickets?)\b)",
    re.IGNORECASE,
)
SEAT = re.compile(r"\b[A-I]\d{1,2}\b", re.IGNORECASE)
PER_PERSON = {"movie", "event", "dining", "flight", "bus"}


def catalog_request(prompt):
    """Require evidence of a bill before interpreting a number as money."""
    if PURCHASE.search(prompt) or BUDGET.search(prompt) or SEAT.search(prompt):
        return True
    if BOOKING.search(prompt) and not (
        PRICE.search(prompt) and BILL_WORDS.search(prompt)
    ):
        return True
    if PRICE.search(prompt):
        return False
    without_people = COUNT.sub("", numbers(prompt))
    return not (
        BILL.search(without_people)
        and (
            sarvam.bill_merchant(prompt)
            or BILL_WORDS.search(prompt)
            or re.fullmatch(r"[\d,.]+", prompt)
        )
    )


def numbers(prompt):
    return re.sub(
        r"\b(one|two|three|four)\b",
        lambda m: WORDS[m[0].lower()],
        prompt,
        flags=re.IGNORECASE,
    )


def budget_paise(prompt):
    amounts = PRICE.findall(prompt)
    if not amounts:
        return None
    if len(amounts) != 1:
        raise InputError("What’s the maximum you’d like to spend on this order?")
    return sarvam.explicit_amount(amounts[0])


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
    # Don't count a number in a title or a show time as a person.
    spoken = re.sub(
        r"\b(?:3 idiots|(?:part|chapter|episode)\s*\d+|\d{1,2}:\d{2})\b",
        "movie",
        prompt,
        flags=re.IGNORECASE,
    )
    match = COUNT.search(spoken)
    count = int(match[1] or match[2]) if match else None
    if count is None and (
        ticket_count := re.search(
            r"\b([1-9]\d*)\s+[a-z][\w ]{0,45}\s+(?:tickets?|seats?)\b",
            spoken,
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


def different_edition(text, product):
    """A title prefix is not evidence that the requested sequel is listed."""
    if product["category"] != "movie":
        return False
    return bool(
        re.search(
            rf"\b{re.escape(product['name'])}\b[\s:–-]+"
            r"(?:(?:(?:part|chapter|episode)\s*|#)(?:\d+|[ivx]+)\b|"
            r"(?:\d+|ii|iii|iv|vi+)\b(?!:|\s*(?:tickets?|seats?|members?|people|friends?)\b))",
            text,
            re.IGNORECASE,
        )
    )


def match_product(text, inventory, seats):
    matches = []
    for product in inventory.values():
        if different_edition(text, product):
            continue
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
        remaining = COUNT.sub(
            "", re.sub(re.escape(product["name"]), "", part, flags=re.IGNORECASE)
        )
        quantity = re.search(
            r"\b(\d{1,3})\s*(?:x\s*|(?=[a-z]))", remaining, re.IGNORECASE
        )
        category = product["category"]
        if category in ("movie", "event"):
            units = count or len(people)
        elif quantity:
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


async def discover(market: Marketplace, merchant, progress: Progress):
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

    async def search(key):
        with progress.step(
            "MCP_DISCOVERY", key, f"Search {key.title()} catalog"
        ) as step:
            inventory = await market.inventory(key)
            step.detail = f"{len(inventory)} listings"
            return inventory

    results = await asyncio.gather(*(search(k) for k in names), return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException) and not isinstance(
            result, (CommerceError, InputError)
        ):
            raise result
    return dict(zip(names, results, strict=True))


async def baskets(
    market: Marketplace, order: Order, prompt: str, progress: Progress, catalogs=None
):
    from_chat = catalogs is not None
    budget = budget_paise(prompt) if from_chat or not order.items else None
    if budget is not None:
        # An explicit amount in an ordering request caps the catalog subtotal.
        prompt = PRICE.sub("", prompt)
    prompt = numbers(prompt)
    people, count, seats = group(prompt, order)
    merchant = order.merchant or sarvam.named_merchant(prompt)
    if catalogs is None:
        catalogs = await discover(market, merchant, progress)

    def build(key, inventory):
        if isinstance(inventory, Exception):
            raise inventory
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
            (not order.items or from_chat)
            and sarvam.restricted(prompt)
            and sarvam.restricted(prompt) not in categories
        ):
            raise InputError("Choose the restricted item explicitly in Marketplace.")
        gross = sum(p.quantity * p.price_paise for p in lines)
        if budget is not None and gross > budget:
            raise InputError("The basket exceeds the stated budget.")
        return Basket(key, category, gross, lines)

    found, errors = [], {}
    for key, inventory in catalogs.items():
        if (
            merchant
            and key != merchant
            and not (merchant == "best" and key in ("swiggy", "zomato"))
        ):
            continue
        try:
            if basket := build(key, inventory):
                found.append(basket)
        except (CommerceError, InputError) as exc:
            errors[key] = exc
    if not found:
        if errors:
            raise next(iter(errors.values()))
        raise NoMatch(
            "No matching item. Search the marketplace or give a merchant and bill total."
        )
    if len({tuple(i.sku for i in b.lines) for b in found}) != 1:
        raise NoMatch("Multiple products matched. Select a listing in Marketplace.")
    return found, people, list(errors)
