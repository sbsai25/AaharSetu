
import pytest

from person2_ai.llm.allergen_assessment import assess_allergens


def make_recipe(*ingredients, cross_contact="not_reported"):
    return {
        "ingredients": [
            {
                "name": name,
                "name_kn": kannada,
                "sub_ingredients": sub_ingredients,
            }
            for name, kannada, sub_ingredients in ingredients
        ],
        "cross_contact_status": cross_contact,
    }


@pytest.mark.parametrize(
    "ingredient, expected",
    [
        ("Wheat flour", "gluten_cereals"),
        ("Barley", "gluten_cereals"),
        ("Oats", "gluten_cereals"),
        ("Prawn", "crustaceans"),
        ("Milk powder", "milk"),
        ("Egg white", "eggs"),
        ("Fish sauce", "fish"),
        ("Almond", "peanuts_tree_nuts"),
        ("Soy protein", "soy"),
        ("E223", "sulphites"),
    ],
)
def test_allergen_category_coverage(ingredient, expected):
    recipe = make_recipe((ingredient, "", []))
    result = assess_allergens(recipe)

    detected = {
        item["allergen_id"]
        for item in result["detected_allergens"]
    }

    assert expected in detected


def test_hidden_wheat_in_hing():
    recipe = make_recipe(
        ("Hing", "ಹಿಂಗು", ["Wheat flour", "Gum arabic"])
    )

    result = assess_allergens(recipe)

    assert any(
        item["allergen_id"] == "gluten_cereals"
        for item in result["detected_allergens"]
    )


def test_unknown_hing_requires_supplier_review():
    recipe = make_recipe(("Hing", "ಹಿಂಗು", []))
    result = assess_allergens(recipe)

    assert result["ingredient_status"] == "unverified"
    assert result["overall_status"] == "review_required"


def test_kannada_peanut_detection():
    recipe = make_recipe(("", "ಕಡಲೆಕಾಯಿ", []))
    result = assess_allergens(recipe)

    assert any(
        item["allergen_id"] == "peanuts_tree_nuts"
        for item in result["detected_allergens"]
    )


def test_unrelated_word_does_not_match_wheat():
    recipe = make_recipe(("Buckwheat", "", []))
    result = assess_allergens(recipe)

    detected = {
        item["allergen_id"]
        for item in result["detected_allergens"]
    }

    assert "gluten_cereals" not in detected


def test_possible_cross_contact_is_flagged():
    recipe = make_recipe(
        ("Rice", "", []),
        cross_contact="possible",
    )

    result = assess_allergens(recipe)

    assert result["cross_contact"]["requires_review"] is True
    assert result["overall_status"] == "review_required"


def test_never_certifies_allergen_free():
    recipe = make_recipe(("Rice", "", []))
    result = assess_allergens(recipe)

    assert result["allergen_free_certified"] is False
