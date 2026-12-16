# AaharSetu Qualified Food Regulatory Expert Review Checklist (Phase 2)

> **IMPORTANT STATUS NOTICE:** This checklist identifies unresolved regulatory, scientific, and provenance items for review by a qualified FSSAI / Legal Metrology regulatory expert. **Nothing in AaharSetu (`person4_compliance` or `foscos`) constitutes certified legal compliance or expert sign-off.**

---

## 1. Unresolved Legal Interpretations
- [ ] **Reg 5(3) Nutrition Exemptions vs. Multi-Ingredient Chutney Pudi:** Confirm whether regional dry chutney powder blends containing roasted pulses, groundnuts, dry coconut, and chillies (`Lakhsmi's Chutney Pudi`) qualify for Reg 5(3) herb/spice/condiment exemptions OR must print full Reg 5(3) nutrition panels unless pack surface area <= 100 cm² under Reg 8.
- [ ] **Reg 2.9.20 Mixed Masala Powder Applicability:** Confirm whether roasted pulse/peanut chutney podis (`~70%` pulse/nut/coconut, `~18%` spices/curry leaves/tamarind) satisfy Reg 2.9.20 *Mixed Masala Powder* composition limits (requiring mandatory minimum `% Spice Content` and `% Salt` if `>5%`), OR classify as horizontal *Seasonings & Condiments* (`FCS 12.2.2`).
- [ ] **Reg 2.12 Proprietary Food vs. Deviation Proviso:** Verify that traditional non-novel regional dry chutney podis are NOT needlessly forced into Reg 2.12 Proprietary Food (Central License, Rs 7,500/yr), while ensuring no standardized food deviating on quality specs is wrongly filed as proprietary.
- [ ] **Gazette 9 Sep 2022 Nutrition Thresholds & Date Formats:** Confirm consolidated interpretation of the `>0.5%` total-fat trigger for Saturated Fat / Trans Fat / Animal-Origin Cholesterol and `DD/MM/YY` date-marking option for products with shelf life `> 3 months`.
- [ ] **Legal Metrology Food-Article Interface (Rules 6(1)(d), 6(11), 26(a)):** Verify DoCA FAQ treatment exempting pre-packaged foods from Rule 6(1)(d) when compliant with FSSAI Reg 5(10), Unit Sale Price (`Rule 6(11)`) rounding precision, and `10g-20g` vs `<=10g` small-pack boundaries.
- [ ] **Future Amendments Not Yet In Force (`24 Mar 2026` eff. `1 Jul 2027` & `6 Nov 2026` eff. `1 Jul 2028`):** Confirm small-pack `<=100 cm²` logo specs, non-retail container disclosures, and Schedule I Milk Logo (for dairy products only) before their statutory commencement dates.

## 2. Provisional Additive Limits (`additives.yaml` -> `needs_review`)
- [ ] **INS 211 (Sodium benzoate):** Numeric MPL (mg/kg as benzoic acid) & Note 91 combined benzoate/sorbate formula across `12.6` vs `04.2.2.6` / Reg 2.3.42 Pickles (`needs_review`; already confirmed prohibited under Reg 2.9.19 Curry Powder).
- [ ] **INS 202 (Potassium sorbate):** Exact sorbic-acid mg/kg limits across `07.0` Bakery vs `12.6` Sauces (`needs_review`; confirm Reg 2.9.20 Mixed Masala exclusions).
- [ ] **INS 223 (Sodium metabisulphite):** Exact Appendix A residual SO2 caps across `04.2.2` vs `12.2.2` Note 223 sub-categories (`needs_review`; `>= 10 mg/kg` Reg 5(14)(h) `"Contains Sulphite"` mandate already flagged).
- [ ] **INS 551 (Silicon dioxide, amorphous):** `15,000 mg/kg` verified for `12.2.1` & `12.2.2`; confirm `12.6` and `12.1` sub-category limits separately (never cross-applied).
- [ ] **INS 414 (Acacia gum / Gum arabic):** Confirm compounded asafoetida (hing) Reg 2.9 binder carry-over threshold vs Reg 5(2) technological function declaration (`needs_review`).
- [ ] **INS 330, INS 300, INS 322, INS 500(ii), INS 420:** Confirm Table-1 GMP exclusions, Reg 2.4 papad `INS 500(ii)` alkaline-salt rules, and `INS 420` `>=10%` polyol laxative warning text under 10 Sep 2021 Gazette.

## 3. Nutrition Data Gaps (`ifct_subset.csv` & `builder.py`)
> IFCT values are not included in the current version (see `ifct_mapping_status.md`). These items apply before they are added back.

- [ ] **Official NIN PDF Page Check & Redistribution Rights:** Obtain ICMR-NIN IFCT 2017 page-by-page verification and written NIN permission before commercial deployment.
- [ ] **Unextracted Reg 5(3) Micronutrients:** Complete Table 6 (`total_sugars_g`), Table 7 (`saturated_fat_g`), `trans_fat_g` (especially commercial oils/ghee), `cholesterol_mg` (for ghee `T013`, milk `L002`, paneer `L003`), and Table 5 (`sodium_mg` for spices/millets/pulses currently left `None`/unknown).
- [ ] **Salt Sodium Assay (`salt`):** Verify supplier NaCl purity / iodine grade (AaharSetu refuses to assume `0 mg` sodium and leaves `sodium_mg` blank until supplier assay / analytical value is verified).
- [ ] **Processed Ingredients Without Raw IFCT 2017 Match:** Validate moisture loss / roasting conversions for `roasted gram` (`legacy_nin_proxy_needs_review`), `dry coconut / roasted groundnut`, `rice flour`, `besan`, `curry leaves` (fresh vs dried), and compounded `hing`.
- [ ] **Laboratory Validation Testing:** Arrange NABL-accredited testing of actual Chutney Pudi & regional batches where Reg 5(3) exemptions do not apply.

## 4. Food-Category Uncertainties (`food_categories.yaml`)
- [ ] **`dry_chutney_powder` Selection:** Confirm FoSCoS Karnataka licensing treatment between **`12.2.2 Seasonings & condiments`** (primary candidate), **`12.2.1 Mixed Masala Powder (Reg 2.9.20)`**, **`18.2 Indian Traditional Mixes`**, and **`99 Proprietary Food (Reg 2.12)`**.
- [ ] **`pickles_condiments` Split:** Confirm fruit pickles (`04.1.2.6` — mango/lemon) vs vegetable pickles/thokku (`04.2.2.6` — Reg 2.3.42).
- [ ] **`snacks` & `traditional_sweets`:** Confirm FoSCoS Category `15.0` vs Section 16(5) Category `18.1 / 18.2` selection and verify Form B `>500 L/day` milk trigger for dairy sweets.
- [ ] **`papad_cereal_mixes`:** Confirm dry `papad / happala / sandige` vs wet fermented dosa batter mapping under `06.6 / 06.7`.

## 5. Allergen Exemptions & Ambiguous Kannada Terms
- [ ] **Reg 5(14) Refined vs. Cold-Pressed Oils:** Legal verification of allergen exemption scope for refined vs unrefined/cold-pressed `groundnut oil`, `sesame oil`, and `mustard oil` (currently kept conservative — `peanut` / `sesame` / `mustard` flagged).
- [ ] **Compounded Hing (`< 5%`) Declaration:** Confirm compound wheat flour & INS 414 disclosure obligation even when hing is `0.47%` (`5 g / 1055 g`) in Lakshmi's recipe (AaharSetu conservatively propagates `wheat/gluten`).
- [ ] **Ambiguous Alias Clarification Flow:** Confirm Kannada disambiguation prompts (e.g., `kadale / ಕಡಲೆ` -> `chana dal` vs `groundnut`, bare `oil / ಎಣ್ಣೆ`, `flour / ಹಿಟ್ಟು`) and `"May Contain: ..."` shared-mill SOP evidence criteria.

## 6. Incomplete Citations & Live Portal Blockers
- [ ] **Incomplete Citations:** Finalize exact sub-clause citations for `LM_MANUFACTURE_MONTH_YEAR` and `FSSAI_2027_CHANGE_NOTICE` unmodeled PDP/non-retail parameters; add `ifct_page` numbers upon NIN PDF access.
- [ ] **Kannada Regulatory Terminology Review:** Have a fluent Kannada food-safety specialist verify `message_kn` / `requirement_kn` strings without altering mandatory English statutory wordings (`Contains: ...`, `MRP Rs. ...`).
- [ ] **Reviewer Sign-Off:** Record Reviewer Name, FSSAI/Regulatory Credentials, Date, and Approved Revision before production use.
