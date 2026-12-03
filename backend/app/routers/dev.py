"""Demo helpers. Turned off when DEV_ROUTES=0 (do that on the public deployment after the demo)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from app.db import get_session
from app.deps import api_error
from app.models import Batch, BatchStatus
from app.seed import reset

router = APIRouter(prefix="/dev", tags=["dev (demo helpers)"])


@router.post("/reset")
def reset_demo(session: Session = Depends(get_session)):
    """Wipe the database and reload seed/lakshmi.json. Run before every rehearsal."""
    reset(session)
    return {"ok": True}


class StatusIn(BaseModel):
    status: BatchStatus


@router.post("/batches/{batch_id}/status", response_model=Batch)
def force_status(batch_id: int, body: StatusIn, session: Session = Depends(get_session)):
    """For P1 to test the RECALLED banner before the real recall flow exists (Day 4)."""
    batch = session.get(Batch, batch_id)
    if batch is None:
        raise api_error(404, "batch_not_found", f"Batch {batch_id} not found.")
    batch.status = body.status
    session.add(batch)
    session.commit()
    session.refresh(batch)
    return batch
