# Official Data & Review Needed From User

The system is fully built and verified with synthetic test fixtures, but **no MCC municipal facts were invented or pre-loaded**. Until you supply verified official materials below, the assistant safely responds *"Could not be verified from official sources"* and directs citizens to confirm with MCC.

---

## 1. Official PDFs
Place official MCC citizen charters, checklists, fee schedules, and forms (searchable text PDFs) into:
- `data/pdfs/trade_licence/`
- `data/pdfs/birth_certificate/`
- `data/pdfs/death_certificate/`
- `data/pdfs/property_tax/`

*(If you add new services later, add a matching key in `data/sources.yaml` and subfolder under `data/pdfs/<service_key>/` — no code changes required.)*

---

## 2. Official URLs & Domain Allowlist (`data/sources.yaml`)
Edit `data/sources.yaml` to add:
- `allowed_domains`: exact official hostnames (e.g. MCC portal, Karnataka Seva Sindhu / e-Aasthi / Janma-Marana domains). Web ingestion refuses any domain not listed here.
- Per-service `department`: official department name for `trade_licence`, `birth_certificate`, `death_certificate`, `property_tax`.
- Per-service `pdfs`: relative paths (e.g. `pdfs/trade_licence/handbook.pdf`).
- Per-service `web`: list of `{url: "https://...", allow: true}` official pages.
- Optional per-service `required_slots` (e.g. `["business_type"]` for `trade_licence` if official rules vary by business category).

After updating `data/sources.yaml`, run:
```bash
docker compose exec backend python -m app.ingest.cli
```
(or `POST /admin/ingest` with `X-Admin-Key: <ADMIN_KEY>`).

---

## 3. Verified Structured DB Records (PostgreSQL)
For authoritative **departments/contacts**, **official form/application links**, and **verified fees**, insert rows directly into PostgreSQL tables (`departments`, `services`, `service_links`, `service_fees`):
- `departments`: `name`, `contact_info` (phone/counter/address), `source_url`, `verified_on`
- `service_links`: `service_key`, `kind` (`'form' | 'apply' | 'info'`), `title`, `url`, `source_url`, `verified_on`
- `service_fees`: `service_key`, `description`, `amount_text` (exact printed text), `source_url`, `source_doc`, `page`, `verified_on`

Example:
```bash
docker compose exec db psql -U mcc -d mcc
```

---

## 4. API Keys & Production Configuration (`.env`)
Copy `.env.example` to `.env` and supply:
- `LLM_PROVIDER=gemini`
- `GEMINI_API_KEY=<your Gemini API key>`
- `GEMINI_MODEL=gemini-3.5-flash-lite` (or your target Gemini model)
- `GROQ_API_KEY=<optional Groq fallback API key>`
- `GROQ_MODEL=openai/gpt-oss-120b`
- `SARVAM_API_KEY=<optional Sarvam AI key for best Kannada/Indian-English voice STT & TTS>`
- `ADMIN_KEY=<strong random secret>` for `POST /admin/ingest`

---

## 5. Native Kannada Review
Before public release, have a native Kannada speaker review:
- UI copy in `frontend/src/i18n/kn.json`
- Fixed fallback templates in `backend/app/llm.py` (`FakeLLMClient`) and live Gemini Kannada outputs against real MCC terminology.
