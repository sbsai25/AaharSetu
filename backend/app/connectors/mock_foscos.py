"""Pretend FoSCoS (FSSAI's licensing portal).

The first attempt always fails with 503 so the demo shows the agent retrying.
It is stateless: the caller passes the attempt number in application["attempt"]
(the agent keeps that count in its saved case, so it survives a restart).
"""
import hashlib

from app.connectors import ConnectorError


def submit(application: dict) -> dict:
    if application.get("attempt", 1) <= 1:
        raise ConnectorError(503, "FoSCoS is not responding (mock outage on the first try).")
    # Same applicant -> same numbers, so a rehearsal always shows the same screen.
    digest = int(hashlib.sha256(application.get("applicant_phone", "").encode()).hexdigest(), 16)
    return {
        "mock": True,
        "application_no": f"MOCK-REG-{digest % 1_000_000:06d}",
        "registration_no": f"2{digest % 10**13:013d}",  # 14 digits, like a real FSSAI number
    }
