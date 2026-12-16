# MCC AI Service Assistant

Grounded civic service guidance desk for **Mangaluru City Corporation (MCC)**. Helps citizens ask in ordinary language (English or Kannada) which department, documents, step-by-step procedure, verified fees, and official forms/links apply to municipal services—with visible citations and zero guessing.

> **Guidance only.** Until official MCC PDFs, URLs, department contacts, and fee schedules are supplied (see [NEEDS_FROM_USER.md](NEEDS_FROM_USER.md)), the system seeds empty service placeholders and responds `"Could not be verified from official sources"` rather than inventing facts.

---

## Architecture

```mermaid
flowchart TD
    U[Citizen: React + Tailwind UI] -->|POST /chat| API[FastAPI Backend + Rate Limiter]
    API --> MEM[1. Load Session & Redact PII<br/>PostgreSQL JSONB + message_log]
    MEM --> UND[2. Understand Query<br/>LLM JSON Schema @ temp=0]
    UND --> GATE{3. Clarification & Scope Gate}
    GATE -->|Out of scope| OOS[Service Menu + Scope Notice]
    GATE -->|Unknown / Low Conf / Missing Slot| CLAR[Ask 1 Question + 1-4 Options<br/>Max 2 -> Fallback Menu]
    GATE -->|Resolved Service| RET[4. Hybrid Retrieval RRF<br/>Chroma e5 Cosine + BM25Plus + PostgreSQL DB]
    RET --> THR{5. Score >= MIN_RETRIEVAL_SCORE?}
    THR -->|No| NF[Not Found / Refusal Template]
    THR -->|Yes| GEN[6. Grounded Generation<br/>Claims with source_ids + Untrusted Data Rule]
    GEN --> VER[7. Deterministic Verify<br/>Check source_ids, verbatim numbers & URLs]
    VER --> REN[8. Render Service Sheet + Sources<br/>Freshness/Stale Check + Safe Translation]
    REN --> SAVE[9. Save Redacted Turn & Summarise]
    SCH[APScheduler Weekly Cron] -->|Refresh allowed_domains| RET
```

## Repository Layout

- `backend/` — FastAPI app, conversation engine (`understanding.py`, `generation.py`, `verify.py`, `render.py`, `memory.py`, `engine.py`), hybrid retrieval (`retrieval/`), ingestion & scheduler (`ingest/`), DB schema & seed (`db/`), and pytest suite (`tests/`).
- `frontend/` — Vite + React + Tailwind civic service-sheet UI with English/Kannada i18n, self-hosted `@fontsource` typography (`Source Serif 4`, `Inter`, `Noto Sans Kannada`), keyboard shortcuts (`1`-`4`), and accessible mobile `<dialog>` drawer.
- `data/` — Official `sources.yaml` (empty placeholders by default), `pdfs/` subfolders, and `eval/test_set.jsonl`.
- `eval/` — Offline evaluation harness (`eval/run_eval.py`) reporting Section 12 metrics on synthetic fixtures.
- `tests/fixtures/` — Clearly synthetic fixtures (`Test Service A`, `TEST-FEE-123`) used only in tests and offline evaluation.
- `scripts/e2e_api_check.sh` — Multi-turn `curl` verification script.

---

## Setup & Running with Docker

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Configure `.env`:
   - For offline/deterministic testing, leave `LLM_PROVIDER=fake`.
   - For live generation with fallback, set `LLM_PROVIDER=groq` (`GROQ_API_KEY=...`, `GROQ_MODEL=qwen/qwen3.8-27b`) with `GEMINI_API_KEY=...` (`GEMINI_MODEL=gemini-3.5-flash-lite`) as fallback (or set `LLM_PROVIDER=gemini` to use Gemini primary with Groq fallback).
   - For multilingual voice, set `VOICE_PROVIDER=auto` and provide `SARVAM_API_KEY` / `GROQ_API_KEY` (`whisper-large-v3-turbo` fallback).
   - Set a strong `ADMIN_KEY` for `POST /admin/ingest`.
   - Default host port mappings in `docker-compose.yml` are `FRONTEND_PORT=3000` and `BACKEND_PORT=8001`.
3. Start PostgreSQL, backend, and frontend:
   ```bash
   # Build and start everything
   docker compose up -d --build

   # Or rebuild using cached base images without pulling
   docker compose build --pull=false && docker compose up -d
   ```
4. Open `http://localhost:3000` (or verify API health at `http://localhost:8001/health`).

### Useful Docker Commands

```bash
# Check container status
docker compose ps

# Follow backend and frontend logs
docker compose logs -f backend frontend

# Re-ingest PDFs & approved URLs from data/sources.yaml
docker compose exec backend python -m app.ingest.cli

# Stop all containers
docker compose down
```

### Port Forwarding (Share on Phone / Another Device)

Because `frontend/nginx.conf` proxies `/api/*` internally to the backend, **only port `3000`** needs to be forwarded. Using an HTTPS tunnel also allows browser microphone access on mobile devices:

```bash
# Quick public HTTPS link using SSH
ssh -R 80:localhost:3000 nokey@localhost.run
```

Alternatively, in VS Code / IDE **Ports** panel, forward port `3000` and set visibility to **Public**.

---

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `fake` | `fake` (deterministic offline), `groq`, or `gemini` |
| `GEMINI_API_KEY` | `""` | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model ID |
| `GROQ_API_KEY` | `""` | Groq API key (used as primary or automatic fallback) |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | Groq model ID |
| `VOICE_PROVIDER` | `auto` | `auto` (Sarvam if key set, else Groq Whisper STT + browser TTS), `sarvam`, `groq`, or `fake` |
| `SARVAM_API_KEY` | `""` | Optional Sarvam AI key for Indian-accent/Kannada STT (`saaras:v4`) & TTS (`bulbul:v3`) |
| `GROQ_STT_MODEL` | `whisper-large-v3-turbo` | Groq multilingual Whisper STT model |
| `EMBED_PROVIDER` | `e5` | `e5` (`intfloat/multilingual-e5-small`) or `fake` (offline tests) |
| `EMBED_MODEL` | `intfloat/multilingual-e5-small` | Sentence-transformers embedding model |
| `DATABASE_URL` | `postgresql://mcc:mcc@db:5432/mcc` | PostgreSQL DSN (`sqlite:///...` supported for local tests) |
| `CHROMA_DIR` | `/data/chroma` | Persistent ChromaDB directory |
| `DATA_DIR` | `/data` | Directory holding `sources.yaml` and `pdfs/` |
| `CONF_MIN` | `0.75` | Minimum understanding confidence before asking clarification |
| `MIN_RETRIEVAL_SCORE` | `0.35` | Minimum cosine similarity required to use a chunk |
| `MAX_CLARIFY` | `2` | Consecutive clarifications before showing service menu |
| `WINDOW` | `6` | Recent verbatim turns retained in context |
| `SUMMARISE_AFTER` | `14` | Turns before older history folds into <=80-word summary |
| `STALE_DAYS` | `30` | Days before web sources display a Stale badge |
| `WEB_REFRESH_CRON` | `0 3 * * 0` | Weekly UTC cron for APScheduler web refresh |
| `ADMIN_KEY` | `""` | Secret header `X-Admin-Key` required for `POST /admin/ingest` |
| `FRONTEND_ORIGIN` | `http://localhost:5173,http://localhost:3000` | Allowed CORS origins |
| `RATE_LIMIT_PER_MIN` | `30` | Per-IP `/chat` requests per minute |

---

## How to Ingest Official Data

1. Populate `data/sources.yaml` with official MCC department names, PDF paths, approved URLs, and `allowed_domains`.
2. Place official PDFs under `data/pdfs/<service_key>/`.
3. Optionally insert verified `departments`, `service_links`, and `service_fees` rows into PostgreSQL.
4. Run ingestion via CLI inside the backend container (or trigger `POST /admin/ingest` with `X-Admin-Key`):
   ```bash
   docker compose exec backend python -m app.ingest.cli
   ```
   Re-running ingestion is idempotent; unchanged PDFs/pages are skipped, and scanned PDFs with no extractable text are flagged in the output for manual OCR.

---

## Running Tests & Linters

### Backend (offline, no API key required)
```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/mypy app
.venv/bin/pytest -q
```

### Frontend
```bash
cd frontend
npm test
npm run build
```

### End-to-End API Script (against running Docker stack)
```bash
./scripts/e2e_api_check.sh http://localhost:8001
```

---

## Running Evaluation

```bash
backend/.venv/bin/python eval/run_eval.py
```
Evaluates 44 synthetic test cases in `data/eval/test_set.jsonl` against `tests/fixtures/eval_synthetic_kb.json` and reports clarification precision/recall, unsupported refusal rate, citation validity, follow-up resolution accuracy, and retrieval hit-rate@5 per service.

---

## Honest Limitations

- **No pre-loaded MCC content:** Per project rules, no municipal URLs, fees, contacts, or procedures were invented. Until official documents are provided and ingested, queries return `"Could not be verified from official sources"`.
- **Scanned PDFs require manual OCR:** PyMuPDF detects image-only PDFs and emits a warning rather than silently indexing empty text.
- **Kannada UI & translations:** Kannada UI strings in `frontend/src/i18n/kn.json` and offline `FakeLLMClient` phrases should be reviewed by a native Kannada speaker before public release.
- **Online Gemini & E5 evaluation:** Offline tests and the starter eval harness run against `FakeLLMClient` and `FakeEmbedder`; once official MCC documents and a `GEMINI_API_KEY` are supplied, thresholds (`CONF_MIN`, `MIN_RETRIEVAL_SCORE`) should be tuned against real queries.
