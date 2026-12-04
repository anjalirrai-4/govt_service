"""Polite, allowlist-enforced web ingestion pipeline."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from app.db.models import Database
from app.embeddings import Embedder
from app.ingest.chunking import build_chunks, clean_text, compute_content_hash
from app.ingest.vector_store import VectorStore

logger = logging.getLogger(__name__)

USER_AGENT = "MCC-Service-Assistant/1.0 (+official-guidance-indexer)"
MIN_REQUEST_INTERVAL_SEC = 2.0


@dataclass
class WebIngestReport:
    """Summary of web ingestion run."""

    urls_fetched: int = 0
    urls_skipped_unchanged: int = 0
    urls_rejected_domain: int = 0
    urls_blocked_robots: int = 0
    urls_failed_marked_stale: int = 0
    chunks_upserted: int = 0
    errors: list[str] = field(default_factory=list)


def is_domain_allowed(url: str, allowed_domains: list[str]) -> bool:
    """Verify URL uses http(s) and its hostname is explicitly listed in allowed_domains."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    allowed = {d.strip().lower() for d in allowed_domains if d and d.strip()}
    return host in allowed


def extract_readable_html(html: str) -> tuple[str, str]:
    """Strip nav/footer/script/style and extract page title and clean body text."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""

    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "svg"]):
        tag.decompose()

    blocks: list[str] = []
    root = soup.find("main") or soup.find("article") or soup.body or soup
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "tr"]):
        if el.name == "tr":
            cells = [c.get_text(" ", strip=True) for c in el.find_all(["th", "td"])]
            line = " | ".join(c for c in cells if c)
        else:
            line = el.get_text(" ", strip=True)
        if line and (not blocks or blocks[-1] != line):
            blocks.append(line)

    body_text = clean_text("\n".join(blocks))
    if not body_text:
        body_text = clean_text(root.get_text("\n", strip=True))
    return title.strip(), body_text


def _can_fetch_robots(
    url: str,
    http_get: Callable[[str], requests.Response],
    cache: dict[str, RobotFileParser | None],
) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    if robots_url not in cache:
        rp = RobotFileParser()
        try:
            resp = http_get(robots_url)
            if resp.status_code == 200:
                rp.parse(resp.text.splitlines())
                cache[robots_url] = rp
            elif resp.status_code in {401, 403}:
                cache[robots_url] = rp
                rp.parse(["User-agent: *", "Disallow: /"])
            else:
                cache[robots_url] = None
        except Exception:  # noqa: BLE001
            cache[robots_url] = None
    cached_rp = cache[robots_url]
    if cached_rp is None:
        return True
    return cached_rp.can_fetch(USER_AGENT, url)


def ingest_web_sources(
    sources_cfg: dict[str, Any],
    *,
    db: Database,
    vector_store: VectorStore,
    embedder: Embedder,
    http_get: Callable[[str], requests.Response] | None = None,
    min_interval_sec: float = MIN_REQUEST_INTERVAL_SEC,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
) -> WebIngestReport:
    """Fetch approved web pages, respect robots.txt & rate limit, and mark stale on failure."""
    report = WebIngestReport()
    allowed_domains: list[str] = list(sources_cfg.get("allowed_domains") or [])
    services = sources_cfg.get("services") or {}

    def default_get(target_url: str) -> requests.Response:
        return requests.get(
            target_url,
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )

    getter = http_get or default_get
    robots_cache: dict[str, RobotFileParser | None] = {}
    last_request_ts: float | None = None

    def rate_limited_get(target_url: str) -> requests.Response:
        nonlocal last_request_ts
        if last_request_ts is not None:
            elapsed = clock_fn() - last_request_ts
            if elapsed < min_interval_sec:
                sleep_fn(min_interval_sec - elapsed)
        last_request_ts = clock_fn()
        return getter(target_url)

    for service_key, entry in services.items():
        if not isinstance(entry, dict):
            continue
        department = str(entry.get("department") or "").strip()
        for item in entry.get("web") or []:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            allow_flag = item.get("allow", True)
            if not url or not allow_flag:
                continue

            if not is_domain_allowed(url, allowed_domains):
                logger.warning("Rejected URL outside allowed_domains: %s", url)
                report.urls_rejected_domain += 1
                continue

            if not _can_fetch_robots(url, rate_limited_get, robots_cache):
                logger.warning("Blocked by robots.txt: %s", url)
                report.urls_blocked_robots += 1
                continue

            now = datetime.now(UTC)
            try:
                resp = rate_limited_get(url)
                resp.raise_for_status()
                title, text = extract_readable_html(resp.text)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Web fetch failed for %s (%s); keeping old chunks and marking stale",
                    url,
                    exc,
                )
                db.mark_web_source_stale(url)
                vector_store.mark_url_stale(url, stale=True)
                report.urls_failed_marked_stale += 1
                report.errors.append(f"{url}: {exc}")
                continue

            if not text.strip():
                logger.warning("Empty readable body from %s; marking stale", url)
                db.mark_web_source_stale(url)
                vector_store.mark_url_stale(url, stale=True)
                report.urls_failed_marked_stale += 1
                continue

            doc_name = title or url
            content_hash = compute_content_hash(text)
            existing = db.get_web_source(url)
            if (
                existing
                and existing.content_hash == content_hash
                and vector_store.has_content_hash(
                    service=service_key,
                    doc=doc_name,
                    source_type="web",
                    content_hash=content_hash,
                )
            ):
                db.upsert_web_source(
                    service_key=service_key,
                    url=url,
                    last_fetched=now,
                    content_hash=content_hash,
                    stale=False,
                )
                vector_store.mark_url_stale(url, stale=False)
                report.urls_skipped_unchanged += 1
                continue

            chunks = build_chunks(
                text,
                service=service_key,
                department=department,
                doc=doc_name,
                page=0,
                source_type="web",
                url=url,
                content_hash=content_hash,
                ingested_at=now.date().isoformat(),
                stale=False,
            )
            vector_store.delete_document_chunks(
                service=service_key,
                doc=doc_name,
                source_type="web",
            )
            upserted = vector_store.upsert_chunks(chunks, embedder)
            db.upsert_web_source(
                service_key=service_key,
                url=url,
                last_fetched=now,
                content_hash=content_hash,
                stale=False,
            )
            report.urls_fetched += 1
            report.chunks_upserted += upserted

    return report
