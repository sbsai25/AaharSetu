"""Versioned, deterministic label rules. Prototype checks are not a legal certification."""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any
import yaml

BASE = Path(__file__).resolve().parent


@lru_cache(maxsize=None)  # read each rule pack once, not on every check
def _load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_rule_packs() -> list[dict]:
    return [_load_yaml(p) for p in sorted((BASE / "packs").glob("*.yaml"))]


def _as_date(value) -> date | None:
    if isinstance(value, date):
        return value
    if not value:
        return None
    return date.fromisoformat(str(value)[:10])


def snapshot_applicable_rules(label: dict, on_date: date | None = None) -> dict[str, Any]:
    """Capture an immutable point-in-time snapshot of all rules & pack versions for historical labels."""
    eval_date = on_date or _as_date(label.get("mfg_date")) or date.today()
    triggered_ids = {f["rule_id"] for f in check_label(label, eval_date)}
    pack_versions: dict[str, str] = {}
    rules_snapshot: list[dict[str, Any]] = []
    for pack in load_rule_packs():
        pid = str(pack.get("pack_id") or "unknown")
        pack_versions[pid] = str(pack.get("version") or "1.0")
        for rule in pack.get("rules") or []:
            status = _rule_lifecycle_status(rule, eval_date)
            if status in {"in_force", "superseded"}:
                ver_entry = get_rule_version_for_date(rule["id"], eval_date)
                rules_snapshot.append(
                    {
                        "pack_id": pid,
                        "rule_id": rule["id"],
                        "rule_version": (ver_entry or {}).get("version") or str(rule.get("rule_version", "1.0")),
                        "enforcement_status_on_mfg_date": status,
                        "published_date": rule.get("published_date"),
                        "effective_from": rule.get("effective_from"),
                        "effective_until": rule.get("effective_until"),
                        "citation": rule.get("citation"),
                        "triggered": rule["id"] in triggered_ids,
                    }
                )
    return {
        "evaluated_on_date": eval_date.isoformat(),
        "mfg_date": str(label.get("mfg_date") or eval_date.isoformat()),
        "pack_versions": pack_versions,
        "rules_snapshot": rules_snapshot,
    }


def _flag(rule: dict, message: str | None = None, status: str = "in_force") -> dict:
    return {
        "rule_id": rule["id"],
        "rule_version": rule.get("rule_version", "1.0"),
        "severity": rule.get("severity", "warning"),
        "message_en": message or rule.get("message_en", ""),
        "message_kn": rule.get("message_kn", ""),
        "citation": rule.get("citation", "REVIEW REQUIRED"),
        "published_date": rule.get("published_date"),
        "effective_from": rule.get("effective_from"),
        "effective_until": rule.get("effective_until"),
        "enforcement_status": status,
        "suggested_fix": rule.get("suggested_fix", ""),
        "review_status": rule.get("review_status", "prototype_check"),
    }


def _missing(value) -> bool:
    return value is None or value == "" or value == []


def _matches_product_type(rule: dict, label: dict) -> bool:
    targets = [str(x).lower() for x in (rule.get("applies_to_product_types") or [])]
    if not targets:
        return True
    ptype = str(label.get("product_type") or label.get("product_category") or "").strip().lower()
    return bool(ptype and ptype in targets)


def _check(rule: dict, label: dict) -> bool:
    kind, field = rule.get("check"), rule.get("field")
    value = label.get(field) if field else None
    if kind == "required":
        return _missing(value)
    if kind == "positive_number":
        try:
            return value is None or float(value) <= 0
        except (TypeError, ValueError):
            return True
    if kind == "positive_quantity_with_unit":
        try:
            return float(label.get("net_qty") or 0) <= 0 or label.get("net_qty_unit") not in {"g", "kg", "ml", "l"}
        except (TypeError, ValueError):
            return True
    if kind == "ingredients_desc_order":
        names, weights = label.get("ingredients_desc_order") or [], label.get("ingredient_weights_g") or {}
        if not names or not weights:
            return True
        expected = sorted(names, key=lambda n: float(weights.get(n, 0)), reverse=True)
        return names != expected
    if kind == "boolean_required":
        return not isinstance(value, bool)
    if kind == "nonempty_list":
        return not isinstance(value, list) or len(value) == 0
    if kind == "consumer_care":
        return not label.get("consumer_care_email") and not label.get("consumer_care_phone")
    if kind == "allergen_declaration":
        return bool(label.get("allergens_detected")) and not bool(label.get("allergens"))
    if kind == "cross_contact_declaration":
        risks = label.get("cross_contact_warnings") or label.get("may_contain_allergens") or []
        return bool(risks) and not bool(label.get("may_contain_declaration"))
    if kind == "date_required":
        return _missing(value)
    if kind == "month_year_required_if_applicable":
        return not label.get("manufacture_month_year") and not label.get("mfg_date")
    if kind == "product_conditional_notice":
        return bool(rule.get("applies_to_product_types")) and _matches_product_type(rule, label)
    return False


def _rule_lifecycle_status(rule: dict, on_date: date) -> str:
    published = _as_date(rule.get("published_date"))
    eff_from = _as_date(rule.get("effective_from"))
    eff_until = _as_date(rule.get("effective_until"))
    if published and on_date < published:
        return "not_published_yet"
    if eff_from and on_date < eff_from:
        return "published_not_yet_in_force"
    if eff_until and on_date > eff_until:
        return "superseded"
    return "in_force"


def check_label(label: dict, on_date: date | None = None) -> list[dict]:
    """Evaluate applicable rules active on `on_date` (or label mfg_date for historical labels); never apply future or superseded rules."""
    on_date = on_date or _as_date(label.get("mfg_date")) or date.today()
    flags = []
    for pack in load_rule_packs():
        for rule in pack.get("rules", []):
            eff_from = _as_date(rule.get("effective_from"))
            eff_until = _as_date(rule.get("effective_until"))
            if eff_from and on_date < eff_from:
                continue
            if eff_until and on_date > eff_until:
                continue
            if not _matches_product_type(rule, label):
                continue
            if _check(rule, label):
                active_ver = get_rule_version_for_date(rule["id"], on_date)
                flagged = _flag(rule, status="in_force")
                if active_ver:
                    flagged["rule_version"] = active_ver["version"]
                flags.append(flagged)

    unknown = label.get("unknown_ingredients") or []
    ambiguous = label.get("ambiguous_ingredients") or []
    if label.get("allergen_status") == "unknown" or unknown or ambiguous:
        if ambiguous:
            amb_names = ", ".join(a.get("input", "") for a in ambiguous if a.get("input"))
            msg = f"Ambiguous or unknown ingredient ({amb_names or ', '.join(unknown)}). Clarify exact ingredient before finalising."
        else:
            msg = "Allergen status unknown. Resolve every ingredient and compound sub-ingredient before finalising the label."
        flags.append(
            {
                "rule_id": "ALLERGEN_UNKNOWN",
                "severity": "block",
                "message_en": msg,
                "message_kn": "ಅಲರ್ಜನ್ ಮಾಹಿತಿ ತಿಳಿದಿಲ್ಲ ಅಥವಾ ದ್ವಂದ್ವವಿದೆ. ಲೇಬಲ್ ಅಂತಿಮಗೊಳಿಸುವ ಮೊದಲು ಎಲ್ಲಾ ಪದಾರ್ಥಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
                "citation": "AaharSetu prototype food-safety safeguard (not a statutory citation)",
                "effective_from": None,
                "suggested_fix": "Clarify ambiguous ingredient names (e.g. kadale -> kadale bele vs kadalekayi/peanut) and add verified entries.",
            }
        )
    weight_check = label.get("weight_check") or {}
    if weight_check and not weight_check.get("within_tolerance", weight_check.get("within_10_percent", True)):
        flags.append(
            {
                "rule_id": "RECIPE_YIELD_MISMATCH",
                "severity": "block",
                "message_en": "Ingredient weights do not reasonably match the declared batch yield.",
                "message_kn": "ಪದಾರ್ಥಗಳ ತೂಕವು ಬ್ಯಾಚ್ ಉತ್ಪಾದನೆಯ ತೂಕಕ್ಕೆ ಹೊಂದಿಕೆಯಾಗುತ್ತಿಲ್ಲ.",
                "citation": "AaharSetu prototype data-quality safeguard",
                "effective_from": None,
                "suggested_fix": "Recheck ingredient quantities, process loss and final batch yield.",
            }
        )
    if label.get("nutrition_status") in {"incomplete", "provisional", "verified_ifct_partial_reg_5_3"}:
        if label.get("nutrition_status") == "incomplete":
            msg = "Nutrition estimate is incomplete because one or more ingredients lack composition data."
        elif label.get("nutrition_status") == "verified_ifct_partial_reg_5_3":
            msg = "Core macros reference IFCT 2017 codes, but some mandatory Reg 5(3) nutrients (sugars, saturated/trans fat, or sodium) remain unverified."
        else:
            msg = "Nutrition estimate uses provisional/proxy composition values or unextracted micronutrients pending verification."
        flags.append(
            {
                "rule_id": "NUTRITION_DATA_INCOMPLETE",
                "severity": "warning",
                "message_en": msg,
                "message_kn": "ಕೆಲವು ಪದಾರ್ಥಗಳ ಪೌಷ್ಟಿಕಾಂಶದ ಮಾಹಿತಿ ಅಪೂರ್ಣವಾಗಿದೆ ಅಥವಾ ಪರಿಶೀಲನೆ ಬಾಕಿ ಇದೆ.",
                "citation": "AaharSetu prototype data-quality safeguard",
                "effective_from": None,
                "suggested_fix": "Verify missing IFCT nutrients / salt sodium assay or obtain laboratory analysis before commercial labelling.",
            }
        )

    for add in label.get("additive_assessments") or []:
        ins = add.get("ins_number") or add.get("detected_as") or "unknown additive"
        fcs = add.get("fcs_code") or "(unspecified FCS category)"
        if add.get("prohibited"):
            flags.append(
                {
                    "rule_id": "LABEL_ADDITIVE_PROHIBITED",
                    "severity": "block",
                    "message_en": f"Additive {ins} ({add.get('additive_name', '')}) is PROHIBITED under FCS category {fcs}.",
                    "message_kn": f"ಆಹಾರ ಸಂಯೋಜಕ {ins} ಅನ್ನು {fcs} ವರ್ಗದಲ್ಲಿ ಅನುಮತಿಸಲಾಗಿಲ್ಲ.",
                    "citation": add.get("basis") or add.get("applicable_regulation") or "FSS (Food Products Standards and Food Additives) Regulations, 2011 Appendix A",
                    "effective_from": add.get("effective_date"),
                    "suggested_fix": "Remove prohibited additive or verify product category standard.",
                }
            )
        elif add.get("status") == "unknown_additive":
            flags.append(
                {
                    "rule_id": "LABEL_ADDITIVE_UNKNOWN",
                    "severity": "block",
                    "message_en": f"Additive '{ins}' is not in the reviewed INS database and cannot be approved.",
                    "message_kn": f"ಆಹಾರ ಸಂಯೋಜಕ '{ins}' ಪರಿಶೀಲಿಸಿದ INS ಪಟ್ಟಿಯಲ್ಲಿಲ್ಲ.",
                    "citation": "AaharSetu fail-closed additive safeguard",
                    "effective_from": None,
                    "suggested_fix": "Identify exact INS number and verify permitted levels under Appendix A.",
                }
            )
        elif add.get("requires_manual_review"):
            flags.append(
                {
                    "rule_id": "LABEL_ADDITIVE_REVIEW_REQUIRED",
                    "severity": "warning",
                    "message_en": f"Additive {ins} under category {fcs} requires manual Appendix A verification ({add.get('permission_status')}).",
                    "message_kn": f"ಆಹಾರ ಸಂಯೋಜಕ {ins} ಮಿತಿಯನ್ನು ತಜ್ಞರಿಂದ ಪರಿಶೀಲಿಸಬೇಕು.",
                    "citation": add.get("basis") or add.get("applicable_regulation") or "FSS Appendix A (needs_review)",
                    "effective_from": add.get("effective_date"),
                    "suggested_fix": "Confirm exact FCS sub-category and Appendix A mg/kg / GMP allowance before commercial print.",
                }
            )
    return flags


def upcoming(label: dict, on_date: date | None = None) -> list[dict]:
    """Return published but not-yet-in-force amendment notices for `on_date`; never enforce early."""
    on_date = on_date or _as_date(label.get("mfg_date")) or date.today()
    notices = []
    for pack in load_rule_packs():
        for rule in pack.get("rules", []):
            eff_from = _as_date(rule.get("effective_from"))
            if eff_from and eff_from > on_date:
                status = _rule_lifecycle_status(rule, on_date)
                notice = _flag(rule, rule.get("upcoming_message_en", rule.get("message_en", "")), status=status)
                notice["applicable_to_this_product"] = _matches_product_type(rule, label)
                notices.append(notice)
    return notices


def get_rule_history(rule_id: str) -> list[dict[str, Any]]:
    """Retrieve all tracked versions (archived historical versions and active rule version) for `rule_id`."""
    history: list[dict[str, Any]] = []
    for pack in load_rule_packs():
        for rule in pack.get("rules", []):
            if rule.get("id") != rule_id:
                continue
            for hv in rule.get("historical_versions") or []:
                history.append(
                    {
                        "rule_id": rule_id,
                        "version": str(hv.get("version")),
                        "effective_from": hv.get("effective_from"),
                        "effective_until": hv.get("effective_until"),
                        "summary": hv.get("summary", ""),
                        "is_archived_snapshot": True,
                    }
                )
            history.append(
                {
                    "rule_id": rule_id,
                    "version": str(rule.get("rule_version", "1.0")),
                    "effective_from": rule.get("effective_from"),
                    "effective_until": rule.get("effective_until"),
                    "summary": rule.get("requirement", ""),
                    "is_archived_snapshot": False,
                }
            )
    return history


def get_rule_version_for_date(rule_id: str, on_date: date) -> dict[str, Any] | None:
    """Return the exact historical or active version of `rule_id` in effect on `on_date`."""
    candidates = get_rule_history(rule_id)
    archived = [c for c in candidates if c["is_archived_snapshot"]]
    for entry in archived + [c for c in candidates if not c["is_archived_snapshot"]]:
        ef = _as_date(entry.get("effective_from"))
        eu = _as_date(entry.get("effective_until"))
        if ef and on_date < ef:
            continue
        if eu and on_date > eu:
            continue
        return entry
    return None


def snapshot_applicable_rules(label: dict, on_date: date | None = None) -> dict[str, Any]:
    """Capture an immutable point-in-time snapshot of all rules & pack versions for historical labels."""
    eval_date = on_date or _as_date(label.get("mfg_date")) or date.today()
    triggered_ids = {f["rule_id"] for f in check_label(label, eval_date)}
    pack_versions: dict[str, str] = {}
    rules_snapshot: list[dict[str, Any]] = []
    for pack in load_rule_packs():
        pid = str(pack.get("pack_id") or "unknown")
        pack_versions[pid] = str(pack.get("version") or "1.0")
        for rule in pack.get("rules") or []:
            status = _rule_lifecycle_status(rule, eval_date)
            if status in {"in_force", "superseded"}:
                ver_entry = get_rule_version_for_date(rule["id"], eval_date)
                rules_snapshot.append(
                    {
                        "pack_id": pid,
                        "rule_id": rule["id"],
                        "rule_version": (ver_entry or {}).get("version") or str(rule.get("rule_version", "1.0")),
                        "enforcement_status_on_mfg_date": status,
                        "published_date": rule.get("published_date"),
                        "effective_from": rule.get("effective_from"),
                        "effective_until": rule.get("effective_until"),
                        "citation": rule.get("citation"),
                        "triggered": rule["id"] in triggered_ids,
                    }
                )
    return {
        "evaluated_on_date": eval_date.isoformat(),
        "mfg_date": str(label.get("mfg_date") or eval_date.isoformat()),
        "pack_versions": pack_versions,
        "rules_snapshot": rules_snapshot,
    }


def amendment_status_summary(on_date: date | None = None) -> list[dict[str, Any]]:
    """Return publication vs enforcement status and historical versions for all tracked rules/amendments."""
    on_date = on_date or date.today()
    summary: list[dict[str, Any]] = []
    for pack in load_rule_packs():
        for rule in pack.get("rules", []):
            status = _rule_lifecycle_status(rule, on_date)
            summary.append(
                {
                    "pack_id": pack.get("pack_id"),
                    "pack_version": pack.get("version"),
                    "rule_id": rule["id"],
                    "rule_version": rule.get("rule_version", "1.0"),
                    "published_date": rule.get("published_date"),
                    "effective_from": rule.get("effective_from"),
                    "effective_until": rule.get("effective_until"),
                    "status": status,
                    "historical_versions": list(rule.get("historical_versions") or []),
                    "source_regulation": rule.get("source_regulation"),
                }
            )
    return summary


def can_finalize_label(label: dict, on_date: date | None = None) -> bool:
    return not any(f["severity"] == "block" for f in check_label(label, on_date))
