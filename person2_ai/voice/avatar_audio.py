import subprocess
from pathlib import Path


def prepare_audio(
    input_path: str,
    output_path: str,
    sample_rate: int = 16000,
    channels: int = 1,
) -> str:
    """Convert audio into PCM 16-bit WAV."""

    if sample_rate <= 0 or channels not in (1, 2):
        raise ValueError("Invalid sample rate or channel count")

    source = Path(input_path)
    destination = Path(output_path)

    if not source.is_file():
        raise FileNotFoundError(f"Audio file not found: {source}")

    destination.parent.mkdir(parents=True, exist_ok=True)

    command = [
        "ffmpeg", "-y",
        "-i", str(source),
        "-ar", str(sample_rate),
        "-ac", str(channels),
        "-c:a", "pcm_s16le",
        str(destination),
    ]

    subprocess.run(command, check=True, capture_output=True, text=True)

    return str(destination)
