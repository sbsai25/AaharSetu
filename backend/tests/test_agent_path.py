"""The thin full path: recipe -> register -> label -> cost -> batch -> list, with P2/P4 fakes."""
from sqlmodel import Session

from app.models import AgentCase

H = {"X-Demo-User": "lakshmi"}


def step(client):
    r = client.post("/agent/step", headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def approve_pending(client, case, decision="approved", payload=None):
    body = {"decision": decision, **({"payload": payload} if payload else {})}
    r = client.post(f"/approvals/{case['pending_approval_id']}", json=body, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def run_until(client, state, max_steps=30, on_approval=None, packs=24):
    if packs:  # as if she had said "I made 24 packets"
        assert client.post("/agent/input", json={"packs": packs}, headers=H).status_code == 200
    for _ in range(max_steps):
        out = step(client)
        case = out["case"]
        if case["state"] == state and case["pending_approval_id"] is None:
            return case
        if out["did"] == "wait_approval" or case["pending_approval_id"]:
            kind = client.get(f"/approvals/{case['pending_approval_id']}", headers=H).json()["kind"]
            if on_approval and on_approval(kind) == "stop":
                return case
            approve_pending(client, case, *(("changed", {"new_price": 110}) if kind == "price" else ()))
    raise AssertionError(f"never reached {state}; last state {case['state']}: {case['history'][-3:]}")


def test_full_path_with_fakes(client):
    case = run_until(client, "LISTED")

    assert case["history"][0]["text"] == "She said: packs = 24."
    kinds = [h["kind"] for h in case["history"]][1:]
    assert kinds[0] == "plan"
    assert "retry" in kinds  # FoSCoS mock fails once, the agent tries again
    assert kinds.count("approval_requested") == 4  # submission, label, price, listing
    assert client.get("/me", headers=H).json()["fssai_no"]  # registration gave her a number
    assert client.get("/products/1", headers=H).json()["current_price"] == 110.0  # her changed price
    newest = client.get("/batches?product_id=1", headers=H).json()[0]
    assert newest["batch_no"] == 14 and newest["packs"] == 24
    assert step(client)["did"] == "done"


def test_case_is_saved_after_every_step(client, engine):
    step(client)
    with Session(engine) as fresh:  # a new connection, as after a server restart
        case = fresh.get(AgentCase, 1)
        assert case.state == "RECIPE_CAPTURED" and len(case.history) == 1


def test_waits_for_her_approval(client):
    run_until(client, "REG_DRAFTED", on_approval=lambda kind: "stop")
    out = step(client)
    assert out["did"] == "wait_approval" and out["case"]["state"] == "REG_DRAFTED"
    assert client.get("/me", headers=H).json()["fssai_no"] is None  # nothing submitted without her OK


def test_cancel_goes_back_and_redrafts(client):
    case = run_until(client, "REG_DRAFTED", on_approval=lambda kind: "stop")
    approve_pending(client, case, "cancelled")
    assert step(client)["case"]["state"] == "RECIPE_CONFIRMED"
    assert step(client)["case"]["state"] == "REG_DRAFTED"  # drafted again, new approval
    assert client.get("/agent/case", headers=H).json()["pending_approval_id"] != case["pending_approval_id"]


def test_unknown_ingredient_blocks(client):
    recipe = client.get("/products/1/recipe", headers=H).json()
    ingredients = recipe["ingredients"] + [{"name": "mystery masala", "qty_g": 10}]
    client.put("/products/1/recipe", json={"ingredients": ingredients, "yield_g": 1010}, headers=H)
    client.post("/products/1/recipe/confirm", headers=H)
    step(client)  # plan
    case = step(client)["case"]  # check_recipe
    assert case["state"] == "RECIPE_CAPTURED"
    assert "mystery masala" in case["history"][-1]["text"] and not case["history"][-1]["ok"]
    saved = client.get("/products/1/recipe", headers=H).json()["ingredients"]
    assert next(i for i in saved if i["name"] == "mystery masala")["allergen_status"] == "unknown"


def test_missing_amount_is_asked_not_guessed(client):
    recipe = client.get("/products/1/recipe", headers=H).json()
    ingredients = [{**i, "qty_g": None} if i["name"] == "salt" else i for i in recipe["ingredients"]]
    client.put("/products/1/recipe", json={"ingredients": ingredients, "yield_g": 1000}, headers=H)
    r = client.post("/products/1/recipe/confirm", headers=H)
    assert r.status_code == 409 and r.json()["detail"]["missing"] == ["salt"]
    step(client)
    case = step(client)["case"]
    assert case["state"] == "RECIPE_CAPTURED"
    assert any("salt" in h["text"] for h in case["history"])


def test_approval_rules(client):
    case = run_until(client, "REG_DRAFTED", on_approval=lambda kind: "stop")
    aid = case["pending_approval_id"]
    r = client.post(f"/approvals/{aid}", json={"decision": "changed"}, headers=H)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "payload_required"
    approve_pending(client, case)
    r = client.post(f"/approvals/{aid}", json={"decision": "approved"}, headers=H)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "already_decided"
    assert client.get("/approvals/999", headers=H).status_code == 404


def test_modules_report_and_none_crash_on_import(client):
    """Real or fake is fine; a teammate module that crashes on import is not (run this at every merge)."""
    mods = client.get("/dev/modules").json()
    assert set(mods) >= {"p2.state_machine.next_action", "p2.agent.AaharSetuAgent", "p4.allergens.lookup",
                         "p4.costing.cost"}
    assert all(m["source"] in ("real", "fake") for m in mods.values())
    assert [k for k, m in mods.items() if m["error"]] == []


def test_batch_never_logged_without_her_pack_count(client):
    case = run_until(client, "COSTED", packs=None)
    batches_before = len(client.get("/batches", headers=H).json())
    for _ in range(3):
        out = step(client)
        assert out["did"] == "log_batch" and out["case"]["state"] == "COSTED"
    asks = [h for h in out["case"]["history"] if "how many packs" in h["text"]]
    assert len(asks) == 1  # asked once, not on every step
    assert len(client.get("/batches", headers=H).json()) == batches_before

    r = client.post("/agent/input", json={"packs": 30}, headers=H)
    assert r.status_code == 200 and r.json()["inputs"] == {"packs": 30}
    out = step(client)
    assert out["case"]["state"] == "BATCH_LOGGED" and out["case"]["inputs"] == {}
    assert client.get("/batches", headers=H).json()[0]["packs"] == 30


def test_input_rejects_bad_counts(client):
    assert client.post("/agent/input", json={"packs": 0}, headers=H).status_code == 422
    assert client.post("/agent/input", json={}, headers=H).status_code == 422


def test_invalid_pack_counts_pause_and_ask(client, monkeypatch):
    from app import bridge
    from app.runner import valid_packs
    from app.schemas import Action

    assert [valid_packs(v) for v in (24, 24.0, "24", " 7 ")] == [24, 24, 24, 7]
    assert [valid_packs(v) for v in (None, 0, -5, 2.5, "abc", "", True, [3])] == [None] * 8

    run_until(client, "COSTED", packs=None)
    batches_before = len(client.get("/batches", headers=H).json())
    for bad in ("abc", -5, 2.5, 0):
        monkeypatch.setattr(bridge, "next_action", lambda case, bad=bad: Action(tool="log_batch", args={"packs": bad}))
        out = step(client)  # no crash, no batch
        assert out["case"]["state"] == "COSTED"
        assert "not a whole number above 0" in out["case"]["history"][-1]["text"]
    assert len(client.get("/batches", headers=H).json()) == batches_before
