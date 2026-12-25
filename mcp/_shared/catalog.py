"""Fictional Hyderabad inventory. Matching SKUs denote comparable products."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    category: str
    detail: str
    price_paise: int
    stock: int
    aliases: list[str]
    seats: list[str]


# Price per portion or cover. Each platform has a different menu and pricing.
FOOD = [
    (
        "biryani",
        "Hyderabadi chicken biryani",
        "Charminar Kitchen",
        500,
        500,
        "biryani|chicken biryani",
    ),
    ("veg-biryani", "Veg dum biryani", "Charminar Kitchen", 310, 290, "veg biryani"),
    (
        "mutton-biryani",
        "Mutton dum biryani",
        "Charminar Kitchen",
        570,
        550,
        "mutton biryani",
    ),
    ("paneer", "Paneer butter masala", "Tandoor House", 290, 315, "paneer"),
    ("dal", "Dal makhani", "Tandoor House", 240, 220, "dal"),
    ("naan", "Garlic naan", "Tandoor House", 80, 65, "naan"),
    ("tikka", "Chicken tikka", "Tandoor House", 350, 325, "tikka"),
    ("kebab", "Seekh kebab", "Charminar Kitchen", 260, 280, "kebabs"),
    ("pizza", "Margherita pizza", "Basil & Brick", 390, 430, "pizza|pizzas"),
    ("pepperoni", "Pepperoni pizza", "Basil & Brick", 550, 530, "pepperoni"),
    ("pasta", "Pesto pasta", "Basil & Brick", 325, 359, "pasta"),
    ("burger", "Crispy chicken burger", "Stack Shack", 230, 240, "burger|burgers"),
    ("fries", "Masala fries", "Stack Shack", 119, 99, "fries"),
    ("dosa", "Masala dosa", "Udupi Corner", 140, 130, "dosa|dosas"),
    ("idli", "Ghee podi idli", "Udupi Corner", 110, 90, "idli"),
    ("thali", "Andhra veg thali", "Udupi Corner", 280, 300, "thali"),
    ("momos", "Steamed veg momos", "Wok Stop", 179, 199, "momos"),
    ("noodles", "Hakka noodles", "Wok Stop", 230, 210, "noodles"),
    ("rice", "Egg fried rice", "Wok Stop", 190, 185, "fried rice"),
    ("sushi", "Avocado sushi rolls", "Wok Stop", 399, 425, "sushi"),
    ("roll", "Paneer kathi roll", "Roll Co.", 160, 180, "kathi roll"),
    ("salad", "Greek salad bowl", "Sprout Lab", 260, 270, "salad"),
    ("coffee", "Cold coffee", "Bean Scene", 150, 175, "coffee"),
    ("chai", "Irani chai", "Bean Scene", 65, 70, "chai"),
    ("lassi", "Mango lassi", "Bean Scene", 110, 95, "lassi"),
    ("brownie", "Fudge brownie", "Bakehouse", 120, 135, "brownie"),
    ("cake", "Chocolate truffle cake", "Bakehouse · 500 g", 620, 590, "cake"),
    ("haleem", "Haleem", "Charminar Kitchen", 320, 0, ""),
    ("shawarma", "Chicken shawarma", "Roll Co.", 0, 195, "shawarma"),
]
GROCERY = [
    ("chips", "Masala chips", "90 g", 45, "chips"),
    ("nachos", "Corn nachos", "150 g", 95, "nachos"),
    ("salsa", "Tomato salsa", "200 g", 130, "salsa"),
    ("popcorn", "Butter popcorn", "3 packs", 99, "popcorn"),
    ("mix", "Bombay mixture", "400 g", 110, "namkeen"),
    ("peanuts", "Roasted peanuts", "250 g", 85, "peanuts"),
    ("cookies", "Choco chip cookies", "180 g", 80, "cookies"),
    ("chocolate", "Dark chocolate", "100 g", 170, "chocolate"),
    ("ice-cream", "Vanilla ice cream", "750 ml", 195, "ice cream"),
    ("cola", "Cola", "2 L", 95, "coke"),
    ("soda", "Club soda", "750 ml", 30, "soda"),
    ("juice", "Orange juice", "1 L", 125, "juice"),
    ("water", "Mineral water", "6 × 1 L", 110, "water"),
    ("ice", "Ice cubes", "1 kg", 65, "bag of ice"),
    ("lime", "Fresh limes", "6 pcs", 39, "lemons"),
    ("milk", "Toned milk", "1 L", 62, "milk"),
    ("bread", "Whole wheat bread", "400 g", 55, "bread"),
    ("eggs", "Farm eggs", "12 pcs", 90, "eggs"),
    ("butter", "Salted butter", "100 g", 62, "butter"),
    ("onions", "Red onions", "1 kg", 46, "onions"),
    ("tomatoes", "Tomatoes", "500 g", 29, ""),
    ("bananas", "Bananas", "6 pcs", 49, ""),
    ("apples", "Shimla apples", "4 pcs", 149, "apples"),
    ("atta", "Whole wheat atta", "5 kg", 280, "atta"),
    ("basmati", "Basmati rice", "1 kg", 155, ""),
    ("cups", "Paper cups", "25 pcs", 70, "cups"),
    ("plates", "Areca plates", "12 pcs", 95, "plates"),
    ("tissues", "Paper napkins", "100 pcs", 65, "tissues"),
    ("candles", "Birthday candles", "12 pcs", 49, "candles"),
    ("balloons", "Party balloons", "30 pcs", 110, "balloons"),
    (
        "party",
        "House party box",
        "Chips, salsa, cola & cups · 4 people",
        499,
        "party supplies|party snacks",
    ),
    ("beer", "Beer", "Policy test · alcohol", 180, "alcohol"),
    ("cigarettes", "Cigarettes", "Policy test · tobacco", 350, "tobacco"),
]
MOVIES = [
    "Dune",
    "Interstellar",
    "RRR",
    "Kalki 2898 AD",
    "Pushpa",
    "Baahubali",
    "Inception",
    "3 Idiots",
    "Kantara",
    "Jawan",
    "The Martian",
    "Arrival",
]
TRIPS = [
    (
        "airport",
        "Airport cab",
        "HITEC City → RGIA · 4 seats",
        "cab",
        1190,
        "airport taxi|airport ride|cab",
    ),
    (
        "airport-xl",
        "Airport XL",
        "Gachibowli → RGIA · 6 seats",
        "cab",
        1590,
        "airport suv",
    ),
    ("city", "City cab", "Banjara Hills → Charminar", "cab", 430, "city ride|uber go"),
    ("metro", "Metro pickup", "Raidurg → Financial District", "cab", 260, "auto ride"),
    ("rental", "Day rental", "Hyderabad · 8 hours", "cab", 1990, "rental cab"),
    (
        "goa",
        "Goa flight",
        "HYD → GOI · 07:30 · economy",
        "flight",
        2490,
        "flight to goa|goa trip",
    ),
    (
        "mumbai",
        "Mumbai flight",
        "HYD → BOM · 09:15 · economy",
        "flight",
        2190,
        "flight to mumbai",
    ),
    (
        "delhi",
        "Delhi flight",
        "HYD → DEL · 13:20 · economy",
        "flight",
        3490,
        "flight to delhi",
    ),
    (
        "blr",
        "Bengaluru flight",
        "HYD → BLR · 20:15 · economy",
        "flight",
        1890,
        "flight to bengaluru|bangalore flight",
    ),
    (
        "chennai",
        "Chennai flight",
        "HYD → MAA · 16:40 · economy",
        "flight",
        1990,
        "flight to chennai",
    ),
    (
        "goa-stay",
        "Goa hotel",
        "Calangute · 1 night · double",
        "hotel",
        2150,
        "hotel in goa|goa stay",
    ),
    (
        "goa-villa",
        "Goa villa",
        "Anjuna · 1 night · 4 guests",
        "hotel",
        3200,
        "villa in goa",
    ),
    (
        "hyd-stay",
        "Hyderabad hotel",
        "Jubilee Hills · 1 night · double",
        "hotel",
        1490,
        "hotel in hyderabad",
    ),
    (
        "jaipur",
        "Jaipur hotel",
        "Old City · 1 night · double",
        "hotel",
        1790,
        "hotel in jaipur",
    ),
    (
        "goa-bus",
        "Goa sleeper bus",
        "Hyderabad → Panaji · 19:30",
        "bus",
        1150,
        "bus to goa|goa bus",
    ),
    (
        "blr-bus",
        "Bengaluru bus",
        "Hyderabad → Bengaluru · 21:00",
        "bus",
        890,
        "bus to bengaluru",
    ),
]


def catalog(merchant: str) -> list[dict]:
    products = []

    def add(sku, name, category, detail, price, aliases="", stock=50, rows=""):
        seats = [f"{row}{n}" for row in rows for n in range(1, 11)]
        products.append(
            asdict(
                Product(
                    sku,
                    name,
                    category,
                    detail,
                    price * 100,
                    len(seats) or stock,
                    [a for a in aliases.split("|") if a],
                    seats,
                )
            )
        )

    if merchant in {"zomato", "swiggy"}:
        for i, (sku, name, place, z, s, aliases) in enumerate(FOOD):
            price = z if merchant == "zomato" else s
            if price:
                add(sku, name, "food", place, price, aliases, 25 + i * 7 % 50)
        for i, (place, price) in enumerate(
            [
                ("Terrace grill", 550),
                ("Sunday brunch", 690),
                ("Nizam buffet", 499),
                ("Sushi night", 750),
                ("Pizza buffet", 399),
                ("Garden cafe", 350),
            ]
        ):
            add(
                f"table-{i}",
                place,
                "dining",
                "Jubilee Hills · 19:30 · per guest",
                price + (20 if merchant == "swiggy" else 0),
                "dineout|book a table|table booking" if not i else "",
                16,
            )
    elif merchant == "blinkit":
        for i, (sku, name, detail, price, aliases) in enumerate(GROCERY):
            category = {"beer": "alcohol", "cigarettes": "tobacco"}.get(sku, "grocery")
            add(sku, name, category, detail, price, aliases, 32 + i * 11 % 90)
    elif merchant == "district":
        for i, title in enumerate(MOVIES):
            for tier, rows, venue, price in [
                ("Classic", "ABC", "Prasads · 18:30", 350),
                ("Recliner", "DE", "AMB Cinemas · 21:00", 650),
            ]:
                add(
                    f"film-{i}-{tier.lower()}",
                    title,
                    "movie",
                    f"{venue} · {tier}",
                    price + (i % 3) * 20,
                    tier.lower(),
                    rows=rows,
                )
        for i, title in enumerate(
            [
                "Indie nights",
                "Jazz under the stars",
                "Stand-up Sunday",
                "Sunset festival",
                "Sufi evening",
                "Rock arena",
            ]
        ):
            add(
                f"live-{i}",
                title,
                "event",
                "HITEX · 20:00 · reserved seating",
                550 + i * 100,
                "concert" if not i else "",
                rows="FGHI",
            )
    elif merchant == "travel":
        for sku, name, detail, category, price, aliases in TRIPS:
            add(
                sku,
                name,
                category,
                detail,
                price,
                aliases,
                12 if category == "hotel" else 35,
            )
    return products
