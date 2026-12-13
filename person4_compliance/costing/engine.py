"""Transparent INR costing using maker-entered, dated purchase prices."""
from __future__ import annotations
from datetime import date

def _nonnegative(name: str, value) -> float:
    number = float(value or 0)
    if number < 0: raise ValueError(f"{name} cannot be negative")
    return number

def calculate_cost(cost_input: dict) -> dict:
    pack_size_g = float(cost_input.get("pack_size_g", 0))
    batch_yield_g = float(cost_input.get("batch_yield_g", 0))
    if pack_size_g <= 0 or batch_yield_g <= 0: raise ValueError("pack_size_g and batch_yield_g must be positive")
    packs_exact = batch_yield_g / pack_size_g
    if packs_exact <= 0: raise ValueError("No saleable packs can be calculated")
    ingredient_total = 0.0
    ingredient_rows = []
    for item in cost_input.get("ingredients", []):
        qty = _nonnegative("ingredient qty_g", item.get("qty_g"))
        price = _nonnegative("price_per_kg", item.get("price_per_kg"))
        if not item.get("as_of"):
            raise ValueError(f"Maker purchase price date (as_of) is required for {item.get('name', 'ingredient')}")
        line = qty / 1000 * price
        ingredient_total += line
        ingredient_rows.append({"name": item.get("name", "ingredient"), "qty_g": qty,
                                "price_per_kg": price, "as_of": str(item["as_of"]), "line_cost": round(line, 2),
                                "source": item.get("source", "maker")})
    packaging = _nonnegative("packaging_total", cost_input.get("packaging_total"))
    fuel = _nonnegative("fuel_total", cost_input.get("fuel_total"))
    labour = _nonnegative("labour_total", cost_input.get("labour_total"))
    wastage_pct = float(cost_input.get("wastage_pct", 0))
    margin_pct = float(cost_input.get("target_margin_pct", 20))
    if not 0 <= wastage_pct < 100: raise ValueError("wastage_pct must be >= 0 and < 100")
    if not 0 <= margin_pct < 100: raise ValueError("target_margin_pct must be >= 0 and < 100")
    batch_direct_cost = ingredient_total + packaging + fuel + labour
    adjusted_batch_cost = batch_direct_cost / (1 - wastage_pct / 100)
    # A fractional pack is useful for theoretical unit costing; actual batch pack count is floored.
    theoretical_cost_per_pack = adjusted_batch_cost / packs_exact
    suggested_price = theoretical_cost_per_pack / (1 - margin_pct / 100)
    packs_full = int(batch_yield_g // pack_size_g)
    result = {
        "ingredients": ingredient_rows,
        "ingredients_total": round(ingredient_total, 2),
        "packaging": round(packaging, 2), "fuel": round(fuel, 2), "labour": round(labour, 2),
        "wastage_pct": round(wastage_pct, 2), "target_margin_pct": round(margin_pct, 2),
        "batch_direct_cost": round(batch_direct_cost, 2), "batch_cost_after_wastage": round(adjusted_batch_cost, 2),
        "packs_theoretical": round(packs_exact, 3), "packs_full": packs_full,
        "cost_per_pack": round(theoretical_cost_per_pack, 2),
        "suggested_price": round(suggested_price, 2),
        "current_price": cost_input.get("current_price"), "currency": "INR",
        "price_basis": "maker-entered ingredient purchase prices; dates retained",
        "note": "Suggested price is a mathematical target only; check taxes, channel fees, competitor pricing and applicable MRP rules separately."
    }
    return result
