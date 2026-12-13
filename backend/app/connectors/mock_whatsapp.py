"""Pretend WhatsApp Business API: "delivers" one outbox message.

Deterministic, so every rehearsal shows the same screen for the batch 13 recall:
- the shop's number is not on WhatsApp            -> permanent failure (the message ends up "failed")
- Shalini's phone is off on the first try         -> temporary failure (stays "pending", sent on the retry)
- everyone else                                   -> sent

Idempotency: a real provider is given our idempotency_key and ignores a repeat. This mock does the
same with an in-memory set, so if the server crashes after "sending" but before saving "sent",
the retry does not message the buyer twice.
"""
import hashlib

from app.connectors import ConnectorError

NOT_ON_WHATSAPP = {"+91 90000 00031"}  # Sri Ganesha Provision Stores (a shop landline in the story)
OFF_ON_FIRST_TRY = {"+91 90000 00013"}  # Shalini D.

_delivered: dict[str, str] = {}  # idempotency_key -> provider message id


def send(message) -> dict:
    """`message` is an OutboxMessage. Returns {"mock", "status": "sent", "provider_id"} or raises ConnectorError.

    ConnectorError.status 400 = will never work (don't retry); 504 = try again later.
    """
    key = message.idempotency_key
    if key in _delivered:  # already delivered once: say so, don't send again
        return {"mock": True, "status": "sent", "provider_id": _delivered[key], "duplicate": True}
    if not message.to_phone:
        raise ConnectorError(400, "No phone number.")
    if message.to_phone in NOT_ON_WHATSAPP:
        raise ConnectorError(400, "This number is not on WhatsApp.")
    if message.to_phone in OFF_ON_FIRST_TRY and message.attempts == 0:
        raise ConnectorError(504, "Phone not reachable right now.")
    provider_id = "MOCK-WA-" + hashlib.sha256(key.encode()).hexdigest()[:10].upper()
    _delivered[key] = provider_id
    return {"mock": True, "status": "sent", "provider_id": provider_id}


def forget_all() -> None:
    """Demo reset and tests: forget what was 'delivered'."""
    _delivered.clear()
