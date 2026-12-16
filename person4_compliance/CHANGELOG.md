# P4 implementation notes

## Completed in this package
- Replaced permissive allergen lookup with conservative recursive ingredient/sub-ingredient checks and aliases.
- Expanded the starter composition file to 30+ entries with explicit provisional provenance metadata.
- Added recipe quantity validation, yield reconciliation and a hard block for unknown ingredients.
- Expanded label output fields and implemented checks for required label data, ingredient ordering, allergen declaration, consumer-care details, MRP/unit price and upcoming notice.
- Added versioned FSSAI, Legal Metrology and 2027 notice rule packs with English/Kannada messages and citations/source notes.
- Added dated maker-price costing, wastage and gross-margin calculation, and separate reference-market movement alerts.
- Added readiness checklist, P3 contract proposal, demo, judge Q&A, expert review checklist and automated tests.

## Deliberate limitations
- Composition values are provisional pending exact IFCT 2017 food-code mapping; not for commercial nutrition labels.
- Rule packs require FSSAI/Legal Metrology expert review against all current amendments and product-specific exemptions.
- The 1 July 2027 pack is notice-only until the exact final Gazette clauses are confirmed.

## 2026-12-13 — FSSAI amendment source review
- Reviewed the six Gazette PDFs supplied in `fssai.zip`.
- Replaced the generic 1 July 2027 placeholder with source-grounded, dated notices for the 2027 amendment and the 2028 milk-logo amendment.
- Added `docs/fssai_amendment_source_review.md` with the six-notification register, commencement dates, product-specific scope and remaining validation work.
- Kept amendment notices informational; no blanket product applicability or legal certification is claimed.

## 2026-12-16 — IFCT values removed
- Removed IFCT 2017 values and mapping records until written ICMR-NIN permission is confirmed; labels now show nutrition as incomplete.
- Nutrition calculations are tested with made-up numbers.
