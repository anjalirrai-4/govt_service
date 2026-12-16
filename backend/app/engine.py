"""Conversation engine: understanding, gating, retrieval, verification, and rendering."""

from __future__ import annotations

import re
import threading
from typing import Any

from app.config import Settings
from app.generation import FIELDS, Claim, generate
from app.llm import FallbackLLMClient, GeminiLLMClient, GroqLLMClient, LLMClient
from app.memory import SessionStore, maybe_summarise, redact
from app.render import SourceRef, render, translate_if_needed
from app.retrieval.types import Retriever
from app.understanding import understand
from app.verify import URL, verify

_FEE_GUARD_RE = re.compile(r"(?:\bRs\.?\s*\d+|₹\s*\d+)", re.IGNORECASE)

_CACHE_LOCK = threading.Lock()
_ANSWER_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def clear_answer_cache() -> None:
    """Invalidate cached grounded replies after ingestion or config changes."""
    with _CACHE_LOCK:
        _ANSWER_CACHE.clear()


def _corpus_signature(retriever: Retriever, catalog: dict[str, dict[str, Any]]) -> Any:
    vs = getattr(retriever, "pdf_store", None)
    vec_count = vs.vector_store.count() if vs is not None and hasattr(vs, "vector_store") else 0
    return (vec_count, tuple(sorted(catalog.keys())))

OUT_OF_SCOPE = (
    "I can only help with the following MCC services right now:\n"
    "{menu}\n"
    "Please tell me which one you need."
)
NOT_FOUND = (
    "I couldn't find verified official information for that, so I won't guess. "
    "Please contact the concerned MCC department directly or check the official MCC portal."
)


def service_menu(catalog: dict[str, dict[str, Any]]) -> str:
    """Format the supported services menu as bulleted text."""
    return "\n".join(f"- {v['label']}" for v in catalog.values())


def handle_turn(
    session_id: str,
    message: str,
    *,
    retriever: Retriever,
    store: SessionStore,
    catalog: dict[str, dict[str, Any]],
    llm: LLMClient,
    settings: Settings,
) -> dict[str, Any]:
    """Process one conversational turn enforcing rules R1-R10."""
    s = store.load(session_id)
    msg = redact(message)
    u = None
    if (
        settings.llm_provider != "fake"
        and isinstance(llm, (GroqLLMClient, GeminiLLMClient, FallbackLLMClient))
    ):
        from app.understanding import _try_deterministic_fast_path

        fast_u = _try_deterministic_fast_path(s, msg, catalog)
        if fast_u is not None and not fast_u.needs_clarification and fast_u.service in catalog:
            u = fast_u

    cache_eligible = (
        settings.llm_provider != "fake"
        and isinstance(llm, (GroqLLMClient, GeminiLLMClient, FallbackLLMClient))
        and not s.pending
    )
    cache_key: tuple[Any, ...] | None = None
    if cache_eligible:
        model_id = (
            settings.groq_model if settings.llm_provider == "groq" else settings.gemini_model
        )
        norm_q = (u.standalone_query if u is not None else msg).strip().lower()
        cache_svc_scope = None if u is not None else s.active_service
        cache_key = (
            norm_q,
            cache_svc_scope,
            settings.llm_provider,
            model_id,
            settings.conf_min,
            settings.min_retrieval_score,
            _corpus_signature(retriever, catalog),
        )
        with _CACHE_LOCK:
            cached_res = _ANSWER_CACHE.get(cache_key)
        if cached_res is not None:
            if cached_res.get("service") in catalog:
                s.active_service = cached_res["service"]
                s.slots = {}
            s.pending = cached_res.get("_pending")
            s.clarify_count = 1 if s.pending else 0
            s.turns += [
                {"role": "user", "text": msg},
                {"role": "assistant", "text": cached_res["reply"]},
            ]
            store.save(s)
            store.log_message(session_id, "user", msg, cached_res["type"])
            store.log_message(session_id, "assistant", cached_res["reply"], cached_res["type"])
            return {k: v for k, v in cached_res.items() if k != "_pending"}

    if u is None:
        u = understand(s, msg, catalog=catalog, llm=llm, window=settings.window)

    # State update: reset slots only when switching between two different services (Section 8.6)
    if u.service in catalog and u.service != s.active_service:
        if s.active_service is not None:
            s.slots = {}
        s.active_service = u.service
    for slot in u.slots:
        s.slots[slot.key] = slot.value

    kind = "answer"
    options: list[str] = []
    source_refs: list[SourceRef] = []

    if u.out_of_scope or (u.service is not None and u.service not in catalog):
        reply = OUT_OF_SCOPE.format(menu=service_menu(catalog))
        kind = "out_of_scope"
        options = [str(v["label"]) for v in catalog.values()]
        s.pending = None
        s.clarify_count = 0

    elif not u.needs_retrieval and u.conversational_reply and not u.needs_clarification:
        conv_text = u.conversational_reply.strip()
        # Rule R4 guardrail: strip any unverified URL or currency figure slipped into chat reply
        if URL.search(conv_text) or _FEE_GUARD_RE.search(conv_text):
            conv_text = (
                "I'd love to check the exact verified official details for you first. "
                "Could you confirm which service or question you want me to look up?"
            )
        options = list(u.clarification_options)[:4]
        reply = conv_text
        if options:
            s.pending = {"question": reply, "options": options}
            kind = "clarify"
        else:
            s.pending = None
            kind = "chat"

    elif u.service not in catalog or u.confidence < settings.conf_min or u.needs_clarification:
        if s.clarify_count >= settings.max_clarify:
            reply = "I'm still not sure what you need. Which of these is closest?\n" + service_menu(
                catalog
            )
            options = [str(v["label"]) for v in catalog.values()]
            s.pending = None
            s.clarify_count = 0
            kind = "fallback_menu"
        else:
            options = list(
                u.clarification_options
                or [str(catalog[k]["label"]) for k in u.candidate_services if k in catalog]
            )[:4]
            q = u.clarifying_question or "Could you tell me a bit more about what you need?"
            reply = q + (
                "\n" + "\n".join(f"{i}. {o}" for i, o in enumerate(options, 1))
                if options
                else ""
            )
            s.pending = {"question": q, "options": options}
            s.clarify_count += 1
            kind = "clarify"

    else:
        assert u.service is not None
        s.pending = None
        s.clarify_count = 0
        raw_chunks = retriever.retrieve(u.standalone_query, u.service)
        chunks = [c for c in raw_chunks if c.score >= settings.min_retrieval_score]
        if not chunks:
            reply = NOT_FOUND
            kind = "not_found"
        else:
            ans = generate(u, chunks, catalog=catalog, llm=llm)
            kept, unverified, partial = verify(ans, chunks)
            if kept:
                wanted_fields = (
                    list(u.info_needs)
                    if u.info_needs
                    else [f for f in FIELDS if f != "eligibility"]
                )
                if "forms" in wanted_fields and not any(c.field == "forms" for c in kept):
                    db_links = [c for c in chunks if c.id.startswith("db:link:")]
                    if db_links:
                        for lnk in db_links:
                            kept.append(Claim(field="forms", text=lnk.text, source_ids=[lnk.id]))
                        unverified.discard("forms")
                        partial.discard("forms")
                if "department" in wanted_fields and not any(
                    c.field == "department" for c in kept
                ):
                    db_depts = [c for c in chunks if c.id.startswith("db:dept:")]
                    if db_depts:
                        for dpt in db_depts:
                            kept.append(
                                Claim(field="department", text=dpt.text, source_ids=[dpt.id])
                            )
                        unverified.discard("department")
                        partial.discard("department")
                if "fees" in wanted_fields and not any(c.field == "fees" for c in kept):
                    db_fees = [c for c in chunks if c.id.startswith("db:fee:")]
                    if db_fees:
                        for fch in db_fees:
                            kept.append(Claim(field="fees", text=fch.text, source_ids=[fch.id]))
                        unverified.discard("fees")
                        partial.discard("fees")
            if not kept:
                reply = NOT_FOUND
                kind = "not_found"
            else:
                reply, source_refs = render(
                    u,
                    kept,
                    unverified,
                    partial,
                    chunks,
                    catalog=catalog,
                    stale_days=settings.stale_days,
                )

    if kind in ("answer", "not_found"):
        reply = translate_if_needed(reply, u.language, llm)

    s.turns += [{"role": "user", "text": msg}, {"role": "assistant", "text": reply}]
    maybe_summarise(s, llm, window=settings.window, summarise_after=settings.summarise_after)
    store.save(s)
    store.log_message(session_id, "user", msg, kind)
    store.log_message(session_id, "assistant", reply, kind)

    result = {
        "reply": reply,
        "type": kind,
        "service": s.active_service,
        "options": options,
        "sources": [sr.model_dump() for sr in source_refs],
    }
    if cache_key is not None and kind in ("answer", "clarify"):
        with _CACHE_LOCK:
            if len(_ANSWER_CACHE) >= 128:
                oldest = next(iter(_ANSWER_CACHE))
                _ANSWER_CACHE.pop(oldest, None)
            _ANSWER_CACHE[cache_key] = {**result, "_pending": s.pending}
    return result
