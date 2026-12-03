"""Batch records: system-assigned numbers, duplicate check, void instead of delete."""
import secrets
from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session, func, select

from app.models import Batch, BatchStatus, Order, Product

# No 0/O, 1/I/L, so a code read aloud or typed from a sticker isn't misread.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


class PossibleDuplicate(Exception):
    def __init__(self, existing: Batch):
        self.existing = existing


class CannotVoid(Exception):
    pass


def next_batch_no(session: Session, product_id: int) -> int:
    """Numbers are never reused, not even after a batch is voided."""
    highest = session.exec(select(func.max(Batch.batch_no)).where(Batch.product_id == product_id)).one()
    return (highest or 0) + 1


def new_code(session: Session, prefix: str, batch_no: int) -> str:
    while True:
        suffix = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
        code = f"{prefix}{batch_no}-{suffix}"
        if session.exec(select(Batch).where(Batch.code == code)).first() is None:
            return code


def find_same_day(session: Session, product_id: int, made_on: date) -> Optional[Batch]:
    return session.exec(
        select(Batch).where(
            Batch.product_id == product_id,
            Batch.made_on == made_on,
            Batch.status != BatchStatus.void,
        )
    ).first()


def create_batch(
    session: Session,
    product: Product,
    packs: int,
    made_on: Optional[date] = None,
    confirm_duplicate: bool = False,
) -> Batch:
    made_on = made_on or date.today()
    if not confirm_duplicate:
        existing = find_same_day(session, product.id, made_on)
        if existing is not None:
            raise PossibleDuplicate(existing)

    batch_no = next_batch_no(session, product.id)
    batch = Batch(
        product_id=product.id,
        batch_no=batch_no,
        code=new_code(session, product.code_prefix, batch_no),
        made_on=made_on,
        packs=packs,
        best_before=made_on + timedelta(days=product.shelf_life_days),
    )
    session.add(batch)
    session.commit()
    session.refresh(batch)
    return batch


def void_batch(session: Session, batch: Batch, reason: str) -> Batch:
    if batch.status != BatchStatus.active:
        raise CannotVoid(f"Batch is {BatchStatus(batch.status).value}; only an active batch can be voided.")
    has_orders = session.exec(select(Order).where(Order.batch_id == batch.id)).first() is not None
    if has_orders:
        raise CannotVoid("This batch already has orders, so it was really made. Correct it instead of voiding it.")
    batch.status = BatchStatus.void
    batch.void_reason = reason
    session.add(batch)
    session.commit()
    session.refresh(batch)
    return batch
