"""Fixed-template response rendering, freshness/staleness display, and translation safety."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from app.generation import FIELDS, Claim
from app.llm import LLMClient
from app.retrieval.types import Chunk
from app.understanding import Understanding
from app.verify import NUM, URL

NOT_VERIFIED = (
    "Could not be verified from official sources. "
    "Please confirm with the department / MCC office."
)


class SourceRef(BaseModel):
    """Structured source metadata returned in /chat response."""

    id: str
    title: str
    url: str | None = None
    page: int | None = None
    source_type: str
    fetched_at: str | None = None
    stale: bool = False


def is_chunk_stale(chunk: Chunk, stale_days: int, *, now: datetime | None = None) -> bool:
    """Return True if chunk is flagged stale or older than STALE_DAYS."""
    if chunk.stale:
        return True
    if chunk.source_type == "web" and chunk.fetched_at:
        try:
            fetched_dt = datetime.fromisoformat(chunk.fetched_at.replace("Z", "+00:00"))
            if fetched_dt.tzinfo is None:
                fetched_dt = fetched_dt.replace(tzinfo=UTC)
            ref_now = now or datetime.now(UTC)
            age_days = (ref_now - fetched_dt).days
            return age_days > stale_days
        except ValueError:
            return False
    return False


def render(
    u: Understanding,
    kept: list[Claim],
    unverified: set[str],
    partial: set[str],
    chunks: list[Chunk],
    *,
    catalog: dict[str, dict[str, Any]],
    stale_days: int,
    now: datetime | None = None,
) -> tuple[str, list[SourceRef]]:
    """Render deterministic service-sheet response and structured SourceRefs."""
    by_id = {c.id: c for c in chunks}
    wanted = list(u.info_needs) if u.info_needs else [f for f in FIELDS if f != "eligibility"]
    service_label = catalog[u.service]["label"] if u.service and u.service in catalog else "Service"

    out = [f"**{service_label}**"]
    summary_claims = [c for c in kept if c.field == "summary"]
    elig_claims = [c for c in kept if c.field == "eligibility"]
    cited_ids: list[str] = []

    # First pass to know citation indices deterministically (summary, optional eligibility, fields)
    for cl in summary_claims:
        for cid in cl.source_ids:
            if cid in by_id and cid not in cited_ids:
                cited_ids.append(cid)
    if "eligibility" not in wanted:
        for cl in elig_claims:
            for cid in cl.source_ids:
                if cid in by_id and cid not in cited_ids:
                    cited_ids.append(cid)
    for f in wanted:
        claims = [c for c in kept if c.field == f]
        for cl in claims:
            for cid in cl.source_ids:
                if cid in by_id and cid not in cited_ids:
                    cited_ids.append(cid)

    cit_index = {cid: idx for idx, cid in enumerate(cited_ids, 1)}

    if summary_claims:
        out.append("\n**Direct answer**")
        for cl in summary_claims:
            markers = "".join(f"[{cit_index[i]}]" for i in cl.source_ids if i in cit_index)
            suffix = f" {markers}" if markers else ""
            out.append(f"- {cl.text}{suffix}")

    if "eligibility" not in wanted and elig_claims:
        out.append(f"\n**{FIELDS['eligibility']}**")
        for cl in elig_claims:
            markers = "".join(f"[{cit_index[i]}]" for i in cl.source_ids if i in cit_index)
            suffix = f" {markers}" if markers else ""
            out.append(f"- {cl.text}{suffix}")

    for f in wanted:
        claims = [c for c in kept if c.field == f]
        out.append(f"\n**{FIELDS[f]}**")
        if claims:
            for cl in claims:
                markers = "".join(f"[{cit_index[i]}]" for i in cl.source_ids if i in cit_index)
                suffix = f" {markers}" if markers else ""
                out.append(f"- {cl.text}{suffix}")
            if f in partial:
                out.append(f"- _Some details could not be verified. {NOT_VERIFIED}_")
        else:
            out.append(f"- {NOT_VERIFIED}")

    out.append("\n**Sources**")
    source_refs: list[SourceRef] = []
    for idx, cid in enumerate(cited_ids, 1):
        c = by_id[cid]
        stale = is_chunk_stale(c, stale_days, now=now)
        ref = c.url or c.doc
        page = f", p.{c.page}" if c.page else ""
        asof = f" (retrieved {c.fetched_at})" if c.fetched_at else ""
        stale_badge = " [STALE]" if stale else ""
        out.append(f"{idx}. {c.doc}{page} - {ref}{asof}{stale_badge}")
        source_refs.append(
            SourceRef(
                id=c.id,
                title=c.doc or ref or c.id,
                url=c.url,
                page=c.page,
                source_type=c.source_type,
                fetched_at=c.fetched_at,
                stale=stale,
            )
        )
    if not cited_ids:
        out.append("- None")

    return "\n".join(out), source_refs


def translate_if_needed(text: str, lang: str, llm: LLMClient) -> str:
    """Translate output to user's language, falling back to English if numbers/URLs are lost."""
    if not lang or lang.startswith("en"):
        return text
    out = llm.llm_text(
        f"Target language code: {lang}\n\n{text}",
        "Translate faithfully. Keep every number, URL, form name and source title "
        "exactly unchanged. Add nothing, remove nothing.",
    )
    nums_ok = set(NUM.findall(text)) <= set(NUM.findall(out))
    urls_ok = set(URL.findall(text)) <= set(URL.findall(out))
    if nums_ok and urls_ok and out.strip():
        return out
    return text
