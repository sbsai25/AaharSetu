# P4 FSSAI Labelling & Display amendment source review

**Review date:** 13 December 2026  
**Basis:** Six Gazette PDFs supplied in `fssai.zip`, plus the FSSAI amendment-index screenshot supplied in this chat.  
**Status:** Source review and prototype update only; not a legal opinion or expert approval.

## What was reviewed

| Amendment shown on FSSAI index | Gazette file supplied | Commencement stated in Gazette | Main subject identified from supplied text | P4 treatment |
|---|---|---|---|---|
| 10 Sep 2021 | `Gazette_Notification_Oil_Sweetner_16_09_2021.pdf` | On Gazette publication; FBO compliance by 17 Nov 2021 | Sweetener warnings and declarations; physically refined rice bran oil in vanaspati; multi-source edible oil front-of-pack declarations and “NOT TO BE SOLD LOOSE” | Product-conditional. Must not apply to ordinary chutney pudi unless the relevant ingredient/product category is present. |
| 9 Sep 2022 | `Gazette_Notification_FSS_Label_12_09_2022.pdf` | On Gazette publication | Nutrition declaration thresholds for saturated/trans fat and cholesterol; date format for shelf life over three months; allergen/gluten exceptions and other display/date provisions | Potentially relevant to nutrition, date marking and allergen checks. Current base text and exemptions still need consolidated legal review. |
| 11 Oct 2022 | `Gazette_Notification_Labelling_14_10_2022.pdf` | 1 May 2023 | Pan masala warning and bread nomenclature/specialty ingredient criteria | Product-specific; not applicable to ordinary chutney pudi. |
| 8 Aug 2025 | `coffee chicory_gazette.pdf` | 1 July 2026 | Replaces Schedule II paragraph 2.2 for coffee-chicory mixtures, including prescribed front-of-pack declaration and coffee/chicory percentages | Product-specific; only applicable if AaharSetu supports coffee-chicory mixtures. |
| 24 Mar 2026 | `Notification dt 24_03_2026_NRC.pdf` | 1 July 2027 | Changes nutrition-information exemptions; logos for packages up to 100 cm² (with information on multi-unit packs); revised non-retail package information and identification; fortified-food logo wording; specified sweetener/pan-masala text | Future-dated. Add a review reminder; do not apply before commencement. Non-retail and product-specific applicability must be represented separately. |
| 6 Nov 2026 | `FSS(Labelling and Display) - Milk logo.pdf` | 1 July 2028 | New prescribed logo for milk and milk products, including composite milk products, with size specifications based on principal display panel area | Future-dated and category-specific. Not applicable to chutney pudi unless it is a milk/composite milk product. |

## Implementation decisions

1. Replaced the earlier generic “1 July 2027 change” placeholder with separate, source-grounded notices for the 1 July 2027 and 1 July 2028 changes.
2. Kept the 2027 notice informational because the current prototype does not model non-retail containers, package surface area, fortified-food status, infant nutrition products, sweetener combinations, or all product categories needed to evaluate applicability safely.
3. Added a separate notice for the 2028 milk logo. The logo's prescribed minimum dimensions are in the Gazette; this prototype does not yet render or validate the logo artwork.
4. Recorded the 2021, 2022 and 2025 amendments in this register. Their product-specific provisions must only be activated when the product type and ingredients establish applicability.
5. Kept the source status as `source_reviewed_expert_review_required`. This means the Gazette text was inspected, not that a qualified regulatory expert has approved the interpretation.

## Important details from the supplied Gazettes

### 2021 amendment

The supplied notification includes specific sweetener-related warnings, including the sorbitol/sorbitol syrup warning at 10% or more, and requirements for multi-source edible oils. It also specifies a physically refined rice bran oil declaration when that ingredient is used in vanaspati. These are not universal declarations for all packaged foods.

### 9 September 2022 amendment

The supplied text says saturated fat and trans fat are to be given only if total fat content is more than 0.5% in the final food; cholesterol is to be given only for products containing fats of animal origin and where total fat is more than 0.5%. It also permits DD/MM/YY for products with shelf life over three months and includes specific allergen/gluten exceptions. These clauses need to be reconciled with the consolidated regulation and any later changes before being encoded as unconditional logic.

### 11 October 2022 amendment

The supplied text introduces specific bread naming and specialty-ingredient thresholds and a pan masala warning. These provisions are product-specific.

### 8 August 2025 amendment

The supplied notification changes coffee-chicory mixture declarations from 1 July 2026. It prescribes front-of-pack wording and declaration of coffee and chicory percentages for regular and instant mixtures.

### 24 March 2026 amendment

The supplied Gazette states commencement on 1 July 2027. Among other changes, it revises nutrition-information exemptions, adds a small-package logo provision (surface area not more than 100 cm², with information on multi-unit packages), revises non-retail package mandatory information and accompanying-document rules, requires non-retail identification, and updates specified Schedule I and II declarations.

### 6 November 2026 amendment

The supplied Gazette is the **Second Amendment Regulations, 2026**, effective 1 July 2028. It inserts a Schedule I requirement for the specified logo on milk and milk products, including composite milk products, with minimum logo dimensions varying by principal display panel area.

## Outstanding work before real-world deployment

- Obtain and review the latest consolidated FSSAI Labelling and Display text and every subsequent notification, including any notifications not included in the six supplied PDFs.
- Have an FSSAI regulatory professional confirm clause interpretation, applicability, exemptions, effective dates and the correct treatment of product categories.
- Add structured product attributes (e.g. food category, retail/non-retail, package area, fortified status, milk-product status, sweetener types) before attempting automated applicability checks.
- Add tests for each implemented clause and ensure future rules are not applied before their commencement dates.
- Do not treat this document or the prototype YAML as legal certification.
