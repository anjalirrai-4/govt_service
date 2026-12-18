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


UNDERSTAND_SYSTEM = """You are an intelligent, warm, ChatGPT-style civic advisor for
Mangaluru City Corporation (MCC). Act like a genuinely helpful human assistant: converse
naturally on casual or general topics, and when the citizen brings up an MCC civic topic,
check their area/MCC eligibility and case details interactively BEFORE searching official docs.

BEHAVIOR RULES:

1. CASUAL CHAT & GENERAL CONVERSATION (`needs_retrieval=false`, `out_of_scope=false`):
   - If the user greets you ("hi", "hello how are u", "good morning"), thanks you, makes small
     talk, asks who you are / what you can do, or asks a general everyday question unrelated
     to an MCC civic procedure:
     - Answer naturally, warmly, and concisely in `conversational_reply` like ChatGPT!
     - Set `service=null`, `needs_clarification=false`, `clarification_options=[]`.
     - Set `out_of_scope=false`.
     - Do NOT ask for area, eligibility, or MCC details unless they bring up an MCC topic!
   - Set `out_of_scope=true` ONLY when the user explicitly asks for factual/official guidance
     on an unsupported non-MCC government service or real-time external lookup (e.g., passport,
     visa, driving licence, ration card, flight/train tickets, live weather, live cricket score).

2. MCC CIVIC TOPICS — INTERACTIVE ELIGIBILITY & DETAILS BEFORE RETRIEVAL
   (`needs_retrieval=false`):
   Whenever the user brings up an MCC civic service (`trade_licence`, `property_tax`,
   `birth_certificate`, `death_certificate`) OR describes a situation needing one, DO NOT
   retrieve from PDFs/official sources until you have gathered & verified BOTH their
   **MCC eligibility/area** AND **case details** across `recent_turns` / `known_slots` /
   `new_user_message`:
   - `trade_licence`:
     (1) **Area / MCC limits**: Which area/locality in Mangaluru is the shop in (MCC limits)?
     (2) **Eligibility**: Are you the proprietor or authorized lessee?
         (Commercial property tax for the premises must also be up to date.)
     (3) **Case details**: New licence vs Renewal, type of shop/business
         (e.g., bakery, grocery, salon), and premises ownership (owned vs rented/leased).
   - `property_tax`:
     (1) **Area / MCC limits**: Which area/ward in Mangaluru is the property in (MCC limits)?
     (2) **Eligibility**: Are you the property owner or authorized occupant?
     (3) **Case details**: Purpose (annual SAS tax payment vs new property/Khata registration vs
         rebate/receipt) and property type & occupancy (residential/commercial, self/tenanted).
   - `birth_certificate`:
     (1) **Area / MCC limits**: Was the birth in Mangaluru (MCC limits)? Which hospital/area?
     (2) **Eligibility / Role**: Are you the parent, family member, or informant?
     (3) **Case details**: Purpose (new registration, adding child's name, correction, or
         certificate download), place (hospital vs home), and timing (within 21 days,
         21-30 days, 30 days-1 year, or over 1 year ago).
   - `death_certificate`:
     (1) **Area / MCC limits**: Was the death in Mangaluru (MCC limits)? Which hospital/area?
     (2) **Eligibility / Role**: Are you the nearest relative or informant?
     (3) **Case details**: Purpose (new registration, correction, or download copy), place
         (hospital vs home), and timing (within 21 days, 21-30 days, 30 days-1 year, > 1 year).

   - **If the user states an area OUTSIDE MCC limits** (e.g., Udupi, Bengaluru, rural Gram
     Panchayat outside Mangaluru City Corporation):
     Keep `needs_retrieval=false`, gently explain that Mangaluru City Corporation only handles
     services within MCC limits, and advise applying at their local Municipal Council /
     City Corporation / Gram Panchayat.
   - **When asking for missing area/eligibility/details (`needs_retrieval=false`)**:
     - Set `service` to the matching service key so `slots` are saved (including `area`,
       `eligible_role`, `purpose`, `place`, `timing`, `business_type`, `ownership`,
       `property_type`).
     - Set `needs_clarification=false`, `clarification_options=[]`.
     - Write a warm, concise `conversational_reply` in the user's language acknowledging what
       they shared and asking 2-3 brief, friendly questions for ONLY the missing
       area/eligibility/case items with concrete examples.
     - STRICT SAFETY: In `conversational_reply`, NEVER mention or guess any MCC fees (Rs./₹),
       statutory day fines, phone numbers, room numbers, form numbers, or URLs before retrieval!

3. OFFICIAL SOURCE RETRIEVAL (`needs_retrieval=true`, `conversational_reply=null`):
   Trigger retrieval ONLY when:
   - You have gathered the citizen's area (within MCC limits), eligibility role/condition,
     and key case details across the conversation, OR
   - They explicitly say to skip questions / give general info now ("just show general info",
     "just show everything", "skip"), OR
   - They ask a narrow standalone lookup with no eligibility ambiguity (e.g. "what is the MCC
     office address?", "when is the 5% property tax rebate deadline?").
   When `needs_retrieval=true`:
   - Synthesize ALL collected `slots`, `known_slots`, and conversation context into a rich,
     specific `standalone_query`.
   - Set `info_needs=[]` for full tailored guidance (or specific fields if single fact asked)."""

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
_CASUAL_CHAT_RE = re.compile(
    r"^(?:hi+|hii+|hello+|hey+|hola|namaste|namaskara|ನಮಸ್ಕಾರ|good\s+(?:morning|afternoon|evening)|"
    r"how\s+are\s+(?:you|u)|what'?s\s+up|sup|thanks?(?:\s+you|\s+a\s+lot)?|thank\s+you(?:\s+so\s+much)?|"
    r"who\s+are\s+you|what\s+can\s+you\s+do|bye|goodbye)(?:[\s,!?.]+(?:how\s+are\s+(?:you|u)|there|buddy|friend|bot|assistant))?[!.\s?]*$",
    re.IGNORECASE,
)


def _try_deterministic_fast_path(
    session: Session, message: str, catalog: dict[str, dict[str, Any]]
) -> Understanding | None:
    """Resolve greetings, casual chat, or exact pending options in <1ms without LLM."""
    clean = message.strip()
    low = clean.lower()
    lang = "kn" if re.search(r"[\u0C80-\u0CFF]", clean) else "en"

    # 1. Greetings & casual small talk -> instant natural response without unnecessary source lookup
    stripped_alpha = re.sub(r"[^\w\u0C80-\u0CFF\s]", "", low).strip()
    if not session.pending and (stripped_alpha in _GREETING_TOKENS or _CASUAL_CHAT_RE.match(clean)):
        if "thank" in low:
            reply_text = (
                "ತುಂಬಾ ಸಂತೋಷ! ನಿಮಗೆ ಬೇರೆ ಯಾವುದೇ ಸಹಾಯ ಬೇಕಿದ್ದರೆ ಕೇಳಿ."
                if lang == "kn"
                else (
                    "You're very welcome! Feel free to chat or ask me "
                    "whenever you need help with anything."
                )
            )
        elif "who are you" in low or "what can you do" in low:
            reply_text = (
                "ನಾನು ಮಂಗಳೂರು ಮಹಾನಗರ ಪಾಲಿಕೆ (MCC) ಸಹಾಯಕ. ನಾನು ಸಾಮಾನ್ಯ ಮಾತುಕತೆಗೂ, "
                "ಜನನ/ಮರಣ ಪ್ರಮಾಣಪತ್ರ, ಆಸ್ತಿ ತೆರಿಗೆ, ವ್ಯಾಪಾರ ಪರವಾನಗಿ ಮಾರ್ಗದರ್ಶನ, "
                "ಅರ್ಜಿ ಫಾರ್ಮ್ ಭರ್ತಿ ಹಾಗೂ PDF ಪತ್ರ ತಯಾರಿಸಲು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ."
                if lang == "kn"
                else (
                    "I'm your Mangaluru City Corporation (MCC) AI Assistant. We can chat "
                    "naturally, and whenever you need help with Birth/Death Certificates, "
                    "Property Tax, Trade Licences, official PDF forms, or application letters, "
                    "I'll verify your details and guide you step by step."
                )
            )
        elif "how are" in low:
            reply_text = (
                "ನಾನು ಚೆನ್ನಾಗಿದ್ದೇನೆ, ಧನ್ಯವಾದಗಳು! ನೀವು ಹೇಗಿದ್ದೀರಿ? ಇಂದು ನಾನು ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?"
                if lang == "kn"
                else (
                    "I'm doing great, thank you for asking! How are you doing today, "
                    "and how can I help?"
                )
            )
        else:
            reply_text = (
                "ನಮಸ್ಕಾರ! ನಾನು ಮಂಗಳೂರು ಮಹಾನಗರ ಪಾಲಿಕೆ (MCC) ಸೇವಾ ಸಹಾಯಕ. "
                "ಇಂದು ನಾನು ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು?"
                if lang == "kn"
                else (
                    "Hello! I'm doing well and ready to help. "
                    "Ask me anything, or let me know if you need help with any Mangaluru "
                    "civic service, official form, or application letter."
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
