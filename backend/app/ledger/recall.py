"""Recall query: every recorded buyer of a batch, grouped by sales channel.

Sending the recall messages is in app/ledger/outbox.py and app/runner.py (start_recall).
"""
from collections import defaultdict

from sqlmodel import Session, select

from app.models import Batch, BatchStatus, Channel, Order
from app.schemas import BuyerGroup, RecallBuyers

CHANNEL_ORDER = ["ondc", "whatsapp", "retailer", "fair"]


def recorded_buyers(session: Session, batch: Batch) -> RecallBuyers:
    orders = session.exec(select(Order).where(Order.batch_id == batch.id).order_by(Order.ordered_on)).all()

    groups: dict[str, list[Order]] = defaultdict(list)
    for order in orders:
        groups[Channel(order.channel).value].append(order)

    by_channel = [
        BuyerGroup(
            channel=ch,
            orders=len(groups[ch]),
            packs=sum(o.packs for o in groups[ch]),
            buyers=[
                {"order_id": o.id, "name": o.buyer_name, "phone": o.buyer_phone,
                 "packs": o.packs, "ordered_on": o.ordered_on.isoformat()}
                for o in groups[ch]
            ],
        )
        for ch in CHANNEL_ORDER
        if groups[ch]
    ]
    return RecallBuyers(
        batch_id=batch.id,
        code=batch.code,
        total_recorded_orders=len(orders),
        reachable_by_phone=sum(1 for o in orders if o.buyer_phone),
        by_channel=by_channel,
        note="Only recorded buyers are listed. Anyone else is warned when they scan the pack's QR code.",
    )


def mark_recalled(session: Session, batch: Batch) -> Batch:
    """Call only after her recall approval (runner._send_recall does)."""
    batch.status = BatchStatus.recalled
    session.add(batch)
    session.commit()
    session.refresh(batch)
    return batch
