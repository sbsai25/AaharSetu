"""Create a draft label from recipe, maker and batch data; never certify compliance."""
from __future__ import annotations
from pathlib import Path
import csv
try:
    from person4_compliance.rules.allergens import resolve_recipe_allergens
except ModuleNotFoundError:
    from rules.allergens import resolve_recipe_allergens

DATA = Path(__file__).resolve().parents[1] / "data" / "ifct_subset.csv"
NUTRIENTS = ("energy_kcal", "protein_g", "carbs_g", "fat_g")

def _nutrition_lookup() -> dict:
    lookup = {}
    with DATA.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            lookup[row["ingredient"].strip().lower()] = row
    return lookup

def _nutrition_per_100g(ingredients: list[dict], total_g: float) -> dict:
    if total_g <= 0: return {"values": {}, "status": "incomplete", "coverage_pct": 0, "missing_ingredients": []}
    lookup = _nutrition_lookup()
    totals = {key: 0.0 for key in NUTRIENTS}
    covered_g = 0.0
    missing = []
    provisional = False
    for item in ingredients:
        name = str(item.get("name", "")).strip().lower()
        grams = float(item.get("qty_g", 0))
        row = lookup.get(name)
        if not row:
            missing.append(name or "(unnamed)")
            continue
        for key in NUTRIENTS: totals[key] += float(row[key]) * grams / 100.0
        covered_g += grams
        if row.get("data_quality", "").lower() != "verified_ifct": provisional = True
    values = {key: round(value * 100.0 / total_g, 2) for key, value in totals.items()}
    return {"values": values, "status": "incomplete" if missing else ("provisional" if provisional else "complete"),
            "coverage_pct": round(covered_g / total_g * 100, 1), "missing_ingredients": sorted(set(missing)),
            "data_quality_note": "Ingredient-level estimate; raw ingredient values do not account for cooking/process changes. Not a substitute for required validated nutrition analysis."}

def build_label(recipe: dict, maker: dict, batch: dict, extra: dict | None = None) -> dict:
    extra = extra or {}
    ingredients = recipe.get("ingredients") or []
    if not ingredients: raise ValueError("recipe.ingredients must contain at least one ingredient")
    cleaned = []
    for item in ingredients:
        name = str(item.get("name", "")).strip()
        try: qty = float(item.get("qty_g", 0))
        except (TypeError, ValueError): raise ValueError(f"Invalid qty_g for ingredient {name or '(unnamed)'}")
        if not name or qty <= 0: raise ValueError("Every ingredient needs a name and positive qty_g")
        cleaned.append({**item, "name": name, "qty_g": qty})
    ordered = sorted(cleaned, key=lambda x: x["qty_g"], reverse=True)
    allergen_data = resolve_recipe_allergens(cleaned)
    yield_g = float(recipe.get("yield_g") or 0)
    ingredient_total_g = sum(x["qty_g"] for x in cleaned)
    tolerance_pct = float(extra.get("yield_tolerance_pct", 10))
    if tolerance_pct < 0 or tolerance_pct > 100: raise ValueError("yield_tolerance_pct must be between 0 and 100")
    deviation_pct = abs(ingredient_total_g - yield_g) / yield_g * 100 if yield_g > 0 else None
    weight_check = {"ingredient_total_g": round(ingredient_total_g, 2), "yield_g": round(yield_g, 2),
                    "deviation_pct": round(deviation_pct, 2) if deviation_pct is not None else None,
                    "tolerance_pct": tolerance_pct,
                    "within_tolerance": deviation_pct is not None and deviation_pct <= tolerance_pct}
    nutrition = _nutrition_per_100g(cleaned, ingredient_total_g)
    allergens = allergen_data["allergens"]
    allergen_line = ["Contains: " + ", ".join(allergens)] if allergens else []
    net_qty = recipe.get("pack_size_g")
    label = {
        "product_name": recipe.get("product_name", ""),
        "ingredients_desc_order": [x["name"] for x in ordered],
        "ingredient_weights_g": {x["name"]: x["qty_g"] for x in cleaned},
        "ingredients_declaration": ", ".join(
            x["name"] + (" (" + ", ".join(str(y.get("name")) if isinstance(y, dict) else str(y) for y in (x.get("sub_ingredients") or [])) + ")" if x.get("sub_ingredients") else "")
            for x in ordered),
        "allergens": allergen_line,
        "allergens_detected": allergens,
        "allergen_status": allergen_data["allergen_status"],
        "unknown_ingredients": allergen_data["unknown_ingredients"],
        "can_finalize": allergen_data["can_finalize"] and weight_check["within_tolerance"],
        "veg_mark": extra.get("veg_mark"),
        "net_qty": net_qty,
        "net_qty_unit": extra.get("net_qty_unit", "g"),
        "batch_no": batch.get("id", batch.get("batch_no")),
        "mfg_date": batch.get("made_on", batch.get("mfg_date")),
        "best_before": batch.get("best_before"),
        "mrp": extra.get("mrp"),
        "unit_sale_price": extra.get("unit_sale_price"),
        "fssai_no": maker.get("fssai_no"),
        "packer_name": maker.get("name"),
        "packer_address": maker.get("address"),
        "consumer_care_phone": maker.get("consumer_care_phone"),
        "consumer_care_email": maker.get("consumer_care_email"),
        "manufacture_month_year": extra.get("manufacture_month_year"),
        "nutrition_per_100g": nutrition["values"],
        "nutrition_status": nutrition["status"],
        "nutrition_coverage_pct": nutrition["coverage_pct"],
        "nutrition_missing_ingredients": nutrition["missing_ingredients"],
        "nutrition_is_estimated": True,
        "nutrition_note": nutrition["data_quality_note"],
        "weight_check": weight_check,
        "label_status": "draft_blocked" if not allergen_data["can_finalize"] or not weight_check["within_tolerance"] else "draft_requires_rule_check",
    }
    return label
