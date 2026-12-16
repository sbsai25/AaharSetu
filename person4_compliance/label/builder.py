"""Create a draft label from recipe, maker and batch data; never certify compliance."""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

try:
    from person4_compliance.rules.allergens import allergen_info, resolve_recipe_allergens
    from person4_compliance.rules.kb import check_additive_for_category, lookup_additive
except ModuleNotFoundError:
    from rules.allergens import allergen_info, resolve_recipe_allergens
    from rules.kb import check_additive_for_category, lookup_additive

DATA = Path(__file__).resolve().parents[1] / "data" / "ifct_subset.csv"
NUTRIENTS = ("energy_kcal", "protein_g", "carbs_g", "fat_g")
REG_5_3_NUTRIENTS = (
    "energy_kcal",
    "protein_g",
    "carbs_g",
    "total_sugars_g",
    "added_sugars_g",
    "fat_g",
    "saturated_fat_g",
    "trans_fat_g",
    "cholesterol_mg",
    "sodium_mg",
)
# FSSAI (Labelling and Display) Regulations 2020, Reg 5(3)(b) RDA baselines
FSSAI_RDA_BASELINES = {
    "energy_kcal": 2000.0,
    "fat_g": 67.0,
    "saturated_fat_g": 22.0,
    "trans_fat_g": 2.0,
    "added_sugars_g": 50.0,
    "sodium_mg": 2000.0,
}
KCAL_TO_KJ = 4.184


def convert_nutrient_units(value: float, from_unit: str, to_unit: str) -> float:
    """Convert supported nutrition units (kcal<->kJ, kg<->g<->mg<->ug) safely."""
    if value is None:
        raise ValueError("Cannot convert None value")
    src = str(from_unit).strip().lower()
    dst = str(to_unit).strip().lower()
    if src == dst:
        return float(value)
    energy_to_kj = {"kcal": KCAL_TO_KJ, "kj": 1.0}
    if src in energy_to_kj and dst in energy_to_kj:
        kj = float(value) * energy_to_kj[src]
        return round(kj / energy_to_kj[dst], 4)
    mass_to_mg = {"kg": 1_000_000.0, "g": 1_000.0, "mg": 1.0, "ug": 0.001, "mcg": 0.001}
    if src in mass_to_mg and dst in mass_to_mg:
        mg = float(value) * mass_to_mg[src]
        return round(mg / mass_to_mg[dst], 6)
    raise ValueError(f"Unsupported or incompatible nutrition unit conversion: {from_unit} -> {to_unit}")


def normalize_quantity_to_grams(item: dict) -> float:
    """Convert recipe ingredient quantity into grams (supports qty_g, qty_kg, or qty+unit)."""
    name = str(item.get("name", "")).strip() or "(unnamed)"
    if item.get("qty_g") is not None:
        raw_val, unit = item.get("qty_g"), "g"
    elif item.get("qty_kg") is not None:
        raw_val, unit = item.get("qty_kg"), "kg"
    elif item.get("qty") is not None:
        raw_val, unit = item.get("qty"), str(item.get("unit") or "g")
    else:
        raise ValueError(f"Missing ingredient quantity for {name}")
    try:
        val = float(raw_val)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid quantity for ingredient {name}")
    grams = convert_nutrient_units(val, unit, "g")
    if grams <= 0:
        raise ValueError("Every ingredient needs a name and positive qty_g")
    return round(grams, 4)


def _parse_float(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    return float(s)


def _nutrition_lookup() -> dict[str, dict]:
    lookup: dict[str, dict] = {}
    with DATA.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            lookup[row["ingredient"].strip().lower()] = row
    return lookup


def _resolve_nutrition_row(name: str, lookup: dict[str, dict]) -> dict | None:
    key = " ".join(str(name or "").strip().lower().replace("_", " ").split())
    if not key:
        return None
    if key in lookup:
        return lookup[key]
    # Use unambiguous allergen/ingredient alias canonicalization only (ambiguous aliases return canonical_name=None).
    info = allergen_info(key)
    canon = info.get("canonical_name")
    if info.get("status") == "known" and canon and canon.lower() in lookup:
        return lookup[canon.lower()]
    return None


def _nutrition_per_100g(
    ingredients: list[dict],
    total_g: float,
    yield_g: float | None = None,
    use_yield_for_nutrition: bool = False,
    serve_size_g: float | None = None,
) -> dict:
    divisor_g = float(yield_g) if (use_yield_for_nutrition and yield_g and yield_g > 0) else float(total_g)
    if divisor_g <= 0:
        return {
            "values": {},
            "reg_5_3_values": {k: None for k in REG_5_3_NUTRIENTS},
            "status": "incomplete",
            "coverage_pct": 0.0,
            "missing_ingredients": [],
            "missing_nutrients": list(REG_5_3_NUTRIENTS),
            "provenance": [],
            "applicability": {},
            "per_serve": None,
            "rda_pct_per_serve": None,
            "calculation_methodology": "invalid_total_weight",
            "data_quality_note": "Weight must be positive.",
        }

    lookup = _nutrition_lookup()
    totals = {key: 0.0 for key in REG_5_3_NUTRIENTS}
    total_kj = 0.0
    kj_missing_in_covered = False
    nutrient_missing_in_covered = {key: False for key in REG_5_3_NUTRIENTS}
    covered_raw_g = 0.0
    missing_ingredients: list[str] = []
    provenance: list[dict[str, Any]] = []
    has_non_verified_primary_pdf = False
    has_animal_fat_source = False

    for item in ingredients:
        raw_name = str(item.get("name", "")).strip()
        grams = float(item.get("qty_g", 0))
        row = _resolve_nutrition_row(raw_name, lookup)
        if not row:
            missing_ingredients.append(raw_name.lower() or "(unnamed)")
            provenance.append(
                {
                    "ingredient": raw_name,
                    "ifct_food_code": None,
                    "mapping_status": "unmapped",
                    "data_quality": "missing",
                    "verification_status": "unmapped",
                }
            )
            continue

        covered_raw_g += grams
        dq = (row.get("data_quality") or "").strip().lower()
        if dq not in {"verified_ifct_primary", "verified_ifct"}:
            has_non_verified_primary_pdf = True
        if str(row.get("cholesterol_applicable", "")).strip().lower() == "true":
            has_animal_fat_source = True

        is_fame_only = "table 12" in (row.get("table_reference") or "").lower() or "fame" in (row.get("nutrient_units") or "").lower()
        prov_entry = {
            "ingredient": raw_name,
            "matched_entry": row["ingredient"],
            "ifct_food_code": row.get("ifct_food_code") or None,
            "ifct_food_name": row.get("ifct_food_name") or None,
            "ifct_page": row.get("ifct_page") or None,
            "table_reference": row.get("table_reference") or None,
            "value_classification": row.get("value_classification") or None,
            "is_approximation": str(row.get("is_approximation") or "").strip().lower() == "true",
            "mapping_status": row.get("mapping_status") or None,
            "data_quality": dq or "unknown",
            "carbohydrates_basis": "IFCT 2017 Table 1 CHOAVLDF (by difference, excl. TDF)",
        }
        if is_fame_only:
            prov_entry["table12_tsfa_pct_fame"] = _parse_float(row.get("table12_tsfa_pct_fame"))
            prov_entry["table12_elaidic_trans_pct_fame"] = _parse_float(row.get("table12_elaidic_trans_pct_fame"))
        provenance.append(prov_entry)

        kj_val = _parse_float(row.get("energy_kj"))
        if kj_val is None:
            kj_missing_in_covered = True
        else:
            total_kj += kj_val * grams / 100.0

        for key in REG_5_3_NUTRIENTS:
            # Never interpret IFCT Table 12 (% FAME) percentages as native grams per 100g edible food.
            if is_fame_only and key in {"saturated_fat_g", "trans_fat_g"}:
                val = None
            else:
                val = _parse_float(row.get(key))
            if val is None:
                nutrient_missing_in_covered[key] = True
            else:
                totals[key] += val * grams / 100.0

    # `numeric_values` holds covered-ingredient estimates ONLY when all covered rows carry non-blank values;
    # `reg_5_3_values` requires 100% ingredient weight coverage AND 100% non-blank nutrient values.
    reg_5_3_values: dict[str, float | None] = {}
    numeric_values: dict[str, float] = {}
    missing_nutrients: list[str] = []
    for key in REG_5_3_NUTRIENTS:
        if covered_raw_g > 0 and not nutrient_missing_in_covered[key]:
            computed = round(totals[key] * 100.0 / divisor_g, 2)
            numeric_values[key] = computed
        if missing_ingredients or nutrient_missing_in_covered[key]:
            reg_5_3_values[key] = None
            missing_nutrients.append(key)
        else:
            reg_5_3_values[key] = numeric_values[key]

    if covered_raw_g > 0 and not kj_missing_in_covered:
        numeric_values["energy_kj"] = round(total_kj * 100.0 / divisor_g, 1)
    elif "energy_kcal" in numeric_values:
        numeric_values["energy_kj"] = round(convert_nutrient_units(numeric_values["energy_kcal"], "kcal", "kj"), 1)

    core_missing = any(nutrient_missing_in_covered[k] for k in NUTRIENTS)
    if covered_raw_g == 0 or core_missing or missing_ingredients:
        status = "incomplete"
    elif has_non_verified_primary_pdf:
        status = "provisional"
    elif missing_nutrients:
        status = "verified_ifct_partial_reg_5_3"
    else:
        status = "complete"

    if covered_raw_g == 0 or core_missing:
        panel_summary_status = "unavailable"
        verification_status = "unavailable"
    elif status == "incomplete" or missing_nutrients:
        panel_summary_status = "partial"
        verification_status = "partial_secondary_or_proxy_unverified"
    elif status == "provisional":
        panel_summary_status = "complete_unverified"
        verification_status = "unverified_secondary_or_proxy"
    else:
        panel_summary_status = "verified_complete"
        verification_status = "verified_ifct_complete"

    fat_pct = reg_5_3_values.get("fat_g")
    applicability = {
        "saturated_fat_required_gt_0_5_pct": (fat_pct > 0.5) if fat_pct is not None else "unknown",
        "trans_fat_required_gt_0_5_pct": (fat_pct > 0.5) if fat_pct is not None else "unknown",
        "cholesterol_applicable": has_animal_fat_source and ((fat_pct > 0.5) if fat_pct is not None else True),
        "basis": "FSS (Labelling and Display) Regulations 2020 Reg 5(3) & Amendment 9 Sep 2022 (>0.5% fat threshold)",
    }

    per_serve = None
    rda_pct_per_serve = None
    if serve_size_g is not None and serve_size_g > 0:
        # Compute directly from unrounded totals / divisor_g * serve_size_g to prevent double-rounding drift.
        per_serve = {
            k: (round(totals[k] / divisor_g * float(serve_size_g), 2) if reg_5_3_values.get(k) is not None else None)
            for k in REG_5_3_NUTRIENTS
        }
        rda_pct_per_serve = {
            k: (round(per_serve[k] * 100.0 / rda, 1) if per_serve.get(k) is not None else None)
            for k, rda in FSSAI_RDA_BASELINES.items()
        }

    method = (
        "yield_adjusted_raw_ifct_summation_per_100g"
        if (use_yield_for_nutrition and yield_g and yield_g > 0)
        else "raw_ingredient_ifct_summation_per_100g"
    )

    return {
        "values": numeric_values,
        "reg_5_3_values": reg_5_3_values,
        "status": status,
        "panel_summary_status": panel_summary_status,
        "verification_status": verification_status,
        "is_fully_verified": status == "complete",
        "coverage_pct": round(covered_raw_g / max(total_g, 1e-9) * 100, 1),
        "missing_ingredients": sorted(set(missing_ingredients)),
        "missing_nutrients": missing_nutrients,
        "provenance": provenance,
        "applicability": applicability,
        "per_serve": per_serve,
        "rda_pct_per_serve": rda_pct_per_serve,
        "calculation_methodology": method,
        "carbohydrates_basis": "IFCT 2017 Table 1 CHOAVLDF (by difference); Table 6 Available CHO differs",
        "data_quality_note": (
            "Ingredient-level nutrition estimate combining primary ICMR-NIN IFCT 2017 Tables 1/5/6/7 entries with "
            "proxies/unverified items where applicable. Table 12 % FAME values are never added as g/100g, and missing values remain None (never 0)."
        ) if lookup else "Nutrition values are not included in this prototype, so no estimate is shown.",
    }


def evaluate_recipe_additives(
    ingredients: list[dict],
    allergen_data: dict[str, Any],
    fcs_code: str | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Evaluate all represented/detected additives fail-closed via check_additive_for_category."""
    candidates: list[str] = list(allergen_data.get("additives_detected") or [])
    ins_pattern = re.compile(r"^(?:ins|e)[\s\-]*\d+[a-z0-9()]*$", re.IGNORECASE)

    for item in ingredients:
        if item.get("ins_number"):
            candidates.append(str(item["ins_number"]).strip())
        names = [str(item.get("name", "")).strip()] + [
            str(s.get("name", "") if isinstance(s, dict) else s).strip()
            for s in (item.get("sub_ingredients") or [])
        ]
        for nm in names:
            if not nm:
                continue
            if ins_pattern.match(nm) or lookup_additive(nm).get("status") == "known":
                candidates.append(nm)

    assessments: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    target_fcs = str(fcs_code or "").strip()
    for raw in candidates:
        res = check_additive_for_category(raw, target_fcs)
        dedupe_key = str(res.get("ins_number") or raw).strip().lower()
        if dedupe_key in seen_keys:
            continue
        seen_keys.add(dedupe_key)
        res["detected_as"] = raw
        assessments.append(res)

    has_block = any(a.get("prohibited") or a.get("status") == "unknown_additive" for a in assessments)
    return assessments, has_block


def build_label(recipe: dict, maker: dict, batch: dict, extra: dict | None = None) -> dict:
    extra = extra or {}
    ingredients = recipe.get("ingredients") or []
    if not ingredients:
        raise ValueError("recipe.ingredients must contain at least one ingredient")
    cleaned = []
    for item in ingredients:
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError("Every ingredient needs a name and positive qty_g")
        qty = normalize_quantity_to_grams(item)
        cleaned.append({**item, "name": name, "qty_g": qty})

    ordered = sorted(cleaned, key=lambda x: x["qty_g"], reverse=True)
    allergen_data = resolve_recipe_allergens(cleaned)
    yield_g = float(recipe.get("yield_g") or 0)
    ingredient_total_g = sum(x["qty_g"] for x in cleaned)
    tolerance_pct = float(extra.get("yield_tolerance_pct", 10))
    if tolerance_pct < 0 or tolerance_pct > 100:
        raise ValueError("yield_tolerance_pct must be between 0 and 100")
    deviation_pct = abs(ingredient_total_g - yield_g) / yield_g * 100 if yield_g > 0 else None
    weight_check = {
        "ingredient_total_g": round(ingredient_total_g, 2),
        "yield_g": round(yield_g, 2),
        "deviation_pct": round(deviation_pct, 2) if deviation_pct is not None else None,
        "tolerance_pct": tolerance_pct,
        "within_tolerance": deviation_pct is not None and deviation_pct <= tolerance_pct,
    }

    serve_size_g = extra.get("serve_size_g", recipe.get("serve_size_g"))
    nutrition = _nutrition_per_100g(
        cleaned,
        ingredient_total_g,
        yield_g=yield_g,
        use_yield_for_nutrition=bool(extra.get("use_yield_for_nutrition", recipe.get("use_yield_for_nutrition", False))),
        serve_size_g=float(serve_size_g) if serve_size_g is not None else None,
    )
    fcs_code = extra.get("fcs_code", recipe.get("fcs_code"))
    additive_assessments, has_additive_block = evaluate_recipe_additives(cleaned, allergen_data, fcs_code=fcs_code)
    allergens = allergen_data["allergens"]
    allergen_line = ["Contains: " + ", ".join(allergens)] if allergens else []
    net_qty = recipe.get("pack_size_g")
    can_finalize_flag = allergen_data["can_finalize"] and weight_check["within_tolerance"] and not has_additive_block
    label = {
        "product_name": recipe.get("product_name", ""),
        "fcs_code_used": fcs_code,
        "ingredients_desc_order": [x["name"] for x in ordered],
        "ingredient_weights_g": {x["name"]: x["qty_g"] for x in cleaned},
        "ingredients_declaration": ", ".join(
            x["name"]
            + (
                " (" + ", ".join(str(y.get("name")) if isinstance(y, dict) else str(y) for y in (x.get("sub_ingredients") or [])) + ")"
                if x.get("sub_ingredients")
                else ""
            )
            for x in ordered
        ),
        "allergens": allergen_line,
        "allergens_detected": allergens,
        "allergen_status": allergen_data["allergen_status"],
        "unknown_ingredients": allergen_data["unknown_ingredients"],
        "ambiguous_ingredients": allergen_data.get("ambiguous_ingredients", []),
        "cross_contact_warnings": allergen_data.get("cross_contact_warnings", []),
        "additives_detected": allergen_data.get("additives_detected", []),
        "additive_assessments": additive_assessments,
        "has_additive_block": has_additive_block,
        "can_finalize": can_finalize_flag,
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
        "nutrition_reg_5_3_per_100g": nutrition["reg_5_3_values"],
        "nutrition_per_serve": nutrition["per_serve"],
        "nutrition_rda_pct_per_serve": nutrition["rda_pct_per_serve"],
        "nutrition_applicability": nutrition["applicability"],
        "nutrition_calculation_methodology": nutrition["calculation_methodology"],
        "nutrition_carbohydrates_basis": nutrition["carbohydrates_basis"],
        "nutrition_provenance": nutrition["provenance"],
        "nutrition_status": nutrition["status"],
        "nutrition_panel_summary_status": nutrition["panel_summary_status"],
        "nutrition_verification_status": nutrition["verification_status"],
        "nutrition_is_fully_verified": nutrition["is_fully_verified"],
        "nutrition_coverage_pct": nutrition["coverage_pct"],
        "nutrition_missing_ingredients": nutrition["missing_ingredients"],
        "nutrition_missing_nutrients": nutrition["missing_nutrients"],
        "nutrition_is_estimated": not nutrition["is_fully_verified"],
        "nutrition_note": nutrition["data_quality_note"],
        "weight_check": weight_check,
        "label_status": "draft_blocked" if not can_finalize_flag else "draft_requires_rule_check",
    }
    return label
