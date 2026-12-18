# MCC AI Service Assistant

A bilingual (**English & Kannada**), citation-grounded civic service platform for **Mangaluru City Corporation (MCC)**. The assistant guides citizens through municipal procedures with zero hallucination, checks eligibility interactively before retrieving official documents, and generates print-and-sign **PDF application forms and formal letters** for MCC counters and Karnataka eJanMa services.

---

## Why This Project

Municipal workflows are often fragmented across multiple portals, statutory circulars, and multi-page forms. Citizens frequently face rejected applications due to missing enclosures, wrong office counters, or misunderstood fee tiers.

This system addresses those gaps with four production guarantees:

1. **Strict Grounding & Deterministic Verification:** All municipal fees, statutory timelines, department contacts, and portal URLs are retrieved from verified MCC/eJanMa sources and deterministically cross-checked against source chunks before rendering. Unverified claims are never guessed.
2. **Pre-Retrieval Eligibility & Exact-Path Guidance:** Rather than dumping generic rules or every conditional branch, the assistant behaves conversationally—handling general chat naturally while gathering jurisdiction (MCC limits), applicant role, and case parameters when a civic service is requested, then returning only the exact applicable path.
3. **Official Forms & Print-Ready PDF Automation:** Delivers downloadable blank official PDFs and optional guided autofill for **Karnataka eJanMa Form No. 1 (Birth Report)** and **Form No. 2 (Death Report)** (coordinate-accurate overlays onto the statutory forms), **MCC Property Tax (SAS)** and **Trade Licence** verified draft forms, and **Formal Application Letters**—formatted for immediate printing and physical signature.
4. **Privacy-First Persistence & Low-Latency Voice:** Mobile numbers, emails, and Aadhaar numbers are redacted before saving session logs (`sessions` and `message_log`), while in-memory extraction populates downloadable PDFs cleanly. Voice interaction uses instant browser Web Speech STT/TTS by default, with optional cloud fallback (Sarvam AI / Groq Whisper).

---

## Core Capabilities

| Area | Details |
|---|---|
| **Supported Services** | Birth Certificate (`eJanMa`), Death Certificate (`eJanMa`), Property Tax (`SAS`), Trade Licence, and General MCC Applications |
| **Hybrid Retrieval** | Reciprocal Rank Fusion (RRF) over ChromaDB (`intfloat/multilingual-e5-small`), `BM25Plus` keyword search, and structured PostgreSQL records |
| **PDF Forms & Letters** | Direct coordinate overlay on statutory `Form-1` / `Form-2` PDFs; paginated A4 verified MCC draft forms and formal letters via PyMuPDF (`Noto Sans Kannada` + Latin) |
| **Voice Pipeline** | Instant browser `SpeechRecognition` + `SpeechSynthesis` (`en-IN` / `kn-IN`) with `MediaRecorder` + Sarvam AI / Groq Whisper fallback |
| **Verification & Safety** | Deterministic verification of citations, numbers, and URLs; prompt-injection defense; per-IP sliding-window rate limiting; PII redaction |

---

## Architecture

```mermaid
flowchart TD
    U["Citizen (React + Tailwind UI)"] -->|POST /chat| API["FastAPI Backend + Rate Limiter"]
    API --> MEM["Load Session & Redact PII (PostgreSQL)"]
    MEM --> ASS{"Active Form / Letter Assist?"}
    ASS -->|Yes| PDF_EXT["Extract Details in Memory -> Autofill PDF"]
    ASS -->|No| UND["NLU Understanding (JSON Schema @ temp=0)"]
    UND --> GATE{"Casual Chat / Missing Eligibility?"}
    GATE -->|Casual or Gathering| CHAT["Conversational Reply / Ask Eligibility & Area"]
    GATE -->|Confirmed Case| RET["Hybrid Retrieval (Chroma e5 + BM25 + PostgreSQL)"]
    RET --> GEN["Grounded Claim Generation (Exact Path Only)"]
    GEN --> VER["Deterministic Verification (IDs, Numbers, URLs)"]
    VER --> REN["Render Service Sheet + Official Forms Offer"]
    SCH["APScheduler Weekly Cron"] -->|Refresh allowed_domains| RET
```

---

## Repository Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI routes (/chat, /forms, /letter, /voice, /admin)
│   │   ├── engine.py           # Conversational turn orchestration & assist gating
│   │   ├── understanding.py    # NLU schema, casual chat fast-path, eligibility gating
│   │   ├── generation.py       # Grounded exact-path claim generation
│   │   ├── verify.py           # Deterministic citation, number & URL verification
│   │   ├── render.py           # Service-sheet formatting, staleness & safe translation
│   │   ├── form_assist.py      # Guided in-chat form/letter filling & extraction
│   │   ├── forms_catalog.py    # Official MCC/eJanMa form & letter field schemas
│   │   ├── pdf_docs.py         # PyMuPDF official PDF overlays & verified draft rendering
│   │   ├── memory.py           # PostgreSQL/SQLite session store & PII redaction
│   │   ├── voice.py            # Speech formatting, Sarvam AI, Groq Whisper & Edge TTS
│   │   ├── db/                 # Schema, models & YAML seeding
│   │   ├── ingest/             # PDF/web ingestion, chunking & APScheduler refresh
│   │   └── retrieval/          # Hybrid vector, keyword & DB retrieval
│   ├── tests/                  # Pytest suite (engine, API, retrieval, voice, PDFs, eval)
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── api/client.ts
│   │   ├── components/         # ServiceSheetMessage, OfficialFormsPanel, FormAssistMessage, LetterGeneratorModal
│   │   ├── hooks/              # useVoiceRecorder (Web Speech + MediaRecorder), useSpeechPlayback
│   │   └── i18n/               # English & Kannada translations
│   ├── nginx.conf              # Static hosting + /api/* reverse proxy to backend
│   └── Dockerfile
├── data/
│   ├── sources.yaml            # Verified MCC/eJanMa sources & domain allowlist
│   ├── pdfs/                   # Official user guides & service summaries
│   ├── forms/                  # Statutory eJanMa blank PDF templates (Form-1, Form-2, Form-4, Form-4A)
│   └── eval/test_set.jsonl     # 44-case offline evaluation suite
├── scripts/
│   ├── setup_official_hybrid_data.py
│   └── e2e_api_check.sh
├── eval/run_eval.py
└── docker-compose.yml
```

---

## Quick Start (Docker Compose)

### Prerequisites
- Docker and Docker Compose v2
- An API key for `GROQ_API_KEY` and/or `GEMINI_API_KEY` (or use `LLM_PROVIDER=fake` for offline testing)

### 1. Configure Environment
```bash
cp .env.example .env
```
Edit `.env` and set your keys and security settings:
```dotenv
LLM_PROVIDER=groq
GROQ_API_KEY=your_groq_api_key
GEMINI_API_KEY=your_optional_gemini_fallback_key
EMBED_PROVIDER=e5
ADMIN_KEY=replace-with-a-strong-random-secret
FRONTEND_ORIGIN=http://localhost:3000
```

### 2. Build & Start Services
```bash
docker compose up -d --build
```
Services start on:
- **Web UI:** `http://localhost:3000`
- **Backend API:** `http://localhost:8001` (health check: `GET /health`)

### 3. Ingest Official Data & Forms
Populate/refresh official PDFs, eJanMa forms, structured DB records, and vector embeddings:
```bash
docker compose exec backend python -m app.ingest.cli
```
Verify ingestion status:
```bash
curl -s http://localhost:3000/api/health
```

---

## Local Development (Without Docker)

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --port 8001
```

### Frontend
```bash
cd frontend
npm ci
npm run dev
```

---

## API Overview

| Method & Path | Description |
|---|---|
| `GET /health` | Service health, vector store count, and active LLM provider |
| `GET /services` | List configured MCC civic services and department metadata |
| `POST /chat` | Process conversational turn, eligibility check, RAG answer, or guided form assist |
| `GET /forms` | Retrieve schemas, fields, and enclosures for all forms and application letters |
| `GET /forms/{form_id}/blank` | Download blank official PDF (`birth_form_1`, `death_form_2`, `property_tax_sas`, `trade_licence_app`, etc.) |
| `POST /forms/{form_id}/fill` | Autofill an official form and download a print-and-sign PDF |
| `POST /letter/generate` | Validate details and generate an editable MCC application letter draft |
| `POST /letter/pdf` | Render an application letter onto verified MCC draft paper as an A4 PDF |
| `POST /voice/transcribe` | Transcribe fallback audio recordings with PII redaction |
| `POST /voice/tts` | Optional cloud TTS synthesis |
| `GET /sessions/{session_id}` | Retrieve redacted session history |
| `DELETE /sessions/{session_id}` | Delete session state and message logs |
| `POST /admin/ingest` | Protected (`X-Admin-Key`) trigger for PDF/web re-ingestion |

---

## Environment Reference

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `fake` | `groq`, `gemini`, or `fake` (deterministic offline mode) |
| `GROQ_API_KEY` / `GROQ_MODEL` | `""` / `qwen/qwen3.8-27b` | Primary or fallback Groq LLM configuration |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | `""` / `gemini-3.5-flash-lite` | Primary or fallback Gemini LLM configuration |
| `VOICE_PROVIDER` | `auto` | `auto`, `sarvam`, `groq`, or `fake` |
| `SARVAM_API_KEY` | `""` | Optional Sarvam AI key for cloud Kannada/Indian English STT & TTS |
| `EMBED_PROVIDER` | `e5` | `e5` (`intfloat/multilingual-e5-small`) or `fake` |
| `DATABASE_URL` | `postgresql://mcc:mcc@db:5432/mcc` | PostgreSQL DSN (`sqlite:///...` supported for tests) |
| `CHROMA_DIR` / `DATA_DIR` | `/data/chroma` / `/data` | Persistent vector store and data directory |
| `CONF_MIN` / `MIN_RETRIEVAL_SCORE` | `0.75` / `0.35` | Confidence and retrieval similarity gates |
| `STALE_DAYS` | `30` | Threshold before web sources display a stale indicator |
| `WEB_REFRESH_CRON` | `0 3 * * 0` | Weekly UTC schedule for approved web source refresh |
| `ADMIN_KEY` | `""` | Secret required in `X-Admin-Key` header for `/admin/ingest` |
| `FRONTEND_ORIGIN` | `http://localhost:5173,http://localhost:3000` | Comma-separated CORS allowlist |
| `RATE_LIMIT_PER_MIN` | `30` | Per-IP rate limit for `/chat` and `/voice/chat` |

---

## Testing, Quality & Evaluation

```bash
# Backend unit, API, PDF, voice & eval tests
backend/.venv/bin/pytest backend/tests -q

# Backend lint & static type checking
cd backend && .venv/bin/ruff check app tests && .venv/bin/mypy app

# Frontend type-check, production build & unit tests
cd frontend && npm run build && npm test -- --run

# Offline RAG & citation evaluation harness (44 cases)
backend/.venv/bin/python eval/run_eval.py

# Live API smoke check (against running stack)
./scripts/e2e_api_check.sh http://localhost:8001
```

---

## Deployment

- **HTTPS Requirement for Voice:** Browser microphone APIs (`SpeechRecognition` and `getUserMedia`) require `https://` in production (or `http://localhost` locally). Place a reverse proxy with TLS (such as Caddy, Nginx + Certbot, or Cloudflare Tunnel) in front of port `3000`:
  ```bash
  cloudflared tunnel --url http://localhost:3000
  ```
- **Resource Sizing:** Allocate at least **2 GB RAM** when running with `EMBED_PROVIDER=e5` (PyTorch CPU + `multilingual-e5-small` + ChromaDB + PostgreSQL).
- **Persistent Volumes:** Preserve `etp_pgdata`, `etp_chroma_data`, and `./data` across container rebuilds (`docker compose up -d --build`).
