"""Text cleaning, section-aware chunking, and deterministic chunk ID generation."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z0-9])-\n([A-Za-z0-9])")
_HEADING_RE = re.compile(
    r"^(?:#{1,4}\s+.+|\d+(?:\.\d+)*[.)]\s+[A-Z].+|[A-Z][A-Z0-9\s/&,-]{4,60}:?)$"
)
_TABLE_ROW_RE = re.compile(r"(?:\|.*\|)|(?:\S+\t\S+)|(?:\S+\s{3,}\S+)")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")


@dataclass(frozen=True)
class ChunkMetadata:
    """Metadata attached to every vector-store chunk."""

    service: str
    department: str
    doc: str
    page: int
    source_type: Literal["pdf", "web"]
    url: str
    language: str
    content_hash: str
    ingested_at: str
    stale: bool = False

    def to_chroma_dict(self) -> dict[str, str | int | float | bool]:
        """Serialize metadata to Chroma-compatible primitive dict."""
        return {
            "service": self.service,
            "department": self.department,
            "doc": self.doc,
            "page": self.page,
            "source_type": self.source_type,
            "url": self.url,
            "language": self.language,
            "content_hash": self.content_hash,
            "ingested_at": self.ingested_at,
            "stale": self.stale,
        }


@dataclass(frozen=True)
class PreparedChunk:
    """Chunk text paired with deterministic ID and metadata."""

    id: str
    text: str
    metadata: ChunkMetadata


def detect_language(text: str) -> str:
    """Detect Kannada vs English from Unicode script distribution."""
    kn_chars = len(_KANNADA_RE.findall(text))
    total_alpha = sum(1 for ch in text if ch.isalpha())
    if total_alpha > 0 and (kn_chars / total_alpha) >= 0.15:
        return "kn"
    return "en"


def compute_content_hash(text: str) -> str:
    """Return stable SHA-256 hex digest for text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_chunk_id(
    doc: str,
    page: int,
    chunk_index: int,
    content_hash: str,
    service: str = "",
) -> str:
    """Deterministic chunk ID = hash(service + doc + page + chunk_index + content_hash)."""
    raw = f"{service}|{doc}|{page}|{chunk_index}|{content_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def clean_text(raw: str) -> str:
    """Fix line-wrap hyphenation and collapse excessive whitespace while keeping line structure."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_BREAK_RE.sub(r"\1\2", text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    cleaned_lines: list[str] = []
    blank_run = 0
    for ln in lines:
        if not ln:
            blank_run += 1
            if blank_run <= 1:
                cleaned_lines.append("")
        else:
            blank_run = 0
            cleaned_lines.append(ln)
    return "\n".join(cleaned_lines).strip()


def strip_repeated_headers_footers(pages: list[str]) -> list[str]:
    """Remove top/bottom lines repeated across >=50% of pages when >=3 pages exist."""
    if len(pages) < 3:
        return pages
    top_counts: Counter[str] = Counter()
    bottom_counts: Counter[str] = Counter()
    split_pages: list[list[str]] = []
    for p in pages:
        lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
        split_pages.append(lines)
        if lines:
            top_counts[lines[0]] += 1
            bottom_counts[lines[-1]] += 1

    threshold = max(2, (len(pages) + 1) // 2)
    repeated_top = {ln for ln, c in top_counts.items() if c >= threshold and len(ln) < 120}
    repeated_bottom = {ln for ln, c in bottom_counts.items() if c >= threshold and len(ln) < 120}

    result: list[str] = []
    for lines in split_pages:
        if lines and lines[0] in repeated_top:
            lines = lines[1:]
        if lines and lines[-1] in repeated_bottom:
            lines = lines[:-1]
        result.append("\n".join(lines))
    return result


def _split_into_sections(text: str) -> list[str]:
    """Split text on heading boundaries while preserving headings with their body."""
    sections: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        if _HEADING_RE.match(line.strip()) and current:
            sec = "\n".join(current).strip()
            if sec:
                sections.append(sec)
            current = [line]
        else:
            current.append(line)
    if current:
        sec = "\n".join(current).strip()
        if sec:
            sections.append(sec)
    return sections or ([text.strip()] if text.strip() else [])


def _is_table_line(line: str) -> bool:
    return bool(_TABLE_ROW_RE.search(line))


def chunk_section_aware(
    text: str,
    target_chars: int = 1750,
    max_chars: int = 2000,
    overlap_chars: int = 150,
) -> list[str]:
    """Split text on headings (~1500-2000 chars, ~150 overlap) preserving table rows."""
    cleaned = clean_text(text)
    if not cleaned:
        return []

    sections = _split_into_sections(cleaned)
    chunks: list[str] = []
    current_blocks: list[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current_blocks, current_len
        if not current_blocks:
            return
        joined = "\n".join(current_blocks).strip()
        if joined:
            chunks.append(joined)
        current_blocks = []
        current_len = 0

    for sec in sections:
        fits_target = current_len + len(sec) + 2 <= target_chars or current_len == 0
        if len(sec) <= max_chars and fits_target:
            current_blocks.append(sec)
            current_len += len(sec) + 1
            if current_len >= target_chars:
                flush()
            continue

        # Flush accumulated sections before splitting a large section
        if current_blocks and current_len >= 400:
            flush()

        # Split large section by lines, never splitting mid-line or mid-table row
        lines = sec.splitlines()
        buf: list[str] = []
        buf_len = 0
        for line in lines:
            line_len = len(line) + 1
            if buf and buf_len + line_len > max_chars:
                # Keep table rows grouped if small enough, otherwise split strictly between rows
                chunk_text = "\n".join(buf).strip()
                if chunk_text:
                    chunks.append(chunk_text)
                # Compute line-aligned overlap up to overlap_chars (never splitting a line)
                overlap_lines: list[str] = []
                ov_len = 0
                for prev in reversed(buf):
                    if ov_len + len(prev) + 1 > overlap_chars and overlap_lines:
                        break
                    if not _is_table_line(prev) or ov_len == 0:
                        overlap_lines.insert(0, prev)
                        ov_len += len(prev) + 1
                    if ov_len >= overlap_chars:
                        break
                buf = overlap_lines
                buf_len = sum(len(x) + 1 for x in buf)
            buf.append(line)
            buf_len += line_len
        if buf:
            leftover = "\n".join(buf).strip()
            if leftover:
                chunks.append(leftover)

    flush()
    return chunks


def build_chunks(
    text: str,
    *,
    service: str,
    department: str,
    doc: str,
    page: int,
    source_type: Literal["pdf", "web"],
    url: str = "",
    content_hash: str | None = None,
    ingested_at: str | None = None,
    stale: bool = False,
) -> list[PreparedChunk]:
    """Chunk text and attach deterministic IDs and complete metadata."""
    c_hash = content_hash or compute_content_hash(text)
    ts = ingested_at or datetime.now(UTC).date().isoformat()
    lang = detect_language(text)
    pieces = chunk_section_aware(text)
    prepared: list[PreparedChunk] = []
    for idx, piece in enumerate(pieces):
        cid = make_chunk_id(
            doc=doc,
            page=page,
            chunk_index=idx,
            content_hash=c_hash,
            service=service,
        )
        meta = ChunkMetadata(
            service=service,
            department=department,
            doc=doc,
            page=page,
            source_type=source_type,
            url=url,
            language=lang,
            content_hash=c_hash,
            ingested_at=ts,
            stale=stale,
        )
        prepared.append(PreparedChunk(id=cid, text=piece, metadata=meta))
    return prepared
