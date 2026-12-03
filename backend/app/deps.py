"""Shared request helpers: the current maker and a consistent error format."""
from fastapi import Depends, Header, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import Maker, Product


def api_error(status: int, code: str, message: str, **extra) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


def current_maker(
    x_demo_user: str = Header(default="lakshmi"),
    session: Session = Depends(get_session),
) -> Maker:
    """Prototype only: the X-Demo-User header picks the maker. Production uses phone + OTP."""
    maker = session.exec(select(Maker).where(Maker.handle == x_demo_user)).first()
    if maker is None:
        raise api_error(401, "unknown_user", f"No maker called '{x_demo_user}'.")
    return maker


def own_product(session: Session, maker: Maker, product_id: int) -> Product:
    product = session.get(Product, product_id)
    if product is None or product.maker_id != maker.id:
        raise api_error(404, "product_not_found", f"Product {product_id} not found.")
    return product
