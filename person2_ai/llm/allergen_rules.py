
import json
import re
from pathlib import Path
from typing import Any


DATABASE_PATH = Path(__file__).with_name("allergen_database.json")


def load_database() -> dict:
    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Allergen database not found: {DATABASE_PATH}"
        )

    with DATABASE_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def normalize(value: str) -> str:
    value = value.casefold().strip()
    value = re.sub(r"[^a-z0-9\u0C80-\u0CFF\s]", " ", value)
    return " ".join(value.split())


def contains_alias(text: str, alias: str) -> bool:
    text = normalize(text)
    alias = normalize(alias)

    if not text or not alias:
        return False

    pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
    return re.search(pattern, text) is not None


def detect_allergens(recipe: dict[str, Any]) -> dict:
    database = load_database()

    findings = []
    unresolved = []

    allergen_categories = database["allergen_categories"]
    compound_ingredients = database["compound_ingredients"]

    for ingredient in recipe.get("ingredients", []):
        name = ingredient.get("name", "")
        name_kn = ingredient.get("name_kn", "")
        sub_ingredients = ingredient.get("sub_ingredients", [])

        searchable_text = " ".join(
            [name, name_kn] + sub_ingredients
        )

        for allergen_id, rule in allergen_categories.items():
            matched_aliases = [
                alias
                for alias in rule["ingredients"]
                if contains_alias(searchable_text, alias)
            ]

            if matched_aliases:
                findings.append({
                    "allergen_id": allergen_id,
                    "label": rule["label"],
                    "source_ingredient": name,
                    "matched_terms": matched_aliases,
                    "status": "detected",
                })

        compound_match = any(
            contains_alias(name, term)
            or contains_alias(name_kn, term)
            for term in compound_ingredients
        )

        if compound_match and not sub_ingredients:
            unresolved.append({
                "ingredient": name,
                "reason": "Supplier composition must be checked.",
                "requires_confirmation": True,
            })

    return {
        "database_version": database["database_version"],
        "detected_allergens": findings,
        "unresolved_ingredients": unresolved,
        "requires_review": bool(unresolved),
        "status": (
            "review_required" if unresolved
            else "allergens_detected" if findings
            else "no_known_allergens_detected"
        ),
    }
