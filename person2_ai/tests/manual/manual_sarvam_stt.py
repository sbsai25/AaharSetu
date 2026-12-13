import os
import sys
from dotenv import load_dotenv
from sarvamai import SarvamAI

load_dotenv()

if len(sys.argv) < 2:
    print("Usage: python test_sarvam_stt.py <audio_file>")
    raise SystemExit(1)

audio_path = sys.argv[1]
api_key = os.getenv("SARVAM_API_KEY")

if not api_key:
    raise ValueError("SARVAM_API_KEY missing from .env")

client = SarvamAI(api_subscription_key=api_key)

with open(audio_path, "rb") as audio:
    response = client.speech_to_text.transcribe(
        file=audio,
        model="saaras:v4",
        mode="transcribe",
        language_code="kn-IN"
    )

print("\n--- SARVAM TRANSCRIPTION ---")
print("Language:", response.language_code)
print("Transcript:", response.transcript)
