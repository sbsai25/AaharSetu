"""Demo helpers. Turned off when DEV_ROUTES=0 (do that on the public deployment after the demo)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from app import bridge
from app.connectors import mock_whatsapp
from app.db import get_session
from app.deps import api_error
from app.models import Batch, BatchStatus
from app.seed import reset

router = APIRouter(prefix="/dev", tags=["dev (demo helpers)"])


@router.post("/reset")
def reset_demo(session: Session = Depends(get_session)):
    """Wipe the database and reload seed/lakshmi.json. Run before every rehearsal."""
    reset(session)
    mock_whatsapp.forget_all()
    return {"ok": True}


@router.get("/modules")
def modules():
    """Which P2/P4 functions are real and which are still the backend's fakes. Check this at the evening merge."""
    return bridge.status()


class StatusIn(BaseModel):
    status: BatchStatus


@router.post("/batches/{batch_id}/status", response_model=Batch)
def force_status(batch_id: int, body: StatusIn, session: Session = Depends(get_session)):
    """Force a status for UI testing. The real recall is POST /batches/{id}/recall."""
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise api_error(404, "batch_not_found", f"Batch {batch_id} not found.")
    batch.status = body.status
    session.add(batch)
    session.commit()
    session.refresh(batch)
    return batch
