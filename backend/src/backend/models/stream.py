"""Wire contract for chat input and the interactive parts of a streamed turn."""

from typing import Literal

from pydantic import BaseModel, Field

from backend.models.schemas import (
    Agent,
    Comparison,
    Line,
    Merchant,
    Order,
    OrderResult,
    Paise,
    Preview,
    Selection,
    Slug,
    Transfer,
)


class ChatTurn(Order):
    prompt: str = Field(alias="message", min_length=1, max_length=4000)
    merchant: Merchant | Literal["best"] | None = Field(None, alias="active_merchant")
    items: list[Selection] = Field(default_factory=list, alias="cart", max_length=30)
    mode: Literal["chat", "preview", "checkout"] = "chat"


class SidePanel(BaseModel):
    message: str
    participants: list[Slug]
    cart: list[Line]
    merchant: Merchant | None
    active_merchant: Merchant | Literal["best"] | None
    gross_paise: Paise
    best_quote: Comparison | None
    shares_paise: dict[Slug, Paise]
    balances: list[Transfer]
    agents: list[Agent]


class Product(BaseModel):
    sku: str
    name: str
    detail: str
    category: str
    stock: int
    price_paise: Paise
    seats: list[str]
    available_seats: list[str]


class CatalogPicker(BaseModel):
    type: Literal["catalog_picker"] = "catalog_picker"
    catalogs: dict[Merchant, list[Product]]


class SeatSelector(BaseModel):
    type: Literal["seat_selector"] = "seat_selector"
    product: Product
    selected: list[str]


class OfferComparison(BaseModel):
    type: Literal["offer_comparison"] = "offer_comparison"
    preview: Preview


class SplitEditor(BaseModel):
    type: Literal["split_editor"] = "split_editor"
    shares: dict[Slug, Paise]
    custom: bool


class ReceiptCard(BaseModel):
    type: Literal["receipt_card"] = "receipt_card"
    result: OrderResult


class Widget(BaseModel):
    merchant: Merchant
    resource: str
    title: str
    data: dict
