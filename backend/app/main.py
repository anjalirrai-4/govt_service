"""FastAPI application entry point for MCC AI Service Assistant."""

from __future__ import annotations

import hmac
import re
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db.models import Database, ServiceInfo
from app.db.seed import seed_from_sources
from app.embeddings import get_embedder
from app.engine import clear_answer_cache, handle_turn
from app.forms_catalog import FORMS_CATALOG, LETTER_SPECS
from app.ingest.cli import run_ingestion
from app.ingest.scheduler import create_scheduler
from app.ingest.vector_store import VectorStore
from app.llm import LLMClient, get_llm_client
from app.memory import Session, SessionStore, redact
from app.pdf_docs import (
    fill_official_form_pdf,
    format_letter_text_deterministic,
    generate_letter_pdf,
    get_blank_form_pdf,
)
from app.ratelimit import SlidingWindowRateLimiter
from app.render import SourceRef
from app.retrieval.hybrid import HybridRetriever
from app.voice import VoiceService, to_speech_text


class HealthResponse(BaseModel):
    """Health check payload."""

    status: str
    vector_count: int
    llm_provider: str


class ChatRequest(BaseModel):
    """POST /chat request body."""

    session_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=2000)
    include_audio: bool = False
    cloud_tts: bool = False
    language: str | None = None


class FormRef(BaseModel):
    """Metadata for an official downloadable / fillable MCC form."""

    form_id: str
    service_key: str
    title: str
    subtitle: str
    is_official_govt_pdf: bool
    fillable: bool
    template_ref: str
    source_url: str
    blank_pdf_url: str


class ChatResponse(BaseModel):
    """POST /chat response payload."""

    reply: str
    type: str
    service: str | None = None
    options: list[str] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    forms: list[FormRef] = Field(default_factory=list)
    assist_prompt: str | None = None
    assist_state: dict[str, Any] | None = None
    assist_draft_updates: dict[str, Any] = Field(default_factory=dict)
    speech_text: str | None = None
    speech_lang: str | None = None
    audio_base64: str | None = None
    audio_mime_type: str | None = None
    tts_provider: str | None = None


class LetterQuestion(BaseModel):
    """Single clarifying question for application letter drafting."""

    key: str
    label: str


class LetterInfoCheck(BaseModel):
    """Structured check for missing service-specific facts in letter drafting."""

    needs_info: bool = False
    questions: list[LetterQuestion] = Field(default_factory=list)


class LetterRequest(BaseModel):
    """POST /letter/generate & POST /letter/pdf request body."""

    full_name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=500)
    phone: str = Field(default="", max_length=32)
    email: str = Field(default="", max_length=128)
    place: str = Field(default="Mangaluru", max_length=120)
    letter_date: str = Field(default="", max_length=32)
    service_key: str = Field(default="general", max_length=64)
    reason: str = Field(default="", max_length=2000)
    language: str = Field(default="en", max_length=16)
    extra_details: dict[str, Any] = Field(default_factory=dict)
    letter_text: str = Field(default="", max_length=12000)
    use_ai_polish: bool = True


class FormFillRequest(BaseModel):
    """POST /forms/{form_id}/fill request body."""

    values: dict[str, Any] = Field(default_factory=dict)
    language: str = Field(default="en", max_length=16)


class ServicesResponse(BaseModel):
    """GET /services response payload."""

    services: list[ServiceInfo]


class DeleteSessionResponse(BaseModel):
    """DELETE /sessions/{id} response payload."""

    status: str
    session_id: str
    deleted: bool


class VoiceChatRequest(BaseModel):
    """POST /voice/chat request body."""

    session_id: str = Field(min_length=1, max_length=128)
    audio_base64: str = Field(min_length=4, max_length=10_000_000)
    mime_type: str = Field(default="audio/webm", max_length=64)
    language: str | None = Field(default=None, max_length=16)
    synthesize_audio: bool = True


class VoiceChatResponse(ChatResponse):
    """POST /voice/chat response payload including transcript and TTS fields."""

    transcript: str
    detected_language: str
    stt_provider: str
    speech_text: str
    speech_lang: str
    audio_base64: str | None = None
    audio_mime_type: str | None = None
    tts_provider: str


class VoiceTtsRequest(BaseModel):
    """POST /voice/tts request body."""

    text: str = Field(min_length=1, max_length=6000)
    type: str = Field(default="answer", max_length=32)
    language: str | None = Field(default=None, max_length=16)


class VoiceTtsResponse(BaseModel):
    """POST /voice/tts response payload."""

    speech_text: str
    speech_lang: str
    audio_base64: str | None = None
    audio_mime_type: str | None = None
    tts_provider: str


def _build_catalog(db: Database) -> dict[str, dict[str, Any]]:
    services = db.list_services()
    return {
        svc.key: {
            "label": svc.label,
            "required_slots": list(svc.required_slots),
            "department": svc.department_name or "",
        }
        for svc in services
    }


def create_app(
    custom_settings: Settings | None = None,
    *,
    custom_llm: LLMClient | None = None,
    enable_scheduler: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = custom_settings or get_settings()
    db = Database(settings.database_url)
    vector_store = VectorStore(settings.chroma_dir)
    embedder = get_embedder(settings)
    llm = custom_llm or get_llm_client(settings)
    store = SessionStore(db)
    retriever = HybridRetriever(db=db, vector_store=vector_store, embedder=embedder)
    rate_limiter = SlidingWindowRateLimiter(max_requests=settings.rate_limit_per_min)
    voice_service = VoiceService(settings)
    scheduler = (
        create_scheduler(settings, db=db, vector_store=vector_store, embedder=embedder)
        if enable_scheduler
        else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db.init_schema()
        seed_from_sources(db, settings.sources_yaml_path)
        def _startup_warm() -> None:
            if settings.embed_provider == "e5":
                with suppress(Exception):
                    embedder.embed_query("warmup")

        if settings.embed_provider == "e5":
            threading.Thread(target=_startup_warm, daemon=True).start()
        if scheduler is not None:
            scheduler.start()
        try:
            yield
        finally:
            if scheduler is not None and scheduler.running:
                scheduler.shutdown(wait=False)

    app = FastAPI(
        title="MCC AI Service Assistant",
        version="0.1.0",
        description="Grounded civic service guidance for Mangaluru City Corporation.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = db
    app.state.vector_store = vector_store
    app.state.store = store
    app.state.retriever = retriever
    app.state.llm = llm
    app.state.voice_service = voice_service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness check and vector store chunk count."""
        return HealthResponse(
            status="ok",
            vector_count=vector_store.count(),
            llm_provider=settings.llm_provider,
        )

    @app.get("/services", response_model=ServicesResponse)
    def list_services() -> ServicesResponse:
        """Return supported MCC services from structured DB."""
        return ServicesResponse(services=db.list_services())

    @app.post("/chat", response_model=ChatResponse)
    def chat(body: ChatRequest, request: Request) -> ChatResponse:
        """Process a citizen message with memory, clarification gate, retrieval, and verify."""
        client_ip = request.client.host if request.client else "unknown"
        if not rate_limiter.allow(client_ip):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait a moment and try again.",
            )
        msg = body.message.strip()
        if not msg:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Message must not be empty.",
            )
        catalog = _build_catalog(db)
        try:
            result = handle_turn(
                body.session_id.strip(),
                msg,
                retriever=app.state.retriever,
                store=store,
                catalog=catalog,
                llm=app.state.llm,
                settings=settings,
                language=body.language,
            )
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Guidance models are temporarily busy. Please try again in a moment.",
            ) from exc
        if body.include_audio:
            sp_text, sp_lang = to_speech_text(
                result["reply"],
                reply_type=result["type"],
                lang=body.language,
            )
            result["speech_text"] = sp_text
            result["speech_lang"] = sp_lang
            result["tts_provider"] = "browser"
            if body.cloud_tts:
                cached_tts = app.state.voice_service.get_cached(
                    result["reply"],
                    reply_type=result["type"],
                    language=body.language,
                )
                if cached_tts is not None:
                    result.update(cached_tts.model_dump())
                elif app.state.voice_service.has_cloud_tts_available():
                    app.state.voice_service.warm_async(
                        result["reply"],
                        reply_type=result["type"],
                        language=body.language,
                    )
        return ChatResponse.model_validate(result)

    @app.get("/forms")
    def list_forms_and_letter_specs() -> dict[str, Any]:
        """Return official forms catalog and accurate letter draft schemas."""
        forms_out = [
            {
                "form_id": f.form_id,
                "service_key": f.service_key,
                "title": f.title,
                "title_kn": f.title_kn,
                "subtitle": f.subtitle,
                "subtitle_kn": f.subtitle_kn,
                "is_official_govt_pdf": f.is_official_govt_pdf,
                "fillable": f.fillable,
                "template_ref": f.template_ref,
                "source_url": f.source_url,
                "blank_pdf_url": f"/forms/{f.form_id}/blank",
                "enclosures": list(f.enclosures),
                "fields": [
                    {
                        "key": fld.key,
                        "label": fld.label,
                        "label_kn": fld.label_kn,
                        "field_type": fld.field_type,
                        "required": fld.required,
                        "placeholder": fld.placeholder,
                        "options": list(fld.options),
                        "section": fld.section,
                    }
                    for fld in f.fields
                ],
            }
            for f in FORMS_CATALOG.values()
        ]
        letters_out = {
            k: {
                "service_key": spec.service_key,
                "label": spec.label,
                "label_kn": spec.label_kn,
                "recipient_title": spec.recipient_title,
                "recipient_address": spec.recipient_address,
                "template_ref": spec.template_ref,
                "request_types": list(spec.request_types),
                "enclosures": list(spec.enclosures),
                "fields": [
                    {
                        "key": fld.key,
                        "label": fld.label,
                        "label_kn": fld.label_kn,
                        "field_type": fld.field_type,
                        "required": fld.required,
                        "placeholder": fld.placeholder,
                        "options": list(fld.options),
                    }
                    for fld in spec.fields
                ],
            }
            for k, spec in LETTER_SPECS.items()
        }
        return {"forms": forms_out, "letters": letters_out}

    @app.get("/forms/{form_id}/blank")
    def download_blank_form(form_id: str, language: str = "en") -> Response:
        """Download blank official PDF form (actual govt PDF or verified MCC draft)."""
        try:
            pdf_bytes, filename = get_blank_form_pdf(
                form_id, settings.data_dir, language=language
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown form '{form_id}'.",
            ) from exc
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/forms/{form_id}/fill")
    def download_filled_form(form_id: str, body: FormFillRequest) -> Response:
        """Autofill an official form and return a print-and-sign PDF."""
        try:
            pdf_bytes, filename = fill_official_form_pdf(
                form_id,
                body.values,
                settings.data_dir,
                language=body.language,
            )
        except KeyError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown form '{form_id}'.",
            ) from exc
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/letter/generate")
    def generate_letter(body: LetterRequest) -> dict[str, Any]:
        """Validate service fields and generate an accurate formal MCC application letter."""
        full_name = body.full_name.strip()
        address = body.address.strip()
        phone = body.phone.strip()
        email = body.email.strip()
        place = body.place.strip() or "Mangaluru"
        letter_date = body.letter_date.strip()
        service_key = body.service_key.strip() or "general"
        reason = body.reason.strip()
        language = "kn" if body.language.strip() == "kn" else "en"
        extra_details: dict[str, Any] = {
            k: str(v).strip()
            for k, v in (body.extra_details or {}).items()
            if str(v).strip()
        }

        if not full_name or not address:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Applicant full name and residential address are required.",
            )

        spec = LETTER_SPECS.get(service_key, LETTER_SPECS["general"])
        to_addr = f"{spec.recipient_title}, {spec.recipient_address.replace(chr(10), ', ')}"

        # Check missing required service-specific fields deterministically first,
        # and optionally enrich with LLM check only when reason is supplied alone.
        missing_questions: list[dict[str, str]] = []
        for fld in spec.fields:
            if fld.required and fld.key not in extra_details and fld.key != "request_type":
                missing_questions.append(
                    {"key": fld.key, "label": fld.label_kn if language == "kn" else fld.label}
                )

        if not extra_details and reason and not missing_questions:
            check_system = (
                "You are an assistant helping draft a formal Mangaluru City Corporation (MCC) "
                "application letter. Check if essential service-specific facts are missing from "
                "the user's reason. Return JSON matching LetterInfoCheck with at most 4 concise "
                "questions, and only if truly missing."
            )
            check_prompt = (
                f"Service: {service_key}\nReason: {reason}\nLanguage: {language}"
            )
            try:
                check_res = app.state.llm.llm_json(
                    check_prompt, LetterInfoCheck, check_system
                )
                if check_res.needs_info and check_res.questions:
                    return {
                        "status": "needs_info",
                        "questions": [q.model_dump() for q in check_res.questions[:4]],
                    }
            except Exception:
                pass

        if not reason and missing_questions:
            return {"status": "needs_info", "questions": missing_questions[:6]}

        extra_lines = "\n".join(
            f"{k.replace('_', ' ').title()}: {v}"
            for k, v in extra_details.items()
        )
        deterministic_text = format_letter_text_deterministic(
            full_name=full_name,
            address=address,
            phone=phone,
            email=email,
            place=place,
            letter_date=letter_date,
            service_key=service_key,
            reason=reason,
            extra_details=extra_details,
            language=language,
        )

        letter_text = deterministic_text
        if body.use_ai_polish and settings.llm_provider != "fake":
            if language == "kn":
                lang_note = (
                    "Write 100% of the letter in pure Kannada script ONLY. "
                    "Every single word, heading (ಇಂದ, ದಿನಾಂಕ, ಸ್ಥಳ, ಗೆ, ವಿಷಯ, ಮಾನ್ಯರೇ, ಲಗತ್ತುಗಳು, ವಂದನೆಗಳು, ಇಂತಿ ತಮ್ಮ ವಿಶ್ವಾಸಿ), "
                    "name, address, and signature MUST be in Kannada script. "
                    "Transliterate any English names, places, or terms into Kannada script. "
                    "Output ZERO English/Latin characters."
                )
                prompt = (
                    f"ಅರ್ಜಿದಾರರ ಹೆಸರು: {full_name}\n"
                    f"ವಿಳಾಸ: {address}\n"
                    f"ದೂರವಾಣಿ: {phone or 'ಲಭ್ಯವಿಲ್ಲ'}\n"
                    f"ಇ-ಮೇಲ್: {email or 'ಲಭ್ಯವಿಲ್ಲ'}\n"
                    f"ಸ್ಥಳ: {place}\n"
                    f"ದಿನಾಂಕ: {letter_date}\n"
                    f"ಗೆ (ವಿಳಾಸ): {to_addr}\n"
                    f"ಸೇವೆ: {service_key}\n"
                    f"ಕಾರಣ / ವಿವರಗಳು: {reason}\n"
                    + (f"ಹೆಚ್ಚುವರಿ ವಿವರಗಳು:\n{extra_lines}\n" if extra_lines else "")
                )
            else:
                lang_note = "Write the letter in formal English."
                prompt = (
                    f"Applicant Name: {full_name}\n"
                    f"Applicant Address: {address}\n"
                    f"Phone: {phone or 'N/A'}\n"
                    f"Email: {email or 'N/A'}\n"
                    f"Place: {place}\n"
                    f"Date: {letter_date}\n"
                    f"To Address: {to_addr}\n"
                    f"Service: {service_key.replace('_', ' ').title()}\n"
                    f"Reason / Details: {reason}\n"
                    + (f"Additional Details:\n{extra_lines}\n" if extra_lines else "")
                )
            system = (
                "You are a formal civic correspondence assistant for Mangaluru City Corporation "
                "(MCC). Output ONLY the formatted application letter with From address, Date, "
                "Place, To address, Subject, Respected Sir/Madam, clear body paragraphs "
                "incorporating ALL provided facts accurately, Enclosures list, Thanking you, "
                "and Yours faithfully with signature block. NEVER insert bracketed placeholders "
                "like [Date] or [Insert Name] or invent facts. "
                f"{lang_note}"
            )
            try:
                ai_out = app.state.llm.llm_text(prompt, system).strip()
                # Reject AI output if it leaves bracketed placeholders
                placeholder_re = r"\[(?:insert|your|date|name|address|enter)[^\]]*\]"
                if ai_out and not re.search(placeholder_re, ai_out, re.I):
                    letter_text = ai_out
            except Exception:
                pass

        return {
            "status": "done",
            "letter_text": letter_text,
            "template_ref": spec.template_ref,
            "recipient": to_addr,
            "enclosures": list(spec.enclosures),
        }

    @app.post("/letter/pdf")
    def download_letter_pdf(body: LetterRequest) -> Response:
        """Render the MCC application letter onto verified draft paper as a PDF."""
        pdf_bytes, filename = generate_letter_pdf(
            full_name=body.full_name.strip(),
            address=body.address.strip(),
            phone=body.phone.strip(),
            email=body.email.strip(),
            place=body.place.strip() or "Mangaluru",
            letter_date=body.letter_date.strip(),
            service_key=body.service_key.strip() or "general",
            reason=body.reason.strip(),
            extra_details=body.extra_details,
            letter_text=body.letter_text.strip(),
            language="kn" if body.language.strip() == "kn" else "en",
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/voice/transcribe")
    def voice_transcribe(body: VoiceChatRequest) -> dict[str, str]:
        """Transcribe voice audio in memory and return redacted text for user review."""
        try:
            stt = app.state.voice_service.transcribe_base64(
                body.audio_base64,
                mime_type=body.mime_type,
                language=body.language,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

        transcript_redacted = redact(stt.text).strip()
        if not transcript_redacted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not hear clear speech. Please try speaking again.",
            )
        return {
            "transcript": transcript_redacted,
            "language": stt.language,
            "provider": stt.provider,
        }

    @app.post("/voice/chat", response_model=VoiceChatResponse)
    def voice_chat(body: VoiceChatRequest, request: Request) -> VoiceChatResponse:
        """Transcribe voice audio in memory, redact PII, run engine, and return spoken reply."""
        client_ip = request.client.host if request.client else "unknown"
        if not rate_limiter.allow(client_ip):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait a moment and try again.",
            )
        try:
            stt = app.state.voice_service.transcribe_base64(
                body.audio_base64,
                mime_type=body.mime_type,
                language=body.language,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

        transcript_redacted = redact(stt.text).strip()
        if not transcript_redacted:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Could not detect clear speech in audio. Please try speaking again.",
            )

        catalog = _build_catalog(db)
        result = handle_turn(
            body.session_id.strip(),
            transcript_redacted,
            retriever=app.state.retriever,
            store=store,
            catalog=catalog,
            llm=app.state.llm,
            settings=settings,
        )
        tts_res = app.state.voice_service.synthesize(
            result["reply"],
            reply_type=result["type"],
            language=body.language or stt.language,
        )
        return VoiceChatResponse(
            **result,
            transcript=transcript_redacted,
            detected_language=stt.language,
            stt_provider=stt.provider,
            speech_text=tts_res.speech_text,
            speech_lang=tts_res.speech_lang,
            audio_base64=tts_res.audio_base64 if body.synthesize_audio else None,
            audio_mime_type=tts_res.audio_mime_type if body.synthesize_audio else None,
            tts_provider=tts_res.tts_provider,
        )

    @app.post("/voice/tts", response_model=VoiceTtsResponse)
    def voice_tts(body: VoiceTtsRequest) -> VoiceTtsResponse:
        """Synthesize or prepare clean spoken summary for an assistant reply."""
        tts_res = app.state.voice_service.synthesize(
            body.text,
            reply_type=body.type,
            language=body.language,
        )
        return VoiceTtsResponse.model_validate(tts_res.model_dump())

    @app.get("/sessions/{session_id}", response_model=Session)
    def get_session(session_id: str) -> Session:
        """Return redacted conversation history and session state."""
        return store.load(session_id)

    @app.delete("/sessions/{session_id}", response_model=DeleteSessionResponse)
    def delete_session(session_id: str) -> DeleteSessionResponse:
        """Wipe session state and redacted logs."""
        deleted = store.delete(session_id)
        return DeleteSessionResponse(status="deleted", session_id=session_id, deleted=deleted)

    @app.post("/admin/ingest")
    def admin_ingest(
        x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    ) -> dict[str, Any]:
        """Protected endpoint to trigger PDF and web ingestion."""
        expected = settings.admin_key.strip()
        if not expected or not x_admin_key or not hmac.compare_digest(x_admin_key, expected):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing X-Admin-Key.",
            )
        res = run_ingestion(
            settings,
            db=db,
            vector_store=vector_store,
            embedder=embedder,
        )
        clear_answer_cache()
        return res

    return app


app = create_app()
