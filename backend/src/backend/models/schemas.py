"""Public wire types. Database rows always pass through an allowlist."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Slug = Literal["you", "bobby", "priya", "arjun"]
SLUGS: tuple[Slug, ...] = ("you", "bobby", "priya", "arjun")
Language = Literal["en-IN", "hi-IN", "te-IN"]
Verdict = Literal["AUTO_APPROVED", "FLAGGED", "DISPUTED"]
Paise = Annotated[int, Field(strict=True, ge=0, le=2147483647)]
PositivePaise = Annotated[Paise, Field(gt=0)]
Category = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, min_length=1, max_length=50
    ),
]
Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.:-]{1,128}$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Mandate(Input):
    max_auto_paise: Paise
    daily_cap_paise: Paise = 500000
    blocked_categories: list[Category] = ["alcohol", "tobacco"]
    frozen: bool = False


class MandatePatch(Input):
    max_auto_paise: Paise | None = None
    daily_cap_paise: Paise | None = None
    blocked_categories: list[Category] | None = None
    frozen: bool | None = None
    is_frozen: bool | None = None
    is_shared_with_group: bool | None = None

    @model_validator(mode="after")
    def nonempty(self) -> Self:
        if not self.model_dump(exclude_none=True):
            raise ValueError("Provide a mandate or card change")
        return self


class Perk(BaseModel):
    bank_code: str
    card_code: str
    card_label: str
    remaining_cap_paise: Paise


class Room(BaseModel):
    id: UUID
    name: str
    created_at: datetime


class Agent(BaseModel):
    id: UUID
    room_id: UUID
    slug: Slug
    display_name: str
    language: Language
    ap2_mandate: Mandate
    perks: list[Perk]
    is_frozen: bool
    is_shared_with_group: bool


class Intent(Input):
    merchant: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    gross_paise: PositivePaise
    participant_slugs: list[Slug] = Field(min_length=1, max_length=4)
    category: Category
    item_notes: list[str] = Field(max_length=100)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len(set(self.participant_slugs)) != len(self.participant_slugs):
            raise ValueError("Duplicate participants")
        return self


class OrderOptions(Input):
    requested_by_slug: Slug = "you"
    participant_slugs: list[Slug] | None = Field(
        default=None, min_length=1, max_length=4
    )
    idempotency_key: Key = Field(default_factory=lambda: str(uuid4()))
    include_audio: bool = True

    @model_validator(mode="after")
    def distinct(self) -> Self:
        people = self.participant_slugs or []
        if len(set(people)) != len(people):
            raise ValueError("Duplicate participants")
        return self


Merchant = Literal["zomato", "swiggy", "blinkit", "district", "travel"]
Sku = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,60}$")]


class Selection(Input):
    sku: Sku
    quantity: int = Field(strict=True, ge=1, le=999)
    seats: list[Annotated[str, StringConstraints(pattern=r"^[A-Z][0-9]{1,2}$")]] = (
        Field(default_factory=list, max_length=40)
    )


class Line(Selection):
    name: str
    detail: str
    category: Category
    price_paise: PositivePaise

    def selection(self):
        return self.model_dump(include={"sku", "quantity", "seats"})


class Comparison(BaseModel):
    merchant: Merchant
    payer: Slug
    card_label: str
    coupon: str
    gross_paise: PositivePaise
    discount_paise: Paise
    net_paise: Paise
    blocked: str | None = None


class Purchase(BaseModel):
    category: Category
    items: list[Line]
    coupon: str
    comparisons: list[Comparison]


class Preview(BaseModel):
    participants: list[Slug]
    shares: dict[Slug, Paise]
    items: list[Line]
    comparisons: list[Comparison]
    unavailable: list[str]
    custom_shares_paise: dict[Slug, Paise] | None = None


class Order(OrderOptions):
    prompt: str = Field(min_length=1, max_length=4000)
    merchant: Merchant | Literal["best"] | None = None
    items: list[Selection] = Field(default_factory=list, max_length=30)
    max_net_paise: Paise | None = None
    custom_shares_paise: dict[Slug, Paise] | None = None

    @model_validator(mode="after")
    def cart(self) -> Self:
        if self.custom_shares_paise is not None:
            if self.participant_slugs and set(self.custom_shares_paise) != set(
                self.participant_slugs
            ):
                raise ValueError("Shares must match participants")
            self.custom_shares_paise = dict(sorted(self.custom_shares_paise.items()))
        if self.items and (
            not self.merchant
            or len({item.sku for item in self.items}) != len(self.items)
        ):
            raise ValueError("Provide a merchant and one entry per product")
        return self


class Transaction(BaseModel):
    id: UUID
    room_id: UUID
    merchant: str
    requested_by_agent_id: UUID
    payer_agent_id: UUID
    gross_paise: PositivePaise
    discount_paise: Paise
    net_paise: Paise
    purchase: Purchase | None = None
    offer_applied: str | None
    receipt_ref: str | None
    idempotency_key: Key
    status: Literal["PENDING", "PAID", "FAILED"]
    created_at: datetime


class Split(BaseModel):
    id: UUID
    transaction_id: UUID
    room_id: UUID
    agent_id: UUID
    share_paise: Paise
    is_payer: bool
    prism_verdict: Verdict
    prism_confidence: float | None = Field(ge=0, le=1)
    prism_reason: str | None
    status: Literal["PENDING", "CONFIRMED", "SETTLED"]


class Transfer(BaseModel):
    debtor: Slug
    creditor: Slug
    amount_paise: PositivePaise


class Event(BaseModel):
    transaction_id: UUID | None = None
    step_order: int
    actor: Slug
    event_type: str
    latency_ms: int
    payload: dict[str, str | int | float | bool | None]

    @field_validator("payload", mode="before")
    @classmethod
    def safe_fields(cls, payload: dict) -> dict:
        # Keep unknown fields out even for rows written outside this app.
        public = {
            "source",
            "merchant",
            "gross_paise",
            "category",
            "participants",
            "count",
            "verdict",
            "confidence",
            "reason",
            "skipped",
            "cap_before",
            "net_paise",
            "coupon",
            "discount_paise",
            "share_paise",
            "items",
            "service_charge_paise",
        }
        return {key: value for key, value in payload.items() if key in public}


class RoomState(BaseModel):
    room: Room
    agents: list[Agent]
    transactions: list[Transaction]
    splits: list[Split]
    balances: list[Transfer]
    agent_events: list[Event]


class OrderResult(BaseModel):
    status: Literal["PAID", "REFUSED"]
    reason: str | None = None
    transaction: Transaction | None = None
    splits: list[Split] = []
    balances: list[Transfer]
    agent_events: list[Event]
    audio_base64: str | None = None
    summary: str | None = None
