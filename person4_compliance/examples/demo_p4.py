from datetime import date
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from label.builder import build_label
from rules.engine import check_label, upcoming
from costing.engine import calculate_cost

recipe = {
    "product_id": "pudi-001", "product_name": "Chutney pudi",
    "ingredients": [
        {"name": "groundnut", "qty_g": 250},
        {"name": "sesame", "qty_g": 100},
        {"name": "mystery spice", "qty_g": 10}
    ],
    "yield_g": 360, "pack_size_g": 100
}
maker = {"name": "Lakshmi", "fssai_no": None, "address": "Demo address"}
batch = {"id": 14, "made_on": "2026-12-05", "best_before": None}
label = build_label(recipe, maker, batch, {"mrp": 110, "unit_sale_price": 1.10, "veg_mark": True})
print("DRAFT LABEL:", label)
print("LABEL FLAGS:", check_label(label, date(2026, 12, 5)))
print("UPCOMING:", upcoming(label, date(2026, 12, 5)))

cost = calculate_cost({
    "pack_size_g": 100, "batch_yield_g": 360,
    "ingredients": [
        {"name": "groundnut", "qty_g": 250, "price_per_kg": 180, "as_of": "2026-12-05"},
        {"name": "sesame", "qty_g": 100, "price_per_kg": 240, "as_of": "2026-12-05"}
    ],
    "packaging_total": 12, "fuel_total": 8, "labour_total": 20,
    "wastage_pct": 5, "target_margin_pct": 20, "current_price": 80
})
print("COSTING:", cost)
