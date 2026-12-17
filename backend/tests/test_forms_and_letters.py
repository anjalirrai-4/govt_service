"""Tests for official forms catalog, PDF autofilling, letter draft API, and chat form-assist."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.models import Database
from app.embeddings import FakeEmbedder
from app.ingest.chunking import build_chunks
from app.ingest.vector_store import VectorStore
from app.llm import FakeLLMClient, TModel
from app.main import create_app
from app.pdf_docs import fill_official_form_pdf, generate_letter_pdf


def test_forms_catalog_and_blank_and_filled_pdfs(test_settings: Settings) -> None:
    with TestClient(create_app(test_settings)) as client:
        resp = client.get("/forms")
        assert resp.status_code == 200
        payload = resp.json()
        form_ids = {f["form_id"] for f in payload["forms"]}
        assert {
            "birth_form_1",
            "death_form_2",
            "mccd_form_4",
            "mccd_form_4a",
            "property_tax_sas",
            "trade_licence_app",
        } <= form_ids
        assert "birth_certificate" in payload["letters"]
        assert "Lalbagh" in payload["letters"]["property_tax"]["recipient_address"]

        for fid in ("birth_form_1", "death_form_2", "property_tax_sas", "trade_licence_app"):
            blank = client.get(f"/forms/{fid}/blank")
            assert blank.status_code == 200
            assert blank.headers["content-type"] == "application/pdf"
            assert blank.content.startswith(b"%PDF")

        # Fill Property Tax SAS verified draft
        pt_fill = client.post(
            "/forms/property_tax_sas/fill",
            json={
                "values": {
                    "application_type": "Annual SAS Property Tax Return / Challan",
                    "assessment_year": "2026-27",
                    "owner_name": "Ramesh Shetty",
                    "guardian_name": "Suresh Shetty",
                    "mobile": "9845012345",
                    "khata_number": "145/2B",
                    "ward_name_no": "Ward 28 - Mannagudda",
                    "door_number": "4-12-89",
                    "street_locality": "Lalbagh, Mangaluru",
                    "pincode": "575003",
                    "property_category": "Residential",
                    "occupancy_status": "Self-Occupied",
                    "built_up_area_sqft": "1500 sq. ft.",
                },
                "language": "en",
            },
        )
        assert pt_fill.status_code == 200
        assert pt_fill.headers["content-type"] == "application/pdf"
        doc = pymupdf.open(stream=pt_fill.content, filetype="pdf")
        full_text = "\n".join(p.get_text() for p in doc)
        assert "Ramesh Shetty" in full_text
        assert "145/2B" in full_text
        assert "Signature of the Applicant" in full_text


def test_real_ejanma_form1_and_form2_overlay_if_present() -> None:
    """Verify overlay on the actual downloaded Karnataka eJanMa Form 1 and Form 2 PDFs."""
    repo_data = Path(__file__).resolve().parents[2] / "data"
    assert (repo_data / "forms" / "1_BirthReportForm_1.pdf").is_file()
    b_bytes, _ = fill_official_form_pdf(
        "birth_form_1",
        {
            "date_of_birth": "15-05-2025",
            "sex": "Male",
            "child_name": "Aarav Ramesh Shetty",
            "father_name": "Ramesh Suresh Shetty",
            "mother_name": "Priya Ramesh Shetty",
            "house_no": "4-12-89, Lalbagh",
            "town_village": "Mangaluru",
            "pincode": "575003",
            "place_of_birth_type": "Hospital / Institution",
            "place_of_birth_name": "KMC Hospital, Attavar",
            "informant_name": "Ramesh Suresh Shetty",
            "informant_mobile": "9845012345",
            "informant_address": "4-12-89, Lalbagh",
        },
        repo_data,
    )
    doc = pymupdf.open(stream=b_bytes, filetype="pdf")
    txt = "\n".join(p.get_text() for p in doc)
    assert "AARAV" in txt and "SHETTY" in txt
    assert "KMC Hospital" in txt

    d_bytes, _ = fill_official_form_pdf(
        "death_form_2",
        {
            "date_of_death": "10-05-2025",
            "deceased_name": "Suresh Narayana Shetty",
            "deceased_age": "72 years",
            "sex": "Male",
            "mother_name": "Lakshmi Narayana Shetty",
            "father_name": "Narayana Vittala Shetty",
            "house_no": "4-12-89, Bejai",
            "town_village": "Mangaluru",
            "pincode": "575004",
            "place_of_death_type": "Hospital / Institution",
            "place_of_death_name": "Father Muller Hospital",
            "informant_name": "Ramesh Suresh Shetty",
            "informant_mobile": "9845012345",
            "informant_address": "4-12-89, Bejai",
        },
        repo_data,
    )
    doc2 = pymupdf.open(stream=d_bytes, filetype="pdf")
    txt2 = "\n".join(p.get_text() for p in doc2)
    assert "SURESH" in txt2 and "Father Muller Hospital" in txt2


def test_letter_generate_and_pdf_endpoints(test_settings: Settings) -> None:
    class _CheckQuestionsLLM(FakeLLMClient):
        def llm_json(self, prompt: str, schema: type[TModel], system: str) -> TModel:
            if schema.__name__ == "LetterInfoCheck":
                return schema.model_validate(
                    {
                        "needs_info": True,
                        "questions": [{"key": "child_name", "label": "Child's Full Name"}],
                    }
                )
            return super().llm_json(prompt, schema, system)

    with TestClient(create_app(test_settings, custom_llm=_CheckQuestionsLLM())) as client:
        # Missing service details with reason only -> needs_info works cleanly (fixed llm_json bug)
        q_resp = client.post(
            "/letter/generate",
            json={
                "full_name": "Ramesh Shetty",
                "address": "Lalbagh, Mangaluru - 575003",
                "service_key": "general",
                "reason": "Need a certificate copy",
            },
        )
        assert q_resp.status_code == 200
        assert q_resp.json()["status"] == "needs_info"
        assert q_resp.json()["questions"][0]["key"] == "child_name"

        # Full birth certificate letter generation + PDF export
        gen = client.post(
            "/letter/generate",
            json={
                "full_name": "Ramesh Shetty",
                "address": "Door No. 4-12-89, Lalbagh, Mangaluru - 575003",
                "phone": "9845012345",
                "service_key": "birth_certificate",
                "reason": "Applying for duplicate birth certificate for school admission.",
                "extra_details": {
                    "request_type": "Issue of Duplicate / Certified Birth Certificate",
                    "child_name": "Aarav Shetty",
                    "date_of_birth": "15-05-2025",
                    "place_of_birth": "KMC Hospital, Attavar",
                    "father_name": "Ramesh Shetty",
                    "mother_name": "Priya Shetty",
                },
            },
        )
        assert gen.status_code == 200
        gdata = gen.json()
        assert gdata["status"] == "done"
        assert "The Registrar of Births and Deaths" in gdata["letter_text"]
        assert "Aarav Shetty" in gdata["letter_text"]
        assert gdata["template_ref"] == "MCC/HLTH/BC-LETTER-V1"

        pdf_resp = client.post(
            "/letter/pdf",
            json={
                "full_name": "Ramesh Shetty",
                "address": "Door No. 4-12-89, Lalbagh, Mangaluru - 575003",
                "phone": "9845012345",
                "service_key": "birth_certificate",
                "reason": "Applying for duplicate birth certificate for school admission.",
                "extra_details": {
                    "request_type": "Issue of Duplicate / Certified Birth Certificate",
                    "child_name": "Aarav Shetty",
                    "date_of_birth": "15-05-2025",
                    "place_of_birth": "KMC Hospital, Attavar",
                    "father_name": "Ramesh Shetty",
                    "mother_name": "Priya Shetty",
                },
            },
        )
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        doc = pymupdf.open(stream=pdf_resp.content, filetype="pdf")
        assert len(doc) == 1
        ptxt = doc[0].get_text()
        assert "VERIFIED MCC DRAFT PAPER" in ptxt
        assert "Signature of the Applicant" in ptxt
        assert "Aarav Shetty" in ptxt

    # Kannada PDF generation check
    kn_pdf, _ = generate_letter_pdf(
        full_name="ರಮೇಶ್ ಶೆಟ್ಟಿ",
        address="ಲಾಲ್‌ಬಾಗ್, ಮಂಗಳೂರು - 575003",
        service_key="property_tax",
        reason="ಆಸ್ತಿ ತೆರಿಗೆ ರಶೀದಿ ಪ್ರತಿಗಾಗಿ ಮನವಿ.",
        language="kn",
    )
    assert kn_pdf.startswith(b"%PDF")


def test_chat_offers_forms_and_assists_only_when_user_says_yes(
    test_settings: Settings,
) -> None:
    with TestClient(create_app(test_settings)) as client:
        vs: VectorStore = client.app.state.vector_store  # type: ignore[attr-defined]
        db: Database = client.app.state.db  # type: ignore[attr-defined]
        emb = FakeEmbedder()
        chunks = build_chunks(
            "Required documents for Birth certificate: Hospital Birth Notification and "
            "Parent Aadhaar. Verified fee: Rs. 0 within 21 days. "
            "Official portal: https://ejanma.karnataka.gov.in",
            service="birth_certificate",
            department="Health Wing",
            doc="birth_guide.pdf",
            page=1,
            source_type="pdf",
        )
        vs.upsert_chunks(chunks, emb)

        # 1. Service answer returns official forms + "Do you need assistance in filling it?"
        r1 = client.post(
            "/chat",
            json={"session_id": "assist-1", "message": "Documents for Birth certificate?"},
        )
        d1 = r1.json()
        assert d1["type"] == "answer"
        assert len(d1["forms"]) >= 1
        assert d1["forms"][0]["form_id"] == "birth_form_1"
        assert "assistance" in (d1["assist_prompt"] or "").lower()

        # 2. If user declines ("No, I'll fill it myself"), assistant does NOT ask for details
        r_no = client.post(
            "/chat",
            json={"session_id": "assist-1", "message": "No, I'll fill it myself"},
        )
        d_no = r_no.json()
        assert d_no["type"] == "chat"
        assert d_no["assist_state"] is None

        # 3. Direct form request -> gives forms and asks "Do you need assistance in filling it?"
        r_req = client.post(
            "/chat",
            json={"session_id": "assist-2", "message": "Give me the trade licence form"},
        )
        d_req = r_req.json()
        assert d_req["service"] == "trade_licence"
        assert d_req["forms"][0]["form_id"] == "trade_licence_app"
        assert "assistance" in (d_req["assist_prompt"] or "").lower()

        # 4. User says Yes -> enters form_assist and asks details; PII stays redacted in DB!
        r_yes = client.post(
            "/chat",
            json={"session_id": "assist-2", "message": "Yes"},
        )
        d_yes = r_yes.json()
        assert d_yes["type"] == "form_assist"
        assert d_yes["assist_state"]["mode"] == "form"
        assert d_yes["assist_state"]["form_id"] == "trade_licence_app"

        r_details = client.post(
            "/chat",
            json={
                "session_id": "assist-2",
                "message": (
                    "Application Type: New Trade Licence\n"
                    "Licence Year: 2026-27\n"
                    "Applicant Name: Ramesh Shetty\n"
                    "Mobile: 9845012345\n"
                    "Firm Name: Coastal Fresh Bakery\n"
                    "Trade Category: Food & Beverages / Bakery / Restaurant\n"
                    "Trade Description: Retail Bakery\n"
                    "Shop Address: Saibeen Complex, Lalbagh\n"
                    "Door Number: 4-12-89\n"
                    "Ward Name: Ward 28\n"
                    "Pincode: 575003\n"
                    "Shop Area: 350 sq ft\n"
                    "Premises Ownership: Rented / Leased"
                ),
            },
        )
        d_det = r_details.json()
        assert d_det["type"] == "form_assist"
        assert d_det["assist_draft_updates"]["mobile"] == "9845012345"
        assert d_det["assist_state"]["ready"] is True

        # Verify Rule R8: raw phone number is NOT stored in DB sessions or message_log!
        sess = client.get("/sessions/assist-2").json()
        assert all("9845012345" not in t["text"] for t in sess["turns"])
        with db.connect() as conn:
            logs = conn.execute(
                "SELECT text FROM message_log WHERE session_id = ?", ("assist-2",)
            ).fetchall()
        assert all("9845012345" not in str(row["text"]) for row in logs)


def test_instant_browser_voice_payload_casual_chat_and_no_generic_eligibility(
    test_settings: Settings,
) -> None:
    """Verify instant speech_text on /chat, casual chat, and omitted generic eligibility."""
    with TestClient(create_app(test_settings)) as client:
        # 1. Casual greeting returns instant reply + speech_text without asking MCC details
        r_hi = client.post(
            "/chat",
            json={
                "session_id": "conv-fast-1",
                "message": "hi how are u",
                "include_audio": True,
            },
        )
        assert r_hi.status_code == 200
        d_hi = r_hi.json()
        assert d_hi["type"] == "chat"
        assert d_hi["service"] is None
        assert d_hi["tts_provider"] == "browser"
        assert d_hi["speech_text"]
        assert d_hi["speech_lang"] == "en-IN"
        assert "area" not in d_hi["reply"].lower()

        # 2. Service answer omits generic Eligibility list unless explicitly asked
        vs: VectorStore = client.app.state.vector_store  # type: ignore[attr-defined]
        emb = FakeEmbedder()
        chunks = build_chunks(
            "Eligibility: Any resident within MCC limits. "
            "Required documents for Birth certificate: Hospital Notification and Parent Aadhaar.",
            service="birth_certificate",
            department="Health Wing",
            doc="birth_guide.pdf",
            page=1,
            source_type="pdf",
        )
        vs.upsert_chunks(chunks, emb)

        r_ans = client.post(
            "/chat",
            json={
                "session_id": "conv-fast-2",
                "message": "Documents for Birth certificate?",
                "include_audio": True,
            },
        )
        assert r_ans.status_code == 200
        d_ans = r_ans.json()
        assert d_ans["type"] == "answer"
        assert "**Eligibility**" not in d_ans["reply"]
        assert d_ans["speech_text"]
        assert d_ans["tts_provider"] == "browser"
