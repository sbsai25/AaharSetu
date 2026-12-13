"""Recall of seeded batch 13 (CP13-R9WX): draft -> her OK -> messages sent / pending / failed -> retry."""
from sqlmodel import select

from app.connectors import mock_lab
from app.models import AgentCase, OutboxMessage

from tests.test_agent_path import run_until

H = {"X-Demo-User": "lakshmi"}
CODE = "CP13-R9WX"


def batch13(client):
    return next(b for b in client.get("/batches", headers=H).json() if b["code"] == CODE)


def start(client, batch_id, reason="Insects found in the packets"):
    r = client.post(f"/batches/{batch_id}/recall", json={"reason": reason}, headers=H)
    assert r.status_code == 201, r.text
    return r.json()


def decide(client, approval_id, decision="approved"):
    r = client.post(f"/approvals/{approval_id}", json={"decision": decision}, headers=H)
    assert r.status_code == 200, r.text


def step(client):
    r = client.post("/agent/step", headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def test_draft_lists_who_gets_told_and_sends_nothing(client):
    b = batch13(client)
    approval = start(client, b["id"])
    p = approval["payload"]
    assert approval["kind"] == "recall" and approval["status"] == "pending"
    assert len(p["recipients"]) == 7  # 8 orders; the fair buyers have no phone
    assert [u["channel"] for u in p["not_reachable"]] == ["fair"]
    assert CODE in p["message_en"] and CODE in p["message_kn"]

    assert client.get(f"/batches/{b['id']}/recall", headers=H).json()["counts"]["sent"] == 0
    assert client.get(f"/public/batch/{CODE}").json()["status"] == "active"  # not recalled until she says yes
    assert step(client)["did"] == "wait_approval"


def test_approved_recall_sends_then_retries(client):
    b = batch13(client)
    decide(client, start(client, b["id"])["id"])

    out = step(client)
    assert out["did"] == "use_decision" and out["case"]["state"] == "RECALL_SENT"
    assert client.get(f"/public/batch/{CODE}").json()["status"] == "recalled"

    status = client.get(f"/batches/{b['id']}/recall", headers=H).json()
    assert status["counts"] == {"pending": 1, "sent": 5, "failed": 1}
    by_name = {m["to_name"]: m for m in status["messages"]}
    assert by_name["Sri Ganesha Provision Stores"]["status"] == "failed"
    assert "not on WhatsApp" in by_name["Sri Ganesha Provision Stores"]["last_error"]
    assert by_name["Shalini D."]["status"] == "pending"
    assert status["not_reachable"][0]["channel"] == "fair"

    assert step(client)["did"] == "send_recall"  # the agent retries what is pending
    status = client.get(f"/batches/{b['id']}/recall", headers=H).json()
    assert status["counts"] == {"pending": 0, "sent": 6, "failed": 1}
    assert step(client)["did"] == "resume_plan"  # recalled before her plan started: back to it
    assert step(client)["case"]["state"] != "RECALL_SENT"


def test_retry_button_and_no_double_messages(client, session):
    b = batch13(client)
    decide(client, start(client, b["id"])["id"])
    step(client)

    r = client.post(f"/batches/{b['id']}/recall/retry", headers=H)
    assert r.json()["counts"] == {"pending": 0, "sent": 6, "failed": 1}
    client.post(f"/batches/{b['id']}/recall/retry", headers=H)  # pressing again changes nothing
    rows = session.exec(select(OutboxMessage).where(OutboxMessage.batch_id == b["id"])).all()
    assert len(rows) == 7
    assert len({r.idempotency_key for r in rows}) == 7


def test_cannot_recall_twice_or_while_a_card_is_open(client):
    b = batch13(client)
    approval = start(client, b["id"])
    r = client.post(f"/batches/{b['id']}/recall", json={"reason": "again"}, headers=H)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "approval_pending"

    decide(client, approval["id"])
    step(client)
    r = client.post(f"/batches/{b['id']}/recall", json={"reason": "again"}, headers=H)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "batch_recalled"


def test_cancelled_recall_changes_nothing(client, session):
    b = batch13(client)
    decide(client, start(client, b["id"])["id"], "cancelled")
    out = step(client)
    assert out["case"]["state"] == "ONBOARDING"  # back where the agent was
    assert client.get(f"/public/batch/{CODE}").json()["status"] == "active"
    assert session.exec(select(OutboxMessage)).first() is None


def test_recall_after_the_full_plan_stays_done(client, session):
    run_until(client, "LISTED")
    b = batch13(client)
    decide(client, start(client, b["id"])["id"])
    step(client)
    step(client)  # retry for Shalini
    assert step(client)["did"] == "done"
    case = session.exec(select(AgentCase)).one()
    session.refresh(case)
    assert case.state == "RECALL_SENT"


def test_recall_only_for_her_own_batches(client):
    assert client.post("/batches/9999/recall", json={"reason": "bad batch"}, headers=H).status_code == 404


def test_mock_lab_books_a_weekday():
    from datetime import date, datetime
    slot = mock_lab.book("shelf_life", today=date(2026, 12, 11))  # a Friday -> Sunday -> Monday
    assert slot["mock"] is True
    assert datetime.fromisoformat(slot["slot"]).weekday() == 0


def test_answered_card_is_used_before_the_recall(client, session):
    """She approved the price card, then started a recall before the agent's next step: the new price still lands."""
    def stop_at_price(kind):
        return "stop" if kind == "price" else None
    case = run_until(client, "COSTED", on_approval=stop_at_price)
    r = client.post(f"/approvals/{case['pending_approval_id']}", json={"decision": "changed",
                                                                       "payload": {"new_price": 110}}, headers=H)
    assert r.status_code == 200
    start(client, batch13(client)["id"])
    assert client.get("/products/1", headers=H).json()["current_price"] == 110
