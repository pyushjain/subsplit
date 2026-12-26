"""Proportional splits for a quoted bill, with one rounding step per person."""

from fractions import Fraction

from backend.models.schemas import SLUGS, Slug


def proportional_shares(
    net_paise: int,
    participants: list[Slug],
    portions: list[tuple[int, list[Slug]]],
    *,
    total_units: int,
    split_remaining: bool = False,
) -> dict[Slug, int]:
    """Use gross paise for expenses or item lines, or 10,000 units for percentages.

    Each portion is shared equally by its owners. An explicit remainder request
    covers participants without assigned portions. Never infer missing owners.
    """
    people = [slug for slug in SLUGS if slug in participants]
    if not people or len(people) != len(participants):
        raise ValueError("Choose distinct room members for the split.")
    if type(net_paise) is not int or net_paise < 0:
        raise ValueError("Expected a non-negative total in paise.")
    if type(total_units) is not int or total_units <= 0:
        raise ValueError("Expected a positive allocation total.")

    weights = {slug: Fraction() for slug in people}
    assigned = set()
    remaining = total_units
    for units, owners in portions:
        if type(units) is not int or not 0 <= units <= remaining:
            raise ValueError("Check the amounts or percentages against the total.")
        if (
            not owners
            or len(set(owners)) != len(owners)
            or not set(owners) <= weights.keys()
        ):
            raise ValueError("Each portion needs distinct owners from the split.")
        for slug in owners:
            weights[slug] += Fraction(units, len(owners))
        assigned.update(owners)
        remaining -= units

    missing = [slug for slug in people if slug not in assigned]
    if remaining or missing:
        if not (split_remaining and remaining and missing):
            raise ValueError("Account for the full total and every participant.")
        for slug in missing:
            weights[slug] = Fraction(remaining, len(missing))

    exact = {slug: weight * net_paise / total_units for slug, weight in weights.items()}
    shares = {slug: int(value) for slug, value in exact.items()}
    # Largest fractional remainders win extra paise. Stable ties use room order.
    ranked = sorted(people, key=lambda slug: exact[slug] - shares[slug], reverse=True)
    for slug in ranked[: net_paise - sum(shares.values())]:
        shares[slug] += 1
    return shares
