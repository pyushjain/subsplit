"""Resolve free-form chat against a single snapshot of the enabled MCP catalogs."""

import asyncio
import re

from backend.models.schemas import SLUGS, Selection
from backend.models.stream import FollowUp
from backend.services import sarvam, shopping
from backend.services.mcp_client import CommerceError
from backend.services.orchestrator import Pipeline, rupees

MOVIE = re.compile(r"\b(?:movies?|films?|cinema|imax|4dx|showtimes?)\b", re.IGNORECASE)
BROWSE = re.compile(r"^browse\b", re.IGNORECASE)
TRIP = re.compile(r"\b(flight|hotel|bus)\b", re.IGNORECASE)
NEW_REQUEST = re.compile(
    r"^(?:please )?(?:order|book|buy|get|reserve|browse)\b", re.IGNORECASE
)
GROUP_WORDS = re.compile(
    r"\b(?:everyone|all|me|myself|bobby|priya|arjun)\b", re.IGNORECASE
)
HELP = re.compile(
    r"^(?:how (?:can|do|does)|what (?:can|is)|help|explain)\b", re.IGNORECASE
)
SHORT_COUNT = re.compile(
    r"(?:make (?:it|that) )?([1-4])(?: please)?[.!]?", re.IGNORECASE
)


def bill(pipe, previous, people):
    """Ask only for the missing bill field. A choice of merchant can follow a price."""
    text = pipe.prompt
    merchant = pipe.order.merchant or sarvam.bill_merchant(text)
    if previous:
        merchant = merchant or previous.merchant
        if not sarvam.AMOUNT.search(text):
            text = previous.message
        if (
            restriction := sarvam.restricted(previous.message)
        ) and not sarvam.restricted(text):
            text = f"{text} {restriction}"
    try:
        amount = sarvam.bill_amount(text)
    except sarvam.InputError:
        where = f" on {merchant.title()}" if merchant and merchant != "best" else ""
        question = (
            f"What was the final amount{where} for the group, including any fees?"
        )
    else:
        if merchant:
            # Retain the confirmed numeric amount even for a bare reply such as "1200 please".
            pipe.prompt = (
                text
                if not shopping.catalog_request(text)
                else f"₹{rupees(amount)} {text}"[:4000]
            )
            pipe.order = pipe.order.model_copy(
                update={"merchant": merchant, "participant_slugs": people}
            )
            return None
        question = f"Which merchant is the ₹{rupees(amount)} bill from?"
    return FollowUp(
        kind="bill",
        message=text[:4000],
        question=question,
        participants=people,
        merchant=merchant,
    )


def guidance(pipe, catalogs, previous, people, count, seats):
    # Only public listing fields. No room IDs, card data, ledger or arbitrary remote tools.
    fields = ("sku", "name", "category", "detail", "price_paise", "stock")
    if seats:
        fields += ("available_seats",)
    data = {
        "message": pipe.prompt,
        "requester": pipe.requester,
        "group": SLUGS,
        "previous": previous.model_dump() if previous else None,
        "parsed": {
            "participants": people,
            "count": count,
            "seats": seats,
            "budget": [m[0] for m in shopping.PRICE.finditer(pipe.prompt)],
        },
        "search_catalog": {
            merchant: [{k: p[k] for k in fields} for p in products.values()]
            for merchant, products in catalogs.items()
        },
    }
    with pipe.progress.step(
        "INTENT", sarvam.SARVAM_MODEL, "Check your request against listings"
    ) as step:
        plan = sarvam.guide(data)
        known = {sku for inventory in catalogs.values() for sku in inventory}
        if plan and (
            not set(plan.skus) <= known
            or len(set(plan.skus)) != len(plan.skus)
            or len(set(plan.participants)) != len(plan.participants)
        ):
            plan = None
        step.detail = (
            f"{sarvam.SARVAM_MODEL} · {plan.action}"
            if plan
            else "Local catalog matching"
        )
        return plan


def option(text, options, seats):
    """Resolve a direct answer by tier, venue, show time, seat or position."""
    if not options:
        return None
    if re.fullmatch(
        r"(?:yes|sure|ok(?:ay)?|go ahead|the first one)[.! ]*", text, re.IGNORECASE
    ):
        return options[0] if len({p["name"] for p in options}) == 1 else None
    if re.search(r"\b(?:second|later)\b", text, re.IGNORECASE) and len(options) == 2:
        return options[1]
    matches = []
    for product in options:
        if (
            seats
            and set(seats) <= set(product["seats"])
            or any(
                re.search(r"\b" + re.escape(part) + r"s?\b", text, re.IGNORECASE)
                for part in [product["name"], *product["detail"].split(" · ")]
            )
        ):
            matches.append(product)
    if len(matches) == 1:
        return matches[0]
    return shopping.match_product(text, {p["sku"]: p for p in matches}, seats)


def continues(previous, plan, options, choice, matched, catalogs):
    if not previous or previous.kind != "catalog":
        return False
    if choice:
        return True
    if plan:
        return plan.continuation
    if not matched:
        return True
    if options:
        return matched["category"] == options[0]["category"]
    return not previous.merchant or matched["sku"] in catalogs.get(
        previous.merchant, {}
    )


def edition_question(variants, count):
    available = [p for p in variants if p["stock"] >= (count or 1)]
    title = variants[0]["name"]
    if not available:
        return (
            f"I couldn't find that edition or enough seats for {title}. Which other movie should I check?",
            [],
        )
    shows = " or ".join(
        f"{p['detail']} (₹{rupees(p['price_paise'])} each)" for p in available[:2]
    )
    tickets = f"{count} ticket{'s' if count != 1 else ''}" if count else "tickets"
    question = (
        f"District lists {title} without a part number. I found {shows}. "
        f"Would you like {tickets} for one of those shows, or a different movie?"
    )
    return question, available


def catalog_limits(inventory, count):
    labels = {
        "food": "food delivery",
        "grocery": "groceries",
        "dining": "dining",
        "movie": "movies",
        "event": "events",
        "flight": "flights",
        "hotel": "hotels",
        "cab": "cabs",
        "bus": "buses",
    }
    group_size = count or 1
    available = {
        p["category"]
        for p in inventory.values()
        if p["stock"] >= (group_size if p["category"] in shopping.PER_PERSON else 1)
    }
    categories = ", ".join(label for key, label in labels.items() if key in available)
    scope = f" Current catalog options include {categories}." if categories else ""
    return (
        "I can only help with group bills and items in the connected catalogs. "
        "I couldn’t find a match for that request."
        + scope
        + " Would you like to browse the catalog or split a bill?"
    )


def unsupported_show(text, inventory):
    constraints = re.findall(
        r"\b(?:imax|4dx|3d|2d|dolby|screenx)\b", text, re.IGNORECASE
    )
    if city := re.search(r"\b(?:in|from)\s+([a-z]+)\b", text, re.IGNORECASE):
        constraints.append(city[1])
    return constraints and not any(
        all(word.lower() in p["detail"].lower() for word in constraints)
        for p in inventory.values()
        if p["category"] in ("movie", "event")
    )


def missing_item(merchant, inventory, count, text):
    if merchant == "district":
        titles = list(
            dict.fromkeys(
                p["name"]
                for p in inventory.values()
                if p["category"] == "movie" and p["stock"] >= (count or 1)
            )
        )
        examples = (
            f" District has {', '.join(titles[:3])} and more."
            if len(titles) > 3
            else ""
        )
        return "Which movie or event would you like tickets for?" + examples
    if merchant == "travel" or re.search(
        r"\b(?:flight|bus|hotel|trip)\b", text, re.IGNORECASE
    ):
        return "Where would you like to go?"
    if merchant in ("zomato", "swiggy") or re.search(
        r"\b(?:eat|food|dinner|lunch)\b", text, re.IGNORECASE
    ):
        return (
            "What would you like to eat?"
            if count
            else "What would you like to eat, and how many people are sharing?"
        )
    if merchant == "blinkit":
        return "What groceries or snacks should I look for on Blinkit?"
    return catalog_limits(inventory, count)


def prepare(pipe: Pipeline, previous: FollowUp | None) -> FollowUp | None:
    """Return a question, or leave the pipeline ready for a validated preview."""
    text = pipe.prompt
    named = pipe.order.merchant or sarvam.named_merchant(text)
    normalized = shopping.numbers(shopping.PRICE.sub("", text)).strip()
    if NEW_REQUEST.search(text) or (
        previous and named and previous.merchant and named != previous.merchant
    ):
        previous = None
    short_count = (
        previous and previous.kind == "catalog" and SHORT_COUNT.fullmatch(normalized)
    )
    if short_count:
        normalized = f"for {short_count[1]}"
    people, count, seats = shopping.group(normalized, pipe.order)
    explicit_group = pipe.order.participant_slugs or count or GROUP_WORDS.search(text)
    bill_reply = (
        previous
        and previous.kind == "bill"
        and not (shopping.BOOKING.search(text) or shopping.PURCHASE.search(text))
    )
    bill_words = shopping.BILL_WORDS.search(text) and not (
        HELP.search(text)
        or shopping.BOOKING.search(text)
        or shopping.PURCHASE.search(text)
    )
    if (
        bill_reply
        or bill_words
        or (not short_count and not shopping.catalog_request(text))
    ):
        if bill_reply and not explicit_group:
            people = previous.participants
        return bill(pipe, previous if bill_reply else None, people)

    if not named and (
        MOVIE.search(text)
        or re.search(r"\btickets?\b", text, re.IGNORECASE)
        and not re.search(r"\b(?:bus|flight|train)\b", text, re.IGNORECASE)
    ):
        named = "district"
    if not named and TRIP.search(text):
        named = "travel"
    pipe.catalogs = asyncio.run(shopping.discover(pipe.market, named, pipe.progress))
    catalogs = {m: inv for m, inv in pipe.catalogs.items() if isinstance(inv, dict)}
    if not catalogs:
        if pipe.catalogs:
            raise CommerceError("No merchant catalog is available right now.")
        raise sarvam.InputError("Enable a merchant in MCP Servers to start shopping.")
    inventory = {sku: p for inv in catalogs.values() for sku, p in inv.items()}
    variants = [
        p for p in inventory.values() if shopping.different_edition(normalized, p)
    ]
    matched = shopping.match_product(normalized, inventory, seats)
    options = (
        [inventory[s] for s in previous.options if s in inventory] if previous else []
    )
    choice = option(text, options, seats) if not variants else None
    if (
        not matched
        and previous
        and previous.kind == "catalog"
        and (trip := TRIP.search(previous.message))
    ):
        # A destination by itself can complete a question about a flight, hotel or bus.
        route = f"{normalized} {trip[1]}"
        choice = shopping.match_product(route, inventory, seats) or choice
    if len(options) == 1 and not matched and not variants and (short_count or count):
        choice = options[0]
    plan = guidance(pipe, catalogs, previous, people, count, seats)
    continuing = continues(previous, plan, options, choice, matched, catalogs)
    if continuing:
        named = named or previous.merchant
        if not explicit_group:
            people = previous.participants
        count = count or previous.quantity
        if not shopping.PRICE.search(text) and (
            budget := shopping.PRICE.search(previous.message)
        ):
            pipe.prompt = f"{budget[0]} {text}"[:4000]
    elif plan and plan.participants and not explicit_group:
        people = plan.participants
    if plan and not count and not variants:
        count = plan.quantity

    def ask(question, products=()):
        return FollowUp(
            kind="catalog",
            message=pipe.prompt,
            question=question,
            participants=people,
            merchant=named,
            quantity=count,
            options=[p["sku"] for p in products][:30],
        )

    if (
        named == "district" or (matched and matched["category"] == "movie")
    ) and unsupported_show(text, inventory):
        title = variants[0] if variants else matched
        shows = [
            p
            for p in inventory.values()
            if title
            and p["category"] == "movie"
            and p["name"] == title["name"]
            and p["stock"] >= (count or 1)
        ]
        named = "district"
        if shows:
            tickets = (
                f"{count} ticket{'s' if count != 1 else ''}" if count else "tickets"
            )
            edition = " without a part number" if variants else ""
            return ask(
                "I couldn’t find that location or format in the connected catalogs. "
                f"District lists {title['name']}{edition}. "
                f"Choose a different show for {tickets} or browse other movies.",
                shows,
            )
        return ask(
            "I couldn’t find a matching show in the connected catalogs. "
            "Browse District for available movies or try another title."
        )
    if plan and plan.action == "unsupported":
        return ask(catalog_limits(inventory, count))
    if variants:
        return ask(*edition_question(variants, count))
    if plan and plan.action != "preview" and plan.reply and not choice:
        return ask(plan.reply, [inventory[s] for s in plan.skus])
    if not choice and plan and len(plan.skus) == 1 and plan.action == "preview":
        proposed = inventory[plan.skus[0]]
        # A model-only match needs confirmation before quoting an alternative.
        if not matched and proposed not in options:
            return ask(
                f"Did you mean {proposed['name']} · {proposed['detail']}?", [proposed]
            )
        if proposed in options or (
            matched and proposed["name"] == matched["name"] and proposed["seats"]
        ):
            choice = proposed
    product = choice or matched
    if not product:
        if options and continuing:
            return ask(previous.question, options)
        return ask(missing_item(named, inventory, count, text))

    if product["seats"] and not count and not explicit_group:
        return ask(f"How many tickets would you like for {product['name']}?", [product])
    if product["seats"] and product["stock"] < (count or len(people)):
        alternatives = [
            p
            for p in inventory.values()
            if p["name"] == product["name"] and p["stock"] >= (count or len(people))
        ]
        if alternatives:
            other = alternatives[0]
            return ask(
                f"There aren’t enough seats for that show. Would {other['name']} at {other['detail']} work instead?",
                [other],
            )
        return ask(
            f"There aren’t enough seats for {product['name']}. What else would you like to see?"
        )
    updates = {"participant_slugs": people, "merchant": named}
    if choice or (continuing and count and product["category"] in shopping.PER_PERSON):
        merchants = [k for k, inv in catalogs.items() if product["sku"] in inv]
        updates["merchant"] = named or ("best" if len(merchants) > 1 else merchants[0])
        quantity = count or (
            len(people) if product["category"] in shopping.PER_PERSON else 1
        )
        updates["items"] = [
            Selection(sku=product["sku"], quantity=quantity, seats=seats)
        ]
    elif continuing and count and product["category"] == "food" and not explicit_group:
        pipe.prompt = f"for {count} {pipe.prompt}"[:4000]
    pipe.order = pipe.order.model_copy(update=updates)
    return None
