"""Query understanding step with code-enforced ambiguity and slot guardrails."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.llm import LLMClient
from app.memory import Session

InfoField = Literal["department", "documents", "procedure", "fees", "forms", "eligibility"]


class Slot(BaseModel):
    """Extracted slot key/value pair."""

    key: str
    value: str


class Understanding(BaseModel):
    """Structured NLU output for one user turn."""

    standalone_query: str
    language: str = "en"
    service: str | None = None
    candidate_services: list[str] = Field(default_factory=list)
    info_needs: list[InfoField] = Field(default_factory=list)
    slots: list[Slot] = Field(default_factory=list)
    confidence: float = 0.0
    needs_clarification: bool = False
    clarifying_question: str | None = None
    clarification_options: list[str] = Field(default_factory=list)
    out_of_scope: bool = False


UNDERSTAND_SYSTEM = """You analyse messages sent to an MCC service assistant.
Rules:
- NEVER guess. If the request could map to more than one service, or a detail that changes
  the answer is missing, set needs_clarification=true and write ONE short, specific question
  in the user's language, with 2-4 options when natural. Do not ask for things already known.
- A follow-up ("and the fee?", "what documents?") inherits the active service ONLY if it
  clearly continues it. If the user changes topic, set the new service.
- If an earlier assistant question is pending, interpret the message as an answer to it
  ("the second one", "yes", "for my shop") using the listed options.
- Set info_needs to the specific fields requested, or include related actionable fields (e.g.
  ["fees", "procedure", "documents"] for scenario questions like delayed registration) when the
  citizen needs steps alongside fees. Leave info_needs=[] for full service overview.
- service must be a key from the catalog or null. confidence must reflect real certainty.
- out_of_scope=true only if unrelated to municipal services (for greetings like "hi"/"hello" or
  unsupported MCC services, treat greetings as needs_clarification=true with service options;
  for unrelated non-MCC topics like weather/passport, set service=null, needs_clarification=false,
  out_of_scope=true).
- Do not answer the question. Do not include any government facts."""

_GENERIC_AMBIGUOUS_TOKENS = ("certificate", "licence", "license", "permit", "tax", "service")
_GREETING_TOKENS = {
    "hi",
    "hii",
    "hello",
    "hey",
    "hola",
    "namaste",
    "namaskara",
    "ನಮಸ್ಕಾರ",
}


def _try_deterministic_fast_path(
    session: Session, message: str, catalog: dict[str, dict[str, Any]]
) -> Understanding | None:
    """Resolve greetings, exact pending options, or exact service clicks in <1ms without LLM."""
    clean = message.strip()
    low = clean.lower()
    lang = "kn" if re.search(r"[\u0C80-\u0CFF]", clean) else "en"

    # 1. Greetings -> immediate clarify menu
    stripped_alpha = re.sub(r"[^\w\u0C80-\u0CFF\s]", "", low).strip()
    if not session.pending and stripped_alpha in _GREETING_TOKENS:
        opts = [str(v.get("label") or k) for k, v in catalog.items()][:4]
        q = (
            "ನಮಸ್ಕಾರ! ನಿಮಗೆ ಯಾವ MCC ಸೇವೆಯ ಬಗ್ಗೆ ಸಹಾಯ ಬೇಕು?"
            if lang == "kn"
            else "Hello! Which municipal service can I help you with today?"
        )
        return Understanding(
            standalone_query=clean,
            language=lang,
            service=None,
            candidate_services=list(catalog.keys())[:4],
            confidence=0.2,
            needs_clarification=True,
            clarifying_question=q,
            clarification_options=opts,
        )

    # 2. Exact pending option resolution ("1", "2", or option text)
    if session.pending and session.pending.get("options"):
        opts = [str(o) for o in session.pending["options"]]
        chosen: str | None = None
        if clean.isdigit():
            idx = int(clean) - 1
            if 0 <= idx < len(opts):
                chosen = opts[idx]
        else:
            for o in opts:
                if low == o.lower():
                    chosen = o
                    break
        if chosen is not None:
            matched_key = next(
                (
                    k
                    for k, v in catalog.items()
                    if str(v.get("label") or k).lower() == chosen.lower()
                ),
                None,
            )
            if matched_key and not (catalog[matched_key].get("required_slots") or []):
                return Understanding(
                    standalone_query=chosen,
                    language=lang,
                    service=matched_key,
                    confidence=1.0,
                    needs_clarification=False,
                )

    # 3. Exact service label click (no missing required slots)
    if not session.pending:
        for k, v in catalog.items():
            label = str(v.get("label") or k).lower()
            if low == label and not (v.get("required_slots") or []):
                return Understanding(
                    standalone_query=str(v.get("label") or k),
                    language=lang,
                    service=k,
                    confidence=1.0,
                    needs_clarification=False,
                )

    return None


def _is_bare_ambiguous(
    message: str, catalog: dict[str, dict[str, Any]], session: Session
) -> list[str]:
    """Detect when a message uses a shared generic noun across >=2 services."""
    if session.pending or session.active_service:
        return []
    low = re.sub(r"[^\w\s]", " ", message.lower())
    words = set(low.split())
    for generic in _GENERIC_AMBIGUOUS_TOKENS:
        if generic not in words:
            continue
        matching: list[str] = []
        distinctive_hit = False
        for key, entry in catalog.items():
            raw_label = str(entry.get("label") or key).lower()
            label_words = set(re.sub(r"[^\w\s]", " ", raw_label).split())
            specific = {
                w for w in label_words if w not in _GENERIC_AMBIGUOUS_TOKENS and len(w) > 2
            }
            if generic in label_words or generic in key:
                matching.append(key)
            if specific & words:
                distinctive_hit = True
        if len(matching) >= 2 and not distinctive_hit:
            return matching[:4]
    return []


def understand(
    session: Session,
    message: str,
    *,
    catalog: dict[str, dict[str, Any]],
    llm: LLMClient,
    window: int,
) -> Understanding:
    """Run LLM understanding and apply deterministic R2/R3 code guardrails."""
    fast = _try_deterministic_fast_path(session, message, catalog)
    if fast is not None:
        return fast

    prompt = json.dumps(
        {
            "catalog": catalog,
            "conversation_summary": session.summary,
            "recent_turns": session.turns[-window:],
            "active_service": session.active_service,
            "known_slots": session.slots,
            "pending_assistant_question": session.pending,
            "new_user_message": message,
        },
        ensure_ascii=False,
    )
    u = llm.llm_json(prompt, Understanding, UNDERSTAND_SYSTEM)

    # Code guardrail 1: never allow an unknown service key
    if u.service is not None and u.service not in catalog:
        u.service = None
        if not u.out_of_scope:
            u.out_of_scope = True

    # Code guardrail 2: block LLM overconfidence on clearly bare ambiguous queries (Rule R2)
    ambiguous_candidates = _is_bare_ambiguous(message, catalog, session)
    if ambiguous_candidates and not u.out_of_scope:
        u.service = None
        u.candidate_services = ambiguous_candidates
        u.confidence = min(u.confidence, 0.4)
        u.needs_clarification = True
        if not u.clarifying_question:
            u.clarifying_question = "Which MCC service do you need help with?"
        if not u.clarification_options:
            u.clarification_options = [str(catalog[k]["label"]) for k in ambiguous_candidates]

    # Code guardrail 3: enforce required_slots check even if LLM missed it
    if u.service in catalog and not u.out_of_scope and not u.needs_clarification:
        merged_slots = dict(session.slots if u.service == session.active_service else {})
        for s in u.slots:
            merged_slots[s.key] = s.value
        req_slots = [str(x) for x in (catalog[u.service].get("required_slots") or [])]
        missing = [s for s in req_slots if s not in merged_slots]
        if missing:
            u.needs_clarification = True
            if not u.clarifying_question:
                u.clarifying_question = (
                    f"Which {missing[0].replace('_', ' ')} applies for "
                    f"{catalog[u.service]['label']}?"
                )

    return u
