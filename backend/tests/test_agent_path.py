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


def run_until(client, state, max_steps=30, on_approval=None):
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

    kinds = [h["kind"] for h in case["history"]]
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
