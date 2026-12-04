"""Generate rich multi-page dummy PDFs, mock HTML pages, and mock sources.yaml for demo.

All content is clearly labeled [DEMO / MOCK DATA] with synthetic fees (MOCK-FEE-*)
and local mock URLs (http://host.docker.internal:8090/...).
Outputs to tests/fixtures/mock_demo/ (use scripts/use_mock_demo.sh to load into data/).
"""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf

REPO_ROOT = Path(__file__).resolve().parents[1]
MOCK_ROOT = REPO_ROOT / "tests" / "fixtures" / "mock_demo"

MOCK_SERVICES: dict[str, dict[str, object]] = {
    "trade_licence": {
        "label": "Trade licence",
        "department": "Trade & Health Licensing Section [DEMO]",
        "contact": "Counter 11, Ground Floor, Demo Civic Annex (Mon-Fri 10:00-17:00) [DEMO]",
        "required_slots": ["business_type"],
        "fees": [
            {
                "description": "Retail shop or small office (Demo)",
                "amount_text": "MOCK-FEE-101 (Rs. 250 / year - DEMO)",
                "source_doc": "mock_trade_licence.pdf",
                "page": 3,
            },
            {
                "description": "Food / restaurant / eatery (Demo)",
                "amount_text": "MOCK-FEE-102 (Rs. 500 / year - DEMO)",
                "source_doc": "mock_trade_licence.pdf",
                "page": 3,
            },
        ],
        "links": [
            {
                "kind": "form",
                "title": "Demo Trade Licence Form T-1",
                "url": "http://host.docker.internal:8090/forms/mock_trade_form.html",
            },
            {
                "kind": "apply",
                "title": "Demo Trade Licence Portal",
                "url": "http://host.docker.internal:8090/trade_licence.html",
            },
        ],
        "pdf_pages": [
            (
                "DEMO CIVIC HANDBOOK - TRADE LICENCE [MOCK]\n"
                "1. Concerned Department and Overview\n"
                "Trade licences for commercial shops, eateries, and small workshops in the "
                "demonstration municipality are handled by the Trade & Health Licensing Section [DEMO] "
                "at Counter 11, Ground Floor, Demo Civic Annex.\n"
                "2. Eligibility (Demo)\n"
                "Any proprietor, partnership, or company operating a commercial premise within municipal "
                "ward limits must hold a valid trade licence before opening.\n"
                "DEMO FOOTER - PAGE 1\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - TRADE LICENCE [MOCK]\n"
                "3. Required Documents (Demo Checklist)\n"
                "- Identity proof document copy of the applicant (Photo ID card)\n"
                "- Premises ownership proof or valid registered rental/lease agreement\n"
                "- Property tax paid receipt copy for the shop premises\n"
                "- Neighbour / building owner No-Objection letter (where applicable)\n"
                "- Passport-size photograph of the proprietor\n"
                "4. Step-by-Step Procedure (Demo)\n"
                "Step 1: Obtain Demo Trade Licence Form T-1 from Counter 11 or download from "
                "http://host.docker.internal:8090/forms/mock_trade_form.html.\n"
                "Step 2: Attach the required document copies and submit at Counter 11.\n"
                "Step 3: Field inspector verifies premises safety and sanitation within 7 working days.\n"
                "Step 4: Collect the approved licence certificate after fee payment.\n"
                "DEMO FOOTER - PAGE 1\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - TRADE LICENCE [MOCK]\n"
                "5. Schedule of Fees (Dummy Demo Values)\n"
                "| Business Type | Demo Fee Code | Demo Amount |\n"
                "| Retail shop | MOCK-FEE-101 | Rs. 250 / year |\n"
                "| Food / restaurant | MOCK-FEE-102 | Rs. 500 / year |\n"
                "| Small workshop | MOCK-FEE-103 | Rs. 400 / year |\n"
                "6. Renewal Note (Demo)\n"
                "Renewals are processed annually at Counter 11 or online via "
                "http://host.docker.internal:8090/trade_licence.html.\n"
                "DEMO FOOTER - PAGE 1\n"
            ),
        ],
        "html": """<!doctype html>
<html lang="en">
<head><title>Demo Trade Licence Portal [MOCK]</title></head>
<body>
  <nav>Demo Header | Home | Login</nav>
  <main>
    <h1>Trade Licence Online Guidance (Dummy Demo Data)</h1>
    <p>Concerned department: Trade &amp; Health Licensing Section [DEMO], Counter 11.</p>
    <p>Official application link: http://host.docker.internal:8090/trade_licence.html</p>
    <p>Download Form T-1: http://host.docker.internal:8090/forms/mock_trade_form.html</p>
    <h2>Required Documents</h2>
    <ul>
      <li>Document: Identity proof copy of applicant</li>
      <li>Document: Rental agreement or ownership deed copy</li>
      <li>Document: Latest property tax paid receipt copy</li>
    </ul>
    <h2>Procedure</h2>
    <p>Submit Form T-1 online or at Counter 11; premises inspection takes 7 working days.</p>
    <h2>Demo Fees</h2>
    <p>Retail shop fee: MOCK-FEE-101 (Rs. 250). Food/restaurant fee: MOCK-FEE-102 (Rs. 500).</p>
  </main>
  <footer>Demo Footer</footer>
</body>
</html>
""",
    },
    "birth_certificate": {
        "label": "Birth certificate",
        "department": "Vital Records & Registration Cell [DEMO]",
        "contact": "Window 21, Demo Civic Bhavan (Mon-Fri 10:00-17:00) [DEMO]",
        "required_slots": [],
        "fees": [
            {
                "description": "Birth certificate standard copy (Demo)",
                "amount_text": "MOCK-FEE-201 (Rs. 20 / copy - DEMO)",
                "source_doc": "mock_birth_certificate.pdf",
                "page": 3,
            },
        ],
        "links": [
            {
                "kind": "apply",
                "title": "Demo Birth Registration Portal",
                "url": "http://host.docker.internal:8090/birth_certificate.html",
            },
        ],
        "pdf_pages": [
            (
                "DEMO CIVIC HANDBOOK - BIRTH CERTIFICATE [MOCK]\n"
                "1. Concerned Department\n"
                "Birth registrations and certificate copies are issued by the Vital Records & "
                "Registration Cell [DEMO] at Window 21, Demo Civic Bhavan.\n"
                "2. Eligibility\n"
                "Parents or legal guardians of a child born within municipal limits may apply.\n"
                "DEMO FOOTER - VITAL\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - BIRTH CERTIFICATE [MOCK]\n"
                "3. Required Documents (Demo Checklist)\n"
                "- Hospital birth notification / discharge summary slip\n"
                "- Identity proof copies of both parents\n"
                "- Permanent address proof document\n"
                "- Marriage certificate copy (if name addition is requested)\n"
                "4. Procedure (Demo)\n"
                "Step 1: Hospital forwards birth report or parent submits Form B-1 at Window 21.\n"
                "Step 2: Registrar verifies hospital record within 5 working days.\n"
                "Step 3: Download certificate at http://host.docker.internal:8090/birth_certificate.html "
                "or collect signed copy from Window 21.\n"
                "DEMO FOOTER - VITAL\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - BIRTH CERTIFICATE [MOCK]\n"
                "5. Fees (Dummy Demo Values)\n"
                "| Request Type | Demo Fee Code | Demo Amount |\n"
                "| Standard copy (within 21 days) | MOCK-FEE-201 | Rs. 20 |\n"
                "| Extra certified copy | MOCK-FEE-202 | Rs. 25 |\n"
                "DEMO FOOTER - VITAL\n"
            ),
        ],
        "html": """<!doctype html>
<html lang="en">
<head><title>Demo Birth Certificate Portal [MOCK]</title></head>
<body>
  <main>
    <h1>Birth Certificate Guidance (Dummy Demo Data)</h1>
    <p>Concerned department: Vital Records &amp; Registration Cell [DEMO], Window 21.</p>
    <p>Required document: Hospital birth notification slip and parents identity proof copies.</p>
    <p>Procedure: Submit Form B-1 at Window 21; verification completes within 5 working days.</p>
    <p>Demo Fee: MOCK-FEE-201 (Rs. 20) per standard copy.</p>
    <p>Portal link: http://host.docker.internal:8090/birth_certificate.html</p>
  </main>
</body>
</html>
""",
    },
    "death_certificate": {
        "label": "Death certificate",
        "department": "Vital Records & Registration Cell [DEMO]",
        "contact": "Window 22, Demo Civic Bhavan (Mon-Fri 10:00-17:00) [DEMO]",
        "required_slots": [],
        "fees": [
            {
                "description": "Death certificate standard copy (Demo)",
                "amount_text": "MOCK-FEE-301 (Rs. 20 / copy - DEMO)",
                "source_doc": "mock_death_certificate.pdf",
                "page": 3,
            },
        ],
        "links": [
            {
                "kind": "apply",
                "title": "Demo Death Registration Portal",
                "url": "http://host.docker.internal:8090/death_certificate.html",
            },
        ],
        "pdf_pages": [
            (
                "DEMO CIVIC HANDBOOK - DEATH CERTIFICATE [MOCK]\n"
                "1. Concerned Department\n"
                "Death registration is handled by the Vital Records & Registration Cell [DEMO] at "
                "Window 22, Demo Civic Bhavan.\n"
                "DEMO FOOTER - VITAL\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - DEATH CERTIFICATE [MOCK]\n"
                "2. Required Documents (Demo Checklist)\n"
                "- Medical certification of cause of death (Form M-4) or crematorium/burial slip\n"
                "- Identity proof copy of the deceased and applicant\n"
                "- Address proof copy of the applicant\n"
                "3. Procedure (Demo)\n"
                "Step 1: Report the event within 21 days at Window 22 with supporting documents.\n"
                "Step 2: Registrar verifies the entry within 5 working days.\n"
                "Step 3: Collect certified copy at Window 22 or via "
                "http://host.docker.internal:8090/death_certificate.html.\n"
                "DEMO FOOTER - VITAL\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - DEATH CERTIFICATE [MOCK]\n"
                "4. Fees (Dummy Demo Values)\n"
                "Verified fee (Demo): Standard copy MOCK-FEE-301 (Rs. 20).\n"
                "DEMO FOOTER - VITAL\n"
            ),
        ],
        "html": """<!doctype html>
<html lang="en">
<head><title>Demo Death Certificate Portal [MOCK]</title></head>
<body>
  <main>
    <h1>Death Certificate Guidance (Dummy Demo Data)</h1>
    <p>Concerned department: Vital Records &amp; Registration Cell [DEMO], Window 22.</p>
    <p>Required document: Medical cause of death form and applicant identity proof.</p>
    <p>Procedure: Submit at Window 22 within 21 days; certificate issued in 5 working days.</p>
    <p>Demo Fee: MOCK-FEE-301 (Rs. 20).</p>
    <p>Portal link: http://host.docker.internal:8090/death_certificate.html</p>
  </main>
</body>
</html>
""",
    },
    "property_tax": {
        "label": "Property tax",
        "department": "Revenue & Property Assessment Wing [DEMO]",
        "contact": "Counter 31, Revenue Block, Demo Civic Office [DEMO]",
        "required_slots": [],
        "fees": [
            {
                "description": "Online receipt processing charge (Demo)",
                "amount_text": "MOCK-FEE-401 (Rs. 15 / receipt - DEMO)",
                "source_doc": "mock_property_tax.pdf",
                "page": 3,
            },
        ],
        "links": [
            {
                "kind": "apply",
                "title": "Demo Property Tax Payment Portal",
                "url": "http://host.docker.internal:8090/property_tax.html",
            },
        ],
        "pdf_pages": [
            (
                "DEMO CIVIC HANDBOOK - PROPERTY TAX [MOCK]\n"
                "1. Concerned Department\n"
                "Self-assessment property tax filings and receipts are managed by the "
                "Revenue & Property Assessment Wing [DEMO] at Counter 31.\n"
                "DEMO FOOTER - REVENUE\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - PROPERTY TAX [MOCK]\n"
                "2. Required Documents (Demo Checklist)\n"
                "- Property Assessment / SAS Folio Number\n"
                "- Previous year property tax receipt copy\n"
                "- Sale deed or Khata extract copy (for new assessments)\n"
                "3. Procedure (Demo)\n"
                "Step 1: Look up your Property Assessment Number on "
                "http://host.docker.internal:8090/property_tax.html.\n"
                "Step 2: Verify built-up area and usage category.\n"
                "Step 3: Pay online or at Counter 31 and download the stamped receipt.\n"
                "DEMO FOOTER - REVENUE\n"
            ),
            (
                "DEMO CIVIC HANDBOOK - PROPERTY TAX [MOCK]\n"
                "4. Fees and Rebate Note (Dummy Demo Values)\n"
                "Verified fee (Demo): Receipt processing charge MOCK-FEE-401 (Rs. 15).\n"
                "DEMO FOOTER - REVENUE\n"
            ),
        ],
        "html": """<!doctype html>
<html lang="en">
<head><title>Demo Property Tax Portal [MOCK]</title></head>
<body>
  <main>
    <h1>Property Tax Guidance (Dummy Demo Data)</h1>
    <p>Concerned department: Revenue &amp; Property Assessment Wing [DEMO], Counter 31.</p>
    <p>Required document: Property Assessment Number and previous year tax receipt copy.</p>
    <p>Procedure: Pay online via http://host.docker.internal:8090/property_tax.html or Counter 31.</p>
    <p>Demo Fee: MOCK-FEE-401 (Rs. 15) receipt processing charge.</p>
  </main>
</body>
</html>
""",
    },
}


def main() -> None:
    pdfs_root = MOCK_ROOT / "pdfs"
    web_root = MOCK_ROOT / "web"
    web_root.mkdir(parents=True, exist_ok=True)
    (web_root / "forms").mkdir(parents=True, exist_ok=True)

    (web_root / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    (web_root / "forms" / "mock_trade_form.html").write_text(
        "<!doctype html><html><body><h1>Demo Trade Form T-1</h1>"
        "<p>Dummy form placeholder for local demonstration only.</p></body></html>\n",
        encoding="utf-8",
    )

    yaml_lines = [
        "# SYNTHETIC DEMO SOURCES FOR LOCAL PRESENTATION ONLY - NOT OFFICIAL MCC DATA",
        "services:",
    ]
    db_records: dict[str, object] = {}

    for key, spec in MOCK_SERVICES.items():
        svc_pdf_dir = pdfs_root / key
        svc_pdf_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = svc_pdf_dir / f"mock_{key}.pdf"

        doc = pymupdf.open()
        pages = list(spec["pdf_pages"])  # type: ignore[call-overload]
        for page_text in pages:
            page = doc.new_page()
            page.insert_text((45, 55), str(page_text), fontsize=10.5)
        doc.save(str(pdf_path))
        doc.close()

        html_path = web_root / f"{key}.html"
        html_path.write_text(str(spec["html"]), encoding="utf-8")

        yaml_lines.extend(
            [
                f"  {key}:",
                f"    label: {spec['label']}",
                f"    department: {spec['department']}",
                f"    required_slots: {json.dumps(spec['required_slots'])}",
                "    pdfs:",
                f"      - pdfs/{key}/mock_{key}.pdf",
                "    web:",
                f"      - url: http://host.docker.internal:8090/{key}.html",
                "        allow: true",
            ]
        )

        db_records[key] = {
            "department": spec["department"],
            "contact": spec["contact"],
            "fees": spec["fees"],
            "links": spec["links"],
        }

    yaml_lines.extend(["allowed_domains:", "  - host.docker.internal", ""])
    (MOCK_ROOT / "sources_mock.yaml").write_text("\n".join(yaml_lines), encoding="utf-8")
    (MOCK_ROOT / "db_records_mock.json").write_text(
        json.dumps(db_records, indent=2), encoding="utf-8"
    )
    print(f"Generated 3-page demo PDFs, HTML pages, and DB records under {MOCK_ROOT}")


if __name__ == "__main__":
    main()
