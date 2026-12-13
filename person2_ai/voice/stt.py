import os
import tempfile
import subprocess
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv
from sarvamai import SarvamAI

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

CHUNK_SECONDS = 25
OVERLAP_SECONDS = 1

MAX_RETRIES = 3
RETRY_DELAYS = [1, 2]
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _is_retryable_error(error: Exception) -> bool:
    """Identify temporary errors that are safe to retry."""

    if isinstance(
        error,
        (
            TimeoutError,
            ConnectionError,
            httpx.TimeoutException,
            httpx.TransportError,
        ),
    ):
        return True

    status_code = getattr(error, "status_code", None)

    if status_code is None:
        response = getattr(error, "response", None)
        status_code = getattr(response, "status_code", None)

    if status_code in RETRYABLE_STATUS_CODES:
        return True

    return False


def _transcribe_chunk(client, chunk_file, language_code):
    """Transcribe one chunk with retries for temporary API failures."""

    for attempt in range(MAX_RETRIES):
        try:
            with chunk_file.open("rb") as audio_file:
                response = client.speech_to_text.transcribe(
                    file=audio_file,
                    model="saaras:v4",
                    mode="transcribe",
                    language_code=language_code,
                )

            return response.transcript.strip()

        except Exception as error:
            if not _is_retryable_error(error):
                raise

            if attempt == MAX_RETRIES - 1:
                raise

            delay = RETRY_DELAYS[attempt]

            print(
                f"Temporary API failure: {error}. "
                f"Retrying in {delay} second(s)... "
                f"Attempt {attempt + 2}/{MAX_RETRIES}"
            )

            time.sleep(delay)


def transcribe_audio(audio_path: str, language_code: str = "kn-IN") -> dict:
    """Transcribe short or long audio using automatic chunking and retries."""

    api_key = os.getenv("SARVAM_API_KEY")

    if not api_key:
        raise ValueError("SARVAM_API_KEY is missing from .env")

    path = Path(audio_path)

    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    client = SarvamAI(api_subscription_key=api_key)

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        converted = temp_path / "converted.wav"

        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(path),
                "-vn", "-ac", "1", "-ar", "16000",
                "-c:a", "pcm_s16le", str(converted)
            ],
            check=True,
            capture_output=True,
        )

        probe = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(converted),
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        duration = float(probe.stdout.strip())

        step = CHUNK_SECONDS - OVERLAP_SECONDS
        transcripts = []

        start = 0.0
        chunk_number = 1

        while start < duration:
            end = min(start + CHUNK_SECONDS, duration)
            chunk_file = temp_path / f"chunk_{chunk_number}.wav"

            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-ss", str(start),
                    "-i", str(converted),
                    "-t", str(end - start),
                    "-ac", "1", "-ar", "16000",
                    "-c:a", "pcm_s16le",
                    str(chunk_file),
                ],
                check=True,
                capture_output=True,
            )

            print(f"Transcribing chunk {chunk_number}...")

            transcript = _transcribe_chunk(
                client,
                chunk_file,
                language_code,
            )

            transcripts.append(transcript)

            if end >= duration:
                break

            start += step
            chunk_number += 1

        return {
            "transcript": " ".join(t for t in transcripts if t),
            "language_code": language_code,
            "duration_seconds": round(duration, 2),
            "chunks": len(transcripts),
        }
