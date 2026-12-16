"""Every visitor should find a clean demo, even if the last one left a recall or a half-finished recipe.

All visitors share one demo maker. So when someone opens the app after nobody has used it for
DEMO_IDLE_RESET_MIN minutes, the demo data is reloaded first. Off (0) by default, so it never surprises
anyone developing locally; the Dockerfile turns it on for the live server.
"""
import os
import time

from sqlmodel import Session

from app.connectors import mock_whatsapp
from app.routers import voice
from app.seed import reset

# Not "using the app": uptime checks, and buyers scanning a QR (a scan must never wipe the batch it looks up).
IGNORED = ("/health", "/public/", "/docs", "/openapi.json")

_last_used: float | None = None  # None = nobody since the server started, and a fresh server has fresh data


def reset_all(session: Session) -> None:
    """Database, mock WhatsApp and the voice conversation back to the start. Saved AI answers are kept."""
    reset(session)
    mock_whatsapp.forget_all()
    voice.forget_talks()


def before_request(path: str, method: str, engine) -> None:
    global _last_used
    minutes = float(os.getenv("DEMO_IDLE_RESET_MIN", "0"))
    if minutes <= 0 or method == "OPTIONS" or path.startswith(IGNORED):
        return
    now, last = time.monotonic(), _last_used
    _last_used = now  # set first, so the app's other requests from the same page load don't reset again
    if last is not None and now - last > minutes * 60:
        with Session(engine) as session:
            reset_all(session)
