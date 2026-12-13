
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime


class AgentState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    EXTRACTING = "extracting"
    VALIDATING = "validating"
    NEEDS_CLARIFICATION = "needs_clarification"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    READY = "ready"
    ERROR = "error"


ALLOWED_TRANSITIONS = {
    AgentState.IDLE: {
        AgentState.LISTENING,
    },
    AgentState.LISTENING: {
        AgentState.TRANSCRIBING,
        AgentState.ERROR,
    },
    AgentState.TRANSCRIBING: {
        AgentState.EXTRACTING,
        AgentState.ERROR,
    },
    AgentState.EXTRACTING: {
        AgentState.VALIDATING,
        AgentState.ERROR,
    },
    AgentState.VALIDATING: {
        AgentState.NEEDS_CLARIFICATION,
        AgentState.AWAITING_CONFIRMATION,
        AgentState.ERROR,
    },
    AgentState.NEEDS_CLARIFICATION: {
        AgentState.VALIDATING,
        AgentState.ERROR,
    },
    AgentState.AWAITING_CONFIRMATION: {
        AgentState.VALIDATING,
        AgentState.NEEDS_CLARIFICATION,
        AgentState.READY,
        AgentState.ERROR,
    },
    AgentState.READY: {
        AgentState.IDLE,
    },
    AgentState.ERROR: set(),
}


@dataclass
class AgentSession:
    session_id: str

    state: AgentState = AgentState.IDLE

    transcript: str = ""
    recipe: dict = field(default_factory=dict)

    clarification_questions: list[str] = field(
        default_factory=list
    )

    error_message: str = ""
    previous_state: AgentState | None = None

    maker_confirmed: bool = False

    history: list[dict] = field(default_factory=list)


class AgentStateMachine:

    def __init__(self, session: AgentSession):
        self.session = session

    def transition(self, new_state: AgentState):
        """Move the agent to a valid next state."""

        current_state = self.session.state

        if new_state not in ALLOWED_TRANSITIONS[current_state]:
            raise ValueError(
                f"Invalid transition: "
                f"{current_state.value} -> {new_state.value}"
            )

        self.session.history.append({
            "from": current_state.value,
            "to": new_state.value,
            "timestamp": datetime.now().isoformat(),
        })

        self.session.state = new_state

    def set_transcript(self, transcript: str):
        if not transcript or not transcript.strip():
            raise ValueError("Transcript cannot be empty")

        self.session.transcript = transcript.strip()

    def set_recipe(self, recipe: dict):
        if not recipe:
            raise ValueError("Recipe cannot be empty")

        self.session.recipe = recipe

    def request_clarification(self, questions: list[str]):
        if not questions:
            raise ValueError("At least one question is required")

        self.session.clarification_questions = questions
        self.transition(AgentState.NEEDS_CLARIFICATION)

    def resolve_clarification(self):
        if self.session.state != AgentState.NEEDS_CLARIFICATION:
            raise ValueError(
                "Agent is not waiting for clarification"
            )

        self.session.clarification_questions.clear()
        self.transition(AgentState.VALIDATING)

    def confirm_recipe(self):
        if self.session.state != AgentState.AWAITING_CONFIRMATION:
            raise ValueError(
                "Recipe is not awaiting confirmation"
            )

        if self.session.clarification_questions:
            raise ValueError(
                "Resolve all clarification questions first"
            )

        self.session.maker_confirmed = True
        self.transition(AgentState.READY)

    def reject_recipe(self):
        if self.session.state != AgentState.AWAITING_CONFIRMATION:
            raise ValueError(
                "Recipe is not awaiting confirmation"
            )

        self.session.maker_confirmed = False
        self.transition(AgentState.VALIDATING)

    def fail(self, error: str):
        if self.session.state == AgentState.ERROR:
            raise ValueError("Agent is already in error state")

        self.session.previous_state = self.session.state
        self.session.error_message = error

        self.session.history.append({
            "from": self.session.state.value,
            "to": AgentState.ERROR.value,
            "timestamp": datetime.now().isoformat(),
        })

        self.session.state = AgentState.ERROR

    def retry(self):
        if self.session.state != AgentState.ERROR:
            raise ValueError("Agent is not in error state")

        if self.session.previous_state is None:
            raise ValueError("No previous state available")

        previous = self.session.previous_state

        self.session.history.append({
            "from": AgentState.ERROR.value,
            "to": previous.value,
            "timestamp": datetime.now().isoformat(),
        })

        self.session.state = previous
        self.session.previous_state = None
        self.session.error_message = ""

    def reset(self):
        """Start a fresh session."""

        self.session.state = AgentState.IDLE
        self.session.transcript = ""
        self.session.recipe = {}
        self.session.clarification_questions.clear()
        self.session.error_message = ""
        self.session.previous_state = None
        self.session.maker_confirmed = False
        self.session.history.clear()


def next_action(case):
    """Return the next deterministic workflow action for the backend."""
    try:
        from app.schemas import Action
    except ModuleNotFoundError as error:
        if error.name != "app":
            raise
        from backend.app.schemas import Action

    actions = {
        "ONBOARDING": ("plan", "Start the maker workflow."),
        "RECIPE_CAPTURED": ("check_recipe", "Validate recipe details."),
        "RECIPE_CONFIRMED": ("draft_registration", "Prepare registration draft."),
        "REG_DRAFTED": ("submit_registration", "Submit approved registration."),
        "REG_SUBMITTING": ("submit_registration", "Retry registration submission."),
        "REGISTERED": ("build_label", "Prepare product label."),
        "LABEL_CHECKED": ("cost", "Calculate product costing."),
        "COSTED": ("log_batch", "Record the production batch."),
        "BATCH_LOGGED": ("draft_listing", "Prepare product listing."),
        "LISTING_DRAFTED": ("publish_listing", "Publish approved listing."),
    }

    state = case.state
    tool, note = actions.get(
        state,
        ("done", "No further workflow action."),
    )

    args = {}

    if tool == "log_batch":
        packs = (case.inputs or {}).get("packs")
        if isinstance(packs, int) and not isinstance(packs, bool) and packs > 0:
            args["packs"] = packs

    return Action(tool=tool, args=args, note=note)
