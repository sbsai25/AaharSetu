
import os
import base64
from pathlib import Path

from dotenv import load_dotenv
from sarvamai import SarvamAI


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

TTS_MODEL = "bulbul:v3"
DEFAULT_LANGUAGE = "kn-IN"
DEFAULT_SPEAKER = "kavitha"


def speak_text(
    text: str,
    output_path: str = "response.wav",
    language_code: str = DEFAULT_LANGUAGE,
) -> dict:
    """
    Convert text into spoken audio using Sarvam TTS.
    Saves the generated audio as a WAV file.
    """

    api_key = os.getenv("SARVAM_API_KEY")

    if not api_key:
        raise ValueError("SARVAM_API_KEY is missing from .env")

    if not text or not text.strip():
        raise ValueError("Text cannot be empty.")

    if len(text) > 2500:
        raise ValueError(
            "Text exceeds the 2500-character TTS limit."
        )

    client = SarvamAI(
        api_subscription_key=api_key
    )

    response = client.text_to_speech.convert(
        text=text,
        language_code=language_code,
        model=TTS_MODEL,
        speaker=DEFAULT_SPEAKER,
        pace=1.0,
        speech_sample_rate=22050,
    )

    if not response.audios:
        raise RuntimeError("Sarvam returned no audio.")

    audio_bytes = base64.b64decode(
        response.audios[0]
    )

    output_file = Path(output_path)

    if not output_file.is_absolute():
        output_file = PROJECT_ROOT / output_file

    output_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_file.write_bytes(audio_bytes)

    return {
        "success": True,
        "output_path": str(output_file),
        "language_code": language_code,
        "model": TTS_MODEL,
        "characters": len(text),
    }
