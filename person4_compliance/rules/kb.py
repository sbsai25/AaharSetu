"""Regulatory knowledge-base loaders and strict schema validation for P4 YAML files & nutrition tables."""
from __future__ import annotations

import csv
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any
import yaml

RULES_DIR = Path(__file__).resolve().parent
DATA_DIR = RULES_DIR.parent / "data"

REQUIRED_RULE_FIELDS = (
    "id",
    "category",
    "requirement",
    "applicability",
    "source_regulation",
    "clause",
    "effective_from",
    "verification_status",
    "last_reviewed_date",
)

REQUIRED_ADDITIVE_FIELDS = (
    "ins_number",
    "additive_name",
    "functional_class",
    "synonyms_aliases",
    "permitted_food_categories",
    "maximum_usage_limit",
    "conditions_and_restrictions",
    "applicable_regulation",
    "clause",
    "effective_date",
    "verification_status",
    "last_reviewed_date",
)

REQUIRED_FOOD_CATEGORY_FIELDS = (
    "aaharsetu_internal_category",
    "category_number",
    "official_category_name",
    "subcategory",
    "example_food_products",
    "relevant_additive_permissions",
    "applicable_standards",
    "verification_status",
    "last_reviewed_date",
)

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


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """YAML SafeLoader that raises ValueError on duplicate mapping keys."""


def _construct_unique_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError(f"Duplicate YAML mapping key detected: {key!r}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


@lru_cache(maxsize=None)  # read each file once, not on every lookup
def load_yaml_strict(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.load(handle, Loader=_UniqueKeySafeLoader)
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping at top level in {path.name}.")
    return data


def _norm(val: str | None) -> str:
    return " ".join(str(val or "").strip().lower().replace("_", " ").split())


def load_additives() -> list[dict[str, Any]]:
    data = load_yaml_strict(RULES_DIR / "additives.yaml")
    return list(data.get("additives") or [])


def lookup_additive(query: str) -> dict[str, Any]:
    q = _norm(query)
    if not q:
        return {"status": "unknown", "additive": None}
    for item in load_additives():
        candidates = {_norm(item["ins_number"]), _norm(item["additive_name"])} | {
            _norm(a) for a in (item.get("synonyms_aliases") or [])
        }
        if q in candidates:
            return {"status": "known", "additive": item}
    return {
        "status": "unknown",
        "additive": None,
        "note": "Additive/INS number not in reviewed YAML database; verify Appendix A permissions manually.",
    }


def check_additive_for_category(query: str, fcs_code: str) -> dict[str, Any]:
    """Check an additive strictly against one exact FCS category; never apply another category's limit."""
    res = lookup_additive(query)
    if res["status"] != "known":
        return {
            "status": "unknown_additive",
            "permitted": False,
            "requires_manual_review": True,
            "fcs_code": fcs_code,
            "note": res.get("note"),
        }
    additive = res["additive"]
    target = str(fcs_code or "").strip()
    for limit in additive.get("category_limits") or []:
        if str(limit.get("fcs_code", "")).strip() == target:
            raw_perm = limit.get("permitted")
            max_level = limit.get("max_level")
            ver_status = limit.get("verification_status")
            verified_permitted_statuses = {"source_verified_appendix_a"}
            prohibited = raw_perm is False
            needs_review = (
                (not prohibited and ver_status not in verified_permitted_statuses)
                or raw_perm == "conditional_needs_review"
                or str(max_level).startswith("needs_review")
            )
            strictly_permitted = (raw_perm is True) and (not needs_review)
            if prohibited:
                perm_status = "prohibited"
            elif strictly_permitted:
                perm_status = "permitted_verified"
            elif raw_perm == "conditional_needs_review":
                perm_status = "conditional_needs_review"
            else:
                perm_status = "unverified_needs_review"
            return {
                "status": "mapped",
                "ins_number": additive["ins_number"],
                "additive_name": additive["additive_name"],
                "fcs_code": target,
                "fcs_name": limit.get("fcs_name"),
                "permitted": strictly_permitted,
                "prohibited": prohibited,
                "permission_status": perm_status,
                "max_level": max_level,
                "unit": limit.get("unit"),
                "basis": limit.get("basis"),
                "effective_date": additive.get("effective_date"),
                "applicable_regulation": additive.get("applicable_regulation"),
                "verification_status": ver_status,
                "requires_manual_review": needs_review,
            }
    return {
        "status": "unmapped_for_category",
        "ins_number": additive["ins_number"],
        "additive_name": additive["additive_name"],
        "fcs_code": target,
        "permitted": False,
        "prohibited": False,
        "permission_status": "unmapped_for_category",
        "max_level": None,
        "effective_date": additive.get("effective_date"),
        "requires_manual_review": True,
        "note": (
            f"No verified Appendix A rule recorded for {additive['ins_number']} under FCS category '{target}'. "
            "Do NOT borrow a limit from another food category."
        ),
    }


def load_food_categories() -> list[dict[str, Any]]:
    data = load_yaml_strict(RULES_DIR / "food_categories.yaml")
    return list(data.get("categories") or [])


def lookup_food_category(internal_category: str) -> dict[str, Any]:
    q = _norm(internal_category)
    for item in load_food_categories():
        if _norm(item["aaharsetu_internal_category"]) == q:
            return {"status": "known", "mapping": item}
    return {
        "status": "unknown",
        "mapping": None,
        "note": "Internal product category has no verified FCS mapping; select manually on FoSCoS.",
    }


def classify_product_category(internal_category: str) -> dict[str, Any]:
    """Return official FSSAI food-category guidance requiring confirmation when classification is uncertain."""
    res = lookup_food_category(internal_category)
    if res["status"] != "known":
        return {
            "status": "unknown",
            "requires_human_confirmation": True,
            "auto_proprietary_classification_prohibited": True,
            "recommended_fcs_code": None,
            "candidates": [],
            "note": res["note"],
        }
    m = res["mapping"]
    return {
        "status": "known",
        "aaharsetu_internal_category": m["aaharsetu_internal_category"],
        "recommended_fcs_code": m["category_number"],
        "official_category_name": m["official_category_name"],
        "applicable_standards": m["applicable_standards"],
        "requires_human_confirmation": bool(m.get("requires_human_confirmation", True)),
        "auto_proprietary_classification_prohibited": bool(m.get("auto_proprietary_classification_prohibited", False)),
        "proprietary_food_risk_note": m.get("proprietary_food_risk_note", ""),
        "candidates": list(m.get("candidate_classifications") or []),
        "verification_status": m["verification_status"],
    }


def audit_nutrition_subset_coverage() -> dict[str, Any]:
    """Audit IFCT dataset coverage, verification breakdown, and Reg 5(3) completeness."""
    allergens_doc = load_yaml_strict(RULES_DIR / "allergens.yaml")
    reviewed_ingredients = set((allergens_doc.get("ingredients") or {}).keys())

    with (DATA_DIR / "ifct_subset.csv").open(newline="", encoding="utf-8") as f:
        ifct_rows = list(csv.DictReader(f))
    with (DATA_DIR / "ifct_mapping_register.csv").open(newline="", encoding="utf-8") as f:
        reg_rows = list(csv.DictReader(f))

    ifct_names = {r["ingredient"].strip().lower() for r in ifct_rows}
    missing_from_ifct = sorted(reviewed_ingredients - ifct_names)

    verified_ifct_codes_count = sum(1 for r in ifct_rows if (r.get("ifct_food_code") or "").strip())
    primary_pdf_verified_count = sum(
        1 for r in ifct_rows if (r.get("data_quality") or "").strip().lower() in {"verified_ifct_primary", "verified_ifct"}
    )
    secondary_cited_count = sum(
        1 for r in ifct_rows if (r.get("value_classification") or "").strip().lower() == "secondary_ifct_cited"
    )
    partial_ifct_count = sum(
        1 for r in ifct_rows if (r.get("value_classification") or "").strip().lower() == "partial_ifct_cited"
    )
    proxy_rows_count = sum(
        1 for r in ifct_rows if (r.get("value_classification") or "").strip().lower() in {"legacy_nin_proxy", "derived_proxy", "chemical_proxy"}
    )
    approximation_rows_count = sum(
        1 for r in ifct_rows if str(r.get("is_approximation") or "").strip().lower() == "true"
    )
    unverified_rows_count = sum(
        1 for r in ifct_rows if (r.get("mapping_status") or "").strip().lower() == "unverified_source_not_extracted"
    )
    approximate_or_proxy_count = len(ifct_rows) - sum(
        1 for r in ifct_rows if (r.get("mapping_status") or "").strip().lower() in {"exact_match", "code_matched_secondary_pending_pdf"}
    )

    per_nutrient_coverage = {}
    for k in REG_5_3_NUTRIENTS:
        populated = sum(1 for r in ifct_rows if str(r.get(k) or "").strip() != "")
        per_nutrient_coverage[k] = round(populated * 100.0 / max(len(ifct_rows), 1), 1)

    reg_5_3_complete_rows = sum(
        1 for r in ifct_rows if all(str(r.get(k) or "").strip() != "" for k in REG_5_3_NUTRIENTS)
    )

    return {
        "ifct_rows_count": len(ifct_rows),
        "register_rows_count": len(reg_rows),
        "reviewed_ingredients_count": len(reviewed_ingredients),
        "missing_from_ifct": missing_from_ifct,
        "coverage_pct_of_reviewed_ingredients": round(
            len(reviewed_ingredients & ifct_names) * 100.0 / max(len(reviewed_ingredients), 1), 1
        ),
        "verified_ifct_codes_count": verified_ifct_codes_count,
        "primary_pdf_verified_rows_count": primary_pdf_verified_count,
        "secondary_cited_rows_count": secondary_cited_count,
        "partial_ifct_rows_count": partial_ifct_count,
        "proxy_rows_count": proxy_rows_count,
        "approximation_rows_count": approximation_rows_count,
        "verified_core_rows_count": secondary_cited_count,
        "approximate_or_proxy_rows_count": approximate_or_proxy_count,
        "unverified_ifct_codes_count": unverified_rows_count,
        "reg_5_3_complete_rows_count": reg_5_3_complete_rows,
        "per_nutrient_populated_pct": per_nutrient_coverage,
        "nutrients_supported_in_schema": list(REG_5_3_NUTRIENTS),
    }


def validate_all_yaml_kb() -> dict[str, Any]:
    """Validate schemas, traceability metadata, uniqueness, ambiguous_aliases, and category_limits across all YAML KB files."""
    allergens_doc = load_yaml_strict(RULES_DIR / "allergens.yaml")
    aliases = allergens_doc.get("aliases") or {}
    ambiguous_aliases = allergens_doc.get("ambiguous_aliases") or {}
    ingredients = allergens_doc.get("ingredients") or {}
    if not aliases or not ingredients:
        raise ValueError("allergens.yaml must define non-empty 'aliases' and 'ingredients'.")

    overlap = set(aliases.keys()) & set(ambiguous_aliases.keys())
    if overlap:
        raise ValueError(f"Keys exist in both aliases and ambiguous_aliases: {sorted(overlap)}")

    for alias, target in aliases.items():
        if target not in ingredients:
            raise ValueError(f"Dangling alias '{alias}' -> '{target}' in allergens.yaml.")

    for amb_key, spec in ambiguous_aliases.items():
        matches = (spec or {}).get("possible_matches") or []
        if len(matches) < 1:
            raise ValueError(f"Ambiguous alias '{amb_key}' must declare at least one candidate in 'possible_matches'.")
        for m in matches:
            if m not in ingredients:
                raise ValueError(f"Ambiguous alias '{amb_key}' references unknown ingredient '{m}'.")

    # 2. additives.yaml
    additives_doc = load_yaml_strict(RULES_DIR / "additives.yaml")
    additives = additives_doc.get("additives") or []
    seen_ins: set[str] = set()
    category_limit_entries = 0
    for add in additives:
        for req in REQUIRED_ADDITIVE_FIELDS:
            if req not in add or add[req] in (None, ""):
                raise ValueError(f"Additive {add.get('ins_number')} missing required field '{req}'.")
        date.fromisoformat(str(add["effective_date"]))
        date.fromisoformat(str(add["last_reviewed_date"]))
        if add["ins_number"] in seen_ins:
            raise ValueError(f"Duplicate INS number '{add['ins_number']}' in additives.yaml.")
        seen_ins.add(add["ins_number"])
        for cl in add.get("category_limits") or []:
            if not cl.get("fcs_code"):
                raise ValueError(f"Additive {add['ins_number']} has category_limits entry without fcs_code.")
            category_limit_entries += 1

    # 3. food_categories.yaml
    cats_doc = load_yaml_strict(RULES_DIR / "food_categories.yaml")
    cats = cats_doc.get("categories") or []
    seen_cats: set[str] = set()
    for cat in cats:
        for req in REQUIRED_FOOD_CATEGORY_FIELDS:
            if req not in cat or cat[req] in (None, ""):
                raise ValueError(f"Category {cat.get('aaharsetu_internal_category')} missing '{req}'.")
        date.fromisoformat(str(cat["last_reviewed_date"]))
        key = cat["aaharsetu_internal_category"]
        if key in seen_cats:
            raise ValueError(f"Duplicate aaharsetu_internal_category '{key}' in food_categories.yaml.")
        seen_cats.add(key)

    # 4. packs/*.yaml
    seen_rule_ids: set[str] = set()
    packs_validated: list[str] = []
    for pack_path in sorted((RULES_DIR / "packs").glob("*.yaml")):
        pack = load_yaml_strict(pack_path)
        packs_validated.append(pack_path.name)
        for rule in pack.get("rules") or []:
            for req in REQUIRED_RULE_FIELDS:
                if req not in rule or rule[req] in (None, ""):
                    raise ValueError(f"Rule {rule.get('id')} in {pack_path.name} missing required field '{req}'.")
            date.fromisoformat(str(rule["effective_from"]))
            if rule.get("effective_until"):
                date.fromisoformat(str(rule["effective_until"]))
            if rule.get("published_date"):
                date.fromisoformat(str(rule["published_date"]))
            date.fromisoformat(str(rule["last_reviewed_date"]))
            rid = rule["id"]
            if rid in seen_rule_ids:
                raise ValueError(f"Duplicate rule ID '{rid}' across rule packs.")
            seen_rule_ids.add(rid)

    return {
        "valid": True,
        "aliases_count": len(aliases),
        "ambiguous_aliases_count": len(ambiguous_aliases),
        "ingredients_count": len(ingredients),
        "additives_count": len(additives),
        "category_limit_entries": category_limit_entries,
        "food_categories_count": len(cats),
        "rule_count": len(seen_rule_ids),
        "packs_validated": packs_validated,
    }
