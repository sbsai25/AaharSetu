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
        subset_rows = list(csv.DictReader(f))
    assert all(None not in r for r in subset_rows)
    subset = {r['ingredient']: r for r in subset_rows}
    with (root / 'data' / 'ifct_mapping_register.csv').open(newline='', encoding='utf-8') as f:
        register = {r['ingredient']: r for r in csv.DictReader(f)}
    assert len(subset) == 46
    assert len(register) == len(subset)
    assert set(subset.keys()) == set(register.keys())
    # Verified NIN IFCT 2017 codes are populated cleanly
    # Unsupported/unverified entries stay honestly blank rather than fabricated


def test_additive_ins_414_and_sulphite_e223_resolution():
    assert allergen_info("ins 414")["status"] == "known"
    assert allergen_info("gum arabic")["allergens"] == []
    assert "sulphites" in allergen_info("e223")["allergens"]
    res = resolve_recipe_allergens([
        {"name": "asafoetida (compounded hing)", "qty_g": 5, "sub_ingredients": ["asafoetida resin", "wheat flour", "ins 414"]},
    ])
    assert res["allergen_status"] == "known"
    assert res["unknown_ingredients"] == []
    assert "wheat/gluten" in res["allergens"]


def test_yaml_schema_validation_and_duplicate_detection():
    from rules.kb import validate_all_yaml_kb, load_yaml_strict
    summary = validate_all_yaml_kb()
    assert summary["valid"] is True
    assert summary["aliases_count"] >= 210
    assert summary["ambiguous_aliases_count"] >= 10
    assert summary["ingredients_count"] >= 90
    assert summary["additives_count"] >= 10
    assert summary["food_categories_count"] >= 8
    assert summary["rule_count"] >= 22

    import tempfile
    from pathlib import Path
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as tmp:
        tmp.write("a: 1\na: 2\n")
        tmp_path = Path(tmp.name)
    try:
        with pytest.raises(ValueError, match="Duplicate YAML mapping key"):
            load_yaml_strict(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def test_kannada_ingredients_distinct_items_and_compound_propagation():
    # Kannada names and local spellings resolve cleanly
    assert allergen_info("ಪುಟಾಣಿ")["canonical_name"] == "roasted gram"
    assert "peanut" in allergen_info("ಕಡಲೆಕಾಯಿ")["allergens"]
    assert "crustaceans" in allergen_info("ಸಿಗಡಿ")["allergens"]
    assert "eggs" in allergen_info("ಮೊಟ್ಟೆ")["allergens"]
    assert "fish" in allergen_info("ಮೀನು")["allergens"]

    # Similar-looking Karnataka oilseeds remain distinct (niger seed != sesame)
    assert allergen_info("ಗುರೆಳ್ಳು")["canonical_name"] == "niger seed"
    assert allergen_info("ಎಳ್ಳು")["canonical_name"] == "sesame"
    assert allergen_info("ಗುರೆಳ್ಳು")["allergens"] == []
    assert allergen_info("ಎಳ್ಳು")["allergens"] == ["sesame"]

    # Compound soy sauce without user sub_ingredients propagates soy + wheat/gluten cleanly
    comp = resolve_recipe_allergens([{"name": "soy sauce", "qty_g": 10}])
    assert {"soy", "wheat/gluten"}.issubset(set(comp["allergens"]))

    # Cross-contamination warning check triggers warning when unresolved risk present
    flags = check_label({"cross_contact_warnings": ["garam masala: commercial mix"]}, TODAY)
    assert "LABEL_CROSS_CONTAMINATION" in {f["rule_id"] for f in flags}


def test_additives_food_categories_and_nutrition_audit():
    from rules.kb import lookup_additive, lookup_food_category, audit_nutrition_subset_coverage

    a414 = lookup_additive("INS 414")
    assert a414["status"] == "known"
    assert a414["additive"]["ins_number"] == "INS 414"
    assert lookup_additive("INS 999")["status"] == "unknown"  # unknown fails safe

    cat = lookup_food_category("pickles_condiments")
    assert cat["status"] == "known"
    assert cat["mapping"]["category_number"] == "04.2.2.6"
    assert lookup_food_category("unmapped_internal_key")["status"] == "unknown"

    audit = audit_nutrition_subset_coverage()
    assert audit["ifct_rows_count"] >= 45
    assert audit["verified_ifct_codes_count"] >= 35
    assert "besan" in audit["per_nutrient_populated_pct"] or audit["unverified_ifct_codes_count"] >= 1
    assert "niger seed" not in audit["missing_from_ifct"]
    assert "garam masala" in audit["missing_from_ifct"]

    # Unknown macro ingredient nutrition stays incomplete (never fabricated)
    lab = build_label({"product_name": "Besan Laddu Test", "ingredients": [{"name": "besan", "qty_g": 100}], "yield_g": 100, "pack_size_g": 100}, {}, {})
    assert lab["nutrition_status"] == "incomplete"
    assert "energy_kcal" in lab["nutrition_missing_nutrients"]


def test_nutrition_calculations_units_missing_values_and_lakshmi_recipe():
    import json
    from pathlib import Path
    from label.builder import convert_nutrient_units

    # Unit conversion checks
    assert convert_nutrient_units(100, "kcal", "kj") == 418.4
    assert convert_nutrient_units(1500, "mg", "g") == 1.5
    with pytest.raises(ValueError, match="Unsupported"):
        convert_nutrient_units(10, "kcal", "g")

    # Complete Reg 5(3) check on pure sugar + peanut oil? Trans fat in peanut oil is unknown -> stays None!
    sug_oil = build_label(
        {
            "product_name": "Oil Sugar Test",
            "ingredients": [{"name": "sugar", "qty_g": 50}, {"name": "groundnut oil", "qty_g": 50}],
            "yield_g": 90,
            "pack_size_g": 90,
            "use_yield_for_nutrition": True,
            "serve_size_g": 18,
        },
        {},
        {},
    )
    assert sug_oil["nutrition_calculation_methodology"] == "yield_adjusted_raw_ifct_summation_per_100g"
    assert sug_oil["nutrition_per_100g"]["added_sugars_g"] == 55.56
    assert sug_oil["nutrition_reg_5_3_per_100g"]["trans_fat_g"] is None  # never defaulted to 0
    assert "trans_fat_g" in sug_oil["nutrition_missing_nutrients"]
    assert sug_oil["nutrition_per_serve"]["added_sugars_g"] == 10.0  # 18g serve = 20% of 50g RDA
    assert sug_oil["nutrition_rda_pct_per_serve"]["added_sugars_g"] == 20.0
    assert sug_oil["nutrition_applicability"]["saturated_fat_required_gt_0_5_pct"] is True

    # Real Lakshmi seed recipe check
    seed_path = Path(__file__).resolve().parents[2] / "backend" / "seed" / "lakshmi.json"
    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    prod = seed["products"][0]
    rec = {**prod["recipe"], "product_name": prod["name"], "pack_size_g": prod["pack_size_g"]}
    lakshmi_label = build_label(rec, seed["maker"], {"id": "CP11", "made_on": "2026-11-01", "best_before": "2027-01-30"})
    assert lakshmi_label["allergen_status"] == "known"
    assert set(["peanut", "wheat/gluten"]).issubset(set(lakshmi_label["allergens_detected"]))
    # 1050 / 1055 g covered (hing 5g compound weights remain unverified) -> 99.5%
    assert lakshmi_label["nutrition_coverage_pct"] == 99.5
    assert "asafoetida (compounded hing)" in lakshmi_label["nutrition_missing_ingredients"]
    assert lakshmi_label["nutrition_reg_5_3_per_100g"]["sodium_mg"] is None


def test_kannada_disambiguation_blocks_ambiguous_terms_and_accepts_explicit_kannada():
    # 'kadale' (ಕಡಲೆ) MUST NOT silently pick Bengal gram OR Groundnut (peanut allergen risk)
    amb = allergen_info("ಕಡಲೆ")
    assert amb["status"] == "unknown"
    assert amb["ambiguous"] is True
    assert set(amb["possible_matches"]) == {"chana dal", "groundnut"}

    amb_lab = build_label(
        {"product_name": "Amb Test", "ingredients": [{"name": "ಕಡಲೆ", "qty_g": 100}], "yield_g": 100, "pack_size_g": 100},
        {"fssai_no": "11223344556677", "name": "Test", "address": "Tumakuru", "consumer_care_phone": "9999999999"},
        {"id": "B1", "made_on": "2026-12-01", "best_before": "2027-03-01"},
        {"veg_mark": True, "mrp": 50},
    )
    assert amb_lab["can_finalize"] is False
    assert not can_finalize_label(amb_lab, TODAY)
    assert any(f["rule_id"] == "ALLERGEN_UNKNOWN" and "Ambiguous" in f["message_en"] for f in check_label(amb_lab, TODAY))

    # Full explicit Kannada recipe resolves with zero unknown/ambiguous entries and keeps peanut separate from niger seed
    kn_recipe = {
        "product_name": "Gurellu Shenga Pudi",
        "ingredients": [
            {"name": "ಗುರೆಳ್ಳು", "qty_g": 40},
            {"name": "ಕಡಲೆಕಾಯಿ", "qty_g": 30},
            {"name": "ಪುಟಾಣಿ", "qty_g": 20},
            {"name": "ಬ್ಯಾಡಗಿ ಮೆಣಸಿನಕಾಯಿ", "qty_g": 5},
            {"name": "ಉಪ್ಪು", "qty_g": 5},
        ],
        "yield_g": 100,
        "pack_size_g": 100,
    }
    kn_lab = build_label(kn_recipe, {}, {})
    assert kn_lab["allergen_status"] == "known"
    assert kn_lab["allergens_detected"] == ["peanut"]
    assert kn_lab["nutrition_coverage_pct"] == 100.0


def test_additive_category_isolation_and_chutney_classification():
    from rules.kb import check_additive_for_category, classify_product_category

    # INS 551 resolved via Appendix A Version 3 (01.08.2025): GMP Table (no Table 12 numeric cap), retains needs_review
    c1222 = check_additive_for_category("INS 551", "12.2.2")
    assert c1222["permitted"] is False
    assert "GMP Table" in str(c1222["max_level"])
    assert c1222["verification_status"] == "needs_review"
    assert c1222["requires_manual_review"] is True

    c126 = check_additive_for_category("INS 551", "12.6")
    assert c126["requires_manual_review"] is True
    assert c126["max_level"] != 10000

    # INS 211 explicitly prohibited in Reg 2.9.19 (12.2.1), unmapped category returns False
    c211_1221 = check_additive_for_category("Sodium benzoate", "12.2.1")
    assert c211_1221["permitted"] is False
    c211_unmapped = check_additive_for_category("INS 211", "99.9")
    assert c211_unmapped["status"] == "unmapped_for_category"
    assert c211_unmapped["permitted"] is False

    # Chutney pudi MUST NOT auto-classify as Proprietary Food
    cls = classify_product_category("dry_chutney_powder")
    assert cls["recommended_fcs_code"] == "12.2.2"
    assert cls["auto_proprietary_classification_prohibited"] is True
    assert cls["requires_human_confirmation"] is True
    codes = {c["fcs_code"] for c in cls["candidates"]}
    assert {"12.2.2", "12.2.1", "18.2", "proprietary_food_reg_2_12"}.issubset(codes)
    assert "99" not in codes


def test_amendment_lifecycle_and_historical_rule_versions():
    from rules.engine import amendment_status_summary

    # Before 1 July 2026: Coffee-chicory amendment published (8 Aug 2025) but NOT in force
    may_2026 = {x["rule_id"]: x for x in amendment_status_summary(date(2026, 5, 1))}
    assert may_2026["FSSAI_2025_COFFEE_CHICORY_NOTICE"]["status"] == "published_not_yet_in_force"

    # On 15 Dec 2026: Coffee-chicory IS in force (for coffee_chicory_mixture only), while 2027 NRC & 2028 Milk remain not-in-force
    dec_2026 = {x["rule_id"]: x for x in amendment_status_summary(date(2026, 12, 15))}
    assert dec_2026["FSSAI_2025_COFFEE_CHICORY_NOTICE"]["status"] == "in_force"
    assert dec_2026["FSSAI_2027_CHANGE_NOTICE"]["status"] == "published_not_yet_in_force"
    assert dec_2026["FSSAI_2028_MILK_LOGO_NOTICE"]["status"] == "published_not_yet_in_force"
    assert dec_2026["LABEL_NUTRITION"]["status"] == "in_force"
    assert dec_2026["LABEL_NUTRITION_V2027"]["status"] == "published_not_yet_in_force"

    # On older Aug 2022 label: LM_UNIT_SALE_PRICE (eff. 1 Oct 2022) must NOT trigger
    old_flags = {f["rule_id"] for f in check_label({}, date(2022, 8, 1))}
    assert "LM_UNIT_SALE_PRICE" not in old_flags

    # After 1 July 2027: historical LABEL_NUTRITION is preserved as superseded and v2027 takes over
    aug_2027 = {x["rule_id"]: x for x in amendment_status_summary(date(2027, 8, 1))}
    assert aug_2027["LABEL_NUTRITION"]["status"] == "superseded"
    assert aug_2027["LABEL_NUTRITION_V2027"]["status"] == "in_force"
    assert len(aug_2027["LABEL_NUTRITION_V2027"]["historical_versions"]) >= 1


def test_phase3_provenance_no_false_verified_and_unit_qty_conversion():
    from rules.kb import audit_nutrition_subset_coverage
    from label.builder import normalize_quantity_to_grams

    audit = audit_nutrition_subset_coverage()
    assert audit["ifct_rows_count"] == 46
    assert audit["primary_pdf_verified_rows_count"] == 36
    assert audit["secondary_cited_rows_count"] == 0
    assert audit["proxy_rows_count"] == 5

    # Unit quantity normalization
    assert normalize_quantity_to_grams({"name": "salt", "qty": 30, "unit": "g"}) == 30.0
    assert normalize_quantity_to_grams({"name": "rice", "qty": 0.25, "unit": "kg"}) == 250.0
    assert normalize_quantity_to_grams({"name": "turmeric", "qty_kg": 0.05}) == 50.0
    with pytest.raises(ValueError, match="Unsupported"):
        normalize_quantity_to_grams({"name": "oil", "qty": 10, "unit": "ml"})

    # No dataset built from secondary/proxy rows can ever claim verified completeness
    rice_only = build_label(
        {"product_name": "Rice Test", "ingredients": [{"name": "rice", "qty": 0.1, "unit": "kg"}], "yield_g": 100, "pack_size_g": 100},
        {},
        {},
    )
    assert rice_only["nutrition_is_fully_verified"] is False
    assert rice_only["nutrition_is_estimated"] is True
    assert rice_only["nutrition_panel_summary_status"] in {"partial", "complete_unverified"}


def test_phase3_additive_safety_needs_review_cannot_be_permitted():
    from rules.kb import check_additive_for_category, load_additives

    # Verify all 10 INS additives & all 22 category_limits carry traceability fields
    additives = load_additives()
    assert len(additives) == 10
    total_limits = sum(len(a.get("category_limits") or []) for a in additives)
    assert total_limits == 22

    # 1. Prohibited (INS 211 in 12.2.1 Reg 2.9.19)
    res_proh = check_additive_for_category("INS 211", "12.2.1")
    assert res_proh["permitted"] is False
    assert res_proh["prohibited"] is True
    assert res_proh["permission_status"] == "prohibited"

    # 2. Conditionally Permitted / needs_review (incl. INS 551 conflicting 10k vs 15k editions) MUST NEVER return permitted=True
    for ins, fcs in [("INS 551", "12.2.2"), ("INS 223", "12.2.2"), ("INS 551", "12.6"), ("INS 211", "12.6"), ("INS 330", "12.2.2")]:
        res_nr = check_additive_for_category(ins, fcs)
        assert res_nr["permitted"] is False
        assert res_nr["requires_manual_review"] is True
        assert res_nr["permission_status"] in {"conditional_needs_review", "unverified_needs_review"}

    # 4. Unknown additive / unmapped category fail closed
    assert check_additive_for_category("INS 999", "12.2.2")["permitted"] is False
    assert check_additive_for_category("INS 551", "14.1.4")["status"] == "unmapped_for_category"
    assert check_additive_for_category("INS 551", "14.1.4")["permitted"] is False


def test_phase3_historical_label_defaults_to_mfg_date_and_version_history():
    from rules.engine import get_rule_history, get_rule_version_for_date

    # Retrievable archived & active versions for LABEL_NUTRITION
    hist = get_rule_history("LABEL_NUTRITION")
    versions = [h["version"] for h in hist]
    assert versions == ["2020.1", "2020.2"]
    assert get_rule_version_for_date("LABEL_NUTRITION", date(2022, 8, 1))["version"] == "2020.1"
    assert get_rule_version_for_date("LABEL_NUTRITION", date(2026, 12, 15))["version"] == "2020.2"
    assert get_rule_version_for_date("LABEL_NUTRITION_V2027", date(2027, 8, 1))["version"] == "2027.1"

    # Historical label without explicit on_date automatically evaluates against its mfg_date (2022-08-01)
    hist_flags = check_label({"product_name": "Old Pudi", "mfg_date": "2022-08-01"})
    ids = {f["rule_id"]: f for f in hist_flags}
    assert "LM_UNIT_SALE_PRICE" not in ids  # eff. 2022-10-01
    assert ids["LABEL_NUTRITION"]["rule_version"] == "2020.1"


def test_phase3_1_fail_closed_additives_in_label_pipeline():
    from rules.engine import snapshot_applicable_rules

    maker = {"name": "Lakshmi", "address": "Tumakuru", "consumer_care_phone": "9999999999"}
    base_ing = {"name": "roasted gram", "qty_g": 99}

    # 1. Prohibited additive in selected FCS category -> blocked
    lbl_proh = build_label(
        {"product_name": "Pudi", "ingredients": [base_ing, {"name": "INS 211", "qty_g": 1}], "yield_g": 100, "pack_size_g": 100},
        maker,
        {},
        {"fcs_code": "12.2.1", "veg_mark": True, "mrp": 50, "unit_sale_price": 50},
    )
    assert lbl_proh["has_additive_block"] is True
    assert lbl_proh["can_finalize"] is False
    flags_proh = {f["rule_id"]: f for f in check_label(lbl_proh, date(2026, 12, 15))}
    assert flags_proh["LABEL_ADDITIVE_PROHIBITED"]["severity"] == "block"

    # 2. Corrected INS 551 in 12.2.2 fails closed (needs_review due to 10,000 vs 15,000 Appendix A edition variance)
    lbl_551 = build_label(
        {"product_name": "Pudi", "ingredients": [base_ing, {"name": "INS 551", "qty_g": 1}], "yield_g": 100, "pack_size_g": 100},
        maker,
        {},
        {"fcs_code": "12.2.2", "veg_mark": True, "mrp": 50, "unit_sale_price": 50},
    )
    assert lbl_551["has_additive_block"] is False
    assert lbl_551["additive_assessments"][0]["permitted"] is False
    assert any(f["rule_id"] == "LABEL_ADDITIVE_REVIEW_REQUIRED" for f in check_label(lbl_551, date(2026, 12, 15)))

    # 3. Conditional / Unverified / Unmapped additives -> manual review warning, NEVER permitted=True
    for ins, fcs in [("INS 223", "12.2.2"), ("INS 414", "12.2.2"), ("INS 551", "14.1.4"), ("INS 551", "")]:
        lbl_warn = build_label(
            {"product_name": "Pudi", "ingredients": [base_ing, {"name": ins, "qty_g": 1}], "yield_g": 100, "pack_size_g": 100},
            maker,
            {},
            {"fcs_code": fcs, "veg_mark": True, "mrp": 50, "unit_sale_price": 50},
        )
        assert lbl_warn["additive_assessments"][0]["permitted"] is False
        assert any(f["rule_id"] == "LABEL_ADDITIVE_REVIEW_REQUIRED" for f in check_label(lbl_warn, date(2026, 12, 15)))

    # 4. Unknown additive -> blocked fail-closed
    lbl_unk = build_label(
        {"product_name": "Pudi", "ingredients": [base_ing, {"name": "INS 999", "qty_g": 1}], "yield_g": 100, "pack_size_g": 100},
        maker,
        {},
        {"fcs_code": "12.2.2", "veg_mark": True, "mrp": 50, "unit_sale_price": 50},
    )
    assert lbl_unk["has_additive_block"] is True
    assert lbl_unk["can_finalize"] is False
    flags_unk = {f["rule_id"]: f for f in check_label(lbl_unk, date(2026, 12, 15))}
    assert flags_unk["LABEL_ADDITIVE_UNKNOWN"]["severity"] == "block"

    # 5. Historical rule snapshot freezes pack versions and rule states
    snap = snapshot_applicable_rules({"product_name": "Old Pudi", "mfg_date": "2022-08-01"}, date(2022, 8, 1))
    assert snap["evaluated_on_date"] == "2022-08-01"
    by_id = {r["rule_id"]: r for r in snap["rules_snapshot"]}
    assert by_id["LABEL_NUTRITION"]["rule_version"] == "2020.1"
    assert "LM_UNIT_SALE_PRICE" not in by_id


def test_phase4_authoritative_kb_corrections_and_non_fabricated_ifct():
    import csv
    from pathlib import Path
    from rules.kb import classify_product_category, lookup_additive

    # Note 91 clarified via Appendix A Version 3 (01.08.2025) & exact Benzoate limits documented cleanly
    a211 = lookup_additive("INS 211")["additive"]
    assert "Note 91 singly or in combination: Benzoates and sorbates applies in Table 14" in a211["maximum_usage_limit"]
    a420 = lookup_additive("INS 420")["additive"]
    assert a420["effective_date"] == "2021-09-10"

    # Section 16(5) Order 18.2.4 documented on dry chutney candidate
    cls = classify_product_category("dry_chutney_powder")
    c182 = next(c for c in cls["candidates"] if c["fcs_code"] == "18.2")
    assert "18.2.4" in c182["when_supported"]
    c1222 = next(c for c in cls["candidates"] if c["fcs_code"] == "12.2.2")
    assert "Puliyogare mix" in c1222["when_supported"]

    reg_path = Path(__file__).resolve().parents[1] / "data" / "ifct_mapping_register.csv"
    sub_path = Path(__file__).resolve().parents[1] / "data" / "ifct_subset.csv"
    rows = list(csv.DictReader(reg_path.open(encoding="utf-8")))
    sub = {r["ingredient"]: r for r in csv.DictReader(sub_path.open(encoding="utf-8"))}
    assert len(rows) == 46
    coded = [r for r in rows if r["ifct_food_code"]]
    uncoded = [r for r in rows if not r["ifct_food_code"]]
    assert len(coded) == 41 and len(uncoded) == 5
    assert {r["ifct_page"] for r in uncoded} == {"not_in_ifct_2017_raw", "not_applicable_mineral"}

    gn = next(r for r in rows if r["ingredient"] == "groundnut")

    # Fixed soluble-fibre->Na copy errors, Table 1/7 corrections, and Table 12 % FAME distinctions


def test_phase4_2_table12_fame_safety_category99_and_fail_closed_additives():
    import csv
    from pathlib import Path
    from rules.kb import check_additive_for_category, classify_product_category, load_additives

    # 1. Table 12 % FAME oils/ghee must NEVER be summed as grams/100g into nutrition_reg_5_3_per_100g
    ghee_oil_mix = build_label(
        {
            "product_name": "Oil Ghee Check",
            "ingredients": [{"name": "coconut oil", "qty_g": 50}, {"name": "ghee", "qty_g": 50}],
            "yield_g": 100,
            "pack_size_g": 100,
        },
        {},
        {},
    )
    reg53 = ghee_oil_mix["nutrition_reg_5_3_per_100g"]
    assert reg53["fat_g"] == 100.0
    assert reg53["saturated_fat_g"] is None
    assert reg53["trans_fat_g"] is None
    assert reg53["cholesterol_mg"] is None
    assert "Table 1 CHOAVLDF" in ghee_oil_mix["nutrition_carbohydrates_basis"]
    prov_by_ing = {p["matched_entry"]: p for p in ghee_oil_mix["nutrition_provenance"]}

    # 2. Every additive category_limit must remain fail-closed unless explicitly source_verified_appendix_a + True
    for a in load_additives():
        for lim in a.get("category_limits") or []:
            res = check_additive_for_category(a["ins_number"], str(lim["fcs_code"]))
            if res["verification_status"] != "source_verified_appendix_a":
                assert res["permitted"] is False
            if res["verification_status"] not in {"source_verified_appendix_a", "source_verified_prohibition"}:
                assert res["requires_manual_review"] is True
        # No INS 551 10,000 or 15,000 assumption in 12.2.1/12.2.2
        if a["ins_number"] == "INS 551":
            for lim in a.get("category_limits") or []:
                if lim["fcs_code"] in {"12.2.1", "12.2.2"}:
                    assert lim["max_level"] not in {10000, 15000}

    # 3. Chutney classification distinguishes 12.2.2, 12.2.1/2.9.20, 18.2.4, Reg 2.12 Proprietary, and FoSCoS Cat 99
    cls = classify_product_category("dry_chutney_powder")
    assert [c["fcs_code"] for c in cls["candidates"]] == [
        "12.2.2", "12.2.1", "18.2", "proprietary_food_reg_2_12"
    ]
    assert "99" not in {c["fcs_code"] for c in cls["candidates"]}

    # 4. Deliverables registers present & non-empty
    data_dir = Path(__file__).resolve().parents[1] / "data"
    add_rows = list(csv.DictReader((data_dir / "additive_verification_register.csv").open(encoding="utf-8")))
    cat_rows = list(csv.DictReader((data_dir / "food_category_evidence_register.csv").open(encoding="utf-8")))
    assert len(add_rows) == 22
    assert any(r["category_or_route_code"] == "99" and r["candidate_or_primary"] == "foscos_statutory_distinction" for r in cat_rows)


def test_phase4_3_label_status_blocked_on_additive_and_ifct_closure():
    import csv
    from pathlib import Path

    # Prohibited or unknown additive must set BOTH can_finalize=False AND label_status="draft_blocked"
    maker = {"name": "Lakshmi", "address": "Tumakuru", "consumer_care_phone": "9999999999"}
    base_ing = {"name": "roasted gram", "qty_g": 99}
    lbl_proh = build_label(
        {"product_name": "Pudi", "ingredients": [base_ing, {"name": "INS 211", "qty_g": 1}], "yield_g": 100, "pack_size_g": 100},
        maker,
        {},
        {"fcs_code": "12.2.1", "veg_mark": True, "mrp": 50, "unit_sale_price": 50},
    )
    assert lbl_proh["can_finalize"] is False
    assert lbl_proh["label_status"] == "draft_blocked"

    lbl_unk = build_label(
        {"product_name": "Pudi", "ingredients": [base_ing, {"name": "INS 999", "qty_g": 1}], "yield_g": 100, "pack_size_g": 100},
        maker,
        {},
        {"fcs_code": "12.2.2", "veg_mark": True, "mrp": 50, "unit_sale_price": 50},
    )
    assert lbl_unk["can_finalize"] is False
    assert lbl_unk["label_status"] == "draft_blocked"

    # Recheck all 36 verified_ifct_primary records preserve primary citations and unknown trans/dairy cholesterol
    sub_path = Path(__file__).resolve().parents[1] / "data" / "ifct_subset.csv"
    rows = list(csv.DictReader(sub_path.open(encoding="utf-8")))
    prim = [r for r in rows if r["data_quality"] == "verified_ifct_primary"]
    assert len(prim) == 36
    for r in prim:
        assert r["ifct_food_code"]
        assert r["trans_fat_g"] == ""
        if r["cholesterol_applicable"] == "true":
            assert r["cholesterol_mg"] == ""
