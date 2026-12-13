"""Recall messages: write them to the outbox first, then send.

Why an outbox: the list of who must be told is saved before anything is sent. If the server
dies halfway, the unsent rows are still "pending" and the next send carries on. Each row's
idempotency_key ("recall:{batch_id}:{phone}") is unique, so queuing twice never makes a second
message, and the provider never delivers the same key twice.

Status of a row: pending (not delivered yet, will retry) -> sent, or -> failed (gave up).
"""
from datetime import datetime, timezone

from sqlmodel import Session, select

from app.connectors import ConnectorError, mock_whatsapp
from app.models import Batch, Channel, Maker, MessageStatus, Order, OutboxMessage, Product

MAX_ATTEMPTS = 3


def recall_text(maker: Maker, product: Product, batch: Batch, reason: str) -> dict[str, str]:
    """The message in both languages. P2 to check the Kannada wording."""
    en = (f"AaharSetu recall: please do not eat {product.name} from {maker.name}, batch {batch.batch_no} "
          f"(code {batch.code}, made {batch.made_on:%d %b %Y}). Reason: {reason}. "
          f"For a refund, call {maker.phone}.")
    kn = (f"ಆಹಾರಸೇತು ಎಚ್ಚರಿಕೆ: {maker.name} ಅವರ {product.name_kn}, ಬ್ಯಾಚ್ {batch.batch_no} "
          f"(ಕೋಡ್ {batch.code}) ತಿನ್ನಬೇಡಿ. ಕಾರಣ: {reason}. ಹಣ ವಾಪಸ್ ಪಡೆಯಲು {maker.phone} ಗೆ ಕರೆ ಮಾಡಿ.")
    return {"en": en, "kn": kn}


def recipients(session: Session, batch: Batch) -> tuple[list[dict], list[dict]]:
    """(people we can message, buyers with no phone). One message per phone, even if they ordered twice."""
    orders = session.exec(select(Order).where(Order.batch_id == batch.id).order_by(Order.id)).all()
    reachable: dict[str, dict] = {}
    unreachable = []
    for o in orders:
        if not o.buyer_phone:
            unreachable.append({"name": o.buyer_name, "channel": Channel(o.channel).value})
            continue
        reachable.setdefault(o.buyer_phone, {"name": o.buyer_name, "phone": o.buyer_phone,
                                             "channel": Channel(o.channel).value})
    return list(reachable.values()), unreachable


def _key(batch: Batch, phone: str) -> str:
    return f"recall:{batch.id}:{''.join(ch for ch in phone if ch.isdigit())}"


def enqueue_recall(session: Session, batch: Batch, people: list[dict], text: str) -> list[OutboxMessage]:
    """Adds a pending row per person, skipping anyone already queued for this batch. Does not commit."""
    existing = set(session.exec(select(OutboxMessage.idempotency_key)
                                .where(OutboxMessage.batch_id == batch.id)).all())
    added = []
    for person in people:
        key = _key(batch, person["phone"])
        if key in existing:
            continue
        msg = OutboxMessage(idempotency_key=key, batch_id=batch.id, to_name=person["name"],
                            to_phone=person["phone"], text=text)
        session.add(msg)
        existing.add(key)
        added.append(msg)
    session.flush()
    return added


def send_pending(session: Session, batch_id: int) -> dict[str, int]:
    """One sending pass over this batch's pending rows. Commits after each message. Returns the counts."""
    pending = session.exec(select(OutboxMessage).where(OutboxMessage.batch_id == batch_id,
                                                       OutboxMessage.status == MessageStatus.pending)
                           .order_by(OutboxMessage.id)).all()
    for msg in pending:
        try:
            mock_whatsapp.send(msg)
        except ConnectorError as err:
            msg.attempts += 1
            msg.last_error = f"{err.status}: {err.message}"
            if err.status < 500 or msg.attempts >= MAX_ATTEMPTS:  # 4xx never gets better
                msg.status = MessageStatus.failed
        else:
            msg.attempts += 1
            msg.status = MessageStatus.sent
            msg.sent_at = datetime.now(timezone.utc)
            msg.last_error = None
        session.add(msg)
        session.commit()  # saved per message, so a crash never loses a "sent"
    return counts(session, batch_id)


def messages(session: Session, batch_id: int) -> list[OutboxMessage]:
    return session.exec(select(OutboxMessage).where(OutboxMessage.batch_id == batch_id)
                        .order_by(OutboxMessage.id)).all()


def counts(session: Session, batch_id: int) -> dict[str, int]:
    out = {s.value: 0 for s in MessageStatus}
    for msg in messages(session, batch_id):
        out[MessageStatus(msg.status).value] += 1
    return out
