
from person2_ai.llm.allergen_rules import detect_allergens


def make_recipe(*ingredients):
    return {
        "ingredients": [
            {
                "name": name,
                "name_kn": "",
                "sub_ingredients": sub_ingredients,
            }
            for name, sub_ingredients in ingredients
        ]
    }


def test_bakery_product_detects_gluten_and_milk():
    recipe = make_recipe(
        ("Wheat flour", []),
        ("Milk powder", []),
    )

    result = detect_allergens(recipe)
    detected = {
        item["allergen_id"]
        for item in result["detected_allergens"]
    }

    assert "gluten_cereals" in detected
    assert "milk" in detected


def test_soy_snack_detects_soy_and_peanuts():
    recipe = make_recipe(
        ("Soy protein", []),
        ("Groundnut", []),
    )

    result = detect_allergens(recipe)
    detected = {
        item["allergen_id"]
        for item in result["detected_allergens"]
    }

    assert "soy" in detected
    assert "peanuts_tree_nuts" in detected


def test_beverage_detects_milk():
    recipe = make_recipe(
        ("Milk", []),
        ("Sugar", []),
        ("Cardamom", []),
    )

    result = detect_allergens(recipe)

    assert any(
        item["allergen_id"] == "milk"
        for item in result["detected_allergens"]
    )


def test_hidden_allergen_in_compound_ingredient():
    recipe = make_recipe(
        ("Hing", []),
    )

    result = detect_allergens(recipe)

    assert result["requires_review"] is True
    assert len(result["unresolved_ingredients"]) == 1


def test_subingredient_reveals_hidden_gluten():
    recipe = make_recipe(
        ("Hing", ["Wheat flour", "Gum arabic"]),
    )

    result = detect_allergens(recipe)

    assert any(
        item["allergen_id"] == "gluten_cereals"
        for item in result["detected_allergens"]
    )

    assert result["requires_review"] is False


def test_sulphite_detection():
    recipe = make_recipe(
        ("Preservative E223", []),
    )

    result = detect_allergens(recipe)

    assert any(
        item["allergen_id"] == "sulphites"
        for item in result["detected_allergens"]
    )


def test_kannada_ingredient_detection():
    recipe = make_recipe(
        ("", ["ಕಡಲೆಕಾಯಿ"]),
    )

    result = detect_allergens(recipe)

    assert any(
        item["allergen_id"] == "peanuts_tree_nuts"
        for item in result["detected_allergens"]
    )


def test_unlisted_ingredient_is_not_certified_safe():
    recipe = make_recipe(
        ("Unknown ingredient", []),
    )

    result = detect_allergens(recipe)

    assert result["status"] == "no_known_allergens_detected"
