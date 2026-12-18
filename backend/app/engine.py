"""Conversation engine: understanding, gating, retrieval, verification, and rendering."""

from __future__ import annotations

import re
import threading
from collections.abc import Sequence
from typing import Any

from app.config import Settings
from app.form_assist import (
    build_service_forms_payload,
    is_affirmative_assist,
    is_cancel_assist,
    is_explicit_form_or_letter_request,
    is_negative_assist,
    process_assist_turn,
    start_assist_session,
)
from app.generation import FIELDS, Claim, ClaimField, generate
from app.llm import FallbackLLMClient, GeminiLLMClient, GroqLLMClient, LLMClient
from app.memory import SessionStore, maybe_summarise, redact
from app.render import SourceRef, render, translate_if_needed
from app.retrieval.types import Chunk, Retriever
from app.understanding import understand
from app.verify import URL, verify

_FEE_GUARD_RE = re.compile(r"(?:\bRs\.?\s*\d+|₹\s*\d+)", re.IGNORECASE)

_CACHE_LOCK = threading.Lock()
_ANSWER_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def clear_answer_cache() -> None:
    """Invalidate cached grounded replies after ingestion or config changes."""
    with _CACHE_LOCK:
        _ANSWER_CACHE.clear()


def _extract_summary_section(chunk: Chunk, header_prefixes: tuple[str, ...]) -> list[str]:
    """Extract verbatim lines belonging to a numbered section inside a summary PDF chunk."""
    lines = chunk.text.splitlines()
    capturing = False
    collected: list[str] = []
    for raw in lines:
        ln = raw.strip()
        if not ln:
            continue
        is_section_hdr = bool(re.match(r"^\d+[A-B]?\.\s+", ln))
        if is_section_hdr:
            if any(ln.lower().startswith(p.lower()) for p in header_prefixes):
                capturing = True
                continue
            if capturing:
                break
        elif capturing:
            collected.append(ln.lstrip("- ").strip())
    return [c for c in collected if c]


def _fill_missing_verified_fields(
    kept: list[Claim],
    unverified: set[str],
    partial: set[str],
    wanted_fields: Sequence[str],
    chunks: list[Chunk],
    include_eligibility: bool = True,
) -> None:
    """Fill sections missed/dropped by LLM strictly from verified DB/summary chunks in `chunks`."""
    present = {c.field for c in kept}
    summary_chunks = [c for c in chunks if "_summary.pdf" in (c.doc or "").lower()]

    db_map: list[tuple[ClaimField, str]] = [
        ("forms", "db:link:"),
        ("department", "db:dept:"),
        ("fees", "db:fee:"),
    ]
    for field_name, id_prefix in db_map:
        if field_name in wanted_fields and field_name not in present:
            matches = [c for c in chunks if c.id.startswith(id_prefix)]
            if matches:
                for m in matches:
                    kept.append(Claim(field=field_name, text=m.text, source_ids=[m.id]))
                unverified.discard(field_name)
                partial.discard(field_name)
                present.add(field_name)

    pdf_map: list[tuple[ClaimField, tuple[str, ...]]] = [
        ("eligibility", ("2. eligibility",)),
        ("documents", ("3. required documents",)),
        (
            "procedure",
            ("4a. how to apply", "4b. how to apply", "3. procedure", "4. procedure"),
        ),
        ("fees", ("5. fees", "5. statutory fees", "4. fees", "4. statutory fees")),
    ]
    for field_name, prefixes in pdf_map:
        want = field_name in wanted_fields or (
            field_name == "eligibility" and include_eligibility
        )
        if want and field_name not in present:
            added = False
            for sc in summary_chunks:
                extracted = _extract_summary_section(sc, prefixes)
                if extracted:
                    for item in extracted[:8]:
                        kept.append(Claim(field=field_name, text=item, source_ids=[sc.id]))
                    added = True
            if added:
                unverified.discard(field_name)
                partial.discard(field_name)
                present.add(field_name)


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
    language: str | None = None,
) -> dict[str, Any]:
    """Process one conversational turn enforcing rules R1-R10."""
    s = store.load(session_id)
    raw_message = message
    msg = redact(message)
    effective_lang = "kn" if (language == "kn" or re.search(r"[\u0C80-\u0CFF]", msg)) else "en"

    def _save_and_return(
        *,
        reply_text: str,
        resp_type: str,
        service: str | None,
        options: list[str] | None = None,
        sources: list[dict[str, Any]] | None = None,
        forms: list[dict[str, Any]] | None = None,
        assist_prompt: str | None = None,
        assist_state_meta: dict[str, Any] | None = None,
        assist_draft_updates: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        s.turns += [{"role": "user", "text": msg}, {"role": "assistant", "text": reply_text}]
        maybe_summarise(s, llm, window=settings.window, summarise_after=settings.summarise_after)
        store.save(s)
        store.log_message(session_id, "user", msg, resp_type)
        store.log_message(session_id, "assistant", reply_text, resp_type)
        return {
            "reply": reply_text,
            "type": resp_type,
            "service": service,
            "options": options or [],
            "sources": sources or [],
            "forms": forms or [],
            "assist_prompt": assist_prompt,
            "assist_state": assist_state_meta,
            "assist_draft_updates": assist_draft_updates or {},
        }

    # 0A. Handle response to "Do you need assistance in filling it?"
    if s.pending_assist_offer and not s.pending:
        yes_assist, mode_hint = is_affirmative_assist(msg)
        if yes_assist:
            svc = s.pending_assist_offer
            mode = mode_hint or "form"
            s.pending_assist_offer = None
            reply_txt, new_state, meta = start_assist_session(
                service_key=svc,
                mode=mode,
                language=effective_lang,
            )
            s.assist_state = new_state
            offer_forms, _ = build_service_forms_payload(svc, language=effective_lang)
            return _save_and_return(
                reply_text=reply_txt,
                resp_type="form_assist",
                service=svc,
                forms=offer_forms,
                assist_state_meta=meta,
            )
        if is_negative_assist(msg):
            svc = s.pending_assist_offer
            s.pending_assist_offer = None
            s.assist_state = None
            reply_txt = (
                "ಸರಿ! ಮೇಲಿನ ಖಾಲಿ ಅಧಿಕೃತ PDF ನಮೂನೆಯನ್ನು ನೀವು ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ ಸ್ವತಃ ಭರ್ತಿ ಮಾಡಬಹುದು. "
                "ಬೇರೆ ಸಹಾಯ ಬೇಕಿದ್ದರೆ ಕೇಳಿ."
                if effective_lang == "kn"
                else (
                    "No problem! You can download the blank official PDF form above anytime "
                    "and fill it out yourself. Let me know if you need anything else."
                )
            )
            return _save_and_return(reply_text=reply_txt, resp_type="chat", service=svc)

    # 0B. Handle active guided form/letter filling turns
    if s.assist_state and not s.pending:
        if is_cancel_assist(msg):
            cancel_svc = str(s.assist_state.get("service") or "") or None
            s.assist_state = None
            reply_txt = (
                "ಫಾರ್ಮ್ ಭರ್ತಿ ಸಹಾಯವನ್ನು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ. "
                "ಬೇರೆ ಯಾವುದೇ ಸೇವೆಯ ಬಗ್ಗೆ ಸಹಾಯ ಬೇಕಿದ್ದರೆ ತಿಳಿಸಿ."
                if effective_lang == "kn"
                else (
                    "Okay, I've cancelled the form-filling session. "
                    "Let me know if you need help with anything else."
                )
            )
            return _save_and_return(reply_text=reply_txt, resp_type="chat", service=cancel_svc)

        # If user asks an unrelated civic question, exit assist and answer normally
        is_civic_q = ":" not in msg and bool(
            re.search(
                r"\b(?:fee|fees|cost|document|documents|procedure|office|address|tell me about)\b",
                msg.lower(),
            )
        )
        if not is_civic_q:
            reply_txt, new_state, draft_updates, meta = process_assist_turn(
                raw_message,
                s.assist_state,
                llm=llm,
                language=effective_lang,
            )
            active_svc = str(new_state.get("service") or s.active_service or "")
            s.assist_state = new_state
            forms_list, _ = build_service_forms_payload(active_svc, language=effective_lang)
            return _save_and_return(
                reply_text=reply_txt,
                resp_type="form_assist",
                service=active_svc or None,
                forms=forms_list,
                assist_state_meta=meta,
                assist_draft_updates=draft_updates,
            )
        s.assist_state = None

    # 0C. Handle explicit request for official form or application letter in chat
    if not s.pending and not s.assist_state:
        req_kind, req_svc = is_explicit_form_or_letter_request(msg, s.active_service)
        if req_kind and req_svc and req_svc in catalog:
            s.active_service = req_svc
            req_forms, req_assist_prompt = build_service_forms_payload(
                req_svc, language=effective_lang
            )
            if req_kind == "letter" and re.search(
                r"\b(?:draft|write|generate|prepare|help)\b", msg.lower()
            ):
                reply_txt, new_state, meta = start_assist_session(
                    service_key=req_svc,
                    mode="letter",
                    language=effective_lang,
                )
                s.assist_state = new_state
                return _save_and_return(
                    reply_text=reply_txt,
                    resp_type="form_assist",
                    service=req_svc,
                    forms=req_forms,
                    assist_state_meta=meta,
                )
            if req_forms:
                s.pending_assist_offer = req_svc
                svc_label = str(catalog[req_svc].get("label") or req_svc)
                reply_txt = (
                    f"**{svc_label}** ಅಧಿಕೃತ ಅರ್ಜಿ ನಮೂನೆಗಳು ಕೆಳಗೆ ಲಭ್ಯವಿವೆ. {req_assist_prompt}"
                    if effective_lang == "kn"
                    else (
                        f"Here are the official application form(s) for **{svc_label}** "
                        "(you can download the blank PDF directly below)."
                        f"\n\n{req_assist_prompt}"
                    )
                )
                return _save_and_return(
                    reply_text=reply_txt,
                    resp_type="chat",
                    service=req_svc,
                    options=(
                        [
                            "Yes, help me fill the form",
                            "Yes, draft application letter",
                            "No, I'll fill it myself",
                        ]
                        if effective_lang == "en"
                        else ["ಹೌದು, ಸಹಾಯ ಬೇಕು", "ಬೇಡ"]
                    ),
                    forms=req_forms,
                    assist_prompt=req_assist_prompt,
                )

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
        and not s.turns
        and not s.slots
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
            language or "",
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
            s.pending_assist_offer = (
                cached_res.get("service") if cached_res.get("forms") else None
            )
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
    if language in ("en", "kn"):
        u.language = language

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
                _fill_missing_verified_fields(
                    kept,
                    unverified,
                    partial,
                    wanted_fields,
                    chunks,
                    include_eligibility="eligibility" in u.info_needs,
                )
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

    forms_items: list[dict[str, Any]] = []
    assist_prompt: str | None = None
    if kind == "answer" and s.active_service:
        forms_items, assist_prompt = build_service_forms_payload(
            s.active_service, language=u.language or effective_lang
        )
        s.pending_assist_offer = s.active_service if forms_items else None
    elif kind in ("clarify", "out_of_scope", "fallback_menu"):
        s.pending_assist_offer = None

    s.turns += [{"role": "user", "text": msg}, {"role": "assistant", "text": reply}]
    maybe_summarise(s, llm, window=settings.window, summarise_after=settings.summarise_after)
    store.save(s)
    store.log_message(session_id, "user", msg, kind)
    store.log_message(session_id, "assistant", reply, kind)

    result: dict[str, Any] = {
        "reply": reply,
        "type": kind,
        "service": s.active_service,
        "options": options,
        "sources": [sr.model_dump() for sr in source_refs],
        "forms": forms_items,
        "assist_prompt": assist_prompt,
        "assist_state": None,
        "assist_draft_updates": {},
    }
    if cache_key is not None and kind in ("answer", "clarify"):
        with _CACHE_LOCK:
            if len(_ANSWER_CACHE) >= 128:
                oldest = next(iter(_ANSWER_CACHE))
                _ANSWER_CACHE.pop(oldest, None)
            _ANSWER_CACHE[cache_key] = {**result, "_pending": s.pending}
    return result
