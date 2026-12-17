"""Multilingual voice STT/TTS providers (Sarvam AI primary + Groq Whisper fallback)."""

from __future__ import annotations

import asyncio
import base64
import logging
import re
import socket
import threading
from collections.abc import Callable
from typing import Any

import requests
from pydantic import BaseModel

from app.config import Settings

logger = logging.getLogger(__name__)

_URL_RE = re.compile(r"https?://[^\s)\]]+")
_CIT_RE = re.compile(r"\[\d+\]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")

_EXT_BY_MIME = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "mp4",
    "audio/m4a": "m4a",
}


class TranscriptionResult(BaseModel):
    """Speech-to-text output."""

    text: str
    language: str
    provider: str


class SpeechSynthesisResult(BaseModel):
    """Text-to-speech output (audio_base64 is None when browser SpeechSynthesis is used)."""

    speech_text: str
    speech_lang: str
    audio_base64: str | None = None
    audio_mime_type: str | None = None
    tts_provider: str


def _normalize_bcp47(lang: str | None, text: str = "") -> str:
    if lang:
        low = lang.lower()
        if low.startswith("kn") or "kannada" in low:
            return "kn-IN"
        if low.startswith("en") or "english" in low:
            return "en-IN"
    if _KANNADA_RE.search(text):
        return "kn-IN"
    return "en-IN"


_RS_RE = re.compile(r"\bRs\.?\s*(\d[\d,]*(?:\.\d+)?)\b", re.IGNORECASE)
_INR_RE = re.compile(r"₹\s*(\d[\d,]*(?:\.\d+)?)")
_STEP_PREFIX_RE = re.compile(r"^(Step\s+\d+)\s*:\s*", re.IGNORECASE)
_NOT_VERIFIED_LINE_RE = re.compile(
    r"could not be verified from official sources|ಅಧಿಕೃತ ಮೂಲಗಳಿಂದ ಪರಿಶೀಲಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ",
    re.IGNORECASE,
)


def _clean_spoken_line(raw: str) -> str:
    """Normalize markdown, URLs, abbreviations, and punctuation for calm TTS playback."""
    ln = raw.strip()
    if not ln:
        return ""
    ln = _URL_RE.sub("the link shown on screen", ln)
    ln = _CIT_RE.sub("", ln)
    is_heading = bool(re.match(r"^\*\*(.+)\*\*$", ln))
    ln = re.sub(r"^\*\*(.+)\*\*$", r"\1", ln)
    ln = re.sub(r"^[-*]\s+", "", ln)
    ln = re.sub(r"^_(.+)_$", r"\1", ln)
    ln = ln.replace("**", "")
    ln = _STEP_PREFIX_RE.sub(r"\1, ", ln)
    ln = _RS_RE.sub(r"\1 rupees", ln)
    ln = _INR_RE.sub(r"\1 rupees", ln)
    ln = re.sub(r"\beJanMa\b", "e-Janma", ln)
    ln = ln.replace(" / ", ", ")
    ln = ln.replace("|", ", ")
    ln = re.sub(r"\s{2,}", " ", ln).strip(" ,")
    if not ln:
        return ""
    if (is_heading and not ln.endswith((".", ":", "?", "!"))) or (
        not is_heading and not ln.endswith((".", "?", "!"))
    ):
        ln += "."
    return ln


def to_speech_text(reply: str, *, reply_type: str, lang: str | None = None) -> tuple[str, str]:
    """Convert markdown service-sheet reply into calm, well-paced spoken text."""
    # Exclude Sources section from spoken output
    body = re.split(r"\*\*(?:Sources|ಮೂಲಗಳು)\*\*", reply)[0]
    lines: list[str] = []
    seen_not_verified = False
    for raw in body.splitlines():
        ln = _clean_spoken_line(raw)
        if not ln:
            continue
        if _NOT_VERIFIED_LINE_RE.search(ln):
            if seen_not_verified:
                continue
            seen_not_verified = True
        lines.append(ln)

    spoken = " ".join(lines).strip()
    if reply_type in ("clarify", "chat") and len(spoken) > 360:
        cut = spoken[:360].rsplit(".", 1)[0]
        spoken = f"{cut}." if cut else spoken[:360]
    elif len(spoken) > 380:
        cut = spoken[:380].rsplit(".", 1)[0]
        spoken = f"{cut}." if cut else spoken[:380]

    bcp47 = _normalize_bcp47(lang, spoken)
    return spoken, bcp47


class SarvamVoiceClient:
    """Sarvam AI Saaras STT + Bulbul TTS client tuned for Kannada & Indian English."""

    STT_URL = "https://api.sarvam.ai/speech-to-text"
    TTS_URL = "https://api.sarvam.ai/text-to-speech"

    def __init__(
        self,
        api_key: str,
        *,
        stt_model: str = "saaras:v4",
        tts_model: str = "bulbul:v3",
        tts_speaker: str = "anand",
        tts_pace: float = 0.86,
        tts_temperature: float = 0.30,
        http_post: Callable[..., requests.Response] | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("SARVAM_API_KEY must be set for SarvamVoiceClient")
        self.api_key = api_key
        self.stt_model = stt_model
        self.tts_model = tts_model
        self.tts_speaker = tts_speaker
        self.tts_pace = tts_pace
        self.tts_temperature = tts_temperature
        self._session = requests.Session() if http_post is None else None
        self._post = http_post or self._session.post  # type: ignore[union-attr]

    def transcribe(
        self,
        audio_bytes: bytes,
        *,
        mime_type: str = "audio/webm",
        language: str | None = None,
    ) -> TranscriptionResult:
        clean_mime = mime_type.split(";")[0].strip().lower()
        ext = _EXT_BY_MIME.get(clean_mime, "webm")
        lang_hint = "unknown"
        if language:
            low = language.lower()
            if low.startswith("kn"):
                lang_hint = "kn-IN"
            elif low.startswith("en"):
                lang_hint = "en-IN"

        data: dict[str, Any] = {
            "model": self.stt_model,
            "language_code": lang_hint,
        }
        resp = self._post(
            self.STT_URL,
            headers={"api-subscription-key": self.api_key},
            files={"file": (f"query.{ext}", audio_bytes, clean_mime or "audio/webm")},
            data=data,
            timeout=15,
        )
        resp.raise_for_status()
        body = resp.json()
        transcript = str(body.get("transcript") or "").strip()
        detected = _normalize_bcp47(body.get("language_code"), transcript)
        return TranscriptionResult(
            text=transcript,
            language="kn" if detected.startswith("kn") else "en",
            provider="sarvam",
        )

    def synthesize(self, text: str, *, language_code: str) -> tuple[str, str]:
        resp = self._post(
            self.TTS_URL,
            headers={
                "api-subscription-key": self.api_key,
                "Content-Type": "application/json",
            },
            json={
                "text": text[:2400],
                "target_language_code": language_code,
                "speaker": self.tts_speaker,
                "model": self.tts_model,
                "pace": self.tts_pace,
                "temperature": self.tts_temperature,
                "speech_sample_rate": 24000,
                "output_audio_codec": "mp3",
            },
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        audios = body.get("audios") or []
        if not audios:
            raise RuntimeError("Sarvam TTS returned empty audio list")
        return str(audios[0]), "audio/mpeg"


class GroqSttClient:
    """Groq Whisper-large-v3-turbo multilingual STT client."""

    STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "whisper-large-v3-turbo",
        http_post: Callable[..., requests.Response] | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GROQ_API_KEY must be set for GroqSttClient")
        self.api_key = api_key
        self.model = model
        self._post = http_post or requests.post
        self._session = requests.Session() if http_post is None else None
        self._post = http_post or self._session.post  # type: ignore[union-attr]

    def transcribe(
        self,
        audio_bytes: bytes,
        *,
        mime_type: str = "audio/webm",
        language: str | None = None,
    ) -> TranscriptionResult:
        clean_mime = mime_type.split(";")[0].strip().lower()
        ext = _EXT_BY_MIME.get(clean_mime, "webm")
        data: dict[str, Any] = {
            "model": self.model,
            "response_format": "verbose_json",
            "temperature": 0,
            "prompt": (
                "ಮಂಗಳೂರು ಮಹಾನಗರ ಪಾಲಿಕೆ (MCC) ನಾಗರಿಕ ಸೇವೆಗಳು: ಜನನ ಪ್ರಮಾಣ ಪತ್ರ, "
                "ಮರಣ ಪ್ರಮಾಣ ಪತ್ರ, ವ್ಯಾಪಾರ ಪರವಾನಗಿ, ಆಸ್ತಿ ತೆರಿಗೆ, ಕಟ್ಟಡ ನಿರ್ಮಾಣ ಅನುಮತಿ. "
                "Mangaluru City Corporation MCC civic services: trade licence, "
                "property tax, birth certificate, death certificate, eJanMa, Khata, SAS."
            ),
        }
        if language and language.lower() in {"en", "kn"}:
            data["language"] = language.lower()

        resp = self._post(
            self.STT_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            files={"file": (f"query.{ext}", audio_bytes, clean_mime or "audio/webm")},
            data=data,
            timeout=15,
        )
        resp.raise_for_status()
        body = resp.json()
        transcript = str(body.get("text") or "").strip()
        lang_raw = str(body.get("language") or "")
        detected = _normalize_bcp47(lang_raw, transcript)
        return TranscriptionResult(
            text=transcript,
            language="kn" if detected.startswith("kn") else "en",
            provider="groq-whisper",
        )


class GroqTtsClient:
    """Groq Orpheus English neural TTS client (used when Groq Orpheus terms are enabled)."""

    TTS_URL = "https://api.groq.com/openai/v1/audio/speech"

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "canopylabs/orpheus-v1-english",
        voice: str = "daniel",
        http_post: Callable[..., requests.Response] | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GROQ_API_KEY must be set for GroqTtsClient")
        self.api_key = api_key
        self.model = model
        self.voice = voice
        self._session = requests.Session() if http_post is None else None
        self._post = http_post or self._session.post  # type: ignore[union-attr]

    def synthesize(self, text: str) -> tuple[str, str]:
        resp = self._post(
            self.TTS_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "input": text[:1500],
                "voice": self.voice,
                "response_format": "wav",
            },
            timeout=20,
        )
        resp.raise_for_status()
        return base64.b64encode(resp.content).decode("ascii"), "audio/wav"


_DNS_LOCK = threading.Lock()


class EdgeNeuralTtsClient:
    """Free calm neural TTS using IPv4-first Edge voices (Baymax-like soft male delivery)."""

    def __init__(
        self,
        *,
        voice_en: str = "en-US-AndrewNeural",
        voice_kn: str = "kn-IN-GaganNeural",
        rate: str = "-10%",
        pitch: str = "-3Hz",
    ) -> None:
        self.voice_en = voice_en
        self.voice_kn = voice_kn
        self.rate = rate
        self.pitch = pitch

    def synthesize(self, text: str, *, language_code: str) -> tuple[str, str]:
        import edge_tts

        voice = self.voice_kn if language_code.startswith("kn") else self.voice_en

        async def _stream() -> bytes:
            comm = edge_tts.Communicate(
                text[:1200],
                voice,
                rate=self.rate,
                pitch=self.pitch,
            )
            buf = bytearray()
            async for chunk in comm.stream():
                if chunk.get("type") == "audio":
                    buf.extend(chunk["data"])
            return bytes(buf)

        # Force IPv4 DNS resolution so Docker does not stall on unreachable IPv6 routes
        with _DNS_LOCK:
            orig_gai = socket.getaddrinfo

            def _ipv4_gai(
                host: Any,
                port: Any,
                family: int = 0,
                type: int = 0,  # noqa: A002
                proto: int = 0,
                flags: int = 0,
            ) -> Any:
                return orig_gai(host, port, socket.AF_INET, type, proto, flags)

            socket.getaddrinfo = _ipv4_gai  # type: ignore[assignment]
            try:
                audio_bytes = asyncio.run(_stream())
            finally:
                socket.getaddrinfo = orig_gai

        if not audio_bytes:
            raise RuntimeError("Edge TTS returned empty audio stream")
        return base64.b64encode(audio_bytes).decode("ascii"), "audio/mpeg"


class VoiceService:
    """Voice-first STT/TTS orchestrator: Sarvam -> Groq -> Edge Neural -> Browser."""

    def __init__(
        self,
        settings: Settings,
        *,
        sarvam: SarvamVoiceClient | None = None,
        groq: GroqSttClient | None = None,
        groq_tts: GroqTtsClient | None = None,
        edge_tts_client: EdgeNeuralTtsClient | None = None,
    ) -> None:
        self.settings = settings
        self.sarvam = sarvam or (
            SarvamVoiceClient(
                settings.sarvam_api_key,
                stt_model=settings.sarvam_stt_model,
                tts_model=settings.sarvam_tts_model,
                tts_speaker=settings.sarvam_tts_speaker,
                tts_pace=settings.sarvam_tts_pace,
                tts_temperature=settings.sarvam_tts_temperature,
            )
            if settings.sarvam_api_key
            else None
        )
        self.groq = groq or (
            GroqSttClient(settings.groq_api_key, model=settings.groq_stt_model)
            if settings.groq_api_key
            else None
        )
        self.groq_tts = groq_tts or (
            GroqTtsClient(settings.groq_api_key)
            if settings.groq_api_key and settings.voice_provider in ("auto", "groq")
            else None
        )
        self.edge_tts = edge_tts_client or (
            EdgeNeuralTtsClient(
                voice_en=settings.edge_tts_voice_en,
                voice_kn=settings.edge_tts_voice_kn,
            )
            if settings.voice_provider != "fake"
            and (settings.llm_provider != "fake" or settings.voice_provider == "sarvam")
            else None
        )
        self._tts_lock = threading.Lock()
        self._tts_cache: dict[tuple[str, str, str], SpeechSynthesisResult] = {}
        self._inflight: dict[tuple[str, str, str], threading.Event] = {}
        self._sarvam_stt_disabled = False
        self._sarvam_tts_disabled = False
        self._groq_tts_disabled = False

    def transcribe_base64(
        self,
        audio_base64: str,
        *,
        mime_type: str = "audio/webm",
        language: str | None = None,
    ) -> TranscriptionResult:
        """Decode base64 audio in memory and transcribe via Sarvam or Groq Whisper."""
        if self.settings.voice_provider == "fake":
            return TranscriptionResult(
                text="Documents for birth certificate?",
                language=language or "en",
                provider="fake",
            )

        raw_b64 = audio_base64.split(",", 1)[-1].strip()
        audio_bytes = base64.b64decode(raw_b64, validate=True)
        if not audio_bytes:
            raise ValueError("Empty audio payload")

        use_sarvam = self.sarvam is not None and self.settings.voice_provider in ("auto", "sarvam")
        use_sarvam = (
            self.sarvam is not None
            and not self._sarvam_stt_disabled
            and self.settings.voice_provider in ("auto", "sarvam")
        )
        if use_sarvam:
            assert self.sarvam is not None
            try:
                return self.sarvam.transcribe(audio_bytes, mime_type=mime_type, language=language)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Sarvam STT failed (%s); falling back to Groq Whisper", type(exc).__name__
                )
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (401, 402, 403):
                    self._sarvam_stt_disabled = True
                    logger.warning(
                        "Sarvam STT disabled after HTTP %s; using Groq Whisper", status
                    )
                else:
                    logger.warning(
                        "Sarvam STT failed (%s); falling back to Groq Whisper",
                        type(exc).__name__,
                    )

        if self.groq is not None and self.settings.voice_provider in ("auto", "groq", "sarvam"):
            return self.groq.transcribe(audio_bytes, mime_type=mime_type, language=language)

        raise RuntimeError(
            "No STT provider available. Configure SARVAM_API_KEY or GROQ_API_KEY."
        )

    def _cache_key(self, speech_text: str, bcp47: str) -> tuple[str, str, str]:
        speaker = self.sarvam.tts_speaker if self.sarvam is not None else "browser"
        return (speech_text, bcp47, speaker)

    def has_cloud_tts_available(self) -> bool:
        """Return True if at least one cloud TTS provider is currently active (not tripped)."""
        sarvam_ok = (
            self.sarvam is not None
            and not self._sarvam_tts_disabled
            and self.settings.voice_provider in ("auto", "sarvam")
        )
        groq_ok = (
            self.groq_tts is not None
            and not self._groq_tts_disabled
            and self.settings.voice_provider in ("auto", "groq")
        )
        edge_ok = self.edge_tts is not None and self.settings.voice_provider == "auto"
        return sarvam_ok or groq_ok or edge_ok

    def get_cached(
        self,
        reply: str,
        *,
        reply_type: str,
        language: str | None = None,
    ) -> SpeechSynthesisResult | None:
        """Return pre-synthesized TTS audio if already cached, else None."""
        speech_text, bcp47 = to_speech_text(reply, reply_type=reply_type, lang=language)
        if not speech_text:
            return None
        key = self._cache_key(speech_text, bcp47)
        with self._tts_lock:
            return self._tts_cache.get(key)

    def warm_async(
        self,
        reply: str,
        *,
        reply_type: str,
        language: str | None = None,
    ) -> None:
        """Start background TTS synthesis so subsequent /voice/tts returns quickly."""
        if not self.has_cloud_tts_available():
            return
        threading.Thread(
            target=self.synthesize,
            args=(reply,),
            kwargs={"reply_type": reply_type, "language": language},
            daemon=True,
        ).start()

    def _try_cloud_tts(self, speech_text: str, bcp47: str) -> tuple[str, str, str] | None:
        if (
            self.sarvam is not None
            and not self._sarvam_tts_disabled
            and self.settings.voice_provider in ("auto", "sarvam")
        ):
            try:
                audio_b64, mime = self.sarvam.synthesize(speech_text, language_code=bcp47)
                return audio_b64, mime, "sarvam"
            except Exception as exc:  # noqa: BLE001
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (401, 402, 403):
                    self._sarvam_tts_disabled = True
                    logger.warning("Sarvam TTS disabled after HTTP %s (check credits/key)", status)
                else:
                    logger.warning("Sarvam TTS failed (%s); trying fallback", type(exc).__name__)

        if (
            self.groq_tts is not None
            and not self._groq_tts_disabled
            and bcp47.startswith("en")
            and self.settings.voice_provider in ("auto", "groq")
        ):
            try:
                audio_b64, mime = self.groq_tts.synthesize(speech_text)
                return audio_b64, mime, "groq-orpheus"
            except Exception as exc:  # noqa: BLE001
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (400, 401, 403):
                    self._groq_tts_disabled = True
                logger.warning("Groq Orpheus TTS unavailable (%s)", type(exc).__name__)

        if self.edge_tts is not None and self.settings.voice_provider == "auto":
            try:
                audio_b64, mime = self.edge_tts.synthesize(speech_text, language_code=bcp47)
                return audio_b64, mime, "edge-neural"
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Edge neural TTS failed (%s); falling back to browser", type(exc).__name__
                )
        return None

    def synthesize(
        self,
        reply: str,
        *,
        reply_type: str,
        language: str | None = None,
    ) -> SpeechSynthesisResult:
        """Build clean spoken summary and synthesize audio via Sarvam/Groq or browser."""
        speech_text, bcp47 = to_speech_text(reply, reply_type=reply_type, lang=language)
        if not speech_text:
            return SpeechSynthesisResult(
                speech_text="",
                speech_lang=bcp47,
                audio_base64=None,
                audio_mime_type=None,
                tts_provider="browser",
            )

        if self.has_cloud_tts_available():
            key = self._cache_key(speech_text, bcp47)
            wait_event: threading.Event | None = None
            with self._tts_lock:
                cached = self._tts_cache.get(key)
                if cached is not None:
                    return cached
                existing_evt = self._inflight.get(key)
                if existing_evt is not None:
                    wait_event = existing_evt
                else:
                    my_evt = threading.Event()
                    self._inflight[key] = my_evt

            if wait_event is not None:
                wait_event.wait(timeout=25)
                with self._tts_lock:
                    cached = self._tts_cache.get(key)
                    if cached is not None:
                        return cached

            try:
                cloud = self._try_cloud_tts(speech_text, bcp47)
                if cloud is not None:
                    audio_b64, mime, provider = cloud
                    res = SpeechSynthesisResult(
                        speech_text=speech_text,
                        speech_lang=bcp47,
                        audio_base64=audio_b64,
                        audio_mime_type=mime,
                        tts_provider=provider,
                    )
                    with self._tts_lock:
                        if len(self._tts_cache) >= 64:
                            oldest = next(iter(self._tts_cache))
                            self._tts_cache.pop(oldest, None)
                        self._tts_cache[key] = res
                        evt = self._inflight.pop(key, None)
                        if evt is not None:
                            evt.set()
                    return res
            finally:
                with self._tts_lock:
                    evt = self._inflight.pop(key, None)
                    if evt is not None:
                        evt.set()

        return SpeechSynthesisResult(
            speech_text=speech_text,
            speech_lang=bcp47,
            audio_base64=None,
            audio_mime_type=None,
            tts_provider="browser",
        )
