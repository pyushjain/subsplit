"""Wire contract for chat input and the interactive parts of a streamed turn."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from backend.models.schemas import (
    Agent,
    Comparison,
    Input,
    Line,
    Merchant,
    Order,
    OrderResult,
    Paise,
    Preview,
    Selection,
    Sku,
    Slug,
    Transfer,
)


class Portion(Input):
    owners: list[Slug] = Field(min_length=1, max_length=4)
    units: Paise
    item: str = Field(default="", max_length=120)


class SplitPlan(Input):
    basis: Literal["amount", "percentage", "item"]
    portions: list[Portion] = Field(min_length=1, max_length=30)
    remaining: bool = False


class SplitEdit(Input):
    kind: Literal["split"]
    plan: SplitPlan | None = None
    instruction: str = Field(default="", max_length=4000)


class FollowUp(Input):
    """A short-lived draft, scoped to one conversation in the browser."""

    kind: Literal["bill", "catalog", "split_bill"]
    message: str = Field(min_length=1, max_length=4000)
    question: str = Field(max_length=600)
    participants: list[Slug] = Field(min_length=1, max_length=4)
    merchant: Merchant | Literal["best"] | None = None
    quantity: int | None = Field(None, gt=0, le=999)
    options: list[Sku] = Field(default_factory=list, max_length=30)

    @field_validator("participants", "options")
    @classmethod
    def distinct(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Duplicate draft entries")
        return values


class ChatTurn(Order):
    prompt: str = Field(alias="message", min_length=1, max_length=4000)
    merchant: Merchant | Literal["best"] | None = Field(None, alias="active_merchant")
    items: list[Selection] = Field(default_factory=list, alias="cart", max_length=30)
    mode: Literal["chat", "preview", "checkout"] = "chat"
    context: FollowUp | SplitEdit | None = None


class ShowOption(BaseModel):
    sku: str
    name: str
    detail: str
    price_paise: Paise


class SidePanel(BaseModel):
    shows: list[ShowOption] = Field(default_factory=list)
    split_plan: SplitPlan | None = None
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
    follow_up: FollowUp | None = None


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
