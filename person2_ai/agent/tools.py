
from person2_ai.llm.recipe_processor import process_recipe


class AgentTools:
    """Controlled tools available to the AaharSetu agent."""

    def process_recipe(self, recipe: dict) -> dict:
        """Convert measurements and assess recipe allergens."""

        return process_recipe(recipe)

    def get_confirmation_requirements(self, recipe: dict) -> list[str]:
        """Identify information that the maker must clarify."""

        questions = []

        for ingredient in recipe.get("ingredients", []):
            name = ingredient.get("name", "Unknown ingredient")

            if ingredient.get("requires_confirmation"):
                questions.append(
                    f"Please confirm the quantity and unit for {name}."
                )

            if ingredient.get("allergen_detection_status") == "detected":
                allergens = ingredient.get("detected_allergens", [])

                for allergen in allergens:
                    label = allergen.get("label", "Unknown allergen")

                    questions.append(
                        f"{name}: detected allergen - {label}. "
                        "Please verify the ingredient information."
                    )

            if ingredient.get("allergen_detection_status") == "not_assessed":
                questions.append(
                    f"Allergen assessment is pending for {name}."
                )

        if recipe.get("yield_requires_confirmation"):
            questions.append(
                "Please confirm the total production quantity."
            )

        assessment = recipe.get("allergen_assessment", {})

        if assessment.get("cross_contact", {}).get(
            "requires_review", False
        ):
            questions.append(
                "Cross-contact information is unknown. "
                "Please verify with the maker or supplier."
            )

        for unresolved in assessment.get(
            "unresolved_ingredients", []
        ):
            name = (
                unresolved.get("ingredient")
                if isinstance(unresolved, dict)
                else str(unresolved)
            )

            questions.append(
                f"Please verify the supplier information for {name}."
            )

        return list(dict.fromkeys(questions))

    def get_allergen_warnings(self, recipe: dict) -> list[dict]:
        """Return detected allergens and unresolved allergen risks."""

        assessment = recipe.get("allergen_assessment", {})

        return {
            "detected_allergens": assessment.get(
                "detected_allergens", []
            ),
            "unresolved_ingredients": assessment.get(
                "unresolved_ingredients", []
            ),
            "cross_contact": assessment.get(
                "cross_contact", {"status": "unknown"}
            ),
            "overall_status": assessment.get(
                "overall_status", "review_required"
            ),
            "allergen_free_certified": False,
        }

    def get_recipe_summary(self, recipe: dict) -> dict:
        """Return a compact recipe summary for the confirmation screen."""

        ingredients = recipe.get("ingredients", [])

        return {
            "product_id": recipe.get("product_id", ""),
            "ingredients_count": len(ingredients),
            "ingredients": [
                {
                    "name": item.get("name"),
                    "name_kn": item.get("name_kn"),
                    "quantity": item.get("quantity"),
                    "unit": item.get("unit"),
                    "qty_g": item.get("qty_g"),
                    "allergen_status": item.get(
                        "allergen_status", "unknown"
                    ),
                    "allergen_detection_status": item.get(
                        "allergen_detection_status", "not_assessed"
                    ),
                    "detected_allergens": item.get(
                        "detected_allergens", []
                    ),
                }
                for item in ingredients
            ],
            "yield_g": recipe.get("yield_g"),
            "pack_size_g": recipe.get("pack_size_g"),
        }

    def run(self, tool_name: str, **kwargs):
        """Execute an explicitly registered tool."""

        available_tools = {
            "process_recipe": self.process_recipe,
            "get_confirmation_requirements":
                self.get_confirmation_requirements,
            "get_allergen_warnings": self.get_allergen_warnings,
            "get_recipe_summary": self.get_recipe_summary,
        }

        if tool_name not in available_tools:
            raise ValueError(f"Unknown agent tool: {tool_name}")

        return available_tools[tool_name](**kwargs)
