"""Deterministic verification of generated claims against cited source chunks (Rule R4)."""

from __future__ import annotations

import re

from app.generation import Answer, Claim
from app.retrieval.types import Chunk

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
URL = re.compile(r"https?://[^\s)\]]+")


def verify(ans: Answer, chunks: list[Chunk]) -> tuple[list[Claim], set[str], set[str]]:
    """Verify every claim has valid source_ids and verbatim numbers/URLs.

    Returns (kept_claims, fully_unverified_fields, partially_verified_fields).
    """
    by_id = {c.id: c for c in chunks}
    kept: list[Claim] = []
    dropped_fields: set[str] = set(ans.unverified_fields)

    for cl in ans.claims:
        srcs = [by_id[i] for i in cl.source_ids if i in by_id]
        if not srcs:
            dropped_fields.add(cl.field)
            continue

        blob_parts = [c.text for c in srcs]
        for c in srcs:
            if c.url:
                blob_parts.append(c.url)
        blob = " ".join(blob_parts)
        blob_no_commas = blob.replace(",", "")

        nums_ok = all(n.replace(",", "") in blob_no_commas for n in NUM.findall(cl.text))
        urls_ok = all(u.rstrip(".,") in blob for u in URL.findall(cl.text))
        if not (nums_ok and urls_ok):
            dropped_fields.add(cl.field)
            continue
        kept.append(cl)

    kept_fields = {c.field for c in kept}
    return kept, dropped_fields - kept_fields, dropped_fields & kept_fields
