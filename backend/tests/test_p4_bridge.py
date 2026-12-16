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


def _lakshmi_like():
    maker = Maker(name="Lakshmi", address="Mysuru, Karnataka", fssai_no=None,
                  handle="bridge-test", district="Mysuru", phone="000")
    product = Product(name="Pudi", name_kn="ಪುಡಿ", code_prefix="P", category="powder",
                      pack_size_g=100, current_price=80, shelf_life_days=30, maker_id=1,
                      costing_inputs={"packaging_per_pack": 2})
    recipe = Recipe(product_id=1, version=1, yield_g=1000,
                    ingredients=[{"name": "groundnut", "qty_g": 900}, {"name": "salt", "qty_g": 100}])
    return maker, product, recipe


def test_cost_lists_ingredients_without_her_price_so_she_is_asked():
    _, product, recipe = _lakshmi_like()
    groundnut = IngredientPrice(maker_id=1, name="groundnut", price_per_kg=100,
                                source=PriceSource.maker, as_of=date.today())
    result = bridge.cost(product, recipe, [groundnut], date.today())  # no price for salt
    assert "salt" in result.stale_prices
    assert "groundnut" not in result.stale_prices


def test_stand_ins_still_work_when_p4_code_is_not_loaded(monkeypatch):
    """If P4's code fails to load, the demo must keep running on the stand-ins (called with backend models)."""
    monkeypatch.setattr(bridge, "_real", lambda key: None)
    maker, product, recipe = _lakshmi_like()
    label = bridge.build_label(maker, product, recipe)
    assert label.product_name == "Pudi"
    assert isinstance(bridge.check_label(label, date.today()), list)
    assert bridge.upcoming(label) == []
    groundnut = IngredientPrice(maker_id=1, name="groundnut", price_per_kg=100,
                                source=PriceSource.maker, as_of=date.today())
    assert bridge.cost(product, recipe, [groundnut], date.today()).cost_per_pack > 0


def test_label_template_is_checked_by_p4_without_batch_fields_blocking():
    """Before any batch, batch code / dates are info ("filled in for each batch"); her phone is the consumer-care contact."""
    maker, product, recipe = _lakshmi_like()
    maker.fssai_no = "21226000000000"
    recipe.ingredients = [{"name": "groundnut", "qty_g": 900}, {"name": "hing", "qty_g": 100}]
    label = bridge.build_label(maker, product, recipe)
    assert "wheat/gluten" in label.allergens
    flags = {f.rule_id: f for f in bridge.check_label(label, date.today())}
    assert flags["LABEL_BATCH"].severity == "info"
    assert "LM_CONSUMER_CARE" not in flags
    assert "LM_UNIT_SALE_PRICE" not in flags
    assert label.unit_sale_price == "₹80.00 per 100 g"  # ₹80 for a 100 g pack


def test_cost_matches_her_prices_when_gemini_uses_another_name():
    def price(name, per_kg):
        return IngredientPrice(maker_id=1, name=name, price_per_kg=per_kg, as_of=date.today(), source=PriceSource.maker)

    def recipe(*names):
        return Recipe(product_id=1, version=1, yield_g=600, confirmed=True,
                      ingredients=[{"name": n, "qty_g": 200} for n in names])

    product = Product(id=1, name="Chutney Pudi", name_kn="", code_prefix="CP", category="powder", pack_size_g=100,
                      current_price=80, shelf_life_days=30, maker_id=1, costing_inputs={"packaging_per_pack": 2})
    prices = [price("groundnut", 140), price("roasted gram", 120), price("dry red chilli (byadagi)", 380)]
    same = bridge.cost(product, recipe("groundnut", "roasted gram", "dry red chilli (byadagi)"), prices, date.today())
    other = bridge.cost(product, recipe("Peanuts", "Roasted split gram", "Dry red chili"), prices, date.today())
    assert other.stale_prices == []
    assert other.cost_per_pack == same.cost_per_pack
    # a name nobody knows is still asked about, never priced by guessing
    assert bridge.cost(product, recipe("mystery masala"), prices, date.today()).stale_prices == ["mystery masala"]
