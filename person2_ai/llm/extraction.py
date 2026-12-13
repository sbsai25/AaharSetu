
import json
import re

from person2_ai.llm.llm_client import generate_text
from person2_ai.llm.prompts import RECIPE_EXTRACTION_PROMPT
from person2_ai.schemas.product import Recipe


def extract_recipe(transcript: str) -> dict:
    """Convert a maker's transcript into validated Recipe data."""

    if not transcript or not transcript.strip():
        raise ValueError("Transcript cannot be empty")

    prompt = RECIPE_EXTRACTION_PROMPT.replace(
        "{transcript}", transcript
    )

    response = generate_text(prompt)

    response = re.sub(r"```(?:json)?", "", response).strip()
    response = response.removesuffix("```").strip()

    try:
        recipe_data = json.loads(response)
    except json.JSONDecodeError as exc:
        raise ValueError("Gemini returned invalid JSON") from exc

    if recipe_data.get("product_id") is None:
        recipe_data["product_id"] = ""

    # Gram conversion is handled separately by the rules engine.
    for ingredient in recipe_data.get("ingredients", []):
        ingredient["qty_g"] = None
        ingredient["allergen_status"] = "unknown"

        # Flag missing or ambiguous measurements.
        if ingredient.get("quantity") is None or not ingredient.get("unit"):
            ingredient["requires_confirmation"] = True

        # Do not trust the LLM to decide allergen confirmation.
        ingredient["allergen_status"] = "unknown"

    recipe = Recipe.model_validate(recipe_data)

    return recipe.model_dump()
