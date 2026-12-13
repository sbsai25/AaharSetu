import json
import re
from copy import deepcopy

from person2_ai.llm.llm_client import generate_text


def interpret_correction(transcript: str, recipe: dict) -> dict:
    """Interpret a maker's correction and safely update one ingredient."""

    if not transcript or not transcript.strip():
        raise ValueError("Correction transcript cannot be empty.")

    ingredients = recipe.get("ingredients", [])

    if not ingredients:
        raise ValueError("Recipe has no ingredients to correct.")

    ingredient_context = [
        {
            "name": item.get("name", ""),
            "name_kn": item.get("name_kn", ""),
            "quantity": item.get("quantity"),
            "unit": item.get("unit"),
        }
        for item in ingredients
    ]

    prompt = f"""
You interpret corrections made by a food business owner.

CURRENT INGREDIENTS:
{json.dumps(ingredient_context, ensure_ascii=False)}

MAKER'S CORRECTION:
{transcript}

Identify the intended correction.

Rules:
1. Only identify an ingredient already present in the current ingredients.
2. Do not invent ingredient names or quantities.
3. Extract the NEW quantity and unit.
4. Do not change unrelated ingredients.
5. If the ingredient or quantity is ambiguous, request clarification.
6. If multiple ingredients could match, request clarification.
7. Return JSON only.

Required JSON structure:
{{
    "ingredient_name": "exact existing ingredient name",
    "quantity": 150,
    "unit": "g",
    "confidence": 0.95,
    "needs_clarification": false,
    "clarification_question": ""
}}

If unclear, use:
{{
    "ingredient_name": "",
    "quantity": null,
    "unit": "",
    "confidence": 0.0,
    "needs_clarification": true,
    "clarification_question": "Ask the maker to clarify the correction."
}}
"""

    response = generate_text(prompt)
    response = re.sub(r"```(?:json)?", "", response).strip()
    response = response.removesuffix("```").strip()

    try:
        correction = json.loads(response)
    except json.JSONDecodeError as exc:
        raise ValueError("Gemini returned invalid correction JSON.") from exc

    if correction.get("needs_clarification"):
        return {
            "success": False,
            "needs_clarification": True,
            "question": correction.get("clarification_question")
            or "Please repeat the correction.",
        }

    name = correction.get("ingredient_name", "").strip()
    quantity = correction.get("quantity")
    unit = correction.get("unit", "").strip()
    confidence = correction.get("confidence", 0)

    if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise ValueError("Invalid correction confidence.")

    if confidence < 0.85:
        return {
            "success": False,
            "needs_clarification": True,
            "question": "Please repeat the correction clearly.",
        }

    if not name or quantity is None or not unit:
        raise ValueError("Correction is missing ingredient, quantity or unit.")

    if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
        raise ValueError("Corrected quantity must be numeric.")

    if quantity <= 0:
        raise ValueError("Corrected quantity must be greater than zero.")

    matches = [
        item for item in ingredients
        if name.casefold() in {
            item.get("name", "").casefold(),
            item.get("name_kn", "").casefold(),
        }
    ]

    if len(matches) != 1:
        return {
            "success": False,
            "needs_clarification": True,
            "question": "I could not identify exactly one ingredient. Please specify its name.",
        }

    updated_recipe = deepcopy(recipe)
    target = next(
        item for item in updated_recipe["ingredients"]
        if item.get("name", "").casefold() == matches[0].get("name", "").casefold()
        and item.get("name_kn", "").casefold() == matches[0].get("name_kn", "").casefold()
    )

    target["quantity"] = float(quantity)
    target["unit"] = unit
    target["qty_g"] = None
    target["requires_confirmation"] = False

    return {
        "success": True,
        "needs_clarification": False,
        "recipe": updated_recipe,
        "corrected_ingredient": target.get("name"),
        "new_quantity": quantity,
        "new_unit": unit,
    }
