"""Exact paise allocation and room-wide cash-flow simplification."""

from collections import Counter
from uuid import UUID

from backend.models.schemas import SLUGS, Slug, Split, Transaction, Transfer
from backend.services.sarvam import InputError


def split_paise(net: int, participants: list[Slug]) -> dict[Slug, int]:
    people = [slug for slug in SLUGS if slug in participants]
    if net < 0 or not people or len(people) != len(participants):
        raise ValueError("Invalid split")
    share, remainder = divmod(net, len(people))
    return {slug: share + int(i < remainder) for i, slug in enumerate(people)}


def allocate_shares(net: int, participants: list[Slug], custom: dict[Slug, int] | None):
    if custom is None:
        return split_paise(net, participants)
    if (
        set(custom) != set(participants)
        or any(type(value) is not int or value < 0 for value in custom.values())
        or sum(custom.values()) != net
    ):
        raise InputError(
            "Give each participant a share adding up to the exact net total."
        )
    return {slug: custom[slug] for slug in SLUGS if slug in custom}


def balances(
    transactions: list[Transaction], splits: list[Split], people: dict[UUID, Slug]
) -> list[Transfer]:
    payers = {
        tx.id: people[tx.payer_agent_id] for tx in transactions if tx.status == "PAID"
    }
    net = Counter({s: 0 for s in SLUGS})
    for split in splits:
        if split.transaction_id not in payers or split.status == "SETTLED":
            continue
        net[people[split.agent_id]] -= split.share_paise
        net[payers[split.transaction_id]] += split.share_paise

    # With four agents we can search every possible pairing, including exact
    # cancellations that the largest-first greedy algorithm can overlook.
    def settle() -> list[Transfer]:
        debtor = next((s for s in SLUGS if net[s] < 0), None)
        if not debtor:
            return []
        choices = []
        for creditor in SLUGS:
            if net[creditor] <= 0:
                continue
            amount = min(-net[debtor], net[creditor])
            net[debtor] += amount
            net[creditor] -= amount
            choices.append(
                [
                    Transfer(debtor=debtor, creditor=creditor, amount_paise=amount),
                    *settle(),
                ]
            )
            net[debtor] -= amount
            net[creditor] += amount
        return min(choices, key=len)

    return settle()
