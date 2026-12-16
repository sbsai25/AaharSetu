import time
import httpx

from person2_ai.config.settings import GEMINI_API_KEY

MODEL = "gemini-3.5-flash-lite"
API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"


ATTEMPTS = 5  # waits 2, 4, 6, 8 s in between: Gemini's "overloaded" (503) usually clears within seconds


def generate_text(prompt: str) -> str:
    """Send a prompt to Gemini with automatic retries."""

    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is missing from .env")

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": prompt}],
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 2048,
            "responseMimeType": "application/json",
        },
    }

    for attempt in range(ATTEMPTS):
        try:
            response = httpx.post(
                API_URL,
                headers=headers,
                json=payload,
                timeout=60.0,
            )

            if response.status_code in (429, 500, 502, 503, 504):
                if attempt < ATTEMPTS - 1:
                    wait = 2 * (attempt + 1)
                    print(f"Gemini temporarily unavailable. Retrying in {wait}s...")
                    time.sleep(wait)
                    continue

            response.raise_for_status()
            data = response.json()

            try:
                return data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError, TypeError):
                raise RuntimeError(f"Unexpected Gemini response: {data}")

        except httpx.RequestError:
            if attempt == ATTEMPTS - 1:
                raise
            time.sleep(2 * (attempt + 1))

    raise RuntimeError(f"Gemini failed after {ATTEMPTS} attempts")
