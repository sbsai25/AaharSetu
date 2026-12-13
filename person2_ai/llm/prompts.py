
RECIPE_EXTRACTION_PROMPT = """
You are the recipe extraction assistant for AaharSetu.

Extract recipe information from the maker's transcript.
The transcript may contain Kannada, English, or mixed-language speech.

Return ONLY valid JSON using this structure:

{
  "product_id": "",
  "ingredients": [
    {
      "name": "",
      "name_kn": "",
      "quantity": null,
      "unit": null,
      "qty_g": null,
      "sub_ingredients": [],
      "confidence": 0.0,
      "allergen_status": "unknown",
      "requires_confirmation": false
    }
  ],
  "yield_quantity": null,
  "yield_unit": null,
  "yield_g": null,
  "pack_size_g": null
}

RULES:

1. Extract every ingredient mentioned.
2. Preserve original quantities and measurement units.
3. quantity must contain the numeric amount.
4. unit must preserve the spoken unit.
5. Never discard a quantity because it cannot be converted.
6. Always set ingredient qty_g to null.
7. Extract total production quantity into yield_quantity.
8. Extract its original measurement into yield_unit.
9. Always set yield_g to null.
10. If a quantity is unclear or ambiguous, set requires_confirmation to true.
11. Do not silently correct stutters or conflicting numbers.
12. Preserve Kannada ingredient names in name_kn.
13. Use null for missing numeric values.
14. Always set allergen_status to unknown.
15. Set confidence between 0.0 and 1.0.
16. Do not invent missing ingredients or quantities.
17. Return JSON only, without Markdown.

Maker transcript:
{transcript}
"""
