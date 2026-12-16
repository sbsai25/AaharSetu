"""Problems found with a real Kannada voice note on the live server (16 Dec)."""
import asyncio
import time

import httpx
import pytest

from app import bridge
from app.db import get_session
from app.main import app
from app.routers import voice

H = {"X-Demo-User": "lakshmi"}


class SlowTalk:
    """Stands in for P2's agent while Gemini is overloaded: the call just takes a long time."""

    def process_transcript(self, _text):
        time.sleep(1.5)

    def get_status(self):
        return {"state": "needs_clarification"}


def test_a_slow_gemini_call_does_not_freeze_the_server(client, monkeypatch):
    """Render restarts the server (and wipes the demo) if /health stops answering."""
    monkeypatch.setattr(bridge, "new_recipe_agent", SlowTalk)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            recipe = asyncio.create_task(c.post("/voice/recipe", data={"transcript": "x"}, headers=H))
            await asyncio.sleep(0.3)  # the recipe call is now waiting for Gemini
            start = time.perf_counter()
            assert (await c.get("/health")).status_code == 200
            waited = time.perf_counter() - start
            assert not recipe.done()
            assert (await recipe).status_code == 200
            return waited

    assert asyncio.run(run()) < 0.5
    voice.forget_talks()


@pytest.mark.parametrize("name, name_kn, saved_as, allergens", [
    ("Kadalekayi", "ಕಡಲೆಕಾಯಿ", "groundnut", ["peanut"]),
    ("Puttani", "ಪುಟಾಣಿ", "roasted gram", []),
    ("Uddinabele", "ಉದ್ದಿನಬೇಳೆ", "urad dal", []),
    ("Hunasehannu", "ಹುಣಸೆಹಣ್ಣು", "tamarind", []),
    ("Hingu", "ಹಿಂಗು", "hing", ["wheat/gluten"]),
    ("groundnut", "ಕಡಲೆಕಾಯಿ", "groundnut", ["peanut"]),  # already known: kept as it is
    ("mystery masala", "ಏನೋ", "mystery masala", []),  # unknown in both languages: still unknown
])
def test_kannada_name_is_used_when_the_english_one_is_unknown(name, name_kn, saved_as, allergens):
    saved = voice._to_backend_ingredient({"name": name, "name_kn": name_kn, "qty_g": 10})
    assert saved.name == saved_as
    info = bridge.allergen_lookup(saved.name)
    assert info.allergens == allergens
    assert info.status == ("unknown" if name == "mystery masala" else "known")


@pytest.mark.parametrize("unit, grams", [("ಗ್ರಾಂ", 30), ("ಗ್ರಾಮ್", 30), ("gm", 30), ("ಕೆಜಿ", 30000), ("ಕೆ.ಜಿ.", 30000)])
def test_spellings_of_gram_and_kilo_from_speech_to_text(unit, grams):
    from person2_ai.llm.units import convert_to_grams

    result = convert_to_grams(30, unit)
    assert result.value_g == grams and not result.requires_confirmation
