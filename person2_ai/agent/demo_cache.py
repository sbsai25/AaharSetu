import hashlib
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CACHE_FILE = PROJECT_ROOT / "person2_ai" / "agent" / "demo_cache.json"


def _audio_hash(audio_path: str | Path) -> str:
    """Generate a SHA-256 hash for an audio file."""
    path = Path(audio_path)

    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    digest = hashlib.sha256()

    with path.open("rb") as audio_file:
        for chunk in iter(lambda: audio_file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def _load_cache() -> dict[str, Any]:
    """Load cached demo results."""
    if not CACHE_FILE.exists():
        return {"version": 1, "recordings": {}}

    try:
        with CACHE_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            return {"version": 1, "recordings": {}}

        data.setdefault("version", 1)
        data.setdefault("recordings", {})
        return data

    except (json.JSONDecodeError, OSError):
        return {"version": 1, "recordings": {}}


def save_demo_result(
    audio_path: str | Path,
    transcript: str,
    extraction_result: dict[str, Any] | None = None,
) -> bool:
    """Save a known recording's transcript and optional extraction result."""
    if not transcript or not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    audio_hash = _audio_hash(audio_path)
    cache = _load_cache()

    cache["recordings"][audio_hash] = {
        "audio_name": Path(audio_path).name,
        "transcript": transcript.strip(),
        "extraction_result": extraction_result,
    }

    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)

    with CACHE_FILE.open("w", encoding="utf-8") as file:
        json.dump(cache, file, ensure_ascii=False, indent=4)

    return True


def get_demo_result(audio_path: str | Path) -> dict[str, Any] | None:
    """Retrieve a cached result for an exact audio recording."""
    audio_hash = _audio_hash(audio_path)
    cache = _load_cache()

    return cache["recordings"].get(audio_hash)


def get_cached_transcript(audio_path: str | Path) -> str | None:
    """Retrieve only the cached transcript."""
    result = get_demo_result(audio_path)
    return result.get("transcript") if result else None


def get_cached_extraction(audio_path: str | Path) -> dict[str, Any] | None:
    """Retrieve the cached recipe extraction."""
    result = get_demo_result(audio_path)
    return result.get("extraction_result") if result else None


def has_demo_result(audio_path: str | Path) -> bool:
    """Check whether a recording exists in the cache."""
    return get_demo_result(audio_path) is not None
