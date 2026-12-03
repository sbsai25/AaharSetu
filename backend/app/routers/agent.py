"""Agent case for the Agent Activity panel. P2 adds the step logic in app/agent/."""
from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.db import get_session
from app.deps import api_error, current_maker
from app.models import AgentCase, Maker

router = APIRouter(prefix="/agent", tags=["agent"])


@router.get("/case", response_model=AgentCase)
def get_case(maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    case = session.exec(select(AgentCase).where(AgentCase.maker_id == maker.id)).first()
    if case is None:
        raise api_error(404, "case_not_found", "No agent case for this maker.")
    return case
