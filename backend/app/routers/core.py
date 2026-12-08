"""Maker, products, recipes and prices."""
from datetime import date

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.db import get_session
from app.deps import api_error, current_maker, own_product
from app.models import IngredientPrice, Maker, PriceSource, Product, Recipe
from app.schemas import PriceIn, RecipeIn

router = APIRouter(tags=["maker and products"])


@router.get("/me", response_model=Maker)
def me(maker: Maker = Depends(current_maker)):
    return maker


@router.get("/products", response_model=list[Product])
def list_products(maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    return session.exec(select(Product).where(Product.maker_id == maker.id)).all()


@router.get("/products/{product_id}", response_model=Product)
def get_product(product_id: int, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    return own_product(session, maker, product_id)


def latest_recipe(session: Session, product_id: int) -> Recipe | None:
    return session.exec(
        select(Recipe).where(Recipe.product_id == product_id).order_by(Recipe.version.desc())
    ).first()


@router.get("/products/{product_id}/recipe", response_model=Recipe)
def get_recipe(product_id: int, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    own_product(session, maker, product_id)
    recipe = latest_recipe(session, product_id)
    if recipe is None:
        raise api_error(404, "recipe_not_found", "This product has no recipe yet.")
    return recipe


@router.put("/products/{product_id}/recipe", response_model=Recipe)
def save_recipe(product_id: int, body: RecipeIn, maker: Maker = Depends(current_maker),
                session: Session = Depends(get_session)):
    """Saves a NEW version. Old versions are kept so past labels can be explained."""
    own_product(session, maker, product_id)
    previous = latest_recipe(session, product_id)
    recipe = Recipe(
        product_id=product_id,
        version=(previous.version + 1) if previous else 1,
        ingredients=[i.model_dump() for i in body.ingredients],
        yield_g=body.yield_g,
        confirmed=False,
    )
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    return recipe


@router.post("/products/{product_id}/recipe/confirm", response_model=Recipe)
def confirm_recipe(product_id: int, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    """She taps 'Yes, that's my recipe' on the confirm card. Refused while any amount is missing."""
    own_product(session, maker, product_id)
    recipe = latest_recipe(session, product_id)
    if recipe is None:
        raise api_error(404, "recipe_not_found", "This product has no recipe yet.")
    missing = [i["name"] for i in recipe.ingredients if i.get("qty_g") is None]
    if missing:
        raise api_error(409, "missing_quantity", f"Ask her how much first: {', '.join(missing)}.", missing=missing)
    recipe.confirmed = True
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    return recipe


@router.get("/prices", response_model=list[IngredientPrice])
def list_prices(maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    return session.exec(
        select(IngredientPrice).where(IngredientPrice.maker_id == maker.id).order_by(IngredientPrice.name)
    ).all()


@router.put("/prices/{name}", response_model=IngredientPrice)
def set_price(name: str, body: PriceIn, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    """She tells us what she paid. Dated today; this is the price costing uses."""
    price = session.exec(
        select(IngredientPrice).where(IngredientPrice.maker_id == maker.id, IngredientPrice.name == name,
                                      IngredientPrice.source == PriceSource.maker)
    ).first() or IngredientPrice(maker_id=maker.id, name=name, price_per_kg=body.price_per_kg, as_of=date.today())
    price.price_per_kg = body.price_per_kg
    price.as_of = date.today()
    session.add(price)
    session.commit()
    session.refresh(price)
    return price
