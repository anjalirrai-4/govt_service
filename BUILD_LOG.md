# Build Log — MCC AI Service Assistant

## Phase 0: Scaffold, docker-compose, config, health route

### Plan
Files to create:
- `.gitignore`
- `.env.example`
- `docker-compose.yml`
- `data/sources.yaml` (empty placeholders only — no invented MCC data)
- `data/pdfs/.gitkeep` (`trade_licence/`, `birth_certificate/`, `death_certificate/`, `property_tax/`)
- `data/eval/.gitkeep`
- `backend/Dockerfile`
- `backend/requirements.txt`
- `backend/pyproject.toml` (ruff, mypy, pytest configuration)
- `backend/app/__init__.py`
- `backend/app/config.py`
- `backend/app/main.py` (FastAPI app with `/health`, CORS, initial structure)
- `backend/tests/test_health.py`
- `DECISIONS.md`, `BLOCKERS.md`

### Verification & Result
- `ruff check app tests`: passed.
- `mypy app`: passed (3 source files).
- `pytest -q`: 1 passed (`test_health_ok`).
- `docker compose up -d --build`: `etp-db-1`, `etp-backend-1`, `etp-frontend-1` started and healthy; `GET http://localhost:8001/health` returned `{"status":"ok","vector_count":0,"llm_provider":"fake"}`.

---

## Phase 1: DB schema + seed from `sources.yaml`; PDF + web ingestion CLI

### Plan
Files to create/update:
- `backend/app/db/__init__.py`
- `backend/app/db/schema.sql` (spec section 7: `departments`, `services`, `service_links`, `service_fees`, `web_sources`, `sessions`, `message_log`)
- `backend/app/db/models.py` (DB connection helpers, typed record models)
- `backend/app/db/seed.py` (idempotent seed from `data/sources.yaml` — empty placeholders only, no invented MCC data)
- `backend/app/embeddings.py` (`Embedder` protocol, `E5Embedder` with `"passage: "` / `"query: "` prefixes + normalization, `FakeEmbedder` for offline tests)
- `backend/app/ingest/__init__.py`
- `backend/app/ingest/chunking.py` (section-aware chunking ~1,500-2,000 chars, ~150 overlap, table-row preservation, deterministic chunk IDs)
- `backend/app/ingest/pdf_ingest.py` (PyMuPDF extraction per page, header/footer cleaning, hyphenation fix, scanned-PDF warning, Chroma upsert)
- `backend/app/ingest/web_ingest.py` (`allowed_domains` check, `robots.txt` respect, User-Agent, >= 2s rate limit, content_hash skip, stale mark on fetch failure, `web_sources` tracking)
- `backend/app/ingest/cli.py` (`python -m app.ingest.cli` for seeding + PDF + web ingestion)
- `backend/app/main.py` (run `schema.sql` + `seed.py` on startup lifespan; update `/health` to report actual Chroma vector count)
- `backend/tests/fixtures/` (synthetic PDF/HTML/sources fixtures — never loaded by seed/CLI/docker)
- `backend/tests/test_db_seed.py`, `backend/tests/test_ingest.py`

### Verification & Result
- `ruff check app tests`: passed.
- `mypy app`: passed (13 source files).
- `pytest -q`: 6 passed (health, empty-placeholder idempotent seed, synthetic seed, chunking/header-strip/table preservation, PDF ingestion idempotency + scanned PDF warning, web ingestion allowlist/robots/rate-limit/idempotency/stale-on-failure).

---

## Phase 2: Retrieval: Chroma (e5, cosine) + BM25 + structured records + RRF

### Plan
Files to create:
- `backend/app/retrieval/__init__.py`
- `backend/app/retrieval/types.py` (`Chunk` model with `source_type: Literal["pdf", "web", "db"]`, `stale: bool`, `fetched_at: Optional[str]`)
- `backend/app/retrieval/pdf_store.py` (Chroma semantic search filtered by `service` and `source_type="pdf"`, cosine similarity)
- `backend/app/retrieval/web_store.py` (Chroma semantic search filtered by `service` and `source_type="web"`, cosine similarity + freshness/stale metadata)
- `backend/app/retrieval/keyword.py` (BM25Okapi keyword search over service-filtered chunks, hydrating exact cosine similarity from stored embeddings)
- `backend/app/retrieval/structured.py` (PostgreSQL/SQLite structured record retrieval -> `Chunk(source_type="db", id="db:...")`)
- `backend/app/retrieval/hybrid.py` (`rrf()` fusion + `HybridRetriever`)
- `backend/tests/test_retrieval.py` (semantic, BM25, structured DB chunks, RRF fusion, service isolation, empty-data returns empty)

### Verification & Result
- `ruff check app tests`: passed.
- `mypy app`: passed (20 source files).
- `pytest -q`: 9 passed (added `rrf` ordering + score preservation, Chroma cosine + BM25Plus + DB structured chunks + service isolation, and empty DB test).

---

## Phase 3: Conversation engine (port Appendix A into modules)

### Plan
Files to create:
- `backend/app/llm.py` (`LLMClient` protocol, `GeminiLLMClient` with temperature=0, deterministic `FakeLLMClient` for offline tests)
- `backend/app/memory.py` (`redact()`, `Session`, `SessionStore` on PostgreSQL/SQLite + `message_log`, `maybe_summarise()`)
- `backend/app/understanding.py` (`Understanding`, `Slot`, `understand()`, deterministic ambiguity & slot guardrails)
- `backend/app/generation.py` (`Claim`, `Answer`, `FIELDS`, `GEN_SYSTEM` with untrusted-sources defense, `generate()`)
- `backend/app/verify.py` (deterministic `verify()` checking source IDs, numbers, and URLs)
- `backend/app/render.py` (`NOT_VERIFIED`, `SourceRef`, `render()` with `STALE_DAYS` check, `translate_if_needed()` integrity fallback)
- `backend/app/engine.py` (`handle_turn()` orchestration returning `reply`, `type`, `service`, `options`, `sources`)
- `backend/tests/test_engine.py` (all required unit & adversarial fake-LLM tests)

### Verification & Result
- `ruff check app tests`: passed.
- `mypy app`: passed (27 source files).
- `pytest -q`: 19 passed (clarify gate, MAX_CLARIFY fallback, overconfident ambiguous FakeLLM blocked, verify() bad numbers/URLs/missing sources, hallucinating FakeLLM blocked, slot reset on service switch, PII redaction & deletion, no-data refusal & guess pressure refusal, prompt-injection defense, translation integrity fallback, stale badge rendering, summary word cap).

---

## Phase 4: API per section 9

### Plan
Files to create/update:
- `backend/app/ratelimit.py` (sliding-window rate limiter for `/chat`)
- `backend/app/main.py` (wire `POST /chat`, `GET /sessions/{id}`, `DELETE /sessions/{id}`, `GET /services`, `POST /admin/ingest`, `GET /health`)
- `backend/tests/test_api.py` (API integration tests covering all 6 routes, admin auth, rate limiting, multi-turn memory, empty-data fallback)
- `scripts/e2e_api_check.sh` (multi-turn `curl` script exercising live server)

### Verification & Result
- `ruff check app tests`: passed.
- `mypy app`: passed (28 source files).
- `pytest -q`: 23 passed (including API multi-turn memory, empty-data refusal, admin X-Admin-Key auth, and 429 rate limiting).
- Live Docker `scripts/e2e_api_check.sh http://localhost:8001`: PASSED (`/health`, `/services`, Turn 1 clarify, Turn 2 resolved to `birth_certificate` -> `not_found`, Turn 3 memory follow-up `"and the fee?"`, Turn 4 guess refusal, `GET /sessions/{id}`, `DELETE /sessions/{id}`).

---

## Phase 5: Frontend (React + Tailwind, civic editorial UI)

### Plan
Files to create/update:
- `frontend/package.json` (React 18/19, Vite, Tailwind CSS, `lucide-react`, `@fontsource/source-serif-4`, `@fontsource/inter`, `@fontsource/noto-sans-kannada`)
- `frontend/index.html`
- `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/tailwind.config.js`, `frontend/postcss.config.js`
- `frontend/src/tokens.css` (single design-token source: warm off-white paper `#FAF8F4`, near-black ink `#182026`, coastal ink-teal primary `#0F4C5C`, terracotta accent `#B8502C`, borders, modular type scale, reduced motion)
- `frontend/src/i18n/en.json`, `frontend/src/i18n/kn.json`, `frontend/src/i18n/index.ts`
- `frontend/src/api/client.ts` (typed `/chat`, `/services`, `/sessions/{id}`, `/health` client)
- `frontend/src/utils/parseServiceSheet.ts` (parses fixed-template markdown into structured service-sheet sections, numbered footnotes, verified vs not-verified items)
- `frontend/src/components/` (`HeaderBar.tsx`, `ServiceSidebar.tsx`, `MobileServicesDrawer.tsx`, `ServiceSheetMessage.tsx`, `ClarifyPrompt.tsx`, `SourcesList.tsx`, `Composer.tsx`, `EmptyState.tsx`)
- `frontend/src/App.tsx`, `frontend/src/main.tsx`
- `frontend/nginx.conf`, `frontend/Dockerfile`
- `frontend/tests/` (Vitest unit tests for service-sheet parser & components) + Playwright UI screenshot capture at 375px and 1280px (`docs/screenshots/`)

### Verification & Result
- `npm test`: 1 test file, 1 test passed (`parseServiceSheet`).
- `npm run build`: `tsc -b && vite build` passed with self-hosted `@fontsource/source-serif-4`, `@fontsource/inter`, and `@fontsource/noto-sans-kannada`.
- UI verification loop (2 rounds across 1280px & 375px for `empty`, `clarify`, `full_answer`, `partial_unverified`, `error`): Round 1 caught sticky composer overlapping bottom of long service sheets and desktop-biased copy on mobile; fixed layout to non-overlapping `h-dvh` scroll container, bumped `EN/ಕನ್ನಡ` touch targets to 44px, improved disabled button contrast, and verified keyboard shortcut `1` + Round 2 screenshots in `docs/screenshots/`.

---

## Phase 6: Scheduler + staleness + Docker polish

### Plan
Files to create/update:
- `backend/app/ingest/scheduler.py` (`APScheduler` `BackgroundScheduler` with `CronTrigger.from_crontab(WEB_REFRESH_CRON)`)
- `backend/app/main.py` (hook scheduler start/shutdown cleanly into FastAPI lifespan)
- `backend/app/ingest/pdf_ingest.py` & `backend/tests/test_ingest.py` (replace deprecated `import fitz` with `import pymupdf`)
- `docker-compose.yml` (add `restart: unless-stopped` and frontend healthcheck polish)
- `backend/tests/test_scheduler.py` (cron trigger validation, scheduled web refresh job, fetch-failure staleness + age-based staleness)

### Verification & Result
- `ruff check app tests`: passed.
- `mypy app`: passed (29 source files).
- `pytest -q`: 25 passed (added scheduler cron job registration, fetch-failure staleness preservation, and age-based `STALE_DAYS` check).
- Replaced deprecated `fitz` import with `pymupdf` cleanly.

---

## Phase 7: Evaluation harness + report

### Plan
Files to create:
- `tests/fixtures/eval_synthetic_kb.json` (synthetic-only evaluation corpus with clearly fake services, fees `TEST-FEE-*`, URLs `*.example.test`, and an injected prompt-injection chunk)
- `data/eval/test_set.jsonl` (44 evaluation cases across all 11 Section 12 categories)
- `eval/run_eval.py` (standalone runner printing Section 12 metrics: clarification precision/recall, refusal-when-unsupported rate, citation validity, follow-up resolution accuracy, retrieval hit-rate@k per service)
- `backend/tests/test_eval_harness.py` (verifies eval harness metrics and 100% citation validity)
- `README.md`, `NEEDS_FROM_USER.md`

### Verification & Result
- `python eval/run_eval.py`: 44 cases, 0 failures; `clarification_precision=1.0`, `clarification_recall=1.0`, `refusal_when_unsupported_rate=1.0`, `citation_validity=1.0`, `followup_resolution_accuracy=1.0`, `retrieval_hit_rate@5_per_service=1.0` across all 4 active synthetic services.
- `ruff check app tests`: passed.
- `mypy app`: passed (29 source files).
- `pytest -q`: 26 passed.

---

## Final Loop Verification
- `docker compose down -v && docker compose up -d --build --wait`: `etp-db-1`, `etp-backend-1`, and `etp-frontend-1` all booted healthy from clean state.
- `./scripts/e2e_api_check.sh http://localhost:8001`: PASSED against clean Docker stack (`/health`, `/services`, ambiguous -> clarify, reply `"1"` -> `birth_certificate` -> `not_found`, follow-up `"and the fee?"` memory, guess pressure refusal, `GET/DELETE /sessions/{id}`).
- `ruff check app tests ../eval/run_eval.py`: passed.
- `mypy app`: passed (29 source files).
- `pytest -q`: 26 passed.
- `python eval/run_eval.py`: 44/44 cases passed (`clarification_precision=1.0`, `clarification_recall=1.0`, `refusal_when_unsupported_rate=1.0`, `citation_validity=1.0`, `followup_resolution_accuracy=1.0`, `retrieval_hit_rate@5_per_service=1.0`).
- `cd frontend && npm test && npm run build`: 1/1 Vitest passed, TypeScript & Vite production build passed.
- UI Playwright verification against `http://localhost:3000`: 10 screenshots captured at 1280px & 375px (`empty`, `clarify`, `full_answer`, `partial_unverified`, `error`) in `docs/screenshots/`, keyboard `1` clarify shortcut verified, backend logs clean.









