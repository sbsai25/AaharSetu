
from person2_ai.llm.units import convert_to_grams
from person2_ai.llm.allergen_assessment import assess_allergens


def process_recipe(recipe: dict) -> dict:
    """
    Process recipe measurements and assess allergens.

    Keeps maker confirmation separate from automated
    allergen detection.
    """

    processed = recipe.copy()
    processed_ingredients = []

    for ingredient in recipe.get("ingredients", []):
        item = ingredient.copy()

        quantity = item.get("quantity")
        unit = item.get("unit")
        ingredient_name = item.get("name")

        previously_uncertain = item.get(
            "requires_confirmation", False
        )

        if quantity is None or not unit:
            item["qty_g"] = None
            item["provisional_qty_g"] = None
            item["requires_confirmation"] = True
            item["conversion_message"] = (
                "Ingredient quantity or unit is missing."
            )
        else:
            result = convert_to_grams(
                quantity=quantity,
                unit=unit,
                ingredient=ingredient_name,
            )

            if result.requires_confirmation or previously_uncertain:
                item["qty_g"] = None
                item["provisional_qty_g"] = result.value_g
                item["requires_confirmation"] = True
                item["conversion_message"] = (
                    result.message
                    or "Measurement requires maker confirmation."
                )
            else:
                item["qty_g"] = result.value_g
                item["provisional_qty_g"] = None
                item["requires_confirmation"] = False
                item["conversion_message"] = ""

        # Automated allergen detection is separate
        # from maker-confirmed allergen status.
        item["detected_allergens"] = []
        item["allergen_detection_status"] = "not_assessed"

        processed_ingredients.append(item)

    processed["ingredients"] = processed_ingredients

    yield_quantity = processed.get("yield_quantity")
    yield_unit = processed.get("yield_unit")

    if yield_quantity is not None and yield_unit:
        yield_result = convert_to_grams(
            quantity=yield_quantity,
            unit=yield_unit,
            ingredient="total yield",
        )

        if yield_result.requires_confirmation:
            processed["yield_g"] = None
            processed["provisional_yield_g"] = yield_result.value_g
            processed["yield_requires_confirmation"] = True
        else:
            processed["yield_g"] = yield_result.value_g
            processed["provisional_yield_g"] = None
            processed["yield_requires_confirmation"] = False

        processed["yield_conversion_message"] = yield_result.message

    else:
        processed["yield_g"] = None
        processed["provisional_yield_g"] = None
        processed["yield_requires_confirmation"] = True
        processed["yield_conversion_message"] = (
            "Yield quantity or unit is missing."
        )

    # Run allergen assessment on the complete recipe.
    assessment = assess_allergens(processed)

    # Attach detected allergens to their corresponding ingredients.
    for item in processed["ingredients"]:
        ingredient_names = {
            (item.get("name") or "").strip().casefold(),
            (item.get("name_kn") or "").strip().casefold(),
        }

        matches = [
            finding
            for finding in assessment.get("detected_allergens", [])
            if (finding.get("source_ingredient") or "").strip().casefold()
            in ingredient_names
        ]

        item["detected_allergens"] = [
            {
                "allergen_id": finding.get("allergen_id"),
                "label": finding.get("label"),
                "matched_terms": finding.get("matched_terms", []),
            }
            for finding in matches
        ]

        item["allergen_detection_status"] = (
            "detected" if matches else "not_detected"
        )

        # Do not automatically mark an allergen as maker-confirmed.
        item["allergen_status"] = "unknown"

    processed["allergen_assessment"] = assessment

    return processed
