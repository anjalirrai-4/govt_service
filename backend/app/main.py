"""FastAPI application entry point for MCC AI Service Assistant."""

from __future__ import annotations

import hmac
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db.models import Database, ServiceInfo
from app.db.seed import seed_from_sources
from app.embeddings import get_embedder
from app.engine import clear_answer_cache, handle_turn
from app.ingest.cli import run_ingestion
from app.ingest.scheduler import create_scheduler
from app.ingest.vector_store import VectorStore
from app.llm import LLMClient, get_llm_client
from app.memory import Session, SessionStore, redact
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


class ChatResponse(BaseModel):
    """POST /chat response payload."""

    reply: str
    type: str
    service: str | None = None
    options: list[str] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    speech_text: str | None = None
    speech_lang: str | None = None
    audio_base64: str | None = None
    audio_mime_type: str | None = None
    tts_provider: str | None = None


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
            if settings.llm_provider != "fake" and vector_store.count() > 0:
                catalog = _build_catalog(db)
                for svc_key, info in catalog.items():
                    label = str(info.get("label") or svc_key)
                    sid = f"__prewarm_{svc_key}__"
                    try:
                        res = handle_turn(
                            sid,
                            label,
                            retriever=retriever,
                            store=store,
                            catalog=catalog,
                            llm=llm,
                            settings=settings,
                        )
                        voice_service.synthesize(res["reply"], reply_type=res["type"])
                    except Exception:  # noqa: BLE001
                        pass
                    finally:
                        store.delete(sid)

        if settings.embed_provider == "e5" or (
            settings.llm_provider != "fake" and vector_store.count() > 0
        ):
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
        result = handle_turn(
            body.session_id.strip(),
            msg,
            retriever=app.state.retriever,
            store=store,
            catalog=catalog,
            llm=app.state.llm,
            settings=settings,
        )
        if body.include_audio:
            cached_tts = app.state.voice_service.get_cached(
                result["reply"],
                reply_type=result["type"],
            )
            if cached_tts is not None:
                result.update(cached_tts.model_dump())
            elif app.state.voice_service.has_cloud_tts_available():
                app.state.voice_service.warm_async(
                    result["reply"],
                    reply_type=result["type"],
                )
            else:
                sp_text, sp_lang = to_speech_text(
                    result["reply"], reply_type=result["type"]
                )
                result["speech_text"] = sp_text
                result["speech_lang"] = sp_lang
                result["tts_provider"] = "browser"
        return ChatResponse.model_validate(result)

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
