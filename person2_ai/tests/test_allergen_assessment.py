
from person2_ai.llm.allergen_assessment import assess_allergens


def test_detected_allergen_requires_review():
    recipe = {
        "ingredients": [
            {
                "name": "Wheat flour",
                "name_kn": "",
                "sub_ingredients": [],
            }
        ],
        "cross_contact_status": "not_reported",
    }

    result = assess_allergens(recipe)

    assert result["ingredient_status"] == "detected"
    assert result["overall_status"] == "review_required"
    assert result["allergen_free_certified"] is False


def test_possible_cross_contact_requires_review():
    recipe = {
        "ingredients": [
            {
                "name": "Rice",
                "name_kn": "",
                "sub_ingredients": [],
            }
        ],
        "cross_contact_status": "possible",
    }

    result = assess_allergens(recipe)

    assert result["cross_contact"]["requires_review"] is True
    assert result["overall_status"] == "review_required"


def test_unknown_cross_contact_requires_review():
    recipe = {
        "ingredients": [
            {
                "name": "Rice",
                "name_kn": "",
                "sub_ingredients": [],
            }
        ]
    }

    result = assess_allergens(recipe)

    assert result["cross_contact"]["status"] == "unknown"
    assert result["overall_status"] == "review_required"


def test_compound_ingredient_requires_review():
    recipe = {
        "ingredients": [
            {
                "name": "Hing",
                "name_kn": "",
                "sub_ingredients": [],
            }
        ],
        "cross_contact_status": "confirmed",
    }

    result = assess_allergens(recipe)

    assert result["ingredient_status"] == "unverified"
    assert result["overall_status"] == "review_required"


def test_never_certifies_allergen_free():
    recipe = {
        "ingredients": [
            {
                "name": "Rice",
                "name_kn": "",
                "sub_ingredients": [],
            }
        ],
        "cross_contact_status": "not_reported",
    }

    result = assess_allergens(recipe)

    assert result["allergen_free_certified"] is False
