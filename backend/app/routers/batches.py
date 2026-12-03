"""Batch log, void, and the recall query."""
from typing import Optional

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.db import get_session
from app.deps import api_error, current_maker, own_product
from app.ledger import batches as ledger
from app.ledger.recall import recorded_buyers
from app.models import Batch, Maker, Product
from app.schemas import BatchIn, RecallBuyers, VoidIn

router = APIRouter(prefix="/batches", tags=["batches"])


def own_batch(session: Session, maker: Maker, batch_id: int) -> Batch:
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise api_error(404, "batch_not_found", f"Batch {batch_id} not found.")
    own_product(session, maker, batch.product_id)
    return batch


@router.get("", response_model=list[Batch])
def list_batches(product_id: Optional[int] = None, maker: Maker = Depends(current_maker),
                 session: Session = Depends(get_session)):
    query = select(Batch).join(Product).where(Product.maker_id == maker.id)
    if product_id is not None:
        query = query.where(Batch.product_id == product_id)
    return session.exec(query.order_by(Batch.made_on.desc(), Batch.batch_no.desc())).all()


@router.post("", response_model=Batch, status_code=201)
def log_batch(body: BatchIn, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    product = own_product(session, maker, body.product_id)
    try:
        return ledger.create_batch(session, product, body.packs, body.made_on, body.confirm_duplicate)
    except ledger.PossibleDuplicate as dup:
        raise api_error(
            409, "possible_duplicate",
            f"Batch {dup.existing.batch_no} of this product was already logged for {dup.existing.made_on}. "
            "Is this a new batch? Send again with confirm_duplicate=true.",
            existing=dup.existing.model_dump(mode="json"),
        )


@router.get("/{batch_id}", response_model=Batch)
def get_batch(batch_id: int, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    return own_batch(session, maker, batch_id)


@router.post("/{batch_id}/void", response_model=Batch)
def void(batch_id: int, body: VoidIn, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    batch = own_batch(session, maker, batch_id)
    try:
        return ledger.void_batch(session, batch, body.reason)
    except ledger.CannotVoid as err:
        raise api_error(409, "cannot_void", str(err))


@router.get("/{batch_id}/buyers", response_model=RecallBuyers)
def buyers(batch_id: int, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    return recorded_buyers(session, own_batch(session, maker, batch_id))
