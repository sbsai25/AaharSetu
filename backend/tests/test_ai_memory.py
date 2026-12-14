"""AI memory (mentor's suggestion): the same question is never sent to Gemini twice, and every
step of the recipe conversation is saved like a chat history (GET /voice/history).

Gemini is replaced by stand-ins that count how often they are really called.
"""
import importlib

import pytest

from app import bridge
from app.models import AiAnswer
from tests.test_voice import _ing, _p2_available

H = {"X-Demo-User": "lakshmi"}
RECIPE = "ಹುರಿಗಡಲೆ ಒಂದು ಕೆಜಿ, ಉಪ್ಪು ಸ್ವಲ್ಪ"

pytestmark = pytest.mark.skipif(not _p2_available(), reason="person2_ai not merged into this checkout yet")


@pytest.fixture
def gemini(monkeypatch):
    """P2's agent offline; returns how many times each 'Gemini' call really ran."""
    agent_mod = importlib.import_module("person2_ai.agent.agent")
    clar_mod = importlib.import_module("person2_ai.llm.clarification")
    corr_mod = importlib.import_module("person2_ai.llm.correction")
    bridge._resolve.cache_clear()
    calls = {"extract": 0, "clarify": 0, "correct": 0}
    unsure = {"clarify": False}

    def fake_extract(transcript):
        calls["extract"] += 1
        return {"product_id": "", "yield_quantity": 2, "yield_unit": "kg", "yield_g": None, "pack_size_g": None,
                "ingredients": [_ing("roasted gram", 1, "kg", "ಹುರಿಗಡಲೆ"), _ing("salt", None, None, "ಉಪ್ಪು")]}

    def fake_clarify(transcript, recipe, question):
        calls["clarify"] += 1
        if unsure["clarify"]:
            return {"success": False, "question": "Please say it again."}
        fixed = dict(recipe)
        fixed["ingredients"] = [dict(i, quantity=40, unit="g", requires_confirmation=False)
                                if i["name"] == "salt" else i for i in recipe["ingredients"]]
        return {"success": True, "recipe": fixed, "updated_field": "salt", "new_quantity": 40, "new_unit": "g"}

    def fake_correct(transcript, recipe):
        calls["correct"] += 1
        fixed = dict(recipe)
        fixed["ingredients"] = [dict(i, quantity=50, unit="g") if i["name"] == "salt" else i
                                for i in recipe["ingredients"]]
        return {"success": True, "recipe": fixed, "corrected_ingredient": "salt", "new_quantity": 50, "new_unit": "g"}

    def no_tts(**_kw):
        raise RuntimeError("TTS off in tests")

    monkeypatch.setattr(agent_mod, "extract_recipe", fake_extract)
    monkeypatch.setattr(agent_mod, "speak_text", no_tts)
    monkeypatch.setattr(clar_mod, "interpret_clarification", fake_clarify)
    monkeypatch.setattr(corr_mod, "interpret_correction", fake_correct)
    monkeypatch.setenv("AI_MEMORY", "1")
    yield calls, unsure
    bridge._resolve.cache_clear()


def _talk_through(client):
    r = client.post("/voice/recipe", data={"transcript": RECIPE}, headers=H)
    assert r.status_code == 200, r.text
    first = r.json()
    r = client.post("/voice/recipe/answer", data={"transcript": "ನಲವತ್ತು ಗ್ರಾಂ"}, headers=H)
    assert r.status_code == 200, r.text
    return first, r.json()


def test_same_recipe_twice_calls_gemini_once(client, gemini):
    calls, _ = gemini
    start, answer = _talk_through(client)
    assert (start["ai_calls"], start["ai_reused"]) == (1, 0)
    assert (answer["ai_calls"], answer["ai_reused"]) == (1, 0)

    again_start, again_answer = _talk_through(client)  # she records the same recipe again
    assert (again_start["ai_calls"], again_start["ai_reused"]) == (0, 1)
    assert (again_answer["ai_calls"], again_answer["ai_reused"]) == (0, 1)
    assert calls == {"extract": 1, "clarify": 1, "correct": 0}  # Gemini really ran once per question

    # the reused answers give exactly the same conversation
    assert again_start["clarification_questions_kn"] == start["clarification_questions_kn"]
    assert again_answer["recipe"] == answer["recipe"] and again_answer["state"] == "awaiting_confirmation"


def test_extra_spaces_are_the_same_question_but_new_words_are_not(client, gemini):
    calls, _ = gemini
    client.post("/voice/recipe", data={"transcript": RECIPE}, headers=H)
    client.post("/voice/recipe", data={"transcript": "  " + RECIPE.replace(" ", "   ") + " "}, headers=H)
    assert calls["extract"] == 1
    client.post("/voice/recipe", data={"transcript": RECIPE + ", ಜೀರಿಗೆ"}, headers=H)
    assert calls["extract"] == 2  # a different recipe always goes to Gemini


def test_unsure_answers_are_not_saved(client, gemini, session):
    calls, unsure = gemini
    client.post("/voice/recipe", data={"transcript": RECIPE}, headers=H)
    unsure["clarify"] = True
    for _ in range(2):
        r = client.post("/voice/recipe/answer", data={"transcript": "ಏನೋ"}, headers=H)
        assert r.status_code == 200 and r.json()["state"] == "needs_clarification"
    assert calls["clarify"] == 2  # asked Gemini both times: an unsure answer is never reused
    assert [a.kind for a in session.exec(AiAnswer.__table__.select()).all()] == ["extract"]


def test_corrections_are_remembered_too(client, gemini):
    calls, _ = gemini
    for _ in range(2):
        _talk_through(client)
        r = client.post("/voice/recipe/answer", data={"transcript": "ಉಪ್ಪು ಐವತ್ತು ಗ್ರಾಂ"}, headers=H)
        assert r.status_code == 200, r.text
    assert calls["correct"] == 1 and r.json()["ai_reused"] == 1


def test_history_reads_like_a_chat(client, gemini):
    _talk_through(client)
    assert client.post("/voice/recipe/confirm", headers=H).status_code == 200
    _talk_through(client)

    r = client.get("/voice/history", headers=H)
    assert r.status_code == 200, r.text
    h = r.json()
    newest, oldest = h["conversations"]
    assert (newest["talk_no"], oldest["talk_no"]) == (2, 1)
    assert [t["step"] for t in oldest["turns"]] == ["start", "answer", "confirm"]
    assert [t["step"] for t in newest["turns"]] == ["start", "answer"]
    assert oldest["turns"][0]["heard"] == RECIPE
    assert oldest["turns"][0]["questions_kn"] == ["ಉಪ್ಪು ಎಷ್ಟು ಬಳಸಿದ್ದೀರಿ? ಪ್ರಮಾಣ ಮತ್ತು ಅಳತೆಯ ಘಟಕವನ್ನು ತಿಳಿಸಿ."]
    assert oldest["turns"][1]["heard"] == "ನಲವತ್ತು ಗ್ರಾಂ"
    assert h["ai_memory"] == {"on": True, "gemini_calls": 2, "answers_reused": 2, "calls_saved_pct": 50,
                              "answers_saved": 2}

    other = client.get("/voice/history", headers={"X-Demo-User": "nobody-yet"})
    assert other.status_code == 401


def test_switch_off(client, gemini, monkeypatch):
    calls, _ = gemini
    monkeypatch.setenv("AI_MEMORY", "0")
    client.post("/voice/recipe", data={"transcript": RECIPE}, headers=H)
    client.post("/voice/recipe", data={"transcript": RECIPE}, headers=H)
    assert calls["extract"] == 2


def test_dev_reset_keeps_saved_answers(session):
    from app.seed import reset
    session.add(AiAnswer(key="k", kind="extract", heard="x", result={"ingredients": [1]}))
    session.commit()
    reset(session)
    assert len(session.exec(AiAnswer.__table__.select()).all()) == 1
