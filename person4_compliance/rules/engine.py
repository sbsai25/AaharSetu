"""Versioned, deterministic label rules. Prototype checks are not a legal certification."""
from __future__ import annotations
from datetime import date
from pathlib import Path
import yaml

BASE = Path(__file__).resolve().parent

def _load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def load_rule_packs() -> list[dict]:
    return [_load_yaml(p) for p in sorted((BASE / "packs").glob("*.yaml"))]

def _as_date(value):
    if isinstance(value, date): return value
    if not value: return None
    return date.fromisoformat(str(value)[:10])

def _flag(rule: dict, message: str | None = None) -> dict:
    return {"rule_id": rule["id"], "severity": rule.get("severity", "warning"),
            "message_en": message or rule.get("message_en", ""),
            "message_kn": rule.get("message_kn", ""), "citation": rule.get("citation", "REVIEW REQUIRED"),
            "effective_from": rule.get("effective_from"), "suggested_fix": rule.get("suggested_fix", ""),
            "review_status": rule.get("review_status", "prototype_check")}

def _missing(value) -> bool:
    return value is None or value == "" or value == []

def _check(rule: dict, label: dict) -> bool:
    kind, field = rule.get("check"), rule.get("field")
    value = label.get(field) if field else None
    if kind == "required": return _missing(value)
    if kind == "positive_number":
        try: return value is None or float(value) <= 0
        except (TypeError, ValueError): return True
    if kind == "positive_quantity_with_unit":
        try: return float(label.get("net_qty") or 0) <= 0 or label.get("net_qty_unit") not in {"g", "kg", "ml", "l"}
        except (TypeError, ValueError): return True
    if kind == "ingredients_desc_order":
        names, weights = label.get("ingredients_desc_order") or [], label.get("ingredient_weights_g") or {}
        if not names or not weights: return True
        expected = sorted(names, key=lambda n: float(weights.get(n, 0)), reverse=True)
        return names != expected
    if kind == "boolean_required": return not isinstance(value, bool)
    if kind == "nonempty_list": return not isinstance(value, list) or len(value) == 0
    if kind == "consumer_care": return not label.get("consumer_care_email") and not label.get("consumer_care_phone")
    if kind == "allergen_declaration": return bool(label.get("allergens_detected")) and not bool(label.get("allergens"))
    if kind == "date_required": return _missing(value)
    if kind == "month_year_required_if_applicable":
        # Food articles have a specific Legal Metrology treatment; keep this human-reviewed, not an unconditional block.
        return not label.get("manufacture_month_year") and not label.get("mfg_date")
    return False

def check_label(label: dict, on_date: date | None = None) -> list[dict]:
    """Evaluate applicable rules; unknown allergen status always produces a blocking flag."""
    on_date = on_date or date.today()
    flags = []
    for pack in load_rule_packs():
        for rule in pack.get("rules", []):
            effective = _as_date(rule.get("effective_from"))
            if effective and on_date < effective: continue
            if _check(rule, label): flags.append(_flag(rule))
    unknown = label.get("unknown_ingredients") or []
    if label.get("allergen_status") == "unknown" or unknown:
        flags.append({"rule_id":"ALLERGEN_UNKNOWN", "severity":"block",
          "message_en":"Allergen status unknown. Resolve every ingredient and compound sub-ingredient before finalising the label.",
          "message_kn":"ಅಲರ್ಜನ್ ಮಾಹಿತಿ ತಿಳಿದಿಲ್ಲ. ಲೇಬಲ್ ಅಂತಿಮಗೊಳಿಸುವ ಮೊದಲು ಎಲ್ಲಾ ಪದಾರ್ಥಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
          "citation":"AaharSetu prototype food-safety safeguard (not a statutory citation)",
          "effective_from":None, "suggested_fix":"Review the purchased-pack ingredient list and add the verified ingredient to the reviewed allergen database."})
    weight_check = label.get("weight_check") or {}
    if weight_check and not weight_check.get("within_tolerance", weight_check.get("within_10_percent", True)):
        flags.append({"rule_id":"RECIPE_YIELD_MISMATCH", "severity":"block",
          "message_en":"Ingredient weights do not reasonably match the declared batch yield.",
          "message_kn":"ಪದಾರ್ಥಗಳ ತೂಕವು ಬ್ಯಾಚ್ ಉತ್ಪಾದನೆಯ ತೂಕಕ್ಕೆ ಹೊಂದಿಕೆಯಾಗುತ್ತಿಲ್ಲ.",
          "citation":"AaharSetu prototype data-quality safeguard", "effective_from":None,
          "suggested_fix":"Recheck ingredient quantities, process loss and final batch yield."})
    if label.get("nutrition_status") in {"incomplete", "provisional"}:
        flags.append({"rule_id":"NUTRITION_DATA_INCOMPLETE", "severity":"warning",
          "message_en":("Nutrition estimate is incomplete because one or more ingredients lack composition data." if label.get("nutrition_status") == "incomplete" else "Nutrition estimate uses provisional composition values that have not been matched to verified IFCT records."),
          "message_kn":"ಕೆಲವು ಪದಾರ್ಥಗಳ ಪೌಷ್ಟಿಕಾಂಶದ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ; ಅಂದಾಜು ಅಪೂರ್ಣವಾಗಿದೆ.",
          "citation":"AaharSetu prototype data-quality safeguard", "effective_from":None,
          "suggested_fix":"Add verified IFCT composition data or obtain laboratory analysis before using nutrition values on a commercial label."})
    return flags

def upcoming(label: dict, on_date: date | None = None) -> list[dict]:
    """Return dated future notices only; do not apply future requirements early."""
    on_date = on_date or date.today()
    notices=[]
    for pack in load_rule_packs():
        for rule in pack.get("rules", []):
            effective = _as_date(rule.get("effective_from"))
            if effective and effective > on_date:
                notices.append(_flag(rule, rule.get("upcoming_message_en", rule.get("message_en", ""))))
    return notices

def can_finalize_label(label: dict, on_date: date | None = None) -> bool:
    return not any(f["severity"] == "block" for f in check_label(label, on_date))
