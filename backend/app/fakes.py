"""Stand-ins for P2's and P4's functions, used only until the real ones exist.

app/bridge.py calls the real function in person2_ai/ or person4_compliance/ when it is there,
and falls back to these otherwise. They are deliberately simple and say FAKE in their output,
so nobody mistakes them for real rules. They are NOT a source of regulatory facts.

One thing they keep from the real design: an ingredient that is not in the allergen table
comes back "unknown", so the unknown-ingredient block can be tested end to end.
"""
from datetime import date, timedelta
import math

from app.schemas import Action, AllergenInfo, CostBreakdown, Label, RuleFlag

FAKE = "fake@0"

# Every ingredient and sub-ingredient in Lakshmi's seed recipe, and nothing else.
_ALLERGENS: dict[str, list[str]] = {
    "roasted gram": [],
    "groundnut": ["peanut"],
    "groundnut oil": ["peanut"],
    "dry coconut (copra)": [],
    "dry red chilli (byadagi)": [],
    "jaggery": [],
    "urad dal": [],
    "tamarind": [],
    "curry leaves": [],
    "salt": [],
    "asafoetida (compounded hing)": [],
    "asafoetida resin": [],
    "wheat flour": ["gluten (wheat)"],
    "gum arabic": [],
}


# ---- P4 ----

def allergen_lookup(ingredient_name: str) -> AllergenInfo:
    found = _ALLERGENS.get(ingredient_name.strip().lower())
    if found is None:
        return AllergenInfo(status="unknown")
    return AllergenInfo(status="known", allergens=found)


def _allergens_of(ingredient: dict) -> list[str]:
    names = [ingredient["name"], *ingredient.get("sub_ingredients", [])]
    return [a for n in names for a in allergen_lookup(n).allergens]


def build_label(maker, product, recipe, batch=None) -> Label:
    ingredients = sorted(recipe.ingredients, key=lambda i: i.get("qty_g") or 0, reverse=True)
    names = []
    for i in ingredients:
        subs = i.get("sub_ingredients") or []
        names.append(f"{i['name']} ({', '.join(subs)})" if subs else i["name"])
    allergens = sorted({a for i in ingredients for a in _allergens_of(i)})
    return Label(
        product_name=product.name,
        ingredients_desc_order=names,
        allergens=allergens,
        veg_mark=True,
        net_qty=f"{product.pack_size_g} g",
        batch_no=batch.code if batch else None,
        mfg_date=batch.made_on if batch else None,
        best_before=batch.best_before if batch else None,
        mrp=product.current_price,
        unit_sale_price=f"₹{product.current_price * 100 / product.pack_size_g:.2f} per 100 g",
        fssai_no=maker.fssai_no,
        packer_address=maker.address,
        nutrition_per_100g={"basis": "not computed (fake)"},
    )


def _flag(rule_id: str, severity: str, message: str) -> RuleFlag:
    return RuleFlag(rule_id=f"FAKE-{rule_id}", severity=severity, message_en=message,
                    citation="none: fake placeholder until P4's rule pack", effective_from=date(2000, 1, 1),
                    rule_pack_version=FAKE)


def check_label(label: Label, on_date: date) -> list[RuleFlag]:
    flags = []
    if not label.fssai_no:
        flags.append(_flag("FSSAI-NO", "error", "FSSAI number missing (fake check)."))
    if label.allergens:
        flags.append(_flag("ALLERGENS", "info", f"Declares: {', '.join(label.allergens)} (fake check)."))
    return flags


def upcoming(label: Label) -> list[RuleFlag]:
    return []


def cost(product, recipe, prices, on_date: date) -> CostBreakdown:
    """Rough cost per pack from her own prices. P4's real costing replaces this."""
    ci = product.costing_inputs or {}
    mine = {p.name: p for p in prices if getattr(p.source, "value", p.source) == "maker"}
    packs_per_batch = recipe.yield_g / product.pack_size_g
    kg_per_pack = product.pack_size_g / 1000

    ingredient_cost, stale, dates = 0.0, [], {}
    for i in recipe.ingredients:
        price = mine.get(i["name"])
        if price is None:
            stale.append(i["name"])  # no price at all: ask her, same as a stale one
            continue
        ingredient_cost += (i.get("qty_g") or 0) / 1000 * price.price_per_kg
        dates[i["name"]] = price.as_of
        if price.as_of < on_date - timedelta(days=30):
            stale.append(i["name"])
    ingredients = ingredient_cost / packs_per_batch

    packaging = ci.get("packaging_per_pack", 0) + ci.get("label_and_sticker_per_pack", 0)
    fuel = ci.get("fuel_per_kg_made", 0) * kg_per_pack
    labour = ci.get("labour_hours_per_kg", 0) * ci.get("labour_rate_per_hour", 0) * kg_per_pack
    wastage = ci.get("wastage_pct", 0)
    per_pack = (ingredients + packaging + fuel + labour) * (1 + wastage / 100)
    suggested = math.ceil(per_pack * (1 + ci.get("target_margin_pct", 0) / 100) / 5) * 5

    return CostBreakdown(ingredients=round(ingredients, 2), packaging=round(packaging, 2), fuel=round(fuel, 2),
                         labour=round(labour, 2), wastage_pct=wastage, cost_per_pack=round(per_pack, 2),
                         suggested_price=float(suggested), current_price=product.current_price,
                         price_dates=dates, stale_prices=stale)


# ---- P2 ----

_NEXT_TOOL = {
    "ONBOARDING": "plan",
    "RECIPE_CAPTURED": "check_recipe",
    "RECIPE_CONFIRMED": "draft_registration",
    "REG_DRAFTED": "submit_registration",
    "REG_SUBMITTING": "submit_registration",
    "REGISTERED": "build_label",
    "LABEL_CHECKED": "cost",
    "COSTED": "log_batch",
    "BATCH_LOGGED": "draft_listing",
    "LISTING_DRAFTED": "publish_listing",
}


def next_action(case) -> Action:
    tool = _NEXT_TOOL.get(case.state, "done")
    packs = (case.inputs or {}).get("packs")
    args = {"packs": packs} if tool == "log_batch" and packs else {}  # no count -> the runner asks her
    return Action(tool=tool, args=args, note="fake state machine")


class VoiceUnavailable(Exception):
    """P2's voice code isn't there. There is deliberately no fake transcript: a made-up recipe is worse than none."""


def no_voice(*_args):
    raise VoiceUnavailable("Voice is not available: P2's code is missing or failed to import. See GET /dev/modules.")
