"""Conservative allergen resolution. Unknown and ambiguous ingredients are never assumed safe."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import yaml

_PATH = Path(__file__).with_name("allergens.yaml")


@lru_cache(maxsize=1)
def _load() -> dict:
    with _PATH.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def reload_allergens() -> None:
    _load.cache_clear()


def _normalise(name: str) -> str:
    return " ".join(str(name or "").strip().lower().replace("_", " ").split())


def allergen_info(ingredient_name: str) -> dict:
    key = _normalise(ingredient_name)
    data = _load()

    ambiguous = data.get("ambiguous_aliases") or {}
    if key in ambiguous:
        spec = ambiguous[key] or {}
        return {
            "status": "unknown",
            "ambiguous": True,
            "canonical_name": None,
            "possible_matches": list(spec.get("possible_matches") or []),
            "allergens": [],
            "requires_clarification": True,
            "note": spec.get("reason", "Ambiguous ingredient name; clarify exact ingredient."),
            "note_kn": spec.get("reason_kn", ""),
        }

    aliases = data.get("aliases", {})
    key = _normalise(aliases.get(key, key))
    item = (data.get("ingredients") or {}).get(key)
    if item is None:
        return {
            "status": "unknown",
            "ambiguous": False,
            "canonical_name": None,
            "allergens": [],
            "note": "Ingredient is not in the reviewed allergen database.",
        }
    return {
        "status": "known",
        "ambiguous": False,
        "canonical_name": key,
        "allergens": list(item.get("allergens", [])),
        "note": item.get("note", ""),
        "name_kn": item.get("name_kn", ""),
        "cross_contact_risk": item.get("cross_contact_risk", ""),
        "declaration_wording_en": item.get("declaration_wording_en", ""),
        "contains_additives": list(item.get("contains_additives", [])),
        "compound_sub_ingredients": list(item.get("compound_sub_ingredients", [])),
    }


def resolve_recipe_allergens(ingredients: list[dict]) -> dict:
    found: set[str] = set()
    unknown: list[str] = []
    ambiguous_entries: list[dict] = []
    cross_contact: list[str] = []
    additives: set[str] = set()
    wordings: set[str] = set()
    visited: set[tuple[str, str]] = set()

    def visit(item: dict, parent: str = "") -> None:
        name = _normalise(item.get("name"))
        if not name:
            unknown.append(parent or "(unnamed ingredient)")
            return
        if (name, parent) in visited:
            return
        visited.add((name, parent))

        info = allergen_info(name)
        if info["status"] == "unknown":
            try:
                from person4_compliance.rules.kb import lookup_additive
            except ModuleNotFoundError:
                from rules.kb import lookup_additive
            add_info = lookup_additive(name)
            if add_info.get("status") == "known":
                add_obj = add_info["additive"] or {}
                additives.add(str(add_obj.get("ins_number") or name))
                return
            unknown.append(name)
            if info.get("ambiguous"):
                ambiguous_entries.append(
                    {
                        "input": name,
                        "possible_matches": list(info.get("possible_matches") or []),
                        "note": info.get("note", ""),
                        "note_kn": info.get("note_kn", ""),
                    }
                )
        found.update(info["allergens"])
        if info.get("cross_contact_risk"):
            cross_contact.append(f"{info.get('canonical_name', name)}: {info['cross_contact_risk']}")
        if info.get("declaration_wording_en"):
            wordings.add(info["declaration_wording_en"])
        additives.update(info.get("contains_additives") or [])

        subs = item.get("sub_ingredients") or []
        if isinstance(subs, str):
            subs = [x.strip() for x in subs.split(",") if x.strip()]
        for sub in subs:
            child = sub if isinstance(sub, dict) else {"name": sub}
            visit(child, name)
        if not subs and info.get("compound_sub_ingredients"):
            for sub_name in info["compound_sub_ingredients"]:
                visit({"name": sub_name}, name)

    for ingredient in ingredients or []:
        visit(ingredient)
    unknown = sorted(set(unknown))
    return {
        "allergens": sorted(found),
        "unknown_ingredients": unknown,
        "ambiguous_ingredients": ambiguous_entries,
        "allergen_status": "unknown" if unknown else "known",
        "can_finalize": not bool(unknown),
        "cross_contact_warnings": sorted(set(cross_contact)),
        "additives_detected": sorted(additives),
        "declaration_wordings_en": sorted(wordings),
    }
