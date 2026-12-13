"""Maker-price freshness plus optional public/reference market movement alerts."""
from datetime import date

def price_alert(current: dict, previous: dict | None = None, as_of: date | None = None,
                threshold_pct: float = 10, max_age_days: int = 30, *,
                reference_current: dict | None = None,
                reference_previous: dict | None = None) -> dict:
    """`current` is the maker's own dated purchase price. Reference prices are only for % movement alerts."""
    if as_of is None: raise ValueError("as_of date is required")
    if threshold_pct < 0 or max_age_days < 0: raise ValueError("threshold_pct and max_age_days cannot be negative")
    current_price = float(current["price_per_kg"])
    if current_price < 0: raise ValueError("price_per_kg cannot be negative")
    current_date = date.fromisoformat(str(current["as_of"])[:10])
    age = (as_of - current_date).days
    if age < 0: raise ValueError("Current maker price date cannot be in the future")
    # Backward-compatible `previous` is treated as a reference observation, never as a cost input.
    ref_now = reference_current
    ref_before = reference_previous
    if ref_now is None and previous is not None:
        ref_now, ref_before = current, previous
    change = None
    if ref_now is not None and ref_before is not None:
        old_price = float(ref_before["price_per_kg"])
        new_price = float(ref_now["price_per_kg"])
        if old_price <= 0 or new_price < 0: raise ValueError("Reference prices must be non-negative and previous price positive")
        change = (new_price - old_price) / old_price * 100
    alert = change is not None and change >= threshold_pct
    stale = age > max_age_days
    message = (f"Reference market price for {current.get('name', 'ingredient')} increased {change:.1f}%" if alert
               else (f"{current.get('name', 'Ingredient')} purchase price is {age} days old; update it." if stale
                     else "No reference-price increase alert."))
    return {"ingredient": current.get("name", "ingredient"), "maker_price_per_kg": current_price,
            "reference_change_pct": round(change, 2) if change is not None else None,
            "change_pct": round(change, 2) if change is not None else None,
            "alert": alert, "price_stale": stale, "age_days": age, "max_age_days": max_age_days,
            "as_of": current_date.isoformat(), "maker_price_source": current.get("source", "maker"),
            "change_source": "reference_market" if change is not None else None, "message": message}
