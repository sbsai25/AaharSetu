
from dataclasses import dataclass


@dataclass
class ConversionResult:
    value_g: float | None
    requires_confirmation: bool
    message: str = ""


# Standard mass conversions to grams
FIXED_MASS_UNITS = {
    "kg": 1000,
    "kilo": 1000,
    "kilogram": 1000,
    "kilograms": 1000,
    "ಕಿಲೋ": 1000,
    "ಕೆಜಿ": 1000,
    "ಕೆ.ಜಿ": 1000,
    "ಕೆ.ಜಿ.": 1000,
    "ಕಿಲೊ": 1000,
    "ಕಿಲೋಗ್ರಾಂ": 1000,
    "ಕಿಲೋಗ್ರಾಮ್": 1000,
    "kgs": 1000,

    "g": 1,
    "gram": 1,
    "grams": 1,
    "ಗ್ರಾಂ": 1,
    "ಗ್ರಾಮ್": 1,  # speech-to-text writes both spellings, even in one sentence
    "ಗ್ರಾಮ": 1,
    "gm": 1,
    "gms": 1,

    "half kg": 500,
    "ardha kg": 500,
    "ಅರ್ಧ ಕೆಜಿ": 500,
    "ಅರ್ಧ ಕಿಲೋ": 500,

    "quarter kg": 250,
    "quarter kilo": 250,
    "ಕಾಲು ಕೆಜಿ": 250,
    "ಕಾಲು ಕಿಲೋ": 250,
}


# Volume units cannot be directly converted to mass.
VOLUME_UNITS = {
    "litre",
    "liter",
    "litres",
    "liters",
    "ಲೀಟರ್",
    "l",
    "ml",
    "millilitre",
    "milliliter",
}


# Household measurements need ingredient-specific verification.
UNCERTAIN_UNITS = {
    "hidi",
    "ಹಿಡಿ",
    "handful",
    "chamcha",
    "ಚಮಚ",
    "spoon",
    "spoons",
}


# Pav is retained as a provisional convention.
# Verify the local measurement before using it in production.
PROVISIONAL_UNITS = {
    "pav": 250,
    "ಪಾವು": 250,
}


# Add entries only after measuring and verifying them.
INGREDIENT_CONVERSIONS = {}


def convert_to_grams(
    quantity: float,
    unit: str,
    ingredient: str | None = None,
) -> ConversionResult:

    unit = " ".join(unit.strip().lower().split())

    ingredient_key = (
        ingredient.strip().lower()
        if ingredient
        else None
    )

    # Known mass units
    if unit in FIXED_MASS_UNITS:
        return ConversionResult(
            value_g=quantity * FIXED_MASS_UNITS[unit],
            requires_confirmation=False,
        )

    # Provisional local units
    if unit in PROVISIONAL_UNITS:
        return ConversionResult(
            value_g=quantity * PROVISIONAL_UNITS[unit],
            requires_confirmation=True,
            message="Pav conversion is provisional. Confirm the local measurement.",
        )

    # Ingredient-specific household conversions
    if unit in UNCERTAIN_UNITS:
        key = (ingredient_key, unit)

        if key in INGREDIENT_CONVERSIONS:
            return ConversionResult(
                value_g=quantity * INGREDIENT_CONVERSIONS[key],
                requires_confirmation=False,
            )

        return ConversionResult(
            value_g=None,
            requires_confirmation=True,
            message=(
                f"Weight of {unit} for "
                f"{ingredient or 'this ingredient'} needs confirmation."
            ),
        )

    # Volume units require ingredient density.
    if unit in VOLUME_UNITS:
        return ConversionResult(
            value_g=None,
            requires_confirmation=True,
            message=(
                "Volume cannot be directly converted to grams "
                "without ingredient density."
            ),
        )

    return ConversionResult(
        value_g=None,
        requires_confirmation=True,
        message=f"Unknown measurement unit: {unit}",
    )
