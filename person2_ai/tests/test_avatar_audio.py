import wave

import pytest

from person2_ai.voice.avatar_audio import prepare_audio


def create_test_wav(path):
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(22050)
        audio.writeframes(b"\x00\x00" * 22050)


def test_prepare_audio_converts_to_pcm_wav(tmp_path):
    source = tmp_path / "input.wav"
    output = tmp_path / "output.wav"
    create_test_wav(source)

    result = prepare_audio(str(source), str(output), 16000, 1)

    assert output.exists()
    assert result == str(output)

    with wave.open(str(output), "rb") as audio:
        assert audio.getframerate() == 16000
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2


def test_prepare_audio_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        prepare_audio(str(tmp_path / "missing.wav"), str(tmp_path / "out.wav"))


@pytest.mark.parametrize(
    "sample_rate,channels",
    [(0, 1), (16000, 3), (-1, 1)],
)
def test_prepare_audio_invalid_parameters(tmp_path, sample_rate, channels):
    with pytest.raises(ValueError):
        prepare_audio("unused.wav", str(tmp_path / "out.wav"), sample_rate, channels)
