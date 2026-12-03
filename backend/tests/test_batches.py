from datetime import date, timedelta

H = {"X-Demo-User": "lakshmi"}


def test_health_and_me(client):
    assert client.get("/health").json() == {"ok": True}
    me = client.get("/me", headers=H).json()
    assert me["name"] == "Lakshmi" and me["fssai_no"] is None


def test_unknown_user_is_refused(client):
    r = client.get("/me", headers={"X-Demo-User": "nobody"})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "unknown_user"


def test_seed_recipe_has_hing_with_wheat(client):
    recipe = client.get("/products/1/recipe", headers=H).json()
    hing = next(i for i in recipe["ingredients"] if "hing" in i["name"])
    assert "wheat flour" in hing["sub_ingredients"]


def test_batch_number_is_assigned_by_system(client):
    r = client.post("/batches", json={"product_id": 1, "packs": 24}, headers=H)
    assert r.status_code == 201
    b = r.json()
    assert b["batch_no"] == 14
    assert b["code"].startswith("CP14-") and len(b["code"]) == len("CP14-XXXX")
    assert b["best_before"] == (date.today() + timedelta(days=90)).isoformat()


def test_same_day_batch_asks_first(client):
    client.post("/batches", json={"product_id": 1, "packs": 24}, headers=H)
    r = client.post("/batches", json={"product_id": 1, "packs": 24}, headers=H)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "possible_duplicate"
    r = client.post("/batches", json={"product_id": 1, "packs": 10, "confirm_duplicate": True}, headers=H)
    assert r.status_code == 201 and r.json()["batch_no"] == 15


def test_void_keeps_record_and_number_is_not_reused(client):
    b = client.post("/batches", json={"product_id": 1, "packs": 5}, headers=H).json()
    r = client.post(f"/batches/{b['id']}/void", json={"reason": "logged twice by mistake"}, headers=H)
    assert r.json()["status"] == "void"
    assert any(x["id"] == b["id"] for x in client.get("/batches", headers=H).json())  # still listed
    nxt = client.post("/batches", json={"product_id": 1, "packs": 5}, headers=H).json()
    assert nxt["batch_no"] == b["batch_no"] + 1
    # voided batches are invisible on the public page
    assert client.get(f"/public/batch/{b['code']}").status_code == 404


def test_cannot_void_a_batch_with_orders(client):
    r = client.post("/batches/3/void", json={"reason": "oops"}, headers=H)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "cannot_void"


def test_recall_query_lists_recorded_buyers_by_channel(client):
    r = client.get("/batches/3/buyers", headers=H).json()
    assert r["code"] == "CP13-R9WX"
    assert r["total_recorded_orders"] == 8
    assert r["reachable_by_phone"] == 7  # the fair buyers have no phone
    assert [g["channel"] for g in r["by_channel"]] == ["ondc", "whatsapp", "retailer", "fair"]


def test_public_page_by_typed_code_and_recalled_banner(client):
    r = client.get("/public/batch/cp13-r9wx")  # lower case, no header: still found
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert "buyer" not in r.text.lower()
    client.post("/dev/batches/3/status", json={"status": "recalled"})
    r = client.get("/public/batch/CP13-R9WX").json()
    assert r["status"] == "recalled" and r["message_en"].startswith("RECALLED")


def test_recipe_edit_makes_new_version(client):
    old = client.get("/products/1/recipe", headers=H).json()
    body = {"ingredients": old["ingredients"] + [{"name": "sesame", "qty_g": 20}], "yield_g": 1020}
    new = client.put("/products/1/recipe", json=body, headers=H).json()
    assert new["version"] == old["version"] + 1 and new["confirmed"] is False
    sesame = new["ingredients"][-1]
    assert sesame["allergen_status"] is None and sesame["confidence"] == 1.0


def test_price_update_is_dated_today(client):
    p = client.put("/prices/groundnut", json={"price_per_kg": 165}, headers=H).json()
    assert p["price_per_kg"] == 165 and p["as_of"] == date.today().isoformat() and p["source"] == "maker"
