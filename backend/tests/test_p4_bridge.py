from datetime import date

from app import bridge
from app.models import Maker, Product, Recipe, IngredientPrice, PriceSource


def test_p4_modules_resolve_to_real_implementations():
    status = bridge.status()
    for key in (
        "p4.allergens.lookup",
        "p4.label_builder.build_label",
        "p4.rules_engine.check_label",
        "p4.rules_engine.upcoming",
        "p4.costing.cost",
        "p4.checklist.market_readiness",
    ):
        assert status[key]["source"] == "real", (key, status[key])


def test_real_p4_allergen_lookup_and_unknown_block():
    assert bridge.allergen_lookup("hing").allergens
    assert bridge.allergen_lookup("not-in-database").status == "unknown"


def test_real_p4_label_and_rule_adapters():
    maker = Maker(name="Lakshmi", address="Mysuru, Karnataka", fssai_no=None,
                  handle="bridge-test", district="Mysuru", phone="000")
    product = Product(name="Chutney pudi", name_kn="ಚಟ್ನಿ ಪುಡಿ", code_prefix="CP",
                      category="powder", pack_size_g=100, current_price=80,
                      shelf_life_days=30, maker_id=1)
    recipe = Recipe(product_id=1, version=1, yield_g=100,
                    ingredients=[{"name":"hing","qty_g":5},{"name":"groundnut","qty_g":95}])
    label = bridge.build_label(maker, product, recipe)
    flags = bridge.check_label(label, date.today())
    assert label.product_name == "Chutney pudi"
    assert "wheat/gluten" in label.allergens
    assert flags


def test_real_p4_cost_adapter():
    maker_price = IngredientPrice(maker_id=1, name="groundnut", price_per_kg=100,
                                  source=PriceSource.maker, as_of=date.today())
    product = Product(name="Pudi", name_kn="ಪುಡಿ", code_prefix="P", category="powder",
                      pack_size_g=100, current_price=80, shelf_life_days=30, maker_id=1,
                      costing_inputs={"packaging_per_pack": 2, "fuel_per_kg_made": 10,
                                      "labour_hours_per_kg": 1, "labour_rate_per_hour": 20})
    recipe = Recipe(product_id=1, version=1, yield_g=1000,
                    ingredients=[{"name":"groundnut","qty_g":1000}])
    result = bridge.cost(product, recipe, [maker_price], date.today())
    assert result.cost_per_pack > 0
    assert result.suggested_price > 0
