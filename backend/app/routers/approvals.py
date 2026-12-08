"""Approval cards: the agent asks, she decides. Nothing is submitted, printed or sent without one."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.db import get_session
from app.deps import api_error, current_maker
from app.models import AgentCase, Approval, ApprovalStatus, Maker
from app.schemas import DecisionIn

router = APIRouter(prefix="/approvals", tags=["approvals"])


def own_approval(session: Session, maker: Maker, approval_id: int) -> Approval:
    approval = session.get(Approval, approval_id)
    case = session.get(AgentCase, approval.case_id) if approval else None
    if case is None or case.maker_id != maker.id:
        raise api_error(404, "approval_not_found", f"Approval {approval_id} not found.")
    return approval


@router.get("/{approval_id}", response_model=Approval)
def get_approval(approval_id: int, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    return own_approval(session, maker, approval_id)


@router.post("/{approval_id}", response_model=Approval)
def decide(approval_id: int, body: DecisionIn, maker: Maker = Depends(current_maker),
           session: Session = Depends(get_session)):
    """Records her decision. The agent acts on it at the next POST /agent/step."""
    approval = own_approval(session, maker, approval_id)
    if approval.status != ApprovalStatus.pending:
        raise api_error(409, "already_decided",
                        f"This approval is already {ApprovalStatus(approval.status).value}.")
    if body.decision == "changed":
        if not body.payload:
            raise api_error(422, "payload_required", "Send her changes in 'payload' when the decision is 'changed'.")
        approval.payload = {**approval.payload, **body.payload}  # her edits win; untouched fields stay
    approval.status = ApprovalStatus(body.decision)
    approval.decided_at = datetime.now(timezone.utc)
    session.add(approval)
    session.commit()
    session.refresh(approval)
    return approval
