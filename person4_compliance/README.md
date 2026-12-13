# AaharSetu — P4 Food Rules, Labels & Costing

P4-owned implementation for deterministic label checks, hidden-allergen detection, draft label construction, estimated ingredient nutrition, maker-entered costing, dated price alerts and market-readiness checklist.

## Scope and safety boundaries
- No LLM makes food-safety decisions. Rules are deterministic Python/YAML.
- An ingredient absent from `rules/allergens.yaml` is **unknown** and blocks final label approval. A maker's free-text assertion does not silently make it safe.
- Hing maps to wheat/gluten as required by the project brief; compounded hing must be checked against the actual bought pack.
- Recipe ingredient weights are checked against declared batch yield (default tolerance ±10%, configurable).
- Nutrition is an estimate only. The 31-row composition subset retains provisional values. `data/ifct_mapping_register.csv` tracks the required code/form/page mapping; no IFCT codes are claimed until directly verified against the official NIN table. It is not ready for regulatory label publication or nutrient claims.
- The 2026/2027 amendment file is a **notice only** for 1 July 2027 as specified in the team plan. It deliberately does not invent amendment clauses.
- Rules cite the located primary/official source and regulation where available, but require qualified FSSAI/Legal Metrology review against all amendments and the Gazette before production use. This prototype is not a legal opinion or compliance certification.

## Layout
```text
rules/engine.py                  rule evaluator + future notices
rules/packs/*.yaml               versioned FSSAI, Legal Metrology and 2027 notice packs
rules/allergens.yaml             ingredient/alias allergen map
rules/allergens.py               conservative ingredient resolution
rules/checklist.py               automated vs guided readiness items
label/builder.py                 recipe → draft label and nutrition estimate
data/ifct_subset.csv             31-ingredient provisional subset with IFCT mapping metadata
data/ifct_mapping_register.csv   per-ingredient IFCT food-code review register
costing/engine.py                maker-price cost per pack and suggested price
costing/price_alert.py           dated maker price freshness/change alert
contracts/schemas.md             P4 ↔ P3 interface proposal
examples/demo_p4.py              runnable end-to-end P4 demonstration
tests/                            automated unit and safety tests
```

## Setup and tests
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
python examples/demo_p4.py
```

## Integration functions
```python
from label.builder import build_label
from rules.engine import check_label, upcoming, can_finalize_label
from costing.engine import calculate_cost
from costing.price_alert import price_alert
from rules.checklist import checklist_status
```
See `contracts/schemas.md` for input/output contracts. P3 owns API/database integration and PDF rendering; P4 does not modify those modules.

## Nutrition data provenance
The project requested approximately 30 ingredients from IFCT. This starter package expands the list to 30 entries, but most rows are explicitly tagged provisional and must be reconciled to exact ICMR-NIN IFCT 2017 food codes, edible portion, raw/cooked state and units. Do not remove the provisional tag without that validation. IFCT 2017 is a raw-food composition reference, not a finished chutney-pudi laboratory analysis.

## Legal references to validate before deployment
- FSSAI, Food Safety and Standards (Labelling and Display) Regulations, 2020, current compendium and amendments: https://www.fssai.gov.in/food-law/regulations/amendments/labelling-display
- FSSAI compendium (Version VIII, 09-09-2025): https://www.fssai.gov.in/docs/food-law/regulations/Comp_Labelling%20Display_Version%20VIII_09_09_2025.pdf
- Department of Consumer Affairs, Legal Metrology (Packaged Commodities) Rules, 2011 and FAQs: https://consumeraffairs.nic.in/
- ICMR-NIN, Indian Food Composition Tables 2017: https://www.nin.res.in/ebooks/IFCT2017.pdf

The FSSAI amendment index lists later 2025 and 2026 amendments. Confirm the latest consolidated law and the exact notification behind the team's 1 July 2027 notice before encoding further checks.

### FSSAI amendment source review

The six Gazette notifications supplied for this project were reviewed and summarized in `docs/fssai_amendment_source_review.md`. The YAML pack now includes separate future notices for the 1 July 2027 amendment and the 1 July 2028 milk/milk-products logo requirement. These are informational reminders only: product-specific applicability is not inferred automatically, and expert review is still required.

### IFCT mapping status

See `docs/ifct_mapping_status.md`. No food codes have been fabricated; all 31 entries remain explicitly unverified pending direct page-level extraction from the official NIN source and confirmation of food form. The IFCT publication also requires prior written NIN permission for electronic reproduction of its data in a product.
