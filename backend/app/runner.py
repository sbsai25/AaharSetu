"""Runs the agent one step at a time and saves the case after every step.

Who decides vs who does:
- P2's next_action(case) decides WHAT to do next (a tool name). It is a pure function.
- This file DOES it: calls P4's functions and the mock services, asks her for approval,
  and writes every step into case.history. The case is committed after every step,
  so if the server dies, the next call carries on from the saved state.

One call to step() = one step. The phone app (or a test) calls POST /agent/step again
after each step, and after she answers an approval card.
"""
from datetime import date, datetime, timezone

from sqlmodel import Session, select

from app import bridge
from app.connectors import ConnectorError, mock_foscos, mock_ondc
from app.ledger import batches as ledger
from app.ledger import outbox
from app.ledger.recall import mark_recalled
from app.models import (AgentCase, Approval, ApprovalKind, ApprovalStatus, Batch, BatchStatus, IngredientPrice,
                        Maker, PriceSource, Product, Recipe)

PLAN = ["register", "label", "cost", "batch", "list"]
MAX_RETRIES = 3

# After she approves (or approves with changes), the state moves here. None = stay; the next step continues.
AFTER_APPROVED = {"submission": None, "label": "LABEL_CHECKED", "price": "COSTED", "listing": None}
# After she cancels, the state goes back here so the step can be drafted again. None = stay.
AFTER_CANCELLED = {"submission": "RECIPE_CONFIRMED", "label": None, "price": None, "listing": "BATCH_LOGGED"}


class StepError(Exception):
    pass


# ---- saving ----

def get_case(session: Session, maker: Maker) -> AgentCase:
    case = session.exec(select(AgentCase).where(AgentCase.maker_id == maker.id)).first()
    if case is None:
        raise StepError("No agent case for this maker.")
    return case


def note(case: AgentCase, kind: str, text: str, ok: bool = True) -> None:
    # A new list (not .append) so SQLAlchemy notices the JSON column changed.
    case.history = [*case.history, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                    "kind": kind, "text": text, "ok": ok}]


def save(session: Session, case: AgentCase) -> None:
    case.updated_at = datetime.now(timezone.utc)
    session.add(case)
    session.commit()
    session.refresh(case)


def ask_approval(session: Session, case: AgentCase, kind: str, payload: dict, text: str) -> None:
    approval = Approval(case_id=case.id, kind=ApprovalKind(kind), payload=payload)
    session.add(approval)
    session.flush()  # gives the approval its id
    case.pending_approval_id = approval.id
    note(case, "approval_requested", text)


def last_approved(session: Session, case: AgentCase, kind: str) -> Approval:
    approval = session.exec(
        select(Approval).where(Approval.case_id == case.id, Approval.kind == ApprovalKind(kind),
                               Approval.status.in_([ApprovalStatus.approved, ApprovalStatus.changed]))
        .order_by(Approval.id.desc())
    ).first()
    if approval is None:
        raise StepError(f"No approved {kind} found.")
    return approval


# ---- helpers ----

def _product(session: Session, maker: Maker) -> Product:
    # The prototype has one product per maker; the agent works on the first.
    product = session.exec(select(Product).where(Product.maker_id == maker.id).order_by(Product.id)).first()
    if product is None:
        raise StepError("She has no product yet.")
    return product


def _recipe(session: Session, product: Product) -> Recipe | None:
    return session.exec(
        select(Recipe).where(Recipe.product_id == product.id).order_by(Recipe.version.desc())
    ).first()


def _latest_batch(session: Session, product: Product) -> Batch | None:
    return session.exec(
        select(Batch).where(Batch.product_id == product.id, Batch.status == BatchStatus.active)
        .order_by(Batch.batch_no.desc())
    ).first()


# ---- tools: one function per tool name that next_action can return ----

def t_plan(session, case, maker, args):
    case.plan = PLAN
    note(case, "plan", "Plan: register → label → cost → batch → list.")
    if _recipe(session, _product(session, maker)) is None:
        note(case, "message", "Waiting for her recipe.", ok=False)
        return
    case.state = "RECIPE_CAPTURED"


def t_check_recipe(session, case, maker, args):
    """Missing amounts → ask. Ingredient not in the allergen list → block. Never guess."""
    recipe = _recipe(session, _product(session, maker))
    missing = [i["name"] for i in recipe.ingredients if i.get("qty_g") is None]

    unknown, checked = [], []
    for ing in recipe.ingredients:
        ing = dict(ing)
        if ing.get("allergen_status") != "confirmed":  # "confirmed" = she already answered the yes/no questions
            names = [ing["name"], *ing.get("sub_ingredients", [])]
            bad = [n for n in names if bridge.allergen_lookup(n).status == "unknown"]
            ing["allergen_status"] = "unknown" if bad else "known"
            unknown += bad
        checked.append(ing)
    recipe.ingredients = checked
    session.add(recipe)
    note(case, "tool_call", f"Checked {len(checked)} ingredients against the allergen list.")

    if missing:
        note(case, "message", f"Ask her how much: {', '.join(missing)}.", ok=False)
    if unknown:
        note(case, "message", f"Label blocked: not in the allergen list: {', '.join(unknown)}. "
                              "Ask her the allergen yes/no questions.", ok=False)
    if missing or unknown:
        return
    if not recipe.confirmed:
        note(case, "message", "Waiting for her to confirm the recipe card.", ok=False)
        return
    case.state = "RECIPE_CONFIRMED"


def t_draft_registration(session, case, maker, args):
    product = _product(session, maker)
    application = {
        "type": "FSSAI basic registration",
        "applicant_name": maker.name, "applicant_phone": maker.phone,
        "address": maker.address, "district": maker.district,
        "products": [{"name": product.name, "category": product.category}],
    }
    ask_approval(session, case, "submission", application, "Registration form filled. Waiting for her OK to submit.")
    case.state = "REG_DRAFTED"


def t_submit_registration(session, case, maker, args):
    application = last_approved(session, case, "submission").payload
    case.state = "REG_SUBMITTING"
    save(session, case)  # saved before the call, so a crash mid-call shows "submitting", not "drafted"
    try:
        result = mock_foscos.submit({**application, "attempt": case.retries + 1})
    except ConnectorError as err:
        case.retries += 1
        if case.retries >= MAX_RETRIES:
            note(case, "message", f"FoSCoS still failing after {case.retries} tries. Try again later.", ok=False)
        else:
            note(case, "retry", f"FoSCoS error {err.status}. Will try again (attempt {case.retries + 1}).", ok=False)
        return
    maker.fssai_no = result["registration_no"]
    session.add(maker)
    case.retries = 0
    note(case, "tool_call", f"Registration submitted: {result['application_no']} (MOCK).")
    case.state = "REGISTERED"


def t_build_label(session, case, maker, args):
    product = _product(session, maker)
    recipe = _recipe(session, product)
    # Second guard for the never-cut rule: an unknown ingredient never reaches a label.
    if any(i.get("allergen_status") == "unknown" for i in recipe.ingredients):
        note(case, "message", "Label blocked: the recipe still has an unknown ingredient.", ok=False)
        return
    label = bridge.build_label(maker, product, recipe)
    label.flags = bridge.check_label(label, date.today()) + bridge.upcoming(label)
    errors = [f for f in label.flags if f.severity == "error"]
    note(case, "tool_call", f"Label built and checked: {len(label.flags)} flags, {len(errors)} errors.")
    if errors:
        note(case, "message", f"Label needs fixing: {errors[0].message_en}", ok=False)
        return
    ask_approval(session, case, "label", label.model_dump(mode="json"), "Label ready. Waiting for her OK.")


def t_cost(session, case, maker, args):
    product = _product(session, maker)
    prices = session.exec(select(IngredientPrice).where(IngredientPrice.maker_id == maker.id)).all()
    cb = bridge.cost(product, _recipe(session, product), prices, date.today())
    note(case, "tool_call", f"Cost per pack ₹{cb.cost_per_pack:.2f}; she sells at ₹{cb.current_price:.0f}.")
    if cb.stale_prices:
        note(case, "message", f"Old or missing prices, ask her to update: {', '.join(cb.stale_prices)}.", ok=False)
    payload = {"current_price": cb.current_price, "new_price": cb.suggested_price,
               "breakdown": cb.model_dump(mode="json")}
    ask_approval(session, case, "price", payload, f"Suggest ₹{cb.suggested_price:.0f}. Waiting for her decision.")


ASK_PACKS = "Ask her how many packs she made (POST /agent/input {packs})."


def valid_packs(value) -> int | None:
    """A whole number above 0, or None. Never rounds: 2.5, "abc", -5, 0 and True are all None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    return value if isinstance(value, int) and value > 0 else None


def t_log_batch(session, case, maker, args):
    """Never guesses the pack count. Uses next_action's args["packs"], else what she said (case.inputs["packs"]).
    Missing or invalid -> nothing is logged, the agent pauses in COSTED and asks her (once)."""
    product = _product(session, maker)
    given = args.get("packs")
    if given is None:  # also covers next_action sending {"packs": None}
        given = case.inputs.get("packs")
    packs = valid_packs(given)
    if packs is None:
        bad = "" if given is None else f"Pack count {given!r} is not a whole number above 0. "
        text = bad + ASK_PACKS
        if not case.history or case.history[-1]["text"] != text:  # ask once, not on every step
            note(case, "message", text, ok=False)
        return
    try:
        batch = ledger.create_batch(session, product, packs)
    except ledger.PossibleDuplicate as dup:
        note(case, "message", f"Batch {dup.existing.batch_no} was already logged today. "
                              "Ask her if this is a new batch.", ok=False)
        return
    note(case, "tool_call", f"Batch {batch.batch_no} logged: {batch.packs} packs, code {batch.code}.")
    case.inputs = {k: v for k, v in case.inputs.items() if k != "packs"}  # the next batch needs a new count
    case.state = "BATCH_LOGGED"


def t_draft_listing(session, case, maker, args):
    product = _product(session, maker)
    batch = _latest_batch(session, product)
    if batch is None:
        raise StepError("No active batch to list.")
    listing = {
        "product_name": product.name, "product_name_kn": product.name_kn,
        "price": product.current_price, "pack_size_g": product.pack_size_g,
        "batch_code": batch.code, "best_before": batch.best_before.isoformat(),
        "packs_available": batch.packs, "fssai_no": maker.fssai_no,
    }
    ask_approval(session, case, "listing", listing, "ONDC listing drafted. Waiting for her OK.")
    case.state = "LISTING_DRAFTED"


def t_publish_listing(session, case, maker, args):
    result = mock_ondc.list_product(last_approved(session, case, "listing").payload)
    note(case, "tool_call", f"Listed on ONDC: {result['listing_id']} (MOCK).")
    case.state = "LISTED"


TOOLS = {
    "plan": t_plan,
    "check_recipe": t_check_recipe,
    "draft_registration": t_draft_registration,
    "submit_registration": t_submit_registration,
    "build_label": t_build_label,
    "cost": t_cost,
    "log_batch": t_log_batch,
    "draft_listing": t_draft_listing,
    "publish_listing": t_publish_listing,
}


def give_input(session: Session, maker: Maker, values: dict) -> AgentCase:
    """Stores what she said (e.g. packs) on the case, for next_action and the tools to use."""
    case = get_case(session, maker)
    case.inputs = {**case.inputs, **values}  # new dict so the JSON column is saved
    note(case, "message", "She said: " + ", ".join(f"{k} = {v}" for k, v in values.items()) + ".")
    save(session, case)
    return case


# ---- recall (started by her, not by the plan) ----

class RecallRefused(Exception):
    """She can't start this recall right now. `code` goes into the API error."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def start_recall(session: Session, maker: Maker, batch: Batch, reason: str) -> Approval:
    """Drafts the recall card: who will be messaged, who can't be, and the message. Nothing is sent yet."""
    case = get_case(session, maker)
    status = BatchStatus(batch.status)
    if status != BatchStatus.active:
        raise RecallRefused(f"batch_{status.value}", f"Batch {batch.batch_no} is already {status.value}.")
    if case.pending_approval_id is not None:
        pending = session.get(Approval, case.pending_approval_id)
        if pending is not None and pending.status == ApprovalStatus.pending:
            raise RecallRefused("approval_pending", f"Answer the open {ApprovalKind(pending.kind).value} card first.")
        if pending is not None:  # she answered a card the agent hasn't acted on yet: act on it first
            _use_decision(session, case, pending)
        case.pending_approval_id = None

    product = session.get(Product, batch.product_id)
    people, unreachable = outbox.recipients(session, batch)
    text = outbox.recall_text(maker, product, batch, reason)
    payload = {
        "batch_id": batch.id, "batch_no": batch.batch_no, "code": batch.code, "reason": reason,
        "message_kn": text["kn"], "message_en": text["en"],
        "recipients": people, "not_reachable": unreachable,
        "previous_state": case.state,  # where the agent goes back to if she cancels
    }
    ask_approval(session, case, "recall", payload,
                 f"Recall of batch {batch.batch_no} drafted: {len(people)} buyers to message, "
                 f"{len(unreachable)} with no phone. Waiting for her OK.")
    case.state = "RECALL_DRAFTED"
    save(session, case)
    return session.get(Approval, case.pending_approval_id)


def _send_recall(session: Session, case: AgentCase, approval: Approval) -> None:
    """After her OK: mark the batch recalled (QR page turns red), queue every message, do one sending pass."""
    p = approval.payload
    batch = session.get(Batch, p["batch_id"])
    mark_recalled(session, batch)
    note(case, "tool_call", f"Batch {batch.batch_no} marked RECALLED. Scanning its QR now shows the warning.")
    outbox.enqueue_recall(session, batch, p["recipients"], p["message_kn"] + "\n\n" + p["message_en"])
    session.commit()  # the outbox rows are saved before the first message goes out
    _note_counts(case, batch, outbox.send_pending(session, batch.id))
    case.state = "RECALL_SENT"


def _note_counts(case: AgentCase, batch: Batch, c: dict[str, int]) -> None:
    text = f"Recall messages for batch {batch.batch_no}: {c['sent']} sent, {c['pending']} pending, {c['failed']} failed."
    note(case, "tool_call", text, ok=c["pending"] == 0 and c["failed"] == 0)
    if c["failed"]:
        note(case, "message", "Some buyers could not get WhatsApp. Ask her to call them.", ok=False)


def _retry_recall(session: Session, case: AgentCase) -> bool:
    """In RECALL_SENT: one more sending pass if anything is still pending. False = nothing left to do."""
    approval = last_approved(session, case, "recall")
    batch = session.get(Batch, approval.payload["batch_id"])
    if outbox.counts(session, batch.id)["pending"] == 0:
        return False
    _note_counts(case, batch, outbox.send_pending(session, batch.id))
    return True


def _state_before_recalls(session: Session, case: AgentCase) -> str | None:
    """Where the plan was before the recall(s) interrupted it. None = the plan was already finished."""
    recalls = session.exec(
        select(Approval).where(Approval.case_id == case.id, Approval.kind == ApprovalKind.recall)
        .order_by(Approval.id.desc())
    ).all()
    for approval in recalls:
        prev = approval.payload.get("previous_state", "")
        if not prev.startswith("RECALL_"):
            return None if prev == "LISTED" else prev
    return None


# ---- approvals ----

def _use_decision(session: Session, case: AgentCase, approval: Approval) -> None:
    kind = ApprovalKind(approval.kind).value
    case.pending_approval_id = None
    if approval.status == ApprovalStatus.cancelled:
        note(case, "rejected", f"She cancelled the {kind}.", ok=False)
        if kind == "recall":
            case.state = approval.payload.get("previous_state", case.state)
        elif AFTER_CANCELLED.get(kind):
            case.state = AFTER_CANCELLED[kind]
        return
    changed = approval.status == ApprovalStatus.changed
    note(case, "approved", f"She approved the {kind}{' with changes' if changed else ''}.")
    if kind == "price":
        product = _product(session, session.get(Maker, case.maker_id))
        product.current_price = float(approval.payload["new_price"])
        session.add(product)
    if kind == "recall":
        _send_recall(session, case, approval)
    if AFTER_APPROVED.get(kind):
        case.state = AFTER_APPROVED[kind]


# ---- one step ----

def step(session: Session, maker: Maker) -> tuple[str, AgentCase]:
    """Does one step. Returns (what it did, the saved case)."""
    case = get_case(session, maker)

    if case.pending_approval_id is not None:
        approval = session.get(Approval, case.pending_approval_id)
        if approval is not None and approval.status == ApprovalStatus.pending:
            return "wait_approval", case  # nothing changed, nothing to save
        if approval is not None:
            _use_decision(session, case, approval)
        else:
            case.pending_approval_id = None
        save(session, case)
        return "use_decision", case

    if case.state == "RECALL_SENT":  # the plan is paused until every recall message is sent or failed
        if _retry_recall(session, case):
            save(session, case)
            return "send_recall", case
        resume = _state_before_recalls(session, case)
        if resume is None:
            return "done", case
        case.state = resume
        note(case, "message", "Recall finished. Back to the plan.")
        save(session, case)
        return "resume_plan", case

    action = bridge.next_action(case)
    if action.tool == "done":
        return "done", case
    tool = TOOLS.get(action.tool)
    if tool is None:
        note(case, "message", f"Unknown tool '{action.tool}' from the state machine.", ok=False)
        save(session, case)
        return action.tool, case
    try:
        tool(session, case, maker, action.args)
    except StepError as err:
        session.rollback()
        case = get_case(session, maker)
        note(case, "message", str(err), ok=False)
    save(session, case)
    return action.tool, case
