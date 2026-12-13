"""Market-readiness checklist. 'automated' is a software check, not regulator approval."""
def checklist_status(maker: dict, product: dict) -> list[dict]:
    label_flags = product.get("flags") or []
    blocking = any(x.get("severity") == "block" for x in label_flags)
    return [
      {"item":"FSSAI registration/licence", "status":"guided" if not maker.get("fssai_no") else "guided",
       "note":"Human verification required: correct registration/licence category, eligibility, premises and displayed number must be checked on FoSCoS."},
      {"item":"Food label review", "status":"automated" if product.get("label_checked") and not blocking else "guided",
       "note":"Automated rule checks can identify missing fields; current law, exemptions, print layout and expert sign-off remain guided."},
      {"item":"Legal Metrology", "status":"guided",
       "note":"Verify packaged-commodity coverage/exemptions, net quantity, MRP inclusive of taxes, unit sale price and consumer-care declarations."},
      {"item":"GST for inter-state sales", "status":"guided",
       "note":"Tax registration and exemptions depend on turnover, supply type and current GST law; obtain tax advice."},
      {"item":"Shelf-life test", "status":"guided",
       "note":"Shelf life must be supported by suitable product/process/storage validation; never infer it from recipe data."},
    ]
