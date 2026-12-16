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
    needs_retrieval: bool = True
    conversational_reply: str | None = None


UNDERSTAND_SYSTEM = """You are a warm, intelligent, ChatGPT-like civic advisor for
Mangaluru City Corporation (MCC). Act like an attentive human assistant: reason through what the
citizen actually wants, gather their exact situational requirements BEFORE looking up sources, and
never jump straight to a generic dump when important details are missing.

REQUIREMENT CHECKLIST PER SERVICE (must know from `recent_turns` / `known_slots` /
`new_user_message` before retrieving a full service guide):
- `trade_licence`: (1) New licence vs Renewal, (2) Type of shop/business (e.g. bakery, grocery,
  salon, clinic), (3) Premises ownership (owned vs rented/leased).
- `property_tax`: (1) Purpose (annual SAS tax payment vs new property/Khata registration vs
  receipt/rebate), (2) Property type & occupancy (residential/commercial, self-occupied/tenanted).
- `birth_certificate`: (1) Purpose (new birth registration, adding child's name, correction, or
  certificate download), (2) Place of birth (hospital vs home), (3) When the birth happened
  (within 21 days, 21-30 days, 30 days-1 year, or over 1 year ago).
- `death_certificate`: (1) Purpose (new registration, correction, or download copy), (2) Place of
  death (hospital vs home), (3) Timing (within 21 days vs delayed beyond 21 days / 1 year).

DECIDE BETWEEN CONVERSATIONAL CLARIFICATION (`needs_retrieval=false`) vs
LOOKUP (`needs_retrieval=true`):
1. INTERACTIVE REASONING & CLARIFICATION (`needs_retrieval=false`):
   Use this whenever:
   - The user is greeting, thanking, chatting, or sharing a situation/concern broadly.
   - OR the user mentions a broad service/topic (even clicking/typing "Birth certificate",
     "Property tax", "Trade licence", "Death certificate") OR describes only part of their case,
     and key requirements from the checklist above are STILL unknown!
   What to output when `needs_retrieval=false`:
   - Set `service` to the best-fitting service key if clearly implied (so `slots` are saved),
     or `null` if still narrowing down which service fits their story.
   - Save every detail they already gave into `slots` (e.g. `purpose`, `business_type`, `ownership`,
     `place`, `timing`, `property_type`).
   - Set `needs_clarification=false` and `clarification_options=[]` (keep it natural prose like
     ChatGPT, NOT rigid button cards!).
   - Write a thoughtful, empathetic, human `conversational_reply` in the user's language that:
     a) Acknowledges what they shared and, if they haven't named a service yet, explains which MCC
        service matches their requirements (e.g. "Since you're opening a bakery, you'll need an MCC
        Trade Licence...").
     b) Asks 1-3 short, friendly questions ONLY for missing items in the REQUIREMENT CHECKLIST
        above **with concrete examples** (e.g. "1. Is this a **new licence** or a **renewal**?
        2. Is the shop space **owned** or **rented** (for example, on a lease agreement)?"). Do NOT
        invent extra questions about unrelated certificates/degrees outside the checklist.
   - STRICT SAFETY: In `conversational_reply`, NEVER mention or guess any MCC fees (Rs./₹),
     statutory day rules, phone numbers, room numbers, form numbers, or URLs—hold all official
     facts until retrieval!
2. OFFICIAL SOURCE LOOKUP (`needs_retrieval=true`, `conversational_reply=null`):
   Trigger retrieval ONLY when:
   - You have gathered the citizen's key requirements across the conversation, OR
   - They asked a narrow, self-contained question with no missing context (e.g. "what is the fine
     for a 10 year delayed birth certificate?", "what is the MCC office address and phone number?",
     "when is the 5% property tax rebate deadline?"), OR
   - They explicitly say to skip questions / give general details now ("just show everything").
   When `needs_retrieval=true`:
   - Synthesize ALL collected `slots`, `known_slots`, and discussion context into a rich, specific
     `standalone_query` (e.g. "New Trade Licence for a rented bakery in Mangaluru: eligibility,
     office address landmark contact, documents for rented shop, procedure, and fees").
   - Set `info_needs=[]` for full tailored guidance (eligibility, office address/landmark/contact,
     documents, steps, fees, links), or specific fields if only a single fact was asked.
3. SCOPE:
   - Never guess a service or invent government facts.
   - Set `out_of_scope=true` ONLY if the user explicitly insists on factual answers unrelated to
     MCC civic life (e.g. passport, visa, weather forecast)."""

_GENERIC_AMBIGUOUS_TOKENS = ("certificate", "licence", "license", "permit", "tax", "service")
_GREETING_TOKENS = {
    "hi",
    "hii",
    "hello",
    "hey",
    "hola",
    "how are you",
    "how are u",
    "good morning",
    "good afternoon",
    "good evening",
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

    # 1. Greetings -> warm conversational response without unnecessary source lookup
    stripped_alpha = re.sub(r"[^\w\u0C80-\u0CFF\s]", "", low).strip()
    if not session.pending and stripped_alpha in _GREETING_TOKENS:
        reply_text = (
            "ನಮಸ್ಕಾರ! ನಾನು ಮಂಗಳೂರು ಮಹಾನಗರ ಪಾಲಿಕೆ ಸೇವಾ ಸಹಾಯಕ. "
            "ನಿಮಗೆ ಯಾವ ವಿಚಾರದಲ್ಲಿ ಸಹಾಯ ಬೇಕು? ನಿಮ್ಮ ಪರಿಸ್ಥಿತಿಯನ್ನು ತಿಳಿಸಿ, ನಾವು ಒಟ್ಟಿಗೆ ನೋಡೋಣ."
            if lang == "kn"
            else (
                "Hello! I'm doing well and glad to help. Tell me what you're working on or "
                "feeling unsure about—we can talk it through first, and whenever you're ready "
                "I'll pull the official MCC details for you."
            )
        )
        return Understanding(
            standalone_query=clean,
            language=lang,
            service=None,
            confidence=1.0,
            needs_clarification=False,
            needs_retrieval=False,
            conversational_reply=reply_text,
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

    # 3. No Turn-1 exact-label bypass: let the LLM clarify requirements with examples first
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
