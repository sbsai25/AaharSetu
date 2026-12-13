# AaharSetu — P4 judge Q&A (food rules, labels and costing)

**1. Does AI decide whether a food label is legally compliant?**  
No. The prototype uses deterministic Python checks loaded from versioned YAML rule packs. Each flag carries a rule identifier, severity, citation, effective date and suggested fix. The checks are decision support, not a regulator certificate.

**2. What happens if an ingredient is not in your database?**  
It is marked `allergen status unknown`; a blocking flag prevents final label approval. The maker must confirm the bought-pack ingredient/sub-ingredient list and the ingredient must be reviewed and added to the database. We do not assume it is allergen-free.

**3. How do you catch hidden allergens?**  
We map ingredient aliases and known compounds. In the demo, hing maps to wheat/gluten because some compounded hing contains wheat flour. The actual commercial pack still needs to be checked; ingredient formulations vary.

**4. How do you calculate nutrition?**  
We weight ingredient composition values by recipe quantities and express the result per 100 g. It is an estimate from raw-ingredient data and does not model cooking loss or recipe variability. Our starter dataset is provisional pending exact IFCT 2017 food-code validation, so it must not be treated as a finished commercial nutrition declaration.

**5. How do you calculate a suggested price?**  
We use the maker's own dated ingredient purchase prices plus packaging, fuel, labour and wastage. The suggested price applies a target gross margin mathematically. It is a planning aid, not an MRP recommendation or tax calculation.

**6. What happens when the maker's purchase prices are old?**  
We retain the date for each maker-entered price and warn when it is more than 30 days old. Public/reference prices are used only for percentage-change alerts; they do not replace the maker's own prices in her cost calculation.

**7. How do you know the ingredient quantities are realistic?**  
We compare the sum of recipe ingredient weights with the declared batch yield. A deviation outside the configured tolerance (10% by default) blocks final label approval and asks the maker to recheck quantities/yield.

**8. What about the 2027 rule change?**  
The team brief calls for an upcoming-change notice effective 1 July 2027. The prototype shows that notice but does not invent clause-level requirements. We need the final Gazette notification and expert review before adding enforcement rules.

**9. Is the checklist an approval?**  
No. It marks what software can check as automated and what needs a person, authority, lab or tax professional as guided. FSSAI category/eligibility, Legal Metrology applicability, GST and shelf-life validation remain guided.

**10. Has the system been legally certified?**  
No. The current rules are traceable to located official source material, but they require review against all amendments and product-specific exemptions by an FSSAI/Legal Metrology expert before commercial use.
