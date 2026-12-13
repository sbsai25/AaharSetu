import pytest
import httpx
from unittest.mock import Mock, patch

from person2_ai.voice import stt


def test_success_on_first_attempt(tmp_path):
    chunk = tmp_path / "sample.wav"
    chunk.write_bytes(b"audio")

    client = Mock()
    client.speech_to_text.transcribe.return_value.transcript = " Kannada speech "

    result = stt._transcribe_chunk(client, chunk, "kn-IN")

    assert result == "Kannada speech"
    assert client.speech_to_text.transcribe.call_count == 1


def test_success_after_temporary_timeouts(tmp_path):
    chunk = tmp_path / "sample.wav"
    chunk.write_bytes(b"audio")

    client = Mock()
    client.speech_to_text.transcribe.side_effect = [
        TimeoutError("Temporary timeout"),
        TimeoutError("Temporary timeout"),
        Mock(transcript="Kannada speech"),
    ]

    with patch.object(stt.time, "sleep"):
        result = stt._transcribe_chunk(client, chunk, "kn-IN")

    assert result == "Kannada speech"
    assert client.speech_to_text.transcribe.call_count == 3


def test_non_retryable_error_fails_immediately(tmp_path):
    chunk = tmp_path / "sample.wav"
    chunk.write_bytes(b"audio")

    client = Mock()
    client.speech_to_text.transcribe.side_effect = ValueError("Invalid request")

    with pytest.raises(ValueError):
        stt._transcribe_chunk(client, chunk, "kn-IN")

    assert client.speech_to_text.transcribe.call_count == 1


def test_failure_after_all_retries(tmp_path):
    chunk = tmp_path / "sample.wav"
    chunk.write_bytes(b"audio")

    client = Mock()
    client.speech_to_text.transcribe.side_effect = TimeoutError("Network timeout")

    with patch.object(stt.time, "sleep"):
        with pytest.raises(TimeoutError):
            stt._transcribe_chunk(client, chunk, "kn-IN")

    assert client.speech_to_text.transcribe.call_count == stt.MAX_RETRIES


def test_retryable_http_status():
    error = Mock()
    error.status_code = 503

    assert stt._is_retryable_error(error) is True


def test_non_retryable_http_status():
    error = Mock()
    error.status_code = 400

    assert stt._is_retryable_error(error) is False
