# Architecture & Engineering Decisions

## Phase 0
- **Python 3.11 in Docker / Python 3.12 compatibility locally**: Use `python:3.11-slim` in `backend/Dockerfile` per spec section 4, while keeping syntax and dependencies compatible with local Python 3.12 for fast unit test execution.
- **Pydantic Settings (`pydantic-settings`)**: Use `pydantic-settings` (or `os.getenv` wrapped in typed `Settings` dataclass/BaseSettings) for `backend/app/config.py` so every threshold (`CONF_MIN`, `MIN_RETRIEVAL_SCORE`, `MAX_CLARIFY`, `WINDOW`, `SUMMARISE_AFTER`, `STALE_DAYS`, `GEMINI_MODEL`, `LLM_PROVIDER`, `EMBED_PROVIDER`) is cleanly typed and overridable via environment variables.
  - Alternative: raw module-level `os.getenv(...)` globals. `pydantic-settings` gives validation, defaults, and easy test overrides.
- **LLM & Embedding Abstraction (`LLM_PROVIDER`, `EMBED_PROVIDER`)**: Support `LLM_PROVIDER=fake|gemini` and `EMBED_PROVIDER=fake|e5` (defaulting `e5` in production/docker and `fake` in offline unit tests/CI where HuggingFace model download isn't available or desired).
  - Alternative: monkeypatching `google-genai` directly in tests. A clean Protocol/factory makes both offline tests, e2e scripts, and eval runs deterministic without network access.
- **Boring, well-known libraries**:
  - `fastapi`, `uvicorn[standard]`: spec-mandated web framework.
  - `pydantic`, `pydantic-settings`: typed config and JSON schemas.
  - `psycopg[binary]` (or `psycopg2-binary`): PostgreSQL driver for Python 3.11/3.12 without requiring system `libpq-dev` build tools.
  - `google-genai`: spec-mandated Gemini SDK.
  - `chromadb`, `sentence-transformers`, `rank-bm25`: spec-mandated vector/keyword retrieval.
  - `pymupdf`, `beautifulsoup4`, `requests`, `pyyaml`, `apscheduler`: spec-mandated ingestion & scheduling.
  - `slowapi` (or simple in-memory sliding-window middleware): rate limiting `/chat` per spec section 13. Using a lightweight dependency-free token-bucket/sliding-window rate limiter (or `slowapi`) — choosing a small self-contained sliding-window rate limiter in FastAPI dependency avoids extra transitive dependencies and supports easy testing/config.
  - `ruff`, `mypy`, `pytest`, `httpx`: dev/test/lint/typecheck tooling.
- **Configurable host ports (`BACKEND_PORT=8001`, `FRONTEND_PORT=3000`)**: Host ports 8000 and 8080 are already bound by unrelated running containers on this machine, so `docker-compose.yml` maps backend to `${BACKEND_PORT:-8001}:8000` and frontend to `${FRONTEND_PORT:-3000}:80` without touching external containers.

## Phase 1 & 2
- **SQLite compatibility in `Database` wrapper**: Spec section 8.6 permits SQLite for local dev while PostgreSQL (`schema.sql`) is used in Docker/production. `Database` uses `psycopg` for `postgresql://` URLs and `sqlite3` when `DATABASE_URL` starts with `sqlite://`, enabling fast, isolated offline unit tests.
- **BM25 cosine score hydration**: Appendix A requires `Chunk.score` to remain cosine similarity so `MIN_RETRIEVAL_SCORE` thresholds consistently across semantic and keyword hits. `KeywordRetriever` fetches stored normalized embeddings from ChromaDB for BM25 hits and computes exact cosine similarity (`dot(q, d)`), so RRF orders results while `.score` remains true cosine similarity.
- **ChromaDB client refresh on `ChromaError`**: When `python -m app.ingest.cli` runs in a separate process while the FastAPI server already holds a `PersistentClient`, Chroma's in-memory HNSW reader can go stale (`Nothing found on disk`). `VectorStore._with_retry` clears `SharedSystemClient` cache and reopens the collection once on `ChromaError`, and `POST /admin/ingest` shares `app.state.vector_store` directly.
- **Groq fallback via `requests` (`FallbackLLMClient`)**: Implemented `GroqLLMClient` using Groq's OpenAI-compatible REST endpoint (`https://api.groq.com/openai/v1/chat/completions`) via existing `requests` rather than adding a new SDK dependency, wrapped in `FallbackLLMClient` so `LLM_PROVIDER=gemini` automatically falls back to Groq at `temperature=0` if Gemini fails.
- **Voice-first JSON base64 transport & provider routing (`Sarvam` + `Groq Whisper` + `edge-tts` + browser TTS)**: `POST /voice/chat` accepts base64-encoded audio in JSON rather than `multipart/form-data` so FastAPI needs no `python-multipart` dependency and raw citizen audio is never persisted to disk. `VoiceService` prioritizes Sarvam AI (`saaras:v4` STT / `bulbul:v3` TTS for `kn-IN` and `en-IN`) when `SARVAM_API_KEY` has credits, falling back to Groq `whisper-large-v3-turbo` for STT and `edge-tts` (`en-US-AndrewNeural` / `kn-IN-GaganNeural` calm soft male neural TTS, zero API key required) + browser `SpeechSynthesis` for TTS.





