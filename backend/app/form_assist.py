"""Conversational official-form & letter-draft assistance state machine."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from app.forms_catalog import FORMS_CATALOG, LETTER_SPECS, FormFieldSpec, get_forms_for_service
from app.llm import LLMClient
from app.memory import redact

_YES_RE = re.compile(
    r"^(?:yes|yeah|yep|yup|sure|ok|okay|please|yes\s+please|help\s+me(?:\s+fill(?:\s+it)?)?|"
    r"fill(?:\s+the)?\s+form|fill\s+it|assist(?:\s+me)?|draft(?:\s+a)?\s+letter|"
    r"yes,?\s+help\s+me\s+fill\s+the\s+form|yes,?\s+draft\s+(?:an?\s+)?application\s+letter|"
    r"ಹೌದು|ಸಹಾಯ\s*ಬೇಕು)[!.\s]*$",
    re.IGNORECASE,
)
_NO_RE = re.compile(
    r"^(?:no|nope|nah|no\s+thanks|no\s+thank\s+you|no\s+need|not\s+now|"
    r"i'?ll\s+fill\s+it(?:\s+myself)?|no,?\s+i'?ll\s+fill\s+it\s+myself|ಬೇಡ)[!.\s]*$",
    re.IGNORECASE,
)
_CANCEL_RE = re.compile(
    r"^(?:cancel|stop|exit|quit|never\s*mind|abort|ನಿಲ್ಲಿಸಿ|ರದ್ದು)[!.\s]*$",
    re.IGNORECASE,
)
_DONE_RE = re.compile(
    r"^(?:done|generate|generate\s+pdf|create\s+pdf|download|finish|ready|skip\s+rest)[!.\s]*$",
    re.IGNORECASE,
)

_FORM_REQ_RE = re.compile(
    r"\b(?:form|forms|blank\s+form|application\s+form|pdf\s+form|ನಮೂನೆ|ಫಾರ್ಮ್)\b",
    re.IGNORECASE,
)
_LETTER_REQ_RE = re.compile(
    r"\b(?:letter|application\s+letter|draft\s+letter|cover\s+letter|ಪತ್ರ)\b",
    re.IGNORECASE,
)

_SERVICE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "birth_certificate": ("birth", "born", "baby", "child", "ejanma", "form 1", "form-1", "ಜನನ"),
    "death_certificate": ("death", "deceased", "mccd", "form 2", "form-2", "ಮರಣ"),
    "property_tax": ("property tax", "property", "sas", "khata", "tax", "ಆಸ್ತಿ", "ತೆರಿಗೆ"),
    "trade_licence": ("trade", "licence", "license", "shop", "business", "bakery", "ವ್ಯಾಪಾರ"),
}

_PRIMARY_FORM_BY_SERVICE: dict[str, str] = {
    "birth_certificate": "birth_form_1",
    "death_certificate": "death_form_2",
    "property_tax": "property_tax_sas",
    "trade_licence": "trade_licence_app",
}


class ExtractedField(BaseModel):
    """Single extracted field key/value pair."""

    key: str
    value: str


class FormFieldExtraction(BaseModel):
    """Structured extraction output for conversational form/letter filling."""

    fields: list[ExtractedField] = Field(default_factory=list)


def is_affirmative_assist(message: str) -> tuple[bool, str | None]:
    """Return (is_yes, mode_hint) when user responds affirmatively to assist offer."""
    clean = message.strip()
    if not _YES_RE.match(clean):
        return False, None
    low = clean.lower()
    if "letter" in low:
        return True, "letter"
    if "form" in low:
        return True, "form"
    return True, None


def is_negative_assist(message: str) -> bool:
    """Return True if user declines form-filling assistance."""
    return bool(_NO_RE.match(message.strip()))


def is_cancel_assist(message: str) -> bool:
    """Return True if user wants to cancel active form-filling session."""
    return bool(_CANCEL_RE.match(message.strip()))


def detect_service_in_text(message: str) -> str | None:
    """Infer MCC service key from explicit keywords in user text."""
    low = message.lower()
    hits = [
        svc
        for svc, kws in _SERVICE_KEYWORDS.items()
        if any(kw in low for kw in kws)
    ]
    if len(hits) == 1:
        return hits[0]
    return None


def is_explicit_form_or_letter_request(
    message: str, active_service: str | None
) -> tuple[str | None, str | None]:
    """Detect direct requests for official forms or application letters.

    Returns (kind: 'form' | 'letter' | None, service_key_or_none).
    """
    clean = message.strip()
    # Ignore questions asking *how* to get forms unless clearly requesting to obtain/fill/draft
    has_form = bool(_FORM_REQ_RE.search(clean))
    has_letter = bool(_LETTER_REQ_RE.search(clean))
    if not has_form and not has_letter:
        return None, None
    svc = detect_service_in_text(clean) or active_service
    # Trigger direct form/letter card flow for action phrases or concise requests
    action_cues = (
        "give", "send", "download", "get", "provide", "need", "want",
        "fill", "draft", "write", "generate", "prepare", "blank", "official",
        "ಬೇಕ", "ಕೊಡಿ", "ನೀಡಿ", "ಡೌನ್‌ಲೋಡ್",
    )
    low = clean.lower()
    if any(c in low for c in action_cues) or len(clean.split()) <= 6:
        kind = "letter" if has_letter and not has_form else "form"
        return kind, svc
    return None, None


def build_service_forms_payload(
    service_key: str | None, *, language: str = "en"
) -> tuple[list[dict[str, Any]], str | None]:
    """Build official form metadata and the 'Do you need assistance in filling it?' prompt."""
    if not service_key:
        return [], None
    forms = get_forms_for_service(service_key)
    if not forms:
        return [], None
    is_kn = language == "kn"
    items = [
        {
            "form_id": f.form_id,
            "service_key": f.service_key,
            "title": f.title_kn if is_kn else f.title,
            "subtitle": f.subtitle_kn if is_kn else f.subtitle,
            "is_official_govt_pdf": f.is_official_govt_pdf,
            "fillable": f.fillable,
            "template_ref": f.template_ref,
            "source_url": f.source_url,
            "blank_pdf_url": f"/forms/{f.form_id}/blank",
        }
        for f in forms
    ]
    prompt = (
        "ಅಧಿಕೃತ ಅರ್ಜಿ ನಮೂನೆ ಅಥವಾ ಅರ್ಜಿ ಪತ್ರವನ್ನು ಭರ್ತಿ ಮಾಡಲು ನಿಮಗೆ ಸಹಾಯ ಬೇಕೇ?"
        if is_kn
        else (
            "Do you need assistance in filling it? I can ask for your details, "
            "autofill the draft, and give you a downloadable print-and-sign PDF."
        )
    )
    return items, prompt


def get_target_fields(mode: str, service_key: str, form_id: str | None) -> list[FormFieldSpec]:
    """Return ordered list of fields for the target official form or application letter."""
    if mode == "letter":
        spec = LETTER_SPECS.get(service_key, LETTER_SPECS["general"])
        common = [
            FormFieldSpec(
                key="full_name",
                label="Applicant Full Name",
                label_kn="ಅರ್ಜಿದಾರರ ಪೂರ್ಣ ಹೆಸರು",
                required=True,
            ),
            FormFieldSpec(
                key="address",
                label="Applicant Residential Address",
                label_kn="ಅರ್ಜಿದಾರರ ವಿಳಾಸ",
                required=True,
            ),
            FormFieldSpec(
                key="phone",
                label="Mobile Number",
                label_kn="ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
                field_type="tel",
                required=True,
            ),
            FormFieldSpec(
                key="email",
                label="Email ID (optional)",
                label_kn="ಇ-ಮೇಲ್",
                field_type="email",
                required=False,
            ),
            FormFieldSpec(
                key="reason",
                label="Brief Reason / Request Summary",
                label_kn="ಅರ್ಜಿಯ ಕಾರಣ",
                field_type="textarea",
                required=True,
            ),
        ]
        return common + list(spec.fields)
    fspec = FORMS_CATALOG.get(form_id or _PRIMARY_FORM_BY_SERVICE.get(service_key, ""))
    if fspec is None:
        return []
    return list(fspec.fields)


def _extract_deterministic_fields(
    raw_message: str, expected_fields: list[FormFieldSpec]
) -> dict[str, str]:
    """Extract phones, emails, Aadhaar, PIN, dates, and explicit key:value pairs in memory."""
    out: dict[str, str] = {}
    keys = {f.key for f in expected_fields}

    # 1. Explicit Key: Value pairs
    for seg in re.split(r"[\n;]+|,\s*(?=[A-Za-z][A-Za-z\s/_-]{1,30}:)", raw_message):
        if ":" not in seg:
            continue
        k_raw, v_raw = seg.split(":", 1)
        val = v_raw.strip()
        if not val:
            continue
        k_norm = re.sub(r"[^a-z0-9]+", "_", k_raw.strip().lower()).strip("_")
        if k_norm in keys:
            out[k_norm] = val
        else:
            for f in expected_fields:
                lbl_norm = re.sub(r"[^a-z0-9]+", "_", f.label.lower()).strip("_")
                if k_norm and (k_norm in f.key or k_norm in lbl_norm):
                    out.setdefault(f.key, val)
                    break

    # 2. Phone / Email / Aadhaar / PIN / Date heuristics for missing keys
    phone_m = re.search(r"(?<!\d)(?:\+91[\s-]?)?([6-9]\d{9})(?!\d)", raw_message)
    if phone_m:
        for pk in ("phone", "mobile", "informant_mobile", "father_mobile", "mother_mobile"):
            if pk in keys and pk not in out:
                out[pk] = phone_m.group(1)
                break

    email_m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", raw_message)
    if email_m:
        for ek in ("email", "informant_email", "father_email", "mother_email"):
            if ek in keys and ek not in out:
                out[ek] = email_m.group(0)
                break

    aad_m = re.search(r"\b(\d{4}[\s-]?\d{4}[\s-]?\d{4})\b", raw_message)
    if aad_m:
        digits = re.sub(r"\D", "", aad_m.group(1))
        aad_keys = (
            "aadhaar_no",
            "informant_aadhaar",
            "father_aadhaar",
            "mother_aadhaar",
            "deceased_aadhaar",
        )
        for ak in aad_keys:
            if ak in keys and ak not in out:
                out[ak] = digits
                break

    pin_m = re.search(r"\b(5\d{5})\b", raw_message)
    if pin_m and "pincode" in keys and "pincode" not in out:
        out["pincode"] = pin_m.group(1)

    date_m = re.search(r"\b(\d{2}[-/]\d{2}[-/]\d{4}|\d{4}-\d{2}-\d{2})\b", raw_message)
    if date_m:
        for dk in ("date_of_birth", "date_of_death"):
            if dk in keys and dk not in out:
                out[dk] = date_m.group(1).replace("/", "-")
                break

    return out


def _resolve_target_name(service_key: str, form_id: str | None, *, is_kn: bool) -> str:
    if form_id and form_id in FORMS_CATALOG:
        return FORMS_CATALOG[form_id].title_kn if is_kn else FORMS_CATALOG[form_id].title
    spec = LETTER_SPECS.get(service_key, LETTER_SPECS["general"])
    return f"{spec.label_kn} ಅರ್ಜಿ ಪತ್ರ" if is_kn else f"{spec.label} Application Letter"


def _build_assist_meta(
    *,
    mode: str,
    service_key: str,
    form_id: str | None,
    target_name: str,
    fields: list[FormFieldSpec],
    missing_req: list[FormFieldSpec],
    ready: bool,
    is_kn: bool,
) -> dict[str, Any]:
    return {
        "mode": mode,
        "service": service_key,
        "form_id": form_id,
        "title": target_name,
        "fields": [
            {
                "key": f.key,
                "label": f.label_kn if is_kn else f.label,
                "field_type": f.field_type,
                "required": f.required,
                "placeholder": f.placeholder,
                "options": list(f.options),
            }
            for f in fields
        ],
        "missing_required": [f.key for f in missing_req],
        "ready": ready,
    }


def start_assist_session(
    *,
    service_key: str,
    mode: str,
    language: str = "en",
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Initialize guided form/letter filling state and produce the first detail-request prompt."""
    form_id = _PRIMARY_FORM_BY_SERVICE.get(service_key) if mode == "form" else None
    fields = get_target_fields(mode, service_key, form_id)
    req_fields = [f for f in fields if f.required]
    batch = req_fields[:5]
    is_kn = language == "kn"
    target_name = _resolve_target_name(service_key, form_id, is_kn=is_kn)

    lines = "\n".join(
        f"{i}. **{f.label_kn if is_kn else f.label}**"
        + (f" (e.g., {f.placeholder})" if f.placeholder else "")
        for i, f in enumerate(batch, 1)
    )
    if is_kn:
        reply = (
            f"ಖಂಡಿತ! **{target_name}** ಅನ್ನು ಭರ್ತಿ ಮಾಡಲು ನಾನು ಸಹಾಯ ಮಾಡುತ್ತೇನೆ.\n\n"
            f"ದಯವಿಟ್ಟು ಈ ವಿವರಗಳನ್ನು ಟೈಪ್ ಮಾಡಿ "
            f"(ಅಥವಾ ಕೆಳಗಿನ ಫಾರ್ಮ್‌ನಲ್ಲಿ ನೇರವಾಗಿ ಭರ್ತಿ ಮಾಡಿ):\n{lines}\n\n"
            "ನೀವು ವಿವರಗಳನ್ನು ಹಂಚಿಕೊಂಡ ನಂತರ, ನಾನು ಮುದ್ರಣ ಮತ್ತು ಸಹಿಗೆ ಸಿದ್ಧವಾದ PDF ಅನ್ನು ತಯಾರಿಸುತ್ತೇನೆ."
        )
    else:
        reply = (
            f"I'd be happy to help you fill out the **{target_name}**.\n\n"
            "Please share the following details "
            "(you can type them together in one message, or use the quick-fill fields below):"
            f"\n{lines}\n\n"
            "Once your details are ready, I will autofill everything into a "
            "downloadable print-and-sign PDF draft."
        )

    assist_state: dict[str, Any] = {
        "mode": mode,
        "service": service_key,
        "form_id": form_id,
        "collected_keys": [],
        "ready": False,
    }
    meta = _build_assist_meta(
        mode=mode,
        service_key=service_key,
        form_id=form_id,
        target_name=target_name,
        fields=fields,
        missing_req=req_fields,
        ready=False,
        is_kn=is_kn,
    )
    return reply, assist_state, meta


def process_assist_turn(
    raw_message: str,
    assist_state: dict[str, Any],
    *,
    llm: LLMClient,
    language: str = "en",
) -> tuple[str, dict[str, Any], dict[str, str], dict[str, Any]]:
    """Extract form/letter fields from user's message without persisting raw PII in session DB."""
    mode = str(assist_state.get("mode") or "form")
    service_key = str(assist_state.get("service") or "general")
    form_id = assist_state.get("form_id")
    fields = get_target_fields(mode, service_key, form_id)
    req_fields = [f for f in fields if f.required]
    collected = set(str(k) for k in (assist_state.get("collected_keys") or []))
    is_kn = language == "kn"

    # 1. Extract deterministic fields (including raw phone/email/Aadhaar in memory ONLY)
    updates = _extract_deterministic_fields(raw_message, fields)

    # 2. Extract remaining natural-language fields via LLM using REDACTED text (Rule R8)
    safe_msg = redact(raw_message)
    remaining_keys = [f.key for f in fields if f.key not in updates]
    if remaining_keys and not _DONE_RE.match(raw_message.strip()):
        extract_prompt = json.dumps(
            {
                "service": service_key,
                "mode": mode,
                "expected_keys": [
                    {"key": f.key, "label": f.label, "options": list(f.options)}
                    for f in fields
                    if f.key in remaining_keys
                ],
                "message": safe_msg,
            },
            ensure_ascii=False,
        )
        extract_sys = (
            "Extract ONLY facts explicitly stated in `message` matching `expected_keys`. "
            "Never invent values or copy placeholder tokens like [PHONE], [EMAIL], or [ID]. "
            "Return JSON matching FormFieldExtraction."
        )
        try:
            res = llm.llm_json(extract_prompt, FormFieldExtraction, extract_sys)
            allowed_map = {f.key for f in fields}
            for item in res.fields:
                v = item.value.strip()
                if (
                    item.key in allowed_map
                    and v
                    and "[PHONE]" not in v
                    and "[EMAIL]" not in v
                    and "[ID]" not in v
                ):
                    updates.setdefault(item.key, v)
        except Exception:
            pass

    # If user provided a single unlabelled answer for 1 missing field, map it directly
    if not updates and not _DONE_RE.match(raw_message.strip()):
        missing_before = [f for f in req_fields if f.key not in collected]
        if len(missing_before) == 1 and len(raw_message.strip()) <= 160:
            updates[missing_before[0].key] = raw_message.strip()

    collected.update(updates.keys())
    missing_req = [f for f in req_fields if f.key not in collected]
    force_done = bool(_DONE_RE.match(raw_message.strip()))
    ready = (len(missing_req) == 0) or force_done
    target_name = _resolve_target_name(service_key, form_id, is_kn=is_kn)

    if ready:
        if is_kn:
            reply = (
                f"**{target_name}** ಗೆ ನಿಮ್ಮ ವಿವರಗಳನ್ನು ಸೇರಿಸಲಾಗಿದೆ! "
                "ಕೆಳಗಿನ **Download PDF Draft** ಬಟನ್ ಒತ್ತಿ PDF ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ, ಪ್ರಿಂಟ್ ತೆಗೆದು ಸಹಿ ಮಾಡಿ."
            )
        else:
            reply = (
                f"Your **{target_name}** draft is ready with all provided details! "
                "Review or edit any field below if needed, then click **Download PDF Draft** — "
                "all that remains is printing and signing."
            )
    else:
        next_batch = missing_req[:4]
        ask_lines = "\n".join(
            f"{i}. **{f.label_kn if is_kn else f.label}**"
            + (f" (e.g., {f.placeholder})" if f.placeholder else "")
            for i, f in enumerate(next_batch, 1)
        )
        captured_note = (
            f"Got it — noted {len(updates)} detail(s). "
            if updates and not is_kn
            else (f"{len(updates)} ವಿವರಗಳನ್ನು ದಾಖಲಿಸಲಾಗಿದೆ. " if updates and is_kn else "")
        )
        if is_kn:
            reply = (
                f"{captured_note}ದಯವಿಟ್ಟು ಇನ್ನೂ ಬಾಕಿ ಇರುವ ಈ ವಿವರಗಳನ್ನು ನೀಡಿ:\n{ask_lines}\n\n"
                "(ಅಥವಾ ಈಗಲೇ PDF ಪಡೆಯಲು 'done' ಎಂದು ಟೈಪ್ ಮಾಡಿ.)"
            )
        else:
            reply = (
                f"{captured_note}Please share the remaining required details:\n{ask_lines}\n\n"
                "(You can also fill them directly in the form panel below, "
                "or type `done` to generate the draft now.)"
            )

    new_state: dict[str, Any] = {
        "mode": mode,
        "service": service_key,
        "form_id": form_id,
        "collected_keys": sorted(collected),
        "ready": ready,
    }
    meta = _build_assist_meta(
        mode=mode,
        service_key=service_key,
        form_id=form_id,
        target_name=target_name,
        fields=fields,
        missing_req=missing_req,
        ready=ready,
        is_kn=is_kn,
    )
    return reply, new_state, updates, meta
