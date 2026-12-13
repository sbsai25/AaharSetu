import pytest

from person2_ai.agent.state_machine import (
    AgentSession,
    AgentState,
    AgentStateMachine,
)


@pytest.fixture
def machine():
    session = AgentSession(session_id="test-session")
    return AgentStateMachine(session)


def move_to(machine, state):
    machine.transition(state)


def test_initial_state(machine):
    assert machine.session.state == AgentState.IDLE
    assert machine.session.maker_confirmed is False


def test_valid_transition(machine):
    machine.transition(AgentState.LISTENING)
    assert machine.session.state == AgentState.LISTENING


def test_invalid_transition(machine):
    with pytest.raises(ValueError):
        machine.transition(AgentState.READY)


def test_transition_records_history(machine):
    machine.transition(AgentState.LISTENING)

    assert len(machine.session.history) == 1
    assert machine.session.history[0]["from"] == "idle"
    assert machine.session.history[0]["to"] == "listening"


def test_set_transcript(machine):
    machine.set_transcript("ನನ್ನ ರಾಗಿ ಮಿಶ್ರಣ  ")
    assert machine.session.transcript == "ನನ್ನ ರಾಗಿ ಮಿಶ್ರಣ"


@pytest.mark.parametrize("transcript", ["", "   ", None])
def test_reject_empty_transcript(machine, transcript):
    with pytest.raises(ValueError):
        machine.set_transcript(transcript)


def test_set_recipe(machine):
    recipe = {"product_id": "ragi_malt"}
    machine.set_recipe(recipe)
    assert machine.session.recipe == recipe


def test_reject_empty_recipe(machine):
    with pytest.raises(ValueError):
        machine.set_recipe({})


def test_request_clarification(machine):
    machine.transition(AgentState.LISTENING)
    machine.transition(AgentState.TRANSCRIBING)
    machine.transition(AgentState.EXTRACTING)
    machine.transition(AgentState.VALIDATING)

    machine.request_clarification(["Confirm ingredient quantity"])

    assert machine.session.state == AgentState.NEEDS_CLARIFICATION
    assert len(machine.session.clarification_questions) == 1


def test_reject_empty_clarification(machine):
    machine.transition(AgentState.LISTENING)
    machine.transition(AgentState.TRANSCRIBING)
    machine.transition(AgentState.EXTRACTING)
    machine.transition(AgentState.VALIDATING)

    with pytest.raises(ValueError):
        machine.request_clarification([])


def test_resolve_clarification(machine):
    machine.transition(AgentState.LISTENING)
    machine.transition(AgentState.TRANSCRIBING)
    machine.transition(AgentState.EXTRACTING)
    machine.transition(AgentState.VALIDATING)
    machine.request_clarification(["Confirm quantity"])

    machine.resolve_clarification()

    assert machine.session.state == AgentState.VALIDATING
    assert machine.session.clarification_questions == []


def test_block_confirmation_with_pending_questions(machine):
    machine.transition(AgentState.LISTENING)
    machine.transition(AgentState.TRANSCRIBING)
    machine.transition(AgentState.EXTRACTING)
    machine.transition(AgentState.VALIDATING)
    machine.request_clarification(["Confirm quantity"])
    machine.transition(AgentState.VALIDATING)
    machine.transition(AgentState.AWAITING_CONFIRMATION)
    machine.session.clarification_questions.append("Still pending")

    with pytest.raises(ValueError, match="Resolve all clarification"):
        machine.confirm_recipe()


def test_successful_maker_confirmation(machine):
    machine.transition(AgentState.LISTENING)
    machine.transition(AgentState.TRANSCRIBING)
    machine.transition(AgentState.EXTRACTING)
    machine.transition(AgentState.VALIDATING)
    machine.transition(AgentState.AWAITING_CONFIRMATION)

    machine.confirm_recipe()

    assert machine.session.state == AgentState.READY
    assert machine.session.maker_confirmed is True


def test_reject_recipe(machine):
    machine.transition(AgentState.LISTENING)
    machine.transition(AgentState.TRANSCRIBING)
    machine.transition(AgentState.EXTRACTING)
    machine.transition(AgentState.VALIDATING)
    machine.transition(AgentState.AWAITING_CONFIRMATION)

    machine.reject_recipe()

    assert machine.session.state == AgentState.VALIDATING
    assert machine.session.maker_confirmed is False


def test_fail_and_retry(machine):
    machine.transition(AgentState.LISTENING)

    machine.fail("Test error")

    assert machine.session.state == AgentState.ERROR
    assert machine.session.error_message == "Test error"

    machine.retry()

    assert machine.session.state == AgentState.LISTENING
    assert machine.session.error_message == ""
    assert machine.session.previous_state is None


def test_retry_without_error(machine):
    with pytest.raises(ValueError):
        machine.retry()


def test_reset_session(machine):
    machine.transition(AgentState.LISTENING)
    machine.set_transcript("Test transcript")
    machine.session.maker_confirmed = True

    machine.reset()

    assert machine.session.state == AgentState.IDLE
    assert machine.session.transcript == ""
    assert machine.session.recipe == {}
    assert machine.session.clarification_questions == []
    assert machine.session.maker_confirmed is False
    assert machine.session.history == []


# ---- Plan-level next_action tests ----

from types import SimpleNamespace
from person2_ai.agent.state_machine import next_action


@pytest.mark.parametrize("state, expected_tool", [
    ("ONBOARDING", "plan"),
    ("RECIPE_CAPTURED", "check_recipe"),
    ("RECIPE_CONFIRMED", "draft_registration"),
    ("REG_DRAFTED", "submit_registration"),
    ("REG_SUBMITTING", "submit_registration"),
    ("REGISTERED", "build_label"),
    ("LABEL_CHECKED", "cost"),
    ("COSTED", "log_batch"),
    ("BATCH_LOGGED", "draft_listing"),
    ("LISTING_DRAFTED", "publish_listing"),
    ("UNKNOWN", "done"),
])
def test_next_action_state_mapping(state, expected_tool):
    case = SimpleNamespace(state=state, inputs={})

    action = next_action(case)

    assert action.tool == expected_tool


def test_next_action_passes_valid_pack_count():
    case = SimpleNamespace(state="COSTED", inputs={"packs": 24})

    action = next_action(case)

    assert action.tool == "log_batch"
    assert action.args == {"packs": 24}


@pytest.mark.parametrize("packs", [None, 0, -2, "24", 2.5, True])
def test_next_action_does_not_guess_invalid_pack_count(packs):
    case = SimpleNamespace(state="COSTED", inputs={"packs": packs})

    action = next_action(case)

    assert action.tool == "log_batch"
    assert action.args == {}


def test_next_action_handles_missing_inputs():
    case = SimpleNamespace(state="COSTED", inputs={})

    action = next_action(case)

    assert action.tool == "log_batch"
    assert action.args == {}
