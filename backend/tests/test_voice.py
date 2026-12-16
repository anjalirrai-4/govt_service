"""Offline unit tests for VoiceService (Sarvam AI, Groq Whisper fallback, PII redaction)."""

from __future__ import annotations

import base64
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.voice import GroqSttClient, SarvamVoiceClient, VoiceService, to_speech_text


class _Resp:
    def __init__(self, status_code: int, body: dict[str, Any]) -> None:
        self.status_code = status_code
        self._body = body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict[str, Any]:
        return self._body


def test_to_speech_text_strips_urls_and_citations() -> None:
    reply = (
        "**Birth certificate**\n\n**Procedure**\n"
        "- Download via https://ejanma.karnataka.gov.in/frmDownloadCertificate.aspx [1]\n\n"
        "**Sources**\n1. Portal - https://ejanma.karnataka.gov.in"
    )
    spoken, lang = to_speech_text(reply, reply_type="answer", lang="en")
    assert "https://" not in spoken
    assert "[1]" not in spoken
    assert "the link shown on screen" in spoken
    assert "Sources" not in spoken
    assert lang == "en-IN"

    kn_spoken, kn_lang = to_speech_text("**ಜನನ ಪ್ರಮಾಣಪತ್ರ**\n- ವಿಧಾನ", reply_type="answer", lang="kn")
    assert kn_lang == "kn-IN"
    assert "ಜನನ ಪ್ರಮಾಣಪತ್ರ" in kn_spoken


def test_to_speech_text_normalizes_currency_steps_and_prosody() -> None:
    reply = (
        "**Birth certificate**\n\n**Direct answer**\n"
        "- Late fee is Rs. 10 via eJanMa portal [1]\n\n"
        "**Procedure**\n- Step 1: Apply online / offline\n\n"
        "**Documents**\n- Could not be verified from official sources.\n\n"
        "**Fees**\n- Could not be verified from official sources."
    )
    spoken, _ = to_speech_text(reply, reply_type="answer", lang="en")
    assert "10 rupees" in spoken
    assert "e-Janma" in spoken
    assert "Step 1," in spoken
    assert spoken.count("Could not be verified") == 1


def test_sarvam_client_and_groq_fallback() -> None:
    def failing_sarvam_post(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("Sarvam unavailable")

    def ok_groq_post(url: str, headers: dict[str, str], files: Any, data: Any, timeout: int) -> Any:
        assert data["model"] == "whisper-large-v3-turbo"
        return _Resp(200, {"text": "ಜನನ ಪ್ರಮಾಣಪತ್ರ ದಾಖಲೆಗಳು?", "language": "kannada"})

    sarvam = SarvamVoiceClient("sarvam-key", http_post=failing_sarvam_post)
    groq = GroqSttClient("groq-key", http_post=ok_groq_post)
    svc = VoiceService(
        Settings(LLM_PROVIDER="fake", EMBED_PROVIDER="fake", VOICE_PROVIDER="auto"),
        sarvam=sarvam,
        groq=groq,
    )
    b64 = base64.b64encode(b"RIFFdummywav").decode("ascii")
    res = svc.transcribe_base64(b64, mime_type="audio/wav")
    assert res.provider == "groq-whisper"
    assert res.language == "kn"
    assert "ಜನನ" in res.text


def test_sarvam_stt_and_tts_happy_path() -> None:
    def ok_sarvam_post(url: str, headers: dict[str, str], **kwargs: Any) -> Any:
        assert headers["api-subscription-key"] == "sarvam-key"
        if "speech-to-text" in url:
            return _Resp(
                200,
                {"transcript": "Documents for trade licence", "language_code": "en-IN"},
            )
        payload = kwargs.get("json") or {}
        assert payload.get("speaker") == "suhani"
        assert payload.get("pace") == 0.9
        assert payload.get("speech_sample_rate") == 24000
        return _Resp(200, {"audios": ["UklGRg=="]})

    sarvam = SarvamVoiceClient("sarvam-key", http_post=ok_sarvam_post)
    svc = VoiceService(
        Settings(LLM_PROVIDER="fake", EMBED_PROVIDER="fake", VOICE_PROVIDER="sarvam"),
        sarvam=sarvam,
    )
    b64 = base64.b64encode(b"RIFFdummy").decode("ascii")
    stt = svc.transcribe_base64(b64, mime_type="audio/wav")
    assert stt.provider == "sarvam"
    assert stt.language == "en"

    tts = svc.synthesize("**Trade licence**\n- Bring ID [1]", reply_type="answer", language="en")
    assert tts.tts_provider == "sarvam"
    assert tts.audio_base64 == "UklGRg=="
    assert tts.audio_mime_type == "audio/mpeg"
    # Second call hits in-memory TTS cache without extra HTTP calls
    tts_cached = svc.synthesize(
        "**Trade licence**\n- Bring ID [1]", reply_type="answer", language="en"
    )
    assert tts_cached.audio_base64 == "UklGRg=="


def test_voice_endpoints_redact_pii_and_return_speech_text(test_settings: Settings) -> None:
    class _PiiVoiceStub(VoiceService):
        def transcribe_base64(self, audio_base64: str, **kwargs: Any) -> Any:
            from app.voice import TranscriptionResult

            return TranscriptionResult(
                text="My phone 9876543210, documents for birth certificate?",
                language="en",
                provider="stub",
            )

    with TestClient(create_app(test_settings)) as client:
        client.app.state.voice_service = _PiiVoiceStub(test_settings)  # type: ignore[attr-defined]
        b64 = base64.b64encode(b"RIFFdummy").decode("ascii")
        resp = client.post(
            "/voice/chat",
            json={"session_id": "v-pii-1", "audio_base64": b64, "mime_type": "audio/wav"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "9876543210" not in body["transcript"]
        assert "[PHONE]" in body["transcript"]
        assert body["service"] == "birth_certificate"
        assert body["speech_lang"] == "en-IN"
        assert body["tts_provider"] == "browser"

        tts_resp = client.post(
            "/voice/tts",
            json={
                "text": "**Birth certificate**\n- See https://ejanma.karnataka.gov.in [1]",
                "language": "en",
            },
        )
        assert tts_resp.status_code == 200
        assert "https://" not in tts_resp.json()["speech_text"]


def test_sarvam_stt_402_trips_circuit_breaker() -> None:
    sarvam_calls = 0

    class _Http402Error(Exception):
        def __init__(self) -> None:
            self.response = type("_R", (), {"status_code": 402})()

    def failing_sarvam_post(*args: Any, **kwargs: Any) -> Any:
        nonlocal sarvam_calls
        sarvam_calls += 1
        raise _Http402Error()

    def ok_groq_post(*args: Any, **kwargs: Any) -> Any:
        return _Resp(200, {"text": "Property tax portal link?", "language": "english"})

    svc = VoiceService(
        Settings(LLM_PROVIDER="fake", EMBED_PROVIDER="fake", VOICE_PROVIDER="auto"),
        sarvam=SarvamVoiceClient("sarvam-key", http_post=failing_sarvam_post),
        groq=GroqSttClient("groq-key", http_post=ok_groq_post),
    )
    b64 = base64.b64encode(b"RIFFdummy").decode("ascii")
    r1 = svc.transcribe_base64(b64, mime_type="audio/wav")
    r2 = svc.transcribe_base64(b64, mime_type="audio/wav")
    assert r1.provider == "groq-whisper"
    assert r2.provider == "groq-whisper"
    # Second call skipped Sarvam immediately after 402
    assert sarvam_calls == 1
