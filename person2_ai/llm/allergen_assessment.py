
from typing import Any

from person2_ai.llm.allergen_rules import detect_allergens


def assess_allergens(recipe: dict[str, Any]) -> dict:
    """
    Assess detected allergens, uncertain ingredients,
    and possible manufacturing cross-contact.

    This module does not certify a product as allergen-free.
    """

    detection = detect_allergens(recipe)

    findings = detection["detected_allergens"]
    unresolved = detection["unresolved_ingredients"]

    cross_contact_status = recipe.get(
        "cross_contact_status", "unknown"
    )

    if cross_contact_status not in {
        "confirmed",
        "possible",
        "not_reported",
        "unknown",
    }:
        cross_contact_status = "unknown"

    if cross_contact_status in {"possible", "unknown"}:
        cross_contact_review = True
    else:
        cross_contact_review = False

    if findings:
        ingredient_status = "detected"
    elif unresolved:
        ingredient_status = "unverified"
    else:
        ingredient_status = "no_known_match"

    if findings or unresolved or cross_contact_review:
        overall_status = "review_required"
    else:
        overall_status = "ingredient_checks_complete"

    return {
        "database_version": detection["database_version"],
        "ingredient_status": ingredient_status,
        "detected_allergens": findings,
        "unresolved_ingredients": unresolved,
        "cross_contact": {
            "status": cross_contact_status,
            "requires_review": cross_contact_review,
        },
        "overall_status": overall_status,
        "allergen_free_certified": False,
    }
