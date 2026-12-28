"""Turn split instructions into a preview. Checkout receives only confirmed paise."""

import re

from backend.models.schemas import SLUGS, Line, Slug
from backend.models.stream import FollowUp, Portion, SplitPlan
from backend.services import sarvam, shopping
from backend.services.allocation import proportional_shares
from backend.services.sarvam import InputError

PERSON = r"(?:you|bobby|priya|arjun|i|me|myself)"
NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
VALUE = re.compile(
    rf"\b({PERSON})\b(?:['’]ll)?\s*(?:(?:had|spent|pays?|paid|owe[sd]?|gets?|covers?|will pay)\s+|[:=]\s*)?"
    rf"(₹|rs\.?|inr)?\s*({NUMBER})(?!\d|[.,]\d)\s*(%|percent\b|rupees\b)?",
    re.IGNORECASE,
)
REST = re.compile(r"\b(?:rest|remaining|remainder|leftover)\b", re.IGNORECASE)
ITEM = re.compile(
    rf"\b({PERSON}(?:\s+(?:and|&)\s+{PERSON})*)\s+(?:had|ordered|got|shared?|ate|gets?|took)\s+(?:the |a |an )?(.+?)(?=\s*(?:[,;.!]|\band\s+{PERSON}\b|$))",
    re.IGNORECASE,
)
MOVE = re.compile(
    rf"(?:give|move|assign)\s+(?:(?:{PERSON})['’]s\s+|the )?(.+?)\s+to\s+({PERSON})\b",
    re.IGNORECASE,
)


def person(name, requester):
    name = name.lower()
    return requester if name in {"i", "me", "myself"} else name


def hundredths(value):
    whole, _, fraction = value.replace(",", "").partition(".")
    if len(whole) > 10:
        raise InputError("Choose a smaller amount.")
    units = int(whole) * 100 + int(fraction.ljust(2, "0"))
    if units > 2147483647:
        raise InputError("Choose a smaller amount.")
    return units


def grounded_values(text, requester):
    """Support indirect phrasing without trusting model-generated money."""
    result = sarvam.share_phrases(text, requester)
    if not result:
        return [], text
    residue = text
    matches = []
    for phrase in result.phrases:
        clause = phrase.clause
        owners = [
            person(n, requester)
            for n in re.findall(rf"\b{PERSON}\b", clause, re.IGNORECASE)
        ]
        values = re.findall(
            rf"(?:₹|rs\.?|inr)?\s*{NUMBER}\s*(?:%|percent\b|rupees\b)?",
            clause,
            re.IGNORECASE,
        )
        if residue.count(clause) != 1 or owners != [phrase.owner] or len(values) != 1:
            raise InputError("Give each name followed by its amount or percentage.")
        value = values[0].strip()
        match = VALUE.fullmatch(f"{phrase.owner} {value}")
        if not match or not (match[2] or match[4]):
            raise InputError("Use ₹ for expenses or % for percentages.")
        matches.append(match)
        residue = residue.replace(clause, " ", 1)
    return matches, residue


def parse(text: str, requester: Slug, prior: SplitPlan | None = None):
    """Return an allocation and the text outside its numeric clauses."""
    # A count in "Bobby had 2 burgers" belongs to the catalog, not the ledger.
    matches = [
        m
        for m in VALUE.finditer(text)
        if m[2]
        or m[4]
        or not re.match(
            r"(?!and\b|for\b|on\b|each\b|split\b)[a-z]", text[m.end() :], re.IGNORECASE
        )
    ]
    spans = {m.span() for m in matches}
    residue = VALUE.sub(lambda m: " " if m.span() in spans else m[0], text)
    if re.search(r"(?:₹\s*-|-\s*₹|\-\d+(?:\.\d+)?\s*%|\d+\.\d{3,})", text):
        raise InputError("Use non-negative amounts with up to two decimal places.")
    if not matches and (
        ("%" in text or "percent" in text.lower())
        or (
            text.count("₹") >= 2
            and not re.search(r"\bor\b", text, re.IGNORECASE)
            and re.search(rf"\b{PERSON}\b", text, re.IGNORECASE)
        )
    ):
        matches, residue = grounded_values(text, requester)
        if not matches:
            raise InputError("Give each name followed by its amount or percentage.")
    rest = bool(REST.search(text))
    if matches and (
        len(matches) > 1
        or rest
        or prior
        or matches[0][4]
        or matches[0][2]
        or re.search(r"\b(?:spent|owe|pay|paid)\b", text, re.IGNORECASE)
    ):
        if "%" in residue or re.search(r"\bpercent\b", residue, re.IGNORECASE):
            raise InputError(
                "Name every percentage, for example Bobby 60% and Priya 40%."
            )
        portions = []
        kinds = set()
        for m in matches:
            kinds.add(
                "percentage" if (m[4] or "").lower() in ("percent", "%") else "amount"
            )
            portions.append(
                Portion(owners=[person(m[1], requester)], units=hundredths(m[3]))
            )
        if len(kinds) != 1 or len({p.owners[0] for p in portions}) != len(portions):
            raise InputError(
                "Use one amount or one percentage per person, in the same format."
            )
        basis = kinds.pop()
        if prior and prior.basis == basis and len(portions) == 1 and not rest:
            portions += [p for p in prior.portions if p.owners != portions[0].owners]
            rest = prior.remaining
        if len(portions) > 4:
            raise InputError("Choose up to four people.")
        return SplitPlan(basis=basis, portions=portions, remaining=rest), residue

    if prior and rest and prior.basis != "item":
        return prior.model_copy(update={"remaining": True}), text
    portions = []
    for match in ITEM.finditer(text):
        owners = [
            person(n, requester)
            for n in re.findall(rf"\b{PERSON}\b", match[1], re.IGNORECASE)
        ]
        label = shopping.numbers(match[2].lower()).strip()
        if not label or len(label) > 120 or len(owners) > 4 or len(portions) >= 30:
            raise InputError("Give one short item name and its owners per line.")
        portions.append(Portion(owners=owners, units=0, item=label))
    if move := MOVE.search(text):
        if not prior or prior.basis != "item":
            raise InputError(
                "Assign the items first, for example Bobby had chips and Priya had salsa."
            )
        portions = [
            Portion(owners=[person(move[2], requester)], units=0, item=move[1][:120])
        ]
    if portions:
        if not move:
            other = ITEM.sub("", text)
            if re.search(rf"\b{PERSON}\b", other, re.IGNORECASE) and not re.search(
                r"\bcan you\b", other, re.IGNORECASE
            ):
                raise InputError(
                    "Name each item's owners together, for example Priya and I shared fries."
                )
        if prior and prior.basis == "item":
            updated = list(prior.portions)
            for part in portions:
                index = match_index(part.item, [p.item for p in updated])
                updated[index] = updated[index].model_copy(
                    update={"owners": part.owners}
                )
            portions = updated
        return SplitPlan(basis="item", portions=portions), text
    return None, text


def match_index(name, labels):
    def key(label):
        return re.sub(r"^\d+\s*(?:x\s*)?", "", label.lower()).strip().removesuffix("s")

    matches = [i for i, label in enumerate(labels) if key(name) == key(label)]
    if not matches:
        matches = [
            i for i, label in enumerate(labels) if key(label).endswith(" " + key(name))
        ]
    if len(matches) != 1:
        raise InputError(f"Which basket item is “{name}”? Use its full name.")
    return matches[0]


def participants(plan):
    return [s for s in SLUGS if any(s in p.owners for p in plan.portions)]


def shares(
    plan: SplitPlan, people: list[Slug], lines: list[Line], gross: int, net: int
):
    parts = []
    if plan.basis == "item":
        used = set()
        for part in plan.portions:
            index = match_index(part.item, [line.name for line in lines])
            if index in used:
                raise InputError("List each item once, naming everyone who shared it.")
            used.add(index)
            line = lines[index]
            parts.append((line.quantity * line.price_paise, part.owners))
        if len(used) != len(lines):
            raise InputError("Who shares each item? Include every basket line.")
    else:
        parts = [(p.units, p.owners) for p in plan.portions]
    try:
        return proportional_shares(
            net,
            people,
            parts,
            total_units=10000 if plan.basis == "percentage" else gross,
            split_remaining=plan.remaining,
        )
    except ValueError as exc:
        raise InputError(str(exc)) from exc


def prepare(pipe, previous):
    """Normalize the bill or catalog request before the ordinary quote pipeline."""
    text = pipe.prompt
    if (
        previous
        and previous.kind == "split_bill"
        and not re.match(r"^(?:order|book|buy|browse)\b", text, re.IGNORECASE)
    ):
        text = f"{previous.message} {text}"
    plan, residue = parse(text, pipe.requester)
    if not plan:
        return None, None
    if previous and previous.kind == "bill" and plan.basis != "item":
        residue = f"{previous.message} {residue}"
        text = f"{previous.message} {text}"
    people = pipe.order.participant_slugs or participants(plan)
    if plan.remaining or re.search(r"\b(?:all 4|everyone)\b", text, re.IGNORECASE):
        people = pipe.order.participant_slugs or list(SLUGS)
    merchant = pipe.order.merchant or sarvam.bill_merchant(text)
    if plan.basis == "item":
        if shopping.PRICE.search(text):
            raise InputError(
                "Use catalog items or give each person's amount for an existing bill."
            )
        pipe.prompt = "Order " + " and ".join(p.item for p in plan.portions)
    else:
        amount = None
        residue = re.sub(r"\b(?:for )?all 4\b", "", residue, flags=re.IGNORECASE)
        residue = shopping.COUNT.sub("", residue)
        if len(list(sarvam.AMOUNT.finditer(residue))) > 1:
            raise InputError("Give one bill total and name each person's share.")
        if sarvam.AMOUNT.search(residue):
            amount = sarvam.bill_amount(residue)
        elif plan.basis == "amount" and not plan.remaining:
            amount = sum(p.units for p in plan.portions)
        target = 10000 if plan.basis == "percentage" else amount
        allocated = sum(p.units for p in plan.portions)
        incomplete = target is not None and allocated < target and not plan.remaining
        if target is not None and allocated > target:
            raise InputError(
                "The shares exceed the total. Check the amounts or percentages."
            )
        if not merchant or amount is None or incomplete:
            return None, FollowUp(
                kind="split_bill",
                message=text[:4000],
                participants=people,
                merchant=merchant,
                question="Which merchant is this bill from?"
                if not merchant
                else "What is the bill total before discounts?"
                if amount is None
                else "Who covers the rest? Give their shares or say ‘split the rest equally’.",
            )
        restriction = sarvam.restricted(text) or ""
        if not amount or amount > 2147483647:
            raise InputError("Provide a positive bill total within the allowed range.")
        pipe.prompt = (
            f"{merchant} ₹{amount // 100}.{amount % 100:02d} {restriction}".strip()
        )
    pipe.order = pipe.order.model_copy(
        update={"merchant": merchant, "participant_slugs": people}
    )
    return plan, None
