"""The agent: its saved case (AgentLog polls this) and one-step-at-a-time running."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from app import runner
from app.db import get_session
from app.deps import api_error, current_maker
from app.models import AgentCase, Maker
from app.schemas import AgentInput

router = APIRouter(prefix="/agent", tags=["agent"])


class StepOut(BaseModel):
    did: str  # the tool that ran, or "wait_approval" | "use_decision" | "done"
    case: AgentCase


@router.get("/case", response_model=AgentCase)
def get_case(maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    try:
        return runner.get_case(session, maker)
    except runner.StepError as err:
        raise api_error(404, "case_not_found", str(err))


@router.post("/input", response_model=AgentCase)
def give_input(body: AgentInput, maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    """What she told the agent, e.g. {"packs": 24} after "I made 24 packets today". Used at the next step."""
    values = body.model_dump(exclude_none=True)
    if not values:
        raise api_error(422, "nothing_given", "Send at least one value, e.g. {\"packs\": 24}.")
    try:
        return runner.give_input(session, maker, values)
    except runner.StepError as err:
        raise api_error(404, "case_not_found", str(err))


@router.post("/step", response_model=StepOut)
def step(maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    """Runs ONE step and saves the case. Call again for the next step, and after she answers an approval."""
    try:
        did, case = runner.step(session, maker)
    except runner.StepError as err:
        raise api_error(404, "case_not_found", str(err))
    return StepOut(did=did, case=case)
