from datetime import date
import csv
import pytest
from rules.engine import check_label, upcoming, can_finalize_label
from rules.allergens import allergen_info, resolve_recipe_allergens
from label.builder import build_label
from costing.engine import calculate_cost
from costing.price_alert import price_alert
from rules.checklist import checklist_status

TODAY = date(2026, 12, 5)

def test_missing_fssai_is_flagged():
    flags = check_label({"product_name": "Pudi"}, TODAY)
    assert "LABEL_FSSAI_NUMBER" in {x["rule_id"] for x in flags}

def test_hing_maps_to_gluten():
    assert "wheat/gluten" in allergen_info("hing")["allergens"]

def test_groundnut_maps_to_peanut():
    assert "peanut" in allergen_info("groundnut")["allergens"]

def test_unknown_ingredient_blocks_label():
    recipe = {"product_name":"Mix", "ingredients":[{"name":"mystery leaf", "qty_g":10}], "yield_g":10, "pack_size_g":10}
    label = build_label(recipe, {}, {"id":1, "made_on":"2026-12-05"})
    flags = check_label(label, TODAY)
    assert any(x["rule_id"] == "ALLERGEN_UNKNOWN" and x["severity"] == "block" for x in flags)
    assert not can_finalize_label(label, TODAY)

def test_unknown_compound_subingredient_blocks():
    data = resolve_recipe_allergens([{"name":"hing", "qty_g":2, "sub_ingredients":["unknown carrier"]}])
    assert data["allergen_status"] == "unknown"
    assert "unknown carrier" in data["unknown_ingredients"]
    assert "wheat/gluten" in data["allergens"]

def test_ingredients_are_sorted_by_weight():
    recipe = {"product_name":"Pudi", "ingredients":[{"name":"sesame", "qty_g":20}, {"name":"groundnut", "qty_g":80}], "yield_g":100, "pack_size_g":50}
    label = build_label(recipe, {}, {"id":1})
    assert label["ingredients_desc_order"] == ["groundnut", "sesame"]

def test_weight_mismatch_blocks_label():
    recipe = {"product_name":"Pudi", "ingredients":[{"name":"sesame", "qty_g":20}, {"name":"groundnut", "qty_g":80}], "yield_g":200, "pack_size_g":50}
    label = build_label(recipe, {}, {"id":1})
    assert label["weight_check"]["within_tolerance"] is False
    assert any(x["rule_id"] == "RECIPE_YIELD_MISMATCH" for x in check_label(label, TODAY))

def test_bad_ingredient_quantity_rejected():
    with pytest.raises(ValueError):
        build_label({"ingredients":[{"name":"salt", "qty_g":0}]}, {}, {})

def test_costing_calculation():
    result = calculate_cost({"pack_size_g":100, "batch_yield_g":1000,
      "ingredients":[{"name":"groundnut", "qty_g":500, "price_per_kg":100, "as_of":"2026-12-05"}],
      "packaging_total":50, "fuel_total":20, "labour_total":30,
      "wastage_pct":10, "target_margin_pct":20, "current_price":80})
    assert result["cost_per_pack"] == 16.67
    assert result["suggested_price"] == 20.83
    assert result["ingredients_total"] == 50

def test_costing_requires_price_date():
    with pytest.raises(ValueError, match="date"):
        calculate_cost({"pack_size_g":100,"batch_yield_g":1000,"ingredients":[{"qty_g":100,"price_per_kg":100}]})

def test_invalid_costing_rejected():
    with pytest.raises(ValueError):
        calculate_cost({"pack_size_g":0,"batch_yield_g":100})

def test_upcoming_rule_notice():
    notices = upcoming({}, date(2026, 12, 5))
    assert any(x["rule_id"] == "FSSAI_2027_CHANGE_NOTICE" for x in notices)

def test_2027_notice_not_applied_early():
    flags = check_label({}, date(2026, 12, 5))
    assert "FSSAI_2027_CHANGE_NOTICE" not in {x["rule_id"] for x in flags}

def test_checklist_is_returned_and_guided_items_are_honest():
    items = checklist_status({"fssai_no":None}, {})
    assert len(items) == 5
    assert all(x["status"] in {"automated", "guided"} for x in items)
    assert items[0]["status"] == "guided"
    assert items[2]["status"] == "guided"

def test_price_alert_and_stale_price():
    result = price_alert(
      {"name":"groundnut", "price_per_kg":100, "as_of":"2026-12-05", "source":"maker"},
      as_of=TODAY,
      reference_current={"price_per_kg":118}, reference_previous={"price_per_kg":100})
    assert result["alert"] is True
    assert result["change_pct"] == 18.0
    stale = price_alert({"name":"groundnut", "price_per_kg":118, "as_of":"2026-10-01"}, as_of=TODAY)
    assert stale["price_stale"] is True

def test_nutrition_subset_has_30_or_more_entries_and_provenance():
    with open("data/ifct_subset.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) >= 30
    assert all(row["data_quality"] for row in rows)
    assert all(row["source_note"] for row in rows)

def test_legal_metrology_consumer_care_flag():
    flags = check_label({"mrp":100,"unit_sale_price":1}, TODAY)
    assert "LM_CONSUMER_CARE" in {x["rule_id"] for x in flags}


def test_ifct_mapping_register_covers_all_subset_rows():
    import csv
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    with (root / 'data' / 'ifct_subset.csv').open(newline='', encoding='utf-8') as f:
        subset = list(csv.DictReader(f))
    with (root / 'data' / 'ifct_mapping_register.csv').open(newline='', encoding='utf-8') as f:
        register = list(csv.DictReader(f))
    assert len(subset) == 31
    assert len(register) == len(subset)
    assert {r['ingredient'] for r in subset} == {r['ingredient'] for r in register}
    assert all(r['mapping_status'] == 'unverified_source_not_extracted' for r in subset)
    assert all(not r['ifct_food_code'] for r in subset)
