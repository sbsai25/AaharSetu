"""Shared objects that are not database tables (see contracts/schemas.md).

P2 and P4 import these so every module speaks the same shapes.
"""
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

AllergenStatus = Literal["known", "unknown", "confirmed"]
Severity = Literal["error", "warning", "info", "upcoming"]


class Ingredient(BaseModel):
    name: str
    name_kn: str = ""
    qty_g: Optional[float] = None  # None = she didn't say -> ask, never guess
    sub_ingredients: list[str] = []
    confidence: float = Field(1.0, ge=0, le=1)
    allergen_status: Optional[AllergenStatus] = None  # None = not checked yet


class RuleFlag(BaseModel):
    rule_id: str
    severity: Severity
    message_en: str
    message_kn: str = ""
    citation: str
    effective_from: date
    suggested_fix: str = ""
    rule_pack_version: str = ""


class Label(BaseModel):
    # P4's label carries more fields than these (ingredient weights, unit, detected allergens...).
    # They are kept, so P4's rules see the whole label when it is checked. Label is never a request body.
    model_config = ConfigDict(extra="allow")

    product_name: str
    ingredients_desc_order: list[str]
    allergens: list[str]
    veg_mark: bool
    net_qty: str
    batch_no: Optional[str] = None
    mfg_date: Optional[date] = None
    best_before: Optional[date] = None
    mrp: Optional[float] = None
    unit_sale_price: Optional[str] = None
    fssai_no: Optional[str] = None
    packer_address: str
    nutrition_per_100g: dict = {}
    # P4 validation metadata is retained so the real rules engine can enforce blocks.
    unknown_ingredients: list[str] = []
    allergen_status: Optional[Literal["known", "unknown"]] = None
    nutrition_status: Optional[str] = None
    nutrition_coverage_pct: Optional[float] = None
    weight_check: dict = {}
    can_finalize: bool = False
    flags: list[RuleFlag] = []


class CostBreakdown(BaseModel):
    ingredients: float
    packaging: float
    fuel: float
    labour: float
    wastage_pct: float
    cost_per_pack: float
    suggested_price: float
    current_price: float
    price_dates: dict[str, date] = {}
    stale_prices: list[str] = []


class ChecklistItem(BaseModel):
    key: str
    title_en: str
    title_kn: str = ""
    mode: Literal["automated", "guided"]
    done: bool = False
    note: str = ""


class AllergenInfo(BaseModel):
    """What P4's allergens.lookup returns for one ingredient name."""
    status: Literal["known", "unknown"]  # "unknown" = not in the allergen list -> the label is blocked
    allergens: list[str] = []  # e.g. ["gluten (wheat)"]; empty = known to have none


class Action(BaseModel):
    """What P2's state_machine.next_action says the agent should do next. The backend runs it.

    `tool` is one of the names in contracts/schemas.md section 3 (plan, check_recipe, ...).
    """
    tool: str
    args: dict = {}
    note: str = ""


# ---- request / response bodies for the HTTP API ----

class RecipeIn(BaseModel):
    ingredients: list[Ingredient]
    yield_g: int = Field(gt=0)


class PriceIn(BaseModel):
    price_per_kg: float = Field(gt=0)


class BatchIn(BaseModel):
    product_id: int
    packs: int = Field(gt=0)
    made_on: Optional[date] = None  # default: today
    confirm_duplicate: bool = False  # set true after she says "yes, this is a new batch"


class VoidIn(BaseModel):
    reason: str = Field(min_length=3)


class RecallIn(BaseModel):
    reason: str = Field(min_length=3)  # in her words, e.g. "ಹುಳು ಬಂದಿದೆ" / "insects found"


class AgentInput(BaseModel):
    """Something she told the agent (by voice, turned into a number by P2, or typed). Only these keys exist."""
    packs: Optional[int] = Field(None, gt=0)  # packs in the batch she just made


class DecisionIn(BaseModel):
    """Her answer on an approval card. `changed` = approved with her edits in `payload`."""
    decision: Literal["approved", "changed", "cancelled"]
    payload: Optional[dict] = None


class PublicBatch(BaseModel):
    """What anyone who scans the QR sees. Never includes buyer data."""
    code: str
    batch_no: int
    product_name: str
    product_name_kn: str
    maker_name: str
    district: str
    fssai_no: Optional[str]
    made_on: date
    best_before: date
    status: str
    message_en: str
    message_kn: str


class BuyerGroup(BaseModel):
    channel: str
    orders: int
    packs: int
    buyers: list[dict]


class RecallBuyers(BaseModel):
    batch_id: int
    code: str
    total_recorded_orders: int
    reachable_by_phone: int
    by_channel: list[BuyerGroup]
    note: str


class RecallMessage(BaseModel):
    id: int
    to_name: str
    to_phone: Optional[str]
    status: str  # pending | sent | failed
    attempts: int
    last_error: Optional[str] = None


class RecallStatus(BaseModel):
    """What the recall screen shows: one line per message, plus the buyers no message can reach."""
    batch_id: int
    code: str
    batch_status: str
    counts: dict[str, int]  # {"pending": n, "sent": n, "failed": n}
    messages: list[RecallMessage]
    not_reachable: list[dict]  # buyers with no phone, e.g. walk-in buyers at the fair
    note: str
