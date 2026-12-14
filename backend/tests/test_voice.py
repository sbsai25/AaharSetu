"""Voice routes. Two layers:

1. Without P2's code: the routes say "voice unavailable" (503) and never invent a transcript.
2. With P2's real AaharSetuAgent (skipped until person2_ai is merged in): only the network calls
   (Gemini extraction and clarification, Sarvam TTS) are replaced, so this checks that the backend
   and P2's agent actually fit together: questions -> answer -> confirm -> saved recipe version.
"""
import importlib

import pytest

from app import bridge

H = {"X-Demo-User": "lakshmi"}


def test_without_p2_voice_is_unavailable(client, monkeypatch):
    monkeypatch.setitem(bridge._SPECS, "p2.agent.AaharSetuAgent",
                        ("person2_ai.not_there", "AaharSetuAgent", bridge.fakes.no_voice))
    bridge._resolve.cache_clear()
    try:
        r = client.post("/voice/recipe", data={"transcript": "ಕಡ್ಲೆ ಪುಡಿ 1 ಕೆಜಿ"}, headers=H)
        assert r.status_code == 503 and r.json()["detail"]["code"] == "voice_unavailable"
    finally:
        bridge._resolve.cache_clear()


def test_needs_audio_or_transcript(client):
    r = client.post("/voice/recipe", headers=H)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "audio_or_transcript"


def test_answer_before_starting(client):
    r = client.post("/voice/recipe/answer", data={"transcript": "1 kg"}, headers={"X-Demo-User": "nobody-yet"})
    assert r.status_code == 401
    r = client.get("/voice/recipe", headers=H)
    assert r.status_code in (200, 404)  # 200 only if an earlier test left a talk in memory


# ---- with P2's real agent ----

def _p2_available() -> bool:
    try:  # the repo's placeholder files are empty, so look for the class itself
        return hasattr(importlib.import_module("person2_ai.agent.agent"), "AaharSetuAgent")
    except Exception:  # noqa: BLE001
        return False


p2 = pytest.mark.skipif(not _p2_available(), reason="person2_ai not merged into this checkout yet")


def _ing(name, quantity, unit, name_kn=""):
    return {"name": name, "name_kn": name_kn, "quantity": quantity, "unit": unit, "qty_g": None,
            "sub_ingredients": [], "confidence": 0.9, "allergen_status": "unknown",
            "requires_confirmation": quantity is None or not unit}


@pytest.fixture
def p2_offline(monkeypatch):
    """P2's agent with Gemini and Sarvam replaced by fixed answers."""
    agent_mod = importlib.import_module("person2_ai.agent.agent")
    clar_mod = importlib.import_module("person2_ai.llm.clarification")
    bridge._resolve.cache_clear()

    def fake_extract(transcript):
        return {"product_id": "", "yield_quantity": 2, "yield_unit": "kg", "yield_g": None, "pack_size_g": None,
                "ingredients": [_ing("roasted gram", 1, "kg", "ಹುರಿಗಡಲೆ"), _ing("salt", None, None, "ಉಪ್ಪು")]}

    def fake_clarify(transcript, recipe, question):
        fixed = dict(recipe)
        fixed["ingredients"] = [dict(i, quantity=40, unit="g", requires_confirmation=False)
                                if i["name"] == "salt" else i for i in recipe["ingredients"]]
        return {"success": True, "recipe": fixed, "updated_field": "salt", "new_quantity": 40, "new_unit": "g"}

    def no_tts(**_kw):
        raise RuntimeError("TTS off in tests")

    monkeypatch.setattr(agent_mod, "extract_recipe", fake_extract)
    monkeypatch.setattr(agent_mod, "speak_text", no_tts)
    monkeypatch.setattr(clar_mod, "interpret_clarification", fake_clarify)
    yield
    bridge._resolve.cache_clear()


@p2
def test_recipe_talk_with_p2_agent(client, p2_offline):
    r = client.post("/voice/recipe", data={"transcript": "ಹುರಿಗಡಲೆ ಒಂದು ಕೆಜಿ, ಉಪ್ಪು ಸ್ವಲ್ಪ"}, headers=H)
    assert r.status_code == 200, r.text
    talk = r.json()
    assert talk["state"] == "needs_clarification"
    assert any("salt" in q for q in talk["clarification_questions"])
    assert talk["clarification_questions_kn"] == ["ಉಪ್ಪು ಎಷ್ಟು ಬಳಸಿದ್ದೀರಿ? ಪ್ರಮಾಣ ಮತ್ತು ಅಳತೆಯ ಘಟಕವನ್ನು ತಿಳಿಸಿ."]
    assert talk["spoken_response"] == talk["clarification_questions_kn"][0]
    assert talk["tts_error"]  # TTS failing doesn't stop the recipe

    r = client.post("/voice/recipe/confirm", headers=H)
    assert r.status_code == 409  # can't confirm with salt missing

    r = client.post("/voice/recipe/answer", data={"transcript": "ನಲವತ್ತು ಗ್ರಾಂ"}, headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "awaiting_confirmation"
    assert r.json()["clarification_questions_kn"] == []
    assert "ಹುರಿಗಡಲೆ, 1000 ಗ್ರಾಂ." in r.json()["spoken_response"]

    r = client.post("/voice/recipe/confirm", headers=H)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["confirmed"] is True and saved["version"] == 2 and saved["yield_g"] == 2000
    by_name = {i["name"]: i for i in saved["ingredients"]}
    assert by_name["roasted gram"]["qty_g"] == 1000 and by_name["salt"]["qty_g"] == 40
    assert all(i["allergen_status"] is None for i in saved["ingredients"])  # backend + P4 check it next
