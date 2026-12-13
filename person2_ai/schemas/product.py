
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class RecipeIngredient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    name_kn: str = ""

    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = None

    qty_g: float | None = Field(default=None, gt=0)

    sub_ingredients: list[str] = Field(default_factory=list)

    confidence: float = Field(ge=0.0, le=1.0)

    allergen_status: Literal[
        "known", "unknown", "confirmed"
    ] = "unknown"

    requires_confirmation: bool = False


class Recipe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = ""

    ingredients: list[RecipeIngredient]

    yield_quantity: float | None = Field(default=None, gt=0)
    yield_unit: str | None = None
    yield_g: float | None = Field(default=None, gt=0)

    pack_size_g: float | None = Field(default=None, gt=0)
