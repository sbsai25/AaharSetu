# P4 ↔ P3 integration contracts

These JSON-compatible shapes are P4's interface proposal. P3 must confirm names/types before merge. All dates are ISO-8601 (`YYYY-MM-DD`); currency is INR. P4 functions accept/return ordinary dictionaries/lists.

## Recipe
```json
{
  "product_id":"pudi-001", "product_name":"Chutney pudi",
  "ingredients":[{"name":"groundnut","name_kn":"ಕಡಲೆಕಾಯಿ","qty_g":250,
    "sub_ingredients":[],"confidence":0.98,"allergen_status":"known"}],
  "yield_g":500,"pack_size_g":100
}
```
`allergen_status` accepts `known | unknown | confirmed` from the shared plan. P4 does not trust this field to override an ingredient absent from its reviewed allergen database. Compound products must include `sub_ingredients`.

## RuleFlag
```json
{"rule_id":"LABEL_FSSAI_NUMBER","severity":"block","message_en":"...",
 "message_kn":"...","citation":"...","effective_from":"2022-07-01",
 "suggested_fix":"...","review_status":"source_located_expert_review_required"}
```
Severity: `info | warning | block`. `review_status` distinguishes source-located prototype checks from fully reviewed law.

## Label (P4 output)
```json
{
  "product_name":"Chutney pudi", "ingredients_desc_order":["groundnut","sesame"],
  "ingredient_weights_g":{"groundnut":250,"sesame":100},
  "allergens":["Contains: peanut, sesame"],"allergen_status":"known",
  "unknown_ingredients":[],"can_finalize":true,"veg_mark":true,
  "net_qty":100,"net_qty_unit":"g","batch_no":"B-014",
  "mfg_date":"2026-12-05","best_before":"2027-03-05","mrp":110,
  "unit_sale_price":1.10,"fssai_no":"...","packer_name":"...",
  "packer_address":"...","consumer_care_phone":"...","consumer_care_email":"...",
  "nutrition_per_100g":{"energy_kcal":0,"protein_g":0,"carbs_g":0,"fat_g":0},
  "nutrition_status":"provisional","nutrition_is_estimated":true,"flags":[]
}
```
P4 returns a **draft**. P3 should call `check_label(label, on_date)`, attach returned flags, and prevent final approval if any flag has `severity == "block"`. Nutrition values are ingredient-weighted estimates; only verified, applicable IFCT/lab values should be used on a commercial label.

## CostBreakdown
```json
{"ingredients":[{"name":"groundnut","qty_g":250,"price_per_kg":180,
  "as_of":"2026-12-05","source":"maker","line_cost":45}],
 "ingredients_total":45,"packaging":12,"fuel":8,"labour":20,
 "wastage_pct":5,"cost_per_pack":0,"suggested_price":0,
 "current_price":80,"currency":"INR"}
```
Maker purchase prices require `as_of`. Public/reference prices must not replace maker prices in cost calculations; use them only for market movement alerts.

## Batch / Maker fields used by P4
Maker: `name`, `language`, `district`, `fssai_no`, `address`, `consumer_care_phone`, `consumer_care_email`.
Batch: `id` (system-assigned by P3), `made_on`, `best_before`.
