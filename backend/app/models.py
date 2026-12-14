"""Database tables. Field meanings are documented in contracts/schemas.md."""
from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BatchStatus(str, Enum):
    active = "active"
    recalled = "recalled"
    void = "void"


class Channel(str, Enum):
    ondc = "ondc"
    whatsapp = "whatsapp"
    retailer = "retailer"
    fair = "fair"


class PriceSource(str, Enum):
    maker = "maker"
    reference = "reference"


class MessageStatus(str, Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"


class ApprovalKind(str, Enum):
    submission = "submission"
    label = "label"
    price = "price"
    listing = "listing"
    recall = "recall"


class ApprovalStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    changed = "changed"
    cancelled = "cancelled"


class Maker(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    handle: str = Field(index=True, unique=True)  # the X-Demo-User value
    name: str
    language: str = "kn"
    district: str
    phone: str
    address: str
    fssai_no: Optional[str] = None


class Product(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    maker_id: int = Field(foreign_key="maker.id", index=True)
    name: str
    name_kn: str
    code_prefix: str  # first letters of every batch code, e.g. "CP"
    category: str
    pack_size_g: int
    current_price: float  # what she sells one pack for today, in rupees
    shelf_life_days: int
    shelf_life_basis: str = "category_default"  # or "lab_tested"
    costing_inputs: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class Recipe(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("product_id", "version"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: int = Field(foreign_key="product.id", index=True)
    version: int
    ingredients: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    yield_g: int
    confirmed: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class IngredientPrice(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    maker_id: int = Field(foreign_key="maker.id", index=True)
    name: str = Field(index=True)
    price_per_kg: float
    source: PriceSource = PriceSource.maker
    as_of: date


class Batch(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("product_id", "batch_no"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: int = Field(foreign_key="product.id", index=True)
    batch_no: int  # assigned by the system, never spoken
    code: str = Field(index=True, unique=True)  # printed on the sticker and in the QR link
    made_on: date
    packs: int
    best_before: date
    status: BatchStatus = BatchStatus.active
    void_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class Order(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    batch_id: int = Field(foreign_key="batch.id", index=True)
    buyer_name: str
    buyer_phone: Optional[str] = None
    channel: Channel
    packs: int = 1
    ordered_on: date


class OutboxMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    idempotency_key: str = Field(index=True, unique=True)  # never send the same key twice
    batch_id: Optional[int] = Field(default=None, foreign_key="batch.id", index=True)
    channel: Channel = Channel.whatsapp
    to_name: str
    to_phone: Optional[str] = None
    text: str
    status: MessageStatus = MessageStatus.pending
    attempts: int = 0
    last_error: Optional[str] = None  # e.g. "400: This number is not on WhatsApp."
    created_at: datetime = Field(default_factory=utcnow)
    sent_at: Optional[datetime] = None


class AgentCase(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    maker_id: int = Field(foreign_key="maker.id", index=True, unique=True)
    state: str = "ONBOARDING"
    plan: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    pending_approval_id: Optional[int] = None
    history: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    inputs: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))  # what she told the agent, e.g. {"packs": 24}
    retries: int = 0
    updated_at: datetime = Field(default_factory=utcnow)


class Approval(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(foreign_key="agentcase.id", index=True)
    kind: ApprovalKind
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    status: ApprovalStatus = ApprovalStatus.pending
    created_at: datetime = Field(default_factory=utcnow)
    decided_at: Optional[datetime] = None


class AiAnswer(SQLModel, table=True):
    """A saved Gemini answer, so the same question is never paid for twice (bridge.ai_memory).

    key = hash of which call it was (extract | clarify | correct) and its exact inputs. Kept by
    /dev/reset on purpose: saved answers aren't demo data, and a rehearsal after a reset reuses them.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    kind: str  # extract | clarify | correct
    heard: str = ""  # what she said, shortened, so a person reading the table knows what this is
    result: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    reused: int = 0  # times this answer was served instead of calling Gemini
    created_at: datetime = Field(default_factory=utcnow)
    last_used_at: Optional[datetime] = None


class VoiceTurn(SQLModel, table=True):
    """One step of a recipe conversation, saved like a chat history (GET /voice/history)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    maker_id: int = Field(foreign_key="maker.id", index=True)
    talk_no: int  # which conversation: each POST /voice/recipe starts a new one
    step: str  # start | answer | edit | confirm
    heard: str = ""  # what she said (transcript), if anything
    agent_state: str = ""  # the agent's state after this step
    agent_said: str = ""  # the Kannada reply / read-back
    questions_kn: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    ai_calls: int = 0  # Gemini calls made in this step
    ai_reused: int = 0  # answers served from AiAnswer instead
    at: datetime = Field(default_factory=utcnow)
