"""Conversation engine: understanding, gating, retrieval, verification, and rendering."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.generation import generate
from app.llm import LLMClient
from app.memory import SessionStore, maybe_summarise, redact
from app.render import SourceRef, render, translate_if_needed
from app.retrieval.types import Retriever
from app.understanding import understand
from app.verify import verify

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
    u = understand(s, msg, catalog=catalog, llm=llm, window=settings.window)

    # State update: reset slots on service switch (Section 8.6)
    if u.service in catalog and u.service != s.active_service:
        s.active_service = u.service
        s.slots = {}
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

    return {
        "reply": reply,
        "type": kind,
        "service": s.active_service,
        "options": options,
        "sources": [sr.model_dump() for sr in source_refs],
    }
