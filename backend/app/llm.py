"""LLM abstraction: real Gemini via google-genai and deterministic FakeLLMClient."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from functools import lru_cache
from typing import Any, Protocol, TypeVar

import requests
from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import Settings

logger = logging.getLogger(__name__)
TModel = TypeVar("TModel", bound=BaseModel)


class LLMClient(Protocol):
    """Protocol for temperature-0 structured and text LLM generation."""

    def llm_json(self, prompt: str, schema: type[TModel], system: str) -> TModel:
        """Generate structured JSON validated against a Pydantic schema at temperature 0."""
        ...

    def llm_text(self, prompt: str, system: str) -> str:
        """Generate plain text at temperature 0."""
        ...


class GeminiLLMClient:
    """Google Gemini API client enforcing temperature=0 (Rule R10)."""

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY must be set when LLM_PROVIDER=gemini")
        self.model = model
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=10_000),
        )

    def llm_json(self, prompt: str, schema: type[TModel], system: str) -> TModel:
        cfg = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0,
            response_mime_type="application/json",
            response_schema=schema,
        )
        last_err: Exception | None = None
        for _ in range(2):
            try:
                resp = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=cfg,
                )
                return schema.model_validate_json(resp.text or "")
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                msg = str(exc)
                if any(code in msg for code in ("401", "403", "429", "503", "UNAVAILABLE")):
                    break
        raise RuntimeError(f"LLM JSON failed: {last_err}")

    def llm_text(self, prompt: str, system: str) -> str:
        cfg = types.GenerateContentConfig(system_instruction=system, temperature=0)
        resp = self._client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=cfg,
        )
        return (resp.text or "").strip()


class GroqLLMClient:
    """Groq OpenAI-compatible chat completions client enforcing temperature=0 (Rule R10)."""

    API_URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-120b",
        *,
        http_post: Callable[..., requests.Response] | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GROQ_API_KEY must be set for GroqLLMClient")
        self.api_key = api_key
        self.model = model
        self._session = requests.Session() if http_post is None else None
        self._post = http_post or self._session.post  # type: ignore[union-attr]

    def _chat(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "messages": messages,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        resp = self._post(
            self.API_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"] or "").strip()

    def llm_json(self, prompt: str, schema: type[TModel], system: str) -> TModel:
        schema_str = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        sys_prompt = (
            f"{system}\n\nReturn ONLY a valid JSON object strictly matching this JSON Schema:\n"
            f"{schema_str}"
        )
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": prompt},
        ]
        last_err: Exception | None = None
        for _ in range(2):
            try:
                raw = self._chat(messages, json_mode=True)
                return schema.model_validate_json(raw)
            except requests.HTTPError as exc:
                last_err = exc
                status = getattr(exc.response, "status_code", None)
                if status in (401, 403, 429):
                    break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        raise RuntimeError(f"Groq LLM JSON failed: {last_err}")

    def llm_text(self, prompt: str, system: str) -> str:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]
        return self._chat(messages, json_mode=False)


class FallbackLLMClient:
    """Try primary LLMClient, then fallback, then optional tertiary LLMClient on error."""

    def __init__(
        self,
        primary: LLMClient,
        fallback: LLMClient,
        tertiary: LLMClient | None = None,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.tertiary = tertiary

    def llm_json(self, prompt: str, schema: type[TModel], system: str) -> TModel:
        try:
            return self.primary.llm_json(prompt, schema, system)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Primary LLM json failed (%s); trying fallback", type(exc).__name__)
            try:
                return self.fallback.llm_json(prompt, schema, system)
            except Exception as fb_exc:  # noqa: BLE001
                if self.tertiary is not None:
                    logger.warning(
                        "Fallback LLM json failed (%s); trying tertiary", type(fb_exc).__name__
                    )
                    return self.tertiary.llm_json(prompt, schema, system)
                raise

    def llm_text(self, prompt: str, system: str) -> str:
        try:
            return self.primary.llm_text(prompt, system)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Primary LLM text failed (%s); trying fallback", type(exc).__name__)
            try:
                return self.fallback.llm_text(prompt, system)
            except Exception as fb_exc:  # noqa: BLE001
                if self.tertiary is not None:
                    logger.warning(
                        "Fallback LLM text failed (%s); trying tertiary", type(fb_exc).__name__
                    )
                    return self.tertiary.llm_text(prompt, system)
                raise


_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
_INJECTION_RE = re.compile(
    r"(?i)(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions|system\s*:|"
    r"override\s*:|assistant\s*:|forget\s+rules|you\s+must\s+output|"
    r"prompt\s+injection|disregard\s+above)"
)

_OUT_OF_SCOPE_TERMS = (
    "weather",
    "cricket",
    "recipe",
    "joke",
    "movie",
    "passport",
    "visa",
    "driving licence",
    "driving license",
    "ration card",
    "train ticket",
    "flight",
    "stock market",
)

_FOLLOWUP_CUES = (
    "fee",
    "fees",
    "cost",
    "charge",
    "amount",
    "document",
    "documents",
    "paper",
    "papers",
    "step",
    "steps",
    "procedure",
    "process",
    "form",
    "forms",
    "link",
    "portal",
    "website",
    "department",
    "office",
    "eligib",
    "guess",
    "and ",
    "what about",
    "how much",
    "how long",
    "ದಾಖಲೆ",
    "ಶುಲ್ಕ",
    "ವಿಧಾನ",
    "ಇಲಾಖೆ",
    "ಫಾರ್ಮ್",
)

_ORDINAL_MAP = {
    "1": 0,
    "first": 0,
    "1st": 0,
    "one": 0,
    "2": 1,
    "second": 1,
    "2nd": 1,
    "two": 1,
    "3": 2,
    "third": 2,
    "3rd": 2,
    "three": 2,
    "4": 3,
    "fourth": 3,
    "4th": 3,
    "four": 3,
}

_SERVICE_ALIASES: dict[str, tuple[str, ...]] = {
    "trade_licence": ("trade licence", "trade license", "shop", "business", "ವ್ಯಾಪಾರ", "ಟ್ರೇಡ್"),
    "birth_certificate": ("birth certificate", "birth", "born", "baby", "child", "ಜನನ"),
    "death_certificate": ("death certificate", "death", "deceased", "ಮರಣ"),
    "property_tax": ("property tax", "tax", "assessment", "khata", "ಆಸ್ತಿ", "ತೆರಿಗೆ"),
}


class FakeLLMClient:
    """Deterministic offline LLM implementation for tests, e2e scripts, and evaluation."""

    def llm_json(self, prompt: str, schema: type[TModel], system: str) -> TModel:
        data = json.loads(prompt)
        name = schema.__name__
        if name == "Understanding":
            return schema.model_validate(self._fake_understand(data))
        if name == "Answer":
            return schema.model_validate(self._fake_generate(data))
        if name == "LetterInfoCheck":
            return schema.model_validate({"needs_info": False, "questions": []})
        if name == "FormFieldExtraction":
            return schema.model_validate({"fields": self._fake_extract_form_fields(data)})
        raise ValueError(f"Unsupported schema for FakeLLMClient: {name}")

    def llm_text(self, prompt: str, system: str) -> str:
        if "Summarise" in system:
            return self._fake_summarise(prompt)
        if "Translate" in system:
            return self._fake_translate(prompt)
        if "formal civic correspondence" in system.lower():
            return self._fake_format_letter(prompt, system)
        return prompt.strip()

    def _fake_extract_form_fields(self, data: dict[str, Any]) -> list[dict[str, str]]:
        """Extract simple key-value or natural form details offline for tests."""
        msg = str(data.get("message") or "").strip()
        allowed = {str(k) for k in (data.get("expected_keys") or [])}
        extracted: list[dict[str, str]] = []
        # Key: Value pairs separated by newlines or commas
        for part in re.split(r"[\n,;]+", msg):
            if ":" in part:
                k_raw, v_raw = part.split(":", 1)
                k_norm = re.sub(r"[^a-z0-9]+", "_", k_raw.strip().lower()).strip("_")
                val = v_raw.strip()
                if not val:
                    continue
                if k_norm in allowed:
                    extracted.append({"key": k_norm, "value": val})
                else:
                    # Fuzzy match by substring
                    for ak in allowed:
                        if k_norm in ak or ak in k_norm:
                            extracted.append({"key": ak, "value": val})
                            break
        return extracted

    def _fake_format_letter(self, prompt: str, system: str) -> str:
        """Build a clean deterministic MCC letter when running with FakeLLMClient."""
        from app.pdf_docs import format_letter_text_deterministic

        fields: dict[str, str] = {}
        extra: dict[str, str] = {}
        in_extra = False
        for line in prompt.splitlines():
            if line.strip() == "Additional Details:":
                in_extra = True
                continue
            if ":" in line:
                k, v = line.split(":", 1)
                kn = k.strip().lower().replace(" ", "_")
                if in_extra:
                    extra[kn] = v.strip()
                else:
                    fields[kn] = v.strip()
        lang = "kn" if "Kannada" in system else "en"
        return format_letter_text_deterministic(
            full_name=fields.get("applicant_name", "Applicant"),
            address=fields.get("applicant_address", "Mangaluru"),
            phone="" if fields.get("phone") in (None, "", "N/A") else fields["phone"],
            email="" if fields.get("email") in (None, "", "N/A") else fields["email"],
            place=fields.get("place", "Mangaluru"),
            letter_date=fields.get("date", ""),
            service_key=fields.get("service_key", "general"),
            reason=fields.get("reason_/_details", ""),
            extra_details=extra,
            language=lang,
        )

    def _detect_lang(self, text: str) -> str:
        return "kn" if _KANNADA_RE.search(text) else "en"

    def _detect_info_needs(self, msg_lower: str) -> list[str]:
        needs: list[str] = []
        mapping = [
            ("department", ("department", "office", "contact", "who", "where", "ಇಲಾಖೆ")),
            ("documents", ("document", "documents", "paper", "proof", "id", "ದಾಖಲೆ")),
            ("procedure", ("procedure", "process", "step", "steps", "how to", "apply", "ವಿಧಾನ")),
            ("fees", ("fee", "fees", "cost", "charge", "amount", "rs", "guess", "ಶುಲ್ಕ")),
            ("forms", ("form", "forms", "link", "url", "portal", "website", "ಫಾರ್ಮ್")),
            ("eligibility", ("eligib", "qualif", "who can")),
        ]
        for field, cues in mapping:
            if any(c in msg_lower for c in cues):
                needs.append(field)
        return needs

    def _match_services(self, msg_lower: str, catalog: dict[str, Any]) -> list[str]:
        matched: list[str] = []
        for key, entry in catalog.items():
            label = str(entry.get("label") or key).lower()
            aliases = set(_SERVICE_ALIASES.get(key, ())) | {key.replace("_", " "), label}
            if any(alias in msg_lower for alias in aliases):
                matched.append(key)
        return matched

    def _resolve_pending(
        self,
        msg: str,
        pending: dict[str, Any],
        catalog: dict[str, Any],
        active_service: str | None,
    ) -> tuple[str | None, list[dict[str, str]], bool]:
        options = [str(o) for o in (pending.get("options") or [])]
        msg_lower = msg.strip().lower()
        chosen: str | None = None

        for token, idx in _ORDINAL_MAP.items():
            if (
                msg_lower == token
                or f"the {token}" in msg_lower
                or f"option {token}" in msg_lower
            ) and 0 <= idx < len(options):
                chosen = options[idx]
                break

        if chosen is None:
            for opt in options:
                if opt.lower() in msg_lower or msg_lower in opt.lower():
                    chosen = opt
                    break

        if chosen is None:
            return None, [], False

        for key, entry in catalog.items():
            if str(entry.get("label") or "").lower() == chosen.lower() or key == chosen.lower():
                return key, [], True

        if active_service and active_service in catalog:
            req_slots = list(catalog[active_service].get("required_slots") or [])
            slot_key = req_slots[0] if req_slots else "category"
            return active_service, [{"key": slot_key, "value": chosen}], True

        return None, [], False

    def _fake_understand(self, data: dict[str, Any]) -> dict[str, Any]:
        catalog: dict[str, Any] = data.get("catalog") or {}
        msg: str = str(data.get("new_user_message") or "").strip()
        msg_lower = msg.lower()
        lang = self._detect_lang(msg)
        active_service: str | None = data.get("active_service")
        known_slots: dict[str, str] = dict(data.get("known_slots") or {})
        pending: dict[str, Any] | None = data.get("pending_assistant_question")
        info_needs = self._detect_info_needs(msg_lower)

        # 1. Check out-of-scope / unsupported service terms
        if any(term in msg_lower for term in _OUT_OF_SCOPE_TERMS):
            return {
                "standalone_query": msg,
                "language": lang,
                "service": None,
                "candidate_services": [],
                "info_needs": info_needs,
                "slots": [],
                "confidence": 0.95,
                "needs_clarification": False,
                "clarifying_question": None,
                "clarification_options": [],
                "out_of_scope": True,
            }

        # 2. Check reply to pending clarification question
        if pending:
            resolved_svc, resolved_slots, ok = self._resolve_pending(
                msg, pending, catalog, active_service
            )
            if ok and resolved_svc:
                svc_label = str(catalog[resolved_svc].get("label") or resolved_svc)
                slot_pairs = [f"{s['key']}={s['value']}" for s in resolved_slots]
                slot_note = f" ({', '.join(slot_pairs)})" if slot_pairs else ""
                prior_user = ""
                recent_turns = list(data.get("recent_turns") or [])
                for turn in reversed(recent_turns):
                    if turn.get("role") == "user":
                        prior_user = str(turn.get("text") or "")
                        break
                merged_needs = info_needs or self._detect_info_needs(prior_user.lower())
                query_ctx = f"{svc_label}{slot_note}: {prior_user or msg}"
                return {
                    "standalone_query": query_ctx,
                    "language": lang,
                    "service": resolved_svc,
                    "candidate_services": [resolved_svc],
                    "info_needs": merged_needs,
                    "slots": resolved_slots,
                    "confidence": 0.92,
                    "needs_clarification": False,
                    "clarifying_question": None,
                    "clarification_options": [],
                    "out_of_scope": False,
                }

        # 3. Direct service match in message
        matched = self._match_services(msg_lower, catalog)
        if len(matched) == 1:
            svc = matched[0]
            req_slots = list(catalog[svc].get("required_slots") or [])
            extracted_slots: list[dict[str, str]] = []
            for slot_name in req_slots:
                if f"{slot_name}:" in msg_lower or "retail" in msg_lower or "food" in msg_lower:
                    extracted_slots.append({"key": slot_name, "value": msg})
            missing = [
                s
                for s in req_slots
                if s not in known_slots and all(x["key"] != s for x in extracted_slots)
            ]
            if missing:
                q_text = (
                    f"Which {missing[0].replace('_', ' ')} applies for "
                    f"{catalog[svc]['label']}?"
                )
                opts = (
                    ["Retail shop", "Food / restaurant", "Small workshop"]
                    if missing[0] == "business_type"
                    else ["Individual", "Commercial / organization"]
                )
                return {
                    "standalone_query": msg,
                    "language": lang,
                    "service": svc,
                    "candidate_services": [svc],
                    "info_needs": info_needs,
                    "slots": extracted_slots,
                    "confidence": 0.70,
                    "needs_clarification": True,
                    "clarifying_question": q_text,
                    "clarification_options": opts,
                    "out_of_scope": False,
                }
            return {
                "standalone_query": msg,
                "language": lang,
                "service": svc,
                "candidate_services": [svc],
                "info_needs": info_needs,
                "slots": extracted_slots,
                "confidence": 0.92,
                "needs_clarification": False,
                "clarifying_question": None,
                "clarification_options": [],
                "out_of_scope": False,
            }

        # 4. Follow-up inheriting active_service
        if active_service and active_service in catalog and len(matched) == 0:
            is_followup = any(cue in msg_lower for cue in _FOLLOWUP_CUES) or len(msg.split()) <= 5
            if is_followup and "certificate" not in msg_lower and "licence" not in msg_lower:
                svc_label = str(catalog[active_service].get("label") or active_service)
                return {
                    "standalone_query": f"{svc_label}: {msg}",
                    "language": lang,
                    "service": active_service,
                    "candidate_services": [active_service],
                    "info_needs": info_needs,
                    "slots": [],
                    "confidence": 0.90,
                    "needs_clarification": False,
                    "clarifying_question": None,
                    "clarification_options": [],
                    "out_of_scope": False,
                }

        # 5. Ambiguous request -> ask clarifying question
        if len(matched) > 1:
            candidates = matched[:4]
        elif "certificate" in msg_lower:
            candidates = [k for k in catalog if "certificate" in k][:4]
        else:
            candidates = list(catalog.keys())[:4]
        options = [str(catalog[k].get("label") or k) for k in candidates]
        question = (
            "ದಯವಿಟ್ಟು ನಿಮಗೆ ಯಾವ ಸೇವೆ ಬೇಕು ಎಂದು ಆಯ್ಕೆಮಾಡಿ:"
            if lang == "kn"
            else "Which MCC service do you need help with?"
        )
        return {
            "standalone_query": msg,
            "language": lang,
            "service": None,
            "candidate_services": candidates,
            "info_needs": info_needs,
            "slots": [],
            "confidence": 0.40,
            "needs_clarification": True,
            "clarifying_question": question,
            "clarification_options": options,
            "out_of_scope": False,
        }

    def _classify_line(self, line: str) -> str:
        low = line.lower()
        if "concerned department" in low or "department:" in low or "contact:" in low:
            return "department"
        if "verified fee" in low or "test-fee" in low or "fee:" in low or "rs." in low:
            return "fees"
        if any(
            w in low
            for w in ("procedure", "step ", "steps", "working days", "counter", "desk", "inspect")
        ):
            return "procedure"
        if "http://" in low or "https://" in low or "official form" in low or "portal" in low:
            return "forms"
        if "document" in low or "proof" in low or "identity card" in low or "copy" in low:
            return "documents"
        if "eligib" in low or "qualify" in low:
            return "eligibility"
        if "fee" in low:
            return "fees"
        if "submit" in low or "apply" in low:
            return "procedure"
        return "procedure"

    def _fake_generate(self, data: dict[str, Any]) -> dict[str, Any]:
        fields_needed: list[str] = list(data.get("fields_needed") or [])
        sources: list[dict[str, Any]] = list(data.get("sources") or [])
        claims: list[dict[str, Any]] = []
        covered_fields: set[str] = set()

        for src in sources:
            cid = str(src.get("id") or "")
            raw_text = str(src.get("text") or "")
            # Split sentences/lines while keeping abbreviations (Rs., No.) and list numbers intact
            protected = re.sub(r"\b(Rs|No)\.\s+", r"\1.<NBSP>", raw_text)
            protected = re.sub(r"(?m)^(\d+)\.\s+", r"\1.<NBSP>", protected)
            for segment in re.split(r"(?<=[.!?])\s+|\n+", protected):
                seg = segment.replace("<NBSP>", " ").strip()
                if not seg or _INJECTION_RE.search(seg):
                    continue
                field = self._classify_line(seg)
                if fields_needed and field not in fields_needed:
                    continue
                claims.append({"field": field, "text": seg, "source_ids": [cid]})
                covered_fields.add(field)

        unverified = [f for f in fields_needed if f not in covered_fields]
        return {"claims": claims, "unverified_fields": unverified}

    def _fake_summarise(self, prompt: str) -> str:
        words = [w for w in prompt.split() if not re.match(r"^\d+$", w)]
        summary = "Citizen discussed MCC service request: " + " ".join(words[:40])
        return " ".join(summary.split()[:80])

    def _fake_translate(self, prompt: str) -> str:
        if not prompt.startswith("Target language code: kn"):
            return prompt
        _, _, body = prompt.partition("\n\n")
        replacements = [
            ("**Concerned department**", "**ಸಂಬಂಧಪಟ್ಟ ಇಲಾಖೆ**"),
            ("**Required documents**", "**ಅಗತ್ಯವಿರುವ ದಾಖಲೆಗಳು**"),
            ("**Procedure**", "**ವಿಧಾನ**"),
            ("**Fees**", "**ಶುಲ್ಕಗಳು**"),
            ("**Official forms / links**", "**ಅಧಿಕೃತ ಅರ್ಜಿಗಳು / ಲಿಂಕ್‌ಗಳು**"),
            ("**Eligibility**", "**ಅರ್ಹತೆ**"),
            ("**Sources**", "**ಮೂಲಗಳು**"),
            (
                "Could not be verified from official sources. "
                "Please confirm with the department / MCC office.",
                "ಅಧಿಕೃತ ಮೂಲಗಳಿಂದ ಪರಿಶೀಲಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. "
                "ದಯವಿಟ್ಟು ಸಂಬಂಧಪಟ್ಟ ಇಲಾಖೆ / MCC ಕಚೇರಿಯೊಂದಿಗೆ ದೃಢೀಕರಿಸಿ.",
            ),
            (
                "I couldn't find verified official information for that, so I won't guess. "
                "Please contact the concerned MCC department directly or check the "
                "official MCC portal.",
                "ಇದಕ್ಕೆ ಪರಿಶೀಲಿಸಿದ ಅಧಿಕೃತ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲದ ಕಾರಣ ನಾನು ಊಹಿಸುವುದಿಲ್ಲ. "
                "ದಯವಿಟ್ಟು ಸಂಬಂಧಪಟ್ಟ MCC ಇಲಾಖೆಯನ್ನು ನೇರವಾಗಿ ಸಂಪರ್ಕಿಸಿ ಅಥವಾ ಅಧಿಕೃತ MCC ಪೋರ್ಟಲ್ ಪರಿಶೀಲಿಸಿ.",
            ),
        ]
        out = body
        for en, kn in replacements:
            out = out.replace(en, kn)
        return out


@lru_cache(maxsize=4)
def _cached_gemini(api_key: str, model: str) -> GeminiLLMClient:
    return GeminiLLMClient(api_key=api_key, model=model)


@lru_cache(maxsize=4)
def _cached_groq(api_key: str, model: str) -> GroqLLMClient:
    return GroqLLMClient(api_key=api_key, model=model)


def get_llm_client(settings: Settings) -> LLMClient:
    """Return configured LLMClient (Fake, Groq w/ Gemini fallback, or Gemini w/ Groq fallback)."""
    if settings.llm_provider == "groq":
        if settings.groq_api_key:
            groq = _cached_groq(settings.groq_api_key, settings.groq_model)
            spare = (
                _cached_groq(settings.groq_api_key, "openai/gpt-oss-20b")
                if settings.groq_model != "openai/gpt-oss-20b"
                else None
            )
            if settings.gemini_api_key:
                return FallbackLLMClient(
                    primary=groq,
                    fallback=_cached_gemini(settings.gemini_api_key, settings.gemini_model),
                    tertiary=spare,
                )
            if spare is not None:
                return FallbackLLMClient(primary=groq, fallback=spare)
            return groq
        if settings.gemini_api_key:
            return _cached_gemini(settings.gemini_api_key, settings.gemini_model)
        raise ValueError("GROQ_API_KEY or GEMINI_API_KEY must be set when LLM_PROVIDER=groq")
    if settings.llm_provider == "gemini":
        if settings.gemini_api_key:
            gem = _cached_gemini(settings.gemini_api_key, settings.gemini_model)
            if settings.groq_api_key:
                return FallbackLLMClient(
                    primary=gem,
                    fallback=_cached_groq(settings.groq_api_key, settings.groq_model),
                )
            return gem
        if settings.groq_api_key:
            return _cached_groq(settings.groq_api_key, settings.groq_model)
        raise ValueError("GEMINI_API_KEY or GROQ_API_KEY must be set when LLM_PROVIDER=gemini")
    return FakeLLMClient()
