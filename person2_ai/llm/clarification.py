import json
import re
from copy import deepcopy

from person2_ai.llm.llm_client import generate_text


def interpret_clarification(
    transcript: str,
    recipe: dict,
    question: str,
) -> dict:
    """Interpret a maker's clarification and safely update one recipe field."""

    if not transcript or not transcript.strip():
        raise ValueError("Clarification transcript cannot be empty.")

    if not question or not question.strip():
        raise ValueError("Clarification question cannot be empty.")

    ingredients = recipe.get("ingredients", [])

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
You interpret a food maker's answer to a clarification question.

CURRENT INGREDIENTS:
{json.dumps(ingredient_context, ensure_ascii=False)}

CURRENT YIELD:
{json.dumps({
    "quantity": recipe.get("yield_quantity"),
    "unit": recipe.get("yield_unit")
}, ensure_ascii=False)}

PENDING QUESTION:
{question}

MAKER'S ANSWER:
{transcript}

Identify exactly what the maker is clarifying.

Rules:
1. Only update the field requested by the pending question.
2. For an ingredient, use its exact existing English or Kannada name.
3. For production yield, use field_type "yield".
4. Extract the new numeric quantity and spoken unit.
5. Never invent a quantity or unit.
6. If the answer is ambiguous, request clarification.
7. Do not interpret unrelated information as an answer.
8. Return valid JSON only.

Required JSON:
{{
    "field_type": "ingredient",
    "ingredient_name": "Ragi flour",
    "quantity": 150,
    "unit": "g",
    "confidence": 0.95,
    "needs_clarification": false,
    "clarification_question": ""
}}

For production yield:
{{
    "field_type": "yield",
    "ingredient_name": "",
    "quantity": 150,
    "unit": "g",
    "confidence": 0.95,
    "needs_clarification": false,
    "clarification_question": ""
}}

If unclear:
{{
    "field_type": "",
    "ingredient_name": "",
    "quantity": null,
    "unit": "",
    "confidence": 0.0,
    "needs_clarification": true,
    "clarification_question": "Please repeat the quantity and unit."
}}
"""

    response = generate_text(prompt)
    response = re.sub(r"```(?:json)?", "", response).strip()
    response = response.removesuffix("```").strip()

    try:
        data = json.loads(response)
    except json.JSONDecodeError as exc:
        raise ValueError("Gemini returned invalid clarification JSON.") from exc

    if data.get("needs_clarification"):
        return {
            "success": False,
            "needs_clarification": True,
            "question": data.get("clarification_question")
            or "Please repeat your answer."
        }

    confidence = data.get("confidence", 0)

    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not 0 <= confidence <= 1
    ):
        raise ValueError("Invalid clarification confidence.")

    if confidence < 0.85:
        return {
            "success": False,
            "needs_clarification": True,
            "question": "Please repeat your answer clearly."
        }

    quantity = data.get("quantity")
    unit = data.get("unit")

    if (
        isinstance(quantity, bool)
        or not isinstance(quantity, (int, float))
        or quantity <= 0
    ):
        raise ValueError("Clarified quantity must be greater than zero.")

    if not isinstance(unit, str) or not unit.strip():
        raise ValueError("Clarification unit is missing.")

    updated_recipe = deepcopy(recipe)
    field_type = data.get("field_type")

    if field_type == "ingredient":
        name = data.get("ingredient_name", "")

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Ingredient name is missing.")

        matches = [
            item for item in ingredients
            if name.strip().casefold() in {
                item.get("name", "").casefold(),
                item.get("name_kn", "").casefold()
            }
        ]

        if len(matches) != 1:
            return {
                "success": False,
                "needs_clarification": True,
                "question": "Please specify which ingredient you mean."
            }

        target = next(
            item for item in updated_recipe["ingredients"]
            if item.get("name", "").casefold()
            == matches[0].get("name", "").casefold()
            and item.get("name_kn", "").casefold()
            == matches[0].get("name_kn", "").casefold()
        )

        target["quantity"] = float(quantity)
        target["unit"] = unit.strip()
        target["qty_g"] = None
        target["requires_confirmation"] = False

        updated_field = target.get("name")

    elif field_type == "yield":
        updated_recipe["yield_quantity"] = float(quantity)
        updated_recipe["yield_unit"] = unit.strip()
        updated_recipe["yield_g"] = None
        updated_recipe["yield_requires_confirmation"] = False

        updated_field = "production yield"

    else:
        return {
            "success": False,
            "needs_clarification": True,
            "question": "I could not identify which detail you are clarifying."
        }

    return {
        "success": True,
        "needs_clarification": False,
        "recipe": updated_recipe,
        "updated_field": updated_field,
        "new_quantity": quantity,
        "new_unit": unit.strip()
    }
