"""Conservative allergen resolution. Unknown ingredients are never assumed safe."""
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
    aliases = data.get("aliases", {})
    key = _normalise(aliases.get(key, key))
    item = (data.get("ingredients") or {}).get(key)
    if item is None:
        return {"status": "unknown", "allergens": [], "note": "Ingredient is not in the reviewed allergen database."}
    return {"status": "known", "allergens": list(item.get("allergens", [])), "note": item.get("note", "")}

def resolve_recipe_allergens(ingredients: list[dict]) -> dict:
    found: set[str] = set()
    unknown: list[str] = []
    visited: set[str] = set()
    def visit(item: dict, parent: str = "") -> None:
        name = _normalise(item.get("name"))
        if not name:
            unknown.append(parent or "(unnamed ingredient)")
            return
        info = allergen_info(name)
        if info["status"] == "unknown":
            unknown.append(name)
        found.update(info["allergens"])
        # Compound ingredients must be inspected; missing sub-ingredient lists are not guessed.
        subs = item.get("sub_ingredients") or []
        if isinstance(subs, str):
            subs = [x.strip() for x in subs.split(",") if x.strip()]
        for sub in subs:
            child = sub if isinstance(sub, dict) else {"name": sub}
            visit(child, name)
    for ingredient in ingredients or []:
        visit(ingredient)
    unknown = sorted(set(unknown))
    return {"allergens": sorted(found), "unknown_ingredients": unknown,
            "allergen_status": "unknown" if unknown else "known",
            "can_finalize": not bool(unknown)}
