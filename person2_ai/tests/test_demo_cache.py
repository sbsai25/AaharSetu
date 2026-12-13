from person2_ai.agent import demo_cache


def test_save_and_retrieve_transcript(tmp_path, monkeypatch):
    audio = tmp_path / "kannada_test.wav"
    audio.write_bytes(b"sample audio data")

    monkeypatch.setattr(
        demo_cache,
        "CACHE_FILE",
        tmp_path / "demo_cache.json"
    )

    transcript = "150 \u0c97\u0ccd\u0cb0\u0cbe\u0c82."

    demo_cache.save_demo_result(
        audio,
        transcript,
        {"ingredients": []}
    )

    result = demo_cache.get_demo_result(audio)

    assert result is not None
    assert result["transcript"] == transcript
    assert result["extraction_result"] == {"ingredients": []}


def test_unknown_audio_returns_none(tmp_path, monkeypatch):
    audio = tmp_path / "unknown.wav"
    audio.write_bytes(b"unknown audio")

    monkeypatch.setattr(
        demo_cache,
        "CACHE_FILE",
        tmp_path / "demo_cache.json"
    )

    assert demo_cache.get_demo_result(audio) is None


def test_cached_transcript_helpers(tmp_path, monkeypatch):
    audio = tmp_path / "recipe.wav"
    audio.write_bytes(b"recipe audio")

    monkeypatch.setattr(
        demo_cache,
        "CACHE_FILE",
        tmp_path / "demo_cache.json"
    )

    demo_cache.save_demo_result(audio, "Test transcript")

    assert demo_cache.has_demo_result(audio)
    assert demo_cache.get_cached_transcript(audio) == "Test transcript"
    assert demo_cache.get_cached_extraction(audio) is None
