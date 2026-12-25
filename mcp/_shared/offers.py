"""Exclusive coupons. Percentages round down to a whole paise."""

from dataclasses import dataclass

HDFC, AXIS, SBI, KIWI = "HDFC_SWIGGY", "AXIS_ACE", "SBI_SIMPLYCLICK", "KIWI_UPI"


@dataclass(frozen=True)
class Deal:
    code: str
    card: str
    percent: int
    cap: int  # rupees
    minimum: int = 0
    category: str = ""
    tier: str = ""

    def description(self):
        benefit = f"{self.percent}% off" if self.percent else "Buy one, get one"
        terms = [f"{benefit} up to ₹{self.cap}"]
        if self.minimum:
            terms.append(f"min ₹{self.minimum}")
        if self.tier:
            terms.append(self.tier)
        return {
            "coupon": self.code,
            "card_code": self.card,
            "category": self.category,
            "terms": " · ".join(terms),
        }

    def discount(self, gross, category, lines):
        if gross < self.minimum * 100 or self.category and self.category != category:
            return 0
        if self.tier and not all(self.tier in item["detail"] for item in lines):
            return 0
        if self.percent:
            value = gross * self.percent // 100
        else:
            # Pairs must belong to the same show and price tier.
            value = sum(line["price_paise"] * (line["quantity"] // 2) for line in lines)
        return min(value, self.cap * 100)


DEALS = {
    "zomato": [
        Deal("HDFC15", HDFC, 15, 300),
        Deal("ACE10", AXIS, 10, 200),
        Deal("SBI5", SBI, 5, 100),
        Deal("KIWI5", KIWI, 5, 100),
        Deal("GOLD25", HDFC, 25, 500, 800, "dining"),
        Deal("GOLD30", AXIS, 30, 600, 1200, "dining"),
        Deal("TABLE20", SBI, 20, 350, 600, "dining"),
        Deal("LUNCH20", AXIS, 20, 120, 350, "food"),
    ],
    "swiggy": [
        Deal("ONE10", HDFC, 10, 200),
        Deal("SWIGGY21", HDFC, 21, 420, 999, "food"),
        Deal("ACE12", AXIS, 12, 240, 300),
        Deal("SIMPLY15", SBI, 15, 250, 500),
        Deal("UPI8", KIWI, 8, 100),
        Deal("DINEOUT35", HDFC, 35, 700, 1000, "dining"),
        Deal("FEAST25", SBI, 25, 500, 750, "dining"),
        Deal("SNACK30", KIWI, 30, 75, 150, "food"),
    ],
    "blinkit": [
        Deal("STOCK10", HDFC, 10, 200),
        Deal("FRESH15", AXIS, 15, 225, 499),
        Deal("BASKET12", SBI, 12, 250, 400),
        Deal("KIWI20", KIWI, 20, 100, 149),
        Deal("PARTY25", SBI, 25, 400, 1200),
        Deal("DAILY5", AXIS, 5, 50),
    ],
    "district": [
        Deal("CINEMA10", HDFC, 10, 300),
        Deal("SCREEN8", AXIS, 8, 200),
        Deal("SHOW5", KIWI, 5, 100),
        Deal("REEL12", SBI, 12, 250),
        Deal("BOGO500", AXIS, 0, 500, 0, "movie", "Classic"),
        Deal("LUXE500", SBI, 0, 500, 0, "movie", "Recliner"),
        Deal("ENCORE25", HDFC, 25, 750, 900, "event"),
        Deal("LIVE20", AXIS, 20, 450, 500, "event"),
    ],
    "travel": [
        Deal("GO8", HDFC, 8, 200),
        Deal("TRIP10", AXIS, 10, 300),
        Deal("ROAM5", SBI, 5, 200),
        Deal("RIDE15", KIWI, 15, 120, 0, "cab"),
        Deal("AIRPORT20", SBI, 20, 300, 800, "cab"),
        Deal("FLY18", HDFC, 18, 900, 1800, "flight"),
        Deal("STAY25", AXIS, 25, 800, 1200, "hotel"),
        Deal("ROAD20", SBI, 20, 350, 600, "bus"),
    ],
}


def quote(merchant: str, gross: int, category: str, lines: list[dict]) -> dict:
    offers = dict.fromkeys([HDFC, AXIS, SBI, KIWI], 0)
    coupons = dict.fromkeys(offers, "STANDARD")
    options = []
    for deal in DEALS[merchant]:
        discount = deal.discount(gross, category, lines)
        if discount:
            options.append({**deal.description(), "discount_paise": discount})
        if discount > offers[deal.card]:
            offers[deal.card] = discount
            coupons[deal.card] = deal.code
    return {"offers": offers, "coupons": coupons, "options": options}
