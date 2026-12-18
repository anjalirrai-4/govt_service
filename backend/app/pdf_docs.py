"""PDF generation and official-form autofilling for MCC civic forms and letters."""

from __future__ import annotations

import html
import io
import re
from datetime import date
from pathlib import Path
from typing import Any

import pymupdf

from app.forms_catalog import (
    FORMS_CATALOG,
    LETTER_SPECS,
    OfficialFormSpec,
)

INK_COLOR = (0.07, 0.14, 0.32)  # Crisp dark civic navy for filled entries


def _esc(val: Any) -> str:
    return html.escape(str(val or "").strip())


def _clean_digits(val: str, max_len: int) -> str:
    return re.sub(r"\D", "", str(val or ""))[:max_len]


def _normalize_dmy(val: str) -> str:
    """Convert YYYY-MM-DD or DD/MM/YYYY or DD-MM-YYYY to 8 digits DDMMYYYY."""
    s = str(val or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
    if m:
        return f"{m.group(3)}{m.group(2)}{m.group(1)}"
    digits = re.sub(r"\D", "", s)
    if len(digits) == 8:
        return digits
    return ""


def _split_name_3(full_name: str) -> tuple[str, str, str]:
    parts = [p for p in str(full_name or "").strip().split() if p]
    if not parts:
        return ("", "", "")
    if len(parts) == 1:
        return (parts[0], "", "")
    if len(parts) == 2:
        return (parts[0], "", parts[1])
    return (parts[0], " ".join(parts[1:-1]), parts[-1])


def _split_address_parts(addr: str) -> tuple[str, str]:
    """Split a free-form address into (house_locality, rest) cleanly."""
    s = str(addr or "").strip()
    if "," in s:
        first, rest = s.split(",", 1)
        return first.strip(), rest.strip()
    return s, ""


def _clear_inner_rect(
    page: pymupdf.Page, rect: tuple[float, float, float, float], pad: float = 1.8
) -> None:
    r = pymupdf.Rect(rect[0] + pad, rect[1] + pad, rect[2] - pad, rect[3] - pad)
    if r.width > 2 and r.height > 2:
        page.draw_rect(r, color=None, fill=(1, 1, 1), overlay=True)


def _draw_centered_text(
    page: pymupdf.Page,
    rect: tuple[float, float, float, float],
    text: str,
    *,
    fontsize: float = 9.5,
    clear_bg: bool = False,
) -> None:
    txt = str(text or "").strip()
    if not txt:
        return
    if clear_bg:
        _clear_inner_rect(page, rect)
    r = pymupdf.Rect(rect[0] + 2, rect[1] + 1.5, rect[2] - 2, rect[3] - 1)
    page.insert_textbox(
        r,
        txt,
        fontsize=fontsize,
        fontname="helv",
        color=INK_COLOR,
        align=pymupdf.TEXT_ALIGN_CENTER,
        overlay=True,
    )


def _draw_left_text(
    page: pymupdf.Page,
    rect: tuple[float, float, float, float],
    text: str,
    *,
    fontsize: float = 8.8,
    clear_bg: bool = False,
) -> None:
    txt = str(text or "").strip()
    if not txt:
        return
    if clear_bg:
        _clear_inner_rect(page, rect, pad=0.8)
    # Use insert_text for single-line clarity without vertical clipping
    baseline_y = rect[1] + min(fontsize + 1.5, (rect[3] - rect[1]) * 0.82)
    max_chars = max(8, int((rect[2] - rect[0] - 4) / (fontsize * 0.50)))
    clipped = txt[:max_chars]
    page.insert_text(
        pymupdf.Point(rect[0] + 2, baseline_y),
        clipped,
        fontsize=fontsize,
        fontname="helv",
        color=INK_COLOR,
        overlay=True,
    )


def _draw_digit_boxes(
    page: pymupdf.Page,
    boxes: list[tuple[float, float, float, float]],
    digits: str,
    *,
    fontsize: float = 10.0,
    clear_bg: bool = True,
) -> None:
    for idx, ch in enumerate(digits[: len(boxes)]):
        if ch == " ":
            continue
        x0, y0, x1, y1 = boxes[idx]
        if clear_bg:
            _clear_inner_rect(page, (x0, y0, x1, y1), pad=1.2)
        cx = (x0 + x1) / 2 - fontsize * 0.28
        cy = (y0 + y1) / 2 + fontsize * 0.34
        page.insert_text(
            pymupdf.Point(cx, cy),
            ch,
            fontsize=fontsize,
            fontname="helv",
            color=INK_COLOR,
            overlay=True,
        )


def _fill_name_boxes(
    page: pymupdf.Page,
    boxes: list[tuple[float, float, float, float]],
    full_name: str,
    *,
    fontsize: float = 8.8,
) -> None:
    """Split a full name into (First, Middle, Last) and render inside 3 boxes."""
    parts = _split_name_3(full_name)
    for box, part in zip(boxes, parts, strict=True):
        if part:
            _draw_centered_text(page, box, part.upper(), fontsize=fontsize, clear_bg=True)


def _grid_boxes(
    x0: float, y0: float, step: float, y1: float, count: int
) -> list[tuple[float, float, float, float]]:
    """Build adjacent uniform boxes along a horizontal row."""
    return [(x0 + i * step, y0, x0 + (i + 1) * step, y1) for i in range(count)]


def _edge_boxes(
    edges: list[float], y0: float, y1: float
) -> list[tuple[float, float, float, float]]:
    """Build horizontal boxes from consecutive column edge x-coordinates."""
    return [(edges[i], y0, edges[i + 1], y1) for i in range(len(edges) - 1)]


_SECTION_TITLES: dict[str, tuple[str, str]] = {
    "general": ("Section A: Application Details", "General Application Details / ಸಾಮಾನ್ಯ ವಿವರಗಳು"),
    "part1": ("Part-1: General Owner & Property Details", "ಭಾಗ-1: ಮಾಲೀಕರು ಮತ್ತು ಆಸ್ತಿ ವಿವರಗಳು"),
    "part2": ("Part-2: Property Classification & Land Details", "ಭಾಗ-2: ಆಸ್ತಿ ವರ್ಗೀಕರಣ ಮತ್ತು ಭೂಮಿ ವಿವರ"),
    "part3": (
        "Part-3: Building & Floor Metrics (for SAS Computation)",
        "ಭಾಗ-3: ಕಟ್ಟಡ ಮತ್ತು ಮಹಡಿ ವಿವರಗಳು",
    ),
    "applicant": ("Section B: Applicant / Proprietor Details", "ವಿಭಾಗ B: ಅರ್ಜಿದಾರರ ವಿವರಗಳು"),
    "business": ("Section C: Business / Trade Category Details", "ವಿಭಾಗ C: ವ್ಯಾಪಾರದ ವಿವರಗಳು"),
    "premises": ("Section D: Premises & Property Tax Details", "ವಿಭಾಗ D: ಅಂಗಡಿ ಸ್ಥಳದ ವಿವರಗಳು"),
    "legal": ("Part-1: Legal Information", "ಭಾಗ-1: ಕಾನೂನು ಮಾಹಿತಿ"),
    "address": ("Address Details", "ವಿಳಾಸ ವಿವರಗಳು"),
    "place": ("Place of Event", "ಘಟನೆಯ ಸ್ಥಳ"),
    "informant": ("Informant Details", "ಮಾಹಿತಿದಾರರ ವಿವರಗಳು"),
    "statistical": ("Part-2: Statistical Information", "ಭಾಗ-2: ಸಾಂಖ್ಯಿಕ ಮಾಹಿತಿ"),
}


def _draw_checkmark(page: pymupdf.Page, rect: tuple[float, float, float, float]) -> None:
    x0, y0, x1, y1 = rect
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    w = min(x1 - x0, y1 - y0) * 0.36
    p1 = pymupdf.Point(cx - w, cy)
    p2 = pymupdf.Point(cx - w * 0.25, cy + w * 0.8)
    p3 = pymupdf.Point(cx + w, cy - w * 0.8)
    page.draw_line(p1, p2, color=INK_COLOR, width=1.6, overlay=True)
    page.draw_line(p2, p3, color=INK_COLOR, width=1.6, overlay=True)


def _story_to_pdf_bytes(html_body: str) -> bytes:
    """Render HTML/CSS to paginated A4 PDF bytes using PyMuPDF Story."""
    buf = io.BytesIO()
    story = pymupdf.Story(html=html_body)
    writer = pymupdf.DocumentWriter(buf)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        writer.end_page()
    writer.close()
    return buf.getvalue()


def _base_pdf_css() -> str:
    return """
    <style>
      body {
        font-family: "Noto Sans Kannada", "DejaVu Sans", Arial, Helvetica, sans-serif;
        font-size: 9pt;
        color: #141c2f;
        line-height: 1.38;
      }
      .sheet-header {
        border: 1.5px solid #16336d;
        border-radius: 4px;
        padding: 8px 11px;
        margin-bottom: 8px;
        background-color: #f4f7fc;
      }
      .corp-title {
        font-size: 12.5pt;
        font-weight: bold;
        color: #102a5c;
        letter-spacing: 0.3px;
        margin: 0;
      }
      .corp-sub {
        font-size: 8.2pt;
        color: #3a4a6b;
        margin: 1px 0 0 0;
      }
      .verified-bar {
        margin-top: 5px;
        padding: 3px 7px;
        border-top: 1px solid #c7d4eb;
        font-size: 7.8pt;
        color: #114b3c;
        background-color: #eaf6f1;
      }
      .verified-tag {
        font-weight: bold;
        color: #0e5a44;
      }
      .form-heading {
        font-size: 11pt;
        font-weight: bold;
        color: #102a5c;
        margin: 6px 0 1px 0;
        text-align: center;
      }
      .form-subheading {
        font-size: 8.2pt;
        color: #475569;
        margin: 0 0 8px 0;
        text-align: center;
      }
      .sec-title {
        background-color: #16336d;
        color: #ffffff;
        font-size: 8.8pt;
        font-weight: bold;
        padding: 4px 8px;
        margin: 8px 0 0 0;
      }
      table.grid {
        width: 100%;
        border-collapse: collapse;
        margin-bottom: 5px;
      }
      table.grid td, table.grid th {
        border: 0.8px solid #94a3b8;
        padding: 4px 7px;
        vertical-align: top;
        font-size: 8.6pt;
      }
      table.grid td.lbl {
        width: 38%;
        font-weight: bold;
        color: #1e293b;
      }
      table.grid td.val {
        width: 62%;
        color: #0f172a;
      }
      .blank-line {
        color: #64748b;
      }
      .checklist {
        border: 0.8px solid #94a3b8;
        padding: 6px 9px;
        background-color: #fcfdff;
        margin-top: 5px;
        break-inside: avoid;
      }
      .checklist p {
        margin: 1.5px 0;
        font-size: 8.4pt;
      }
      .decl-box {
        border: 1px solid #64748b;
        padding: 8px 10px;
        margin-top: 8px;
        background-color: #ffffff;
        break-inside: avoid;
      }
      .sig-row {
        width: 100%;
        border-collapse: collapse;
        margin-top: 10px;
        break-inside: avoid;
      }
      .sig-row td {
        border: none;
        padding: 3px 2px;
        vertical-align: bottom;
        font-size: 8.8pt;
      }
      .sig-box {
        border-top: 1px solid #1e293b;
        padding-top: 3px;
        text-align: center;
        font-weight: bold;
        width: 210px;
      }
      .letter-body p {
        margin: 0 0 6.5px 0;
        text-align: left;
      }
      .footer-note {
        margin-top: 8px;
        font-size: 7.6pt;
        color: #475569;
        border-top: 0.6px dashed #cbd5e1;
        padding-top: 4px;
      }
    </style>
    """


def _civic_header_html(
    *,
    doc_title: str,
    doc_subtitle: str,
    template_ref: str,
    source_url: str,
    badge_label: str = "VERIFIED OFFICIAL DRAFT FORMAT",
    language: str = "en",
) -> str:
    corp = (
        "ಮಂಗಳೂರು ಮಹಾನಗರ ಪಾಲಿಕೆ (MCC)"
        if language == "kn"
        else "MANGALURU CITY CORPORATION (MAHANAGARA PALIKE)"
    )
    addr = (
        "ಎಂ.ಜಿ. ರಸ್ತೆ, ಲಾಲ್‌ಬಾಗ್, ಮಂಗಳೂರು - 575003, ದಕ್ಷಿಣ ಕನ್ನಡ, ಕರ್ನಾಟಕ"
        if language == "kn"
        else "M.G. Road, Lalbagh, Mangaluru - 575003, Dakshina Kannada, Karnataka"
    )
    return f"""
    <div class="sheet-header">
      <p class="corp-title">{_esc(corp)}</p>
      <p class="corp-sub">{_esc(addr)}</p>
      <div class="verified-bar">
        <span class="verified-tag">&#10003; {_esc(badge_label)}</span>
        &nbsp;|&nbsp; Ref: <b>{_esc(template_ref)}</b>
        &nbsp;|&nbsp; Official Source: {_esc(source_url)}
        &nbsp;|&nbsp; <i>Ready to Print &amp; Sign</i>
      </div>
    </div>
    <p class="form-heading">{_esc(doc_title)}</p>
    <p class="form-subheading">{_esc(doc_subtitle)}</p>
    """


# ---------------------------------------------------------------------------
# Coordinate-Accurate Overlay on Real eJanMa Form-1 (Birth Report)
# ---------------------------------------------------------------------------

def _fill_ejanma_form1_pdf(pdf_path: Path, values: dict[str, Any]) -> bytes:
    """Fill official Karnataka eJanMa Form-1 PDF cleanly leaving signature blank."""
    doc = pymupdf.open(str(pdf_path))
    p1 = doc[0]
    p2 = doc[1]

    # 1. Date of Birth (Page 1: exact D D - M M - Y Y Y Y slot coordinates)
    dob_dmy = _normalize_dmy(str(values.get("date_of_birth") or ""))
    if dob_dmy:
        dob_boxes = [
            (331.0, 141.0, 349.5, 157.0),
            (352.0, 141.0, 371.5, 157.0),
            (396.0, 141.0, 415.5, 157.0),
            (418.5, 141.0, 438.0, 157.0),
            (463.0, 141.0, 483.0, 157.0),
            (485.0, 141.0, 505.5, 157.0),
            (508.0, 141.0, 527.5, 157.0),
            (530.0, 141.0, 549.5, 157.0),
        ]
        _draw_digit_boxes(p1, dob_boxes, dob_dmy, fontsize=10.5, clear_bg=True)
        # Also mirror DOB on Page 2 Statistical side (y=267..281)
        p2_dob_x = [
            (208.0, 232.0), (240.0, 264.0),
            (292.0, 316.0), (332.0, 356.0),
            (384.0, 410.0), (420.0, 446.0), (456.0, 482.0), (492.0, 518.0),
        ]
        p2_dob_boxes = [(x0, 267.5, x1, 281.5) for x0, x1 in p2_dob_x]
        _draw_digit_boxes(p2, p2_dob_boxes, dob_dmy, fontsize=9.5, clear_bg=True)

    # 2. Sex (Page 1 & Page 2 checkboxes)
    sex = str(values.get("sex") or "").strip()
    if sex:
        _draw_left_text(p1, (302.0, 166.0, 560.0, 188.0), sex.upper(), fontsize=10.5)
        low_sex = sex.lower()
        if "trans" in low_sex:
            _draw_checkmark(p2, (514.9, 293.8, 529.4, 306.2))
        elif "female" in low_sex:
            _draw_checkmark(p2, (342.5, 295.2, 357.1, 307.6))
        elif "male" in low_sex:
            _draw_checkmark(p2, (235.2, 293.8, 249.7, 306.1))

    # 3. Child's Name & Aadhaar
    _fill_name_boxes(
        p1,
        [
            (294.2, 194.5, 391.2, 241.8),
            (391.2, 194.5, 490.4, 241.6),
            (490.1, 194.8, 587.4, 241.9),
        ],
        str(values.get("child_name") or ""),
        fontsize=9.2,
    )

    aad_x = [
        294.0, 316.0, 342.0, 367.0, 391.0, 414.5, 440.0,
        465.5, 490.0, 513.5, 538.0, 563.0, 587.0,
    ]
    child_aad = _clean_digits(str(values.get("child_aadhaar") or ""), 12)
    if child_aad:
        _draw_digit_boxes(
            p1,
            _edge_boxes(aad_x, 242.0, 267.5),
            child_aad,
            fontsize=9.5,
            clear_bg=False,
        )

    # 4. Father's Name, Aadhaar, Mobile, Email
    _fill_name_boxes(
        p1,
        [
            (294.4, 268.8, 391.9, 296.9),
            (391.9, 268.8, 489.4, 296.9),
            (489.5, 268.8, 586.9, 296.9),
        ],
        str(values.get("father_name") or ""),
        fontsize=9.0,
    )

    father_aad = _clean_digits(str(values.get("father_aadhaar") or ""), 12)
    if father_aad:
        _draw_digit_boxes(
            p1,
            _edge_boxes(aad_x, 297.0, 316.8),
            father_aad,
            fontsize=9.2,
            clear_bg=False,
        )

    mob_edges = [
        294.0, 332.3, 355.0, 376.8, 397.8, 418.6,
        441.0, 462.8, 484.1, 504.0, 526.6, 548.5,
    ]
    f_mob = _clean_digits(str(values.get("father_mobile") or ""), 10)
    if f_mob:
        _draw_digit_boxes(
            p1, _edge_boxes(mob_edges[:11], 318.2, 338.2), f_mob, fontsize=9.2, clear_bg=False
        )
    f_email = str(values.get("father_email") or "").strip()
    if f_email:
        _draw_left_text(p1, (298.0, 340.5, 585.0, 354.0), f_email, fontsize=8.5)

    # 5. Mother's Name, Aadhaar, Mobile, Email
    _fill_name_boxes(
        p1,
        [
            (294.4, 354.6, 391.8, 376.1),
            (391.9, 354.6, 489.4, 376.1),
            (489.5, 354.6, 587.0, 376.1),
        ],
        str(values.get("mother_name") or ""),
        fontsize=8.8,
    )

    mother_aad = _clean_digits(str(values.get("mother_aadhaar") or ""), 12)
    if mother_aad:
        _draw_digit_boxes(
            p1,
            _edge_boxes(aad_x, 376.2, 396.0),
            mother_aad,
            fontsize=9.2,
            clear_bg=False,
        )

    m_mob = _clean_digits(str(values.get("mother_mobile") or ""), 10)
    if m_mob:
        _draw_digit_boxes(
            p1, _edge_boxes(mob_edges[:11], 397.0, 417.5), m_mob, fontsize=9.2, clear_bg=False
        )
    m_email = str(values.get("mother_email") or "").strip()
    if m_email:
        _draw_left_text(p1, (298.0, 419.0, 585.0, 433.5), m_email, fontsize=8.5)

    # 6. Parents' Address at time of birth & 7. Permanent Address
    house_loc = str(values.get("house_no") or "").strip()
    h_no, loc = _split_address_parts(house_loc)
    ward_no = str(values.get("ward_no") or "").strip()
    town = str(values.get("town_village") or "Mangaluru").strip()
    taluk = str(values.get("taluk") or "Mangaluru").strip()
    district = str(values.get("district") or "Dakshina Kannada").strip()
    state = str(values.get("state") or "Karnataka").strip()
    pincode = _clean_digits(str(values.get("pincode") or ""), 6)

    def _fill_addr_block(y_base: float, pin_boxes: list[tuple[float, float, float, float]]) -> None:
        if h_no:
            _draw_left_text(p1, (340.0, y_base + 5.0, 414.0, y_base + 23.0), h_no, fontsize=8.2)
        if loc:
            _draw_left_text(p1, (472.0, y_base + 5.0, 586.0, y_base + 23.0), loc, fontsize=8.2)
        if ward_no:
            _draw_left_text(p1, (476.0, y_base + 27.0, 586.0, y_base + 45.0), ward_no, fontsize=8.2)
        if town:
            _draw_left_text(p1, (438.0, y_base + 46.0, 586.0, y_base + 62.0), town, fontsize=8.4)
        if taluk:
            _draw_left_text(p1, (362.0, y_base + 64.0, 426.0, y_base + 79.0), taluk, fontsize=8.2)
        if district:
            _draw_left_text(
                p1, (486.0, y_base + 64.0, 586.0, y_base + 79.0), district, fontsize=8.0
            )
        if state:
            _draw_left_text(p1, (345.0, y_base + 81.0, 425.0, y_base + 96.0), state, fontsize=8.2)
        if pincode:
            _draw_digit_boxes(p1, pin_boxes, pincode, fontsize=8.8, clear_bg=False)

    pin_6 = [
        (489.0, 515.5, 505.8, 528.7),
        (505.3, 515.5, 522.1, 528.7),
        (521.8, 515.5, 538.6, 528.7),
        (538.0, 515.5, 554.8, 528.7),
        (554.5, 515.5, 571.3, 528.7),
        (570.8, 515.5, 587.6, 528.7),
    ]
    _fill_addr_block(433.0, pin_6)

    perm_same = str(values.get("permanent_address_same") or "Yes").strip().lower() != "no"
    pin_7 = [
        (488.8, 612.2, 505.6, 625.4),
        (505.1, 612.2, 521.9, 625.4),
        (521.6, 612.2, 538.4, 625.4),
        (537.8, 612.2, 554.6, 625.4),
        (554.3, 612.2, 571.1, 625.4),
        (570.6, 612.2, 587.4, 625.4),
    ]
    if perm_same:
        _fill_addr_block(529.0, pin_7)
    else:
        perm_addr = str(values.get("permanent_address") or "").strip()
        if perm_addr:
            _draw_left_text(p1, (342.0, 535.0, 586.0, 608.0), perm_addr, fontsize=8.2)

    # 8. Place of Birth
    pob_type = str(values.get("place_of_birth_type") or "").lower()
    pob_name = str(values.get("place_of_birth_name") or "").strip()
    if "hospital" in pob_type or "institution" in pob_type:
        _draw_checkmark(p1, (376.6, 630.7, 403.1, 644.3))
        _draw_checkmark(p2, (253.9, 319.0, 268.4, 332.4))
        if pob_name:
            _draw_left_text(p1, (500.0, 634.0, 587.0, 650.0), pob_name, fontsize=7.6)
            _draw_left_text(p2, (275.0, 319.0, 560.0, 342.0), pob_name, fontsize=8.0)
    elif "house" in pob_type:
        _draw_checkmark(p1, (369.0, 661.9, 389.6, 678.2))
        _draw_checkmark(p2, (230.3, 347.8, 244.9, 360.2))
    elif "other" in pob_type:
        _draw_checkmark(p1, (557.4, 661.4, 582.1, 677.2))
        _draw_checkmark(p2, (335.3, 349.0, 349.9, 361.6))

    if pob_name:
        _draw_left_text(p1, (492.0, 694.0, 586.0, 710.0), pob_name, fontsize=7.6)
        _draw_left_text(p1, (438.0, 741.0, 586.0, 756.0), town, fontsize=8.2)
        _draw_left_text(p1, (362.0, 755.0, 424.0, 770.0), taluk, fontsize=8.0)
        _draw_left_text(p1, (486.0, 759.0, 586.0, 774.0), district, fontsize=8.0)
        _draw_left_text(p1, (346.0, 770.0, 424.0, 785.0), state, fontsize=8.0)
        if pincode:
            pin_8 = [
                (489.2, 778.1, 506.0, 791.3),
                (505.6, 778.1, 522.4, 791.3),
                (522.1, 778.1, 538.9, 791.3),
                (538.3, 778.1, 555.1, 791.3),
                (554.8, 778.1, 571.6, 791.3),
                (571.1, 778.1, 587.9, 791.3),
            ]
            _draw_digit_boxes(p1, pin_8, pincode, fontsize=8.8, clear_bg=False)

    # 9. Statistical Information (Page 1 right side)
    if town:
        _draw_left_text(p1, (782.0, 191.0, 1130.0, 208.0), town, fontsize=9.0)
    if taluk:
        _draw_left_text(p1, (705.0, 219.0, 920.0, 234.0), taluk, fontsize=9.0)
    if district:
        _draw_left_text(p1, (998.0, 233.0, 1132.0, 246.0), district, fontsize=8.8)
    if state:
        _draw_left_text(p1, (695.0, 246.0, 920.0, 262.0), state, fontsize=9.0)
    if pincode:
        pin_10 = [
            (1004.0, 245.2, 1025.8, 263.6),
            (1025.4, 245.2, 1047.1, 263.6),
            (1047.0, 245.2, 1068.7, 263.6),
            (1068.7, 245.2, 1090.3, 263.6),
            (1090.2, 245.2, 1111.9, 263.6),
            (1111.7, 245.2, 1133.4, 263.6),
        ]
        _draw_digit_boxes(p1, pin_10, pincode, fontsize=9.5, clear_bg=False)

    rel = str(values.get("religion") or "").strip()
    if rel:
        _draw_left_text(p1, (802.0, 315.0, 868.0, 332.0), rel, fontsize=8.8)
        _draw_left_text(p1, (1058.0, 315.0, 1132.0, 332.0), rel, fontsize=8.8)
    if values.get("father_education"):
        _draw_left_text(
            p1, (868.0, 346.0, 1132.0, 362.0), str(values["father_education"]), fontsize=8.8
        )
    if values.get("mother_education"):
        _draw_left_text(
            p1, (868.0, 366.0, 1132.0, 382.0), str(values["mother_education"]), fontsize=8.8
        )
    if values.get("father_occupation"):
        _draw_left_text(
            p1, (815.0, 384.0, 1132.0, 400.0), str(values["father_occupation"]), fontsize=8.8
        )
    if values.get("mother_occupation"):
        _draw_left_text(
            p1, (815.0, 403.0, 1132.0, 419.0), str(values["mother_occupation"]), fontsize=8.8
        )

    del_att = str(values.get("delivery_attention") or "").lower()
    att_boxes = [
        ("private", (1030.9, 554.9, 1051.0, 565.7)),
        ("non-government", (1030.9, 554.9, 1051.0, 565.7)),
        ("government", (1030.9, 541.1, 1051.0, 551.9)),
        ("doctor", (1030.9, 572.2, 1051.0, 583.0)),
        ("traditional", (1030.9, 588.5, 1051.0, 599.3)),
        ("relatives", (1030.8, 604.1, 1050.8, 614.9)),
    ]
    for key, rect in att_boxes:
        if key in del_att:
            _draw_checkmark(p1, rect)
            break

    del_method = str(values.get("delivery_method") or "").lower()
    if "natural" in del_method:
        _draw_checkmark(p1, (704.3, 641.2, 718.4, 653.4))
    elif "caesarean" in del_method:
        _draw_checkmark(p1, (831.4, 641.4, 845.5, 653.6))
    elif "forceps" in del_method or "vacuum" in del_method:
        _draw_checkmark(p1, (1077.7, 642.8, 1091.9, 655.1))

    if values.get("birth_weight_kg"):
        _draw_left_text(
            p1, (900.0, 686.0, 1020.0, 704.0), f"{values['birth_weight_kg']} kg", fontsize=9.0
        )

    # 10. Page 2: Informant Details (Item 9) & Declaration (Signature blank for physical sign!)
    _fill_name_boxes(
        p2,
        [
            (827.2, 130.7, 924.7, 154.2),
            (924.2, 130.4, 1022.3, 154.1),
            (1022.4, 130.6, 1119.8, 154.8),
        ],
        str(values.get("informant_name") or ""),
        fontsize=8.8,
    )

    inf_aad = _clean_digits(str(values.get("informant_aadhaar") or ""), 12)
    if inf_aad:
        aad_fmt = " ".join(inf_aad[i : i + 4] for i in range(0, 12, 4))
        _draw_left_text(p2, (830.0, 159.0, 1115.0, 173.0), aad_fmt, fontsize=9.0)
    inf_mob = _clean_digits(str(values.get("informant_mobile") or ""), 10)
    if inf_mob:
        _draw_left_text(p2, (830.0, 175.0, 1115.0, 190.0), inf_mob, fontsize=9.2)
    inf_email = str(values.get("informant_email") or "").strip()
    if inf_email:
        _draw_left_text(p2, (830.0, 191.5, 1115.0, 206.0), inf_email, fontsize=8.8)

    inf_addr = str(values.get("informant_address") or "").strip()
    if inf_addr:
        ih, iloc = _split_address_parts(inf_addr)
        _draw_left_text(p2, (872.0, 208.0, 960.0, 224.0), ih, fontsize=8.0)
        if iloc:
            _draw_left_text(p2, (1010.0, 208.0, 1120.0, 224.0), iloc, fontsize=8.0)
        _draw_left_text(p2, (968.0, 249.0, 1120.0, 263.0), town, fontsize=8.2)
        _draw_left_text(p2, (894.0, 264.0, 958.0, 276.0), taluk, fontsize=8.0)
        _draw_left_text(p2, (1018.0, 264.0, 1120.0, 276.0), district, fontsize=8.0)
        _draw_left_text(p2, (880.0, 278.0, 956.0, 291.0), state, fontsize=8.0)
        if pincode:
            pin_9 = [
                (1021.4, 278.9, 1038.2, 292.1),
                (1037.8, 278.9, 1054.6, 292.1),
                (1054.2, 278.9, 1071.0, 292.1),
                (1070.4, 278.9, 1087.2, 292.1),
                (1087.0, 278.9, 1103.8, 292.1),
                (1103.3, 278.9, 1120.1, 292.1),
            ]
            _draw_digit_boxes(p2, pin_9, pincode, fontsize=8.8, clear_bg=False)

    # Tick declaration box & set today's date; Signature left blank for user to print & sign!
    _draw_checkmark(p2, (700.3, 294.2, 711.2, 304.0))
    _draw_left_text(
        p2, (675.0, 378.0, 775.0, 392.0), date.today().strftime("%d-%m-%Y"), fontsize=9.0
    )

    out = bytes(doc.tobytes())
    doc.close()
    return out


# ---------------------------------------------------------------------------
# Coordinate-Accurate Overlay on Real eJanMa Form-2 (Death Report)
# ---------------------------------------------------------------------------

def _fill_ejanma_form2_pdf(pdf_path: Path, values: dict[str, Any]) -> bytes:
    """Fill official Karnataka eJanMa Form-2 PDF cleanly leaving signature blank."""
    doc = pymupdf.open(str(pdf_path))
    p1 = doc[0]
    p2 = doc[1]

    # 1. Date of Death (Page 1 top: exact D D - M M - Y Y Y Y slot coordinates)
    dod_dmy = _normalize_dmy(str(values.get("date_of_death") or ""))
    if dod_dmy:
        p1_dod_boxes = [
            (322.0, 156.0, 342.5, 173.0),
            (344.5, 156.0, 364.5, 173.0),
            (388.5, 156.0, 408.5, 173.0),
            (410.5, 156.0, 430.5, 173.0),
            (454.5, 156.0, 474.5, 173.0),
            (476.5, 156.0, 496.5, 173.0),
            (498.5, 156.0, 518.5, 173.0),
            (520.5, 156.0, 540.5, 173.0),
        ]
        _draw_digit_boxes(p1, p1_dod_boxes, dod_dmy, fontsize=10.0, clear_bg=True)
        # Mirror on Page 2 Statistical side (y=284.5..302.2)
        p2_dod_boxes = [(287.2, 284.5, 308.0, 302.2), (307.8, 284.5, 328.6, 302.2),
                        (349.1, 284.5, 369.8, 302.2), (369.7, 284.5, 390.5, 302.2),
                        (410.8, 284.5, 431.5, 302.2), (431.4, 284.5, 452.2, 302.2),
                        (452.0, 284.5, 472.8, 302.2), (472.6, 284.5, 493.3, 302.2)]
        _draw_digit_boxes(p2, p2_dod_boxes, dod_dmy, fontsize=9.5, clear_bg=True)

    # 2. Deceased Name, Aadhaar, DOB, Age
    _fill_name_boxes(
        p1,
        [
            (295.7, 175.9, 394.0, 209.4),
            (393.6, 176.3, 491.9, 209.4),
            (491.4, 176.5, 585.5, 209.4),
        ],
        str(values.get("deceased_name") or ""),
        fontsize=9.0,
    )

    dec_aad = _clean_digits(str(values.get("deceased_aadhaar") or ""), 12)
    if dec_aad:
        _draw_digit_boxes(
            p1, _grid_boxes(325.3, 209.4, 18.9, 229.2, 12), dec_aad, fontsize=9.2, clear_bg=False
        )

    dec_dob = _normalize_dmy(str(values.get("deceased_dob") or ""))
    if dec_dob:
        dob_2_boxes = [
            (349.0 + idx * 18.9, 231.0, 349.0 + (idx + 1) * 18.9, 250.8)
            for idx in (0, 1, 3, 4, 6, 7, 8, 9)
        ]
        _draw_digit_boxes(p1, dob_2_boxes, dec_dob, fontsize=9.0, clear_bg=True)

    if values.get("deceased_age"):
        _draw_left_text(
            p1, (300.0, 255.0, 480.0, 274.0), str(values["deceased_age"]), fontsize=9.5
        )

    # 3. Sex
    sex = str(values.get("sex") or "").strip()
    if sex:
        _draw_left_text(p1, (300.0, 284.0, 560.0, 306.0), sex.upper(), fontsize=10.0)
        low_sex = sex.lower()
        if "trans" in low_sex:
            _draw_checkmark(p2, (521.5, 307.3, 539.9, 319.3))
        elif "female" in low_sex:
            _draw_checkmark(p2, (346.9, 306.6, 365.3, 318.6))
        elif "male" in low_sex:
            _draw_checkmark(p2, (239.8, 306.6, 258.0, 318.6))

    # 4. Mother's Name
    _fill_name_boxes(
        p1,
        [(295.7, 314.9, 391.6, 346.2), (391.6, 315.2, 491.4, 346.2), (491.4, 315.2, 585.5, 346.2)],
        str(values.get("mother_name") or ""),
    )

    # 5. Father's Name
    _fill_name_boxes(
        p1,
        [(295.4, 403.4, 394.2, 436.9), (393.6, 403.4, 491.4, 436.9), (491.4, 403.8, 585.5, 436.9)],
        str(values.get("father_name") or ""),
    )

    # 6. Spouse Name
    _fill_name_boxes(
        p1,
        [(295.4, 498.0, 394.0, 532.0), (394.0, 498.0, 491.4, 532.0), (491.4, 498.0, 585.5, 532.0)],
        str(values.get("spouse_name") or ""),
    )

    # 7 & 8. Addresses
    h_no, loc = _split_address_parts(str(values.get("house_no") or ""))
    ward_no = str(values.get("ward_no") or "").strip()
    town = str(values.get("town_village") or "Mangaluru").strip()
    taluk = str(values.get("taluk") or "Mangaluru").strip()
    district = str(values.get("district") or "Dakshina Kannada").strip()
    state = str(values.get("state") or "Karnataka").strip()
    pincode = _clean_digits(str(values.get("pincode") or ""), 6)

    def _fill_d_addr(y_top: float, pin_y0: float, pin_y1: float) -> None:
        if h_no:
            _draw_left_text(p1, (345.0, y_top - 1.0, 430.0, y_top + 12.0), h_no, fontsize=7.8)
        if loc:
            _draw_left_text(p1, (485.0, y_top - 1.0, 585.0, y_top + 12.0), loc, fontsize=7.8)
        if ward_no:
            _draw_left_text(p1, (515.0, y_top + 11.0, 585.0, y_top + 24.0), ward_no, fontsize=7.6)
        if town:
            _draw_left_text(p1, (430.0, y_top + 28.0, 585.0, y_top + 42.0), town, fontsize=8.0)
        if taluk:
            _draw_left_text(p1, (358.0, y_top + 38.0, 415.0, y_top + 50.0), taluk, fontsize=7.8)
        if district:
            _draw_left_text(p1, (465.0, y_top + 38.0, 585.0, y_top + 50.0), district, fontsize=7.8)
        if state:
            _draw_left_text(p1, (350.0, y_top + 48.0, 420.0, y_top + 61.0), state, fontsize=7.8)
        if pincode:
            pboxes = [(472.8 + i * 15.9, pin_y0, 472.8 + (i + 1) * 15.9, pin_y1) for i in range(6)]
            _draw_digit_boxes(p1, pboxes, pincode, fontsize=8.4, clear_bg=False)

    _fill_d_addr(645.0, 700.0, 712.4)
    if str(values.get("permanent_address_same") or "Yes").strip().lower() != "no":
        _fill_d_addr(718.0, 771.6, 783.0)

    # Statistical side (Page 1 right)
    if town:
        _draw_left_text(p1, (775.0, 229.0, 1080.0, 243.0), town, fontsize=8.6)
    if taluk:
        _draw_left_text(p1, (692.0, 244.0, 860.0, 258.0), taluk, fontsize=8.6)
    if district:
        _draw_left_text(p1, (938.0, 244.0, 1100.0, 258.0), district, fontsize=8.6)
    if state:
        _draw_left_text(p1, (682.0, 260.0, 860.0, 274.0), state, fontsize=8.6)
    if pincode:
        p1_stat_pin = [(932.3 + i * 20.8, 270.4, 932.3 + (i + 1) * 20.8, 285.2) for i in range(6)]
        _draw_digit_boxes(p1, p1_stat_pin, pincode, fontsize=9.2, clear_bg=False)

    if values.get("religion"):
        _draw_left_text(p1, (710.0, 296.0, 920.0, 312.0), str(values["religion"]), fontsize=9.0)
    if values.get("occupation"):
        _draw_left_text(p1, (825.0, 368.0, 1110.0, 384.0), str(values["occupation"]), fontsize=8.8)

    med_att = str(values.get("medical_attention") or "").lower()
    if "institutional" in med_att:
        _draw_checkmark(p1, (1027.2, 409.2, 1048.1, 422.8))
    elif "other" in med_att:
        _draw_checkmark(p1, (1027.2, 425.3, 1048.1, 438.0))
    elif "no medical" in med_att:
        _draw_checkmark(p1, (1027.2, 440.5, 1048.1, 453.0))

    med_cert = str(values.get("medically_certified") or "").lower()
    if med_cert == "yes":
        _draw_checkmark(p1, (736.7, 490.6, 753.0, 500.9))
    elif med_cert == "no":
        _draw_checkmark(p1, (806.5, 490.6, 822.8, 500.9))

    if values.get("cause_of_death"):
        _draw_left_text(
            p1, (875.0, 526.0, 1125.0, 544.0), str(values["cause_of_death"]), fontsize=8.8
        )

    # 9. Page 2: Place of Death
    pod_type = str(values.get("place_of_death_type") or "").lower()
    pod_name = str(values.get("place_of_death_name") or "").strip()
    if "hospital" in pod_type or "institution" in pod_type:
        _draw_checkmark(p2, (966.0, 140.0, 989.0, 154.7))
        _draw_checkmark(p2, (355.7, 325.3, 373.9, 337.3))
        if pod_name:
            _draw_left_text(p2, (1052.0, 140.0, 1132.0, 155.0), pod_name, fontsize=7.6)
            _draw_left_text(p2, (465.0, 325.0, 575.0, 342.0), pod_name, fontsize=8.0)
    elif "house" in pod_type:
        _draw_checkmark(p2, (909.1, 166.6, 932.2, 181.2))
        _draw_checkmark(p2, (205.2, 346.2, 223.4, 358.2))
    elif "other" in pod_type:
        _draw_checkmark(p2, (1028.6, 165.8, 1051.7, 180.5))
        _draw_checkmark(p2, (342.7, 345.5, 361.0, 357.5))

    if pod_name:
        if "hospital" not in pod_type and "institution" not in pod_type:
            _draw_left_text(p2, (950.0, 194.0, 1130.0, 208.0), pod_name, fontsize=7.6)
        _draw_left_text(p2, (992.0, 229.0, 1130.0, 242.0), town, fontsize=7.8)
        _draw_left_text(p2, (922.0, 242.0, 1015.0, 255.0), taluk, fontsize=7.8)
        _draw_left_text(p2, (1076.0, 234.0, 1130.0, 247.0), district, fontsize=7.4)
        _draw_left_text(p2, (900.0, 255.0, 956.0, 267.0), state, fontsize=7.8)
        if pincode:
            _draw_digit_boxes(
                p2,
                _grid_boxes(1012.9, 246.6, 18.8, 263.5, 6),
                pincode,
                fontsize=8.6,
                clear_bg=False,
            )

    # 10. Page 2: Informant Details
    _fill_name_boxes(
        p2,
        [
            (842.0, 267.6, 937.6, 299.6),
            (937.6, 267.6, 1035.2, 299.6),
            (1034.6, 268.0, 1130.0, 299.6),
        ],
        str(values.get("informant_name") or ""),
    )

    inf_aad = _clean_digits(str(values.get("informant_aadhaar") or ""), 12)
    if inf_aad:
        _draw_digit_boxes(
            p2, _grid_boxes(870.0, 299.6, 18.7, 322.8, 12), inf_aad, fontsize=8.8, clear_bg=False
        )
    inf_mob = _clean_digits(str(values.get("informant_mobile") or ""), 10)
    if inf_mob:
        _draw_digit_boxes(
            p2, _grid_boxes(893.4, 323.4, 18.7, 342.5, 10), inf_mob, fontsize=8.8, clear_bg=False
        )
    inf_email = str(values.get("informant_email") or "").strip()
    if inf_email:
        _draw_left_text(p2, (845.0, 343.5, 1128.0, 360.0), inf_email, fontsize=8.8)

    inf_addr = str(values.get("informant_address") or "").strip()
    if inf_addr:
        ih, iloc = _split_address_parts(inf_addr)
        _draw_left_text(p2, (945.0, 369.0, 995.0, 384.0), ih, fontsize=7.8)
        if iloc:
            _draw_left_text(p2, (1035.0, 369.0, 1128.0, 384.0), iloc, fontsize=7.8)
        _draw_left_text(p2, (988.0, 402.0, 1128.0, 415.0), town, fontsize=8.0)
        _draw_left_text(p2, (908.0, 414.5, 1005.0, 428.0), taluk, fontsize=8.0)
        _draw_left_text(p2, (1010.0, 427.5, 1128.0, 441.0), district, fontsize=8.0)
        _draw_left_text(p2, (892.0, 440.5, 960.0, 454.0), state, fontsize=8.0)
        if pincode:
            _draw_digit_boxes(
                p2,
                _grid_boxes(1012.9, 443.6, 18.8, 460.7, 6),
                pincode,
                fontsize=8.6,
                clear_bg=False,
            )

    # Tick Declaration checkbox & set Date; leave Informant Signature blank for print & sign!
    _draw_checkmark(p2, (725.5, 464.2, 739.8, 475.4))
    _draw_left_text(
        p2, (675.0, 601.0, 775.0, 616.0), date.today().strftime("%d-%m-%Y"), fontsize=9.0
    )

    out = bytes(doc.tobytes())
    doc.close()
    return out


# ---------------------------------------------------------------------------
# Verified Official-Style Draft Form PDFs (Fallback / SAS / Trade Licence)
# ---------------------------------------------------------------------------

def _render_verified_form_pdf(
    spec: OfficialFormSpec,
    values: dict[str, Any],
    *,
    language: str = "en",
) -> bytes:
    """Render an official-style verified MCC draft form PDF ready for print & signature."""
    is_kn = language == "kn"
    title = spec.title_kn if is_kn else spec.title
    subtitle = spec.subtitle_kn if is_kn else spec.subtitle
    header = _civic_header_html(
        doc_title=title,
        doc_subtitle=subtitle,
        template_ref=spec.template_ref,
        source_url=spec.source_url,
        badge_label="VERIFIED OFFICIAL DRAFT FORM" if not is_kn else "ಪರಿಶೀಲಿಸಿದ ಅಧಿಕೃತ ಅರ್ಜಿ ನಮೂನೆ",
        language=language,
    )

    grouped: dict[str, list[tuple[str, str]]] = {}
    blank_html = '<span class="blank-line">____________________________</span>'
    for f in spec.fields:
        raw_val = str(values.get(f.key) or "").strip()
        disp_val = _esc(raw_val) if raw_val else blank_html
        lbl = f.label_kn if is_kn else f.label
        grouped.setdefault(f.section, []).append((_esc(lbl), disp_val))

    sections_html: list[str] = []
    for sec_key, rows in grouped.items():
        pair = _SECTION_TITLES.get(sec_key)
        sec_hdr = pair[1 if is_kn else 0] if pair else sec_key.title()
        tr_html = "".join(
            f"<tr><td class='lbl'>{lbl}</td><td class='val'>{val}</td></tr>"
            for lbl, val in rows
        )
        sections_html.append(
            f"<div class='sec-title'>{_esc(sec_hdr)}</div><table class='grid'>{tr_html}</table>"
        )

    enclosures_html = ""
    if spec.enclosures:
        items = "".join(f"<p>&#9744; &nbsp;{_esc(enc)}</p>" for enc in spec.enclosures)
        enc_hdr = "Required Enclosures Checklist" if not is_kn else "ಲಗತ್ತಿಸಬೇಕಾದ ದಾಖಲೆಗಳ ಪಟ್ಟಿ"
        enclosures_html = (
            f"<div class='sec-title'>{enc_hdr}</div><div class='checklist'>{items}</div>"
        )

    decl_hdr = "Declaration &amp; Verification" if not is_kn else "ಘೋಷಣೆ ಮತ್ತು ದೃಢೀಕರಣ"
    decl_body = (
        "I hereby declare that the particulars furnished above are true, complete, and correct "
        "to the best of my knowledge and belief. I undertake to abide by the rules and bylaws of "
        "the Mangaluru City Corporation and submit original supporting documents for verification "
        "when required."
        if not is_kn
        else (
            "ಮೇಲೆ ನೀಡಿರುವ ಎಲ್ಲಾ ವಿವರಗಳು ನನ್ನ ತಿಳುವಳಿಕೆ ಮತ್ತು ನಂಬಿಕೆಯಂತೆ ಸತ್ಯವಾಗಿವೆ ಎಂದು "
            "ಈ ಮೂಲಕ ಘೋಷಿಸುತ್ತೇನೆ."
        )
    )
    sig_label = "Signature of the Applicant" if not is_kn else "ಅರ್ಜಿದಾರರ ಸಹಿ"
    today_str = date.today().strftime("%d-%m-%Y")
    applicant_print = _esc(
        values.get("owner_name")
        or values.get("applicant_name")
        or values.get("informant_name")
        or "____________________"
    )

    body = f"""
    <html><head>{_base_pdf_css()}</head>
    <body>
      {header}
      {"".join(sections_html)}
      {enclosures_html}
      <div class="decl-box">
        <p style="margin:0 0 4px 0; font-weight:bold;">{decl_hdr}</p>
        <p style="margin:0; font-size:8.6pt;">{decl_body}</p>
        <table class="sig-row">
          <tr>
            <td style="width:55%;">
              <b>Place:</b> Mangaluru<br/>
              <b>Date:</b> {today_str}
            </td>
            <td style="width:45%; text-align:center;">
              <div style="height:34px;"></div>
              <div class="sig-box">{sig_label}</div>
              <div style="font-size:8.4pt; color:#334155; margin-top:2px;">
                Name: {applicant_print}
              </div>
            </td>
          </tr>
        </table>
      </div>
      <div class="footer-note">
        Submission Office: Mangaluru City Corporation Head Office, M.G. Road, Lalbagh,
        Mangaluru - 575003 (Mon-Fri 10:00 AM - 5:00 PM) &nbsp;|&nbsp;
        Generated as a Print-and-Sign Verified Draft.
      </div>
    </body></html>
    """
    return _story_to_pdf_bytes(body)


def get_blank_form_pdf(
    form_id: str, data_dir: str | Path, *, language: str = "en"
) -> tuple[bytes, str]:
    """Return (pdf_bytes, filename) for a blank official form."""
    spec = FORMS_CATALOG.get(form_id)
    if spec is None:
        raise KeyError(f"Unknown form_id: {form_id}")
    if spec.static_filename:
        p = Path(data_dir) / "forms" / spec.static_filename
        if p.is_file():
            return p.read_bytes(), f"{form_id}_official_blank.pdf"
    return _render_verified_form_pdf(spec, {}, language=language), f"{form_id}_verified_blank.pdf"


def fill_official_form_pdf(
    form_id: str,
    values: dict[str, Any],
    data_dir: str | Path,
    *,
    language: str = "en",
) -> tuple[bytes, str]:
    """Autofill an official form (overlaying actual govt PDF) and return (pdf_bytes, filename)."""
    spec = FORMS_CATALOG.get(form_id)
    if spec is None:
        raise KeyError(f"Unknown form_id: {form_id}")
    if spec.static_filename:
        p = Path(data_dir) / "forms" / spec.static_filename
        if p.is_file():
            if form_id == "birth_form_1":
                return _fill_ejanma_form1_pdf(p, values), f"{form_id}_filled_draft.pdf"
            if form_id == "death_form_2":
                return _fill_ejanma_form2_pdf(p, values), f"{form_id}_filled_draft.pdf"
            return p.read_bytes(), f"{form_id}_official.pdf"
    return _render_verified_form_pdf(spec, values, language=language), f"{form_id}_filled_draft.pdf"


# ---------------------------------------------------------------------------
# Formal MCC Application Letter Draft & Print-Ready PDF
# ---------------------------------------------------------------------------

def format_letter_text_deterministic(
    *,
    full_name: str,
    address: str,
    phone: str = "",
    email: str = "",
    place: str = "Mangaluru",
    letter_date: str = "",
    service_key: str = "general",
    reason: str = "",
    extra_details: dict[str, Any] | None = None,
    language: str = "en",
) -> str:
    """Build an accurate, complete, formal MCC application letter (no placeholders)."""
    spec = LETTER_SPECS.get(service_key, LETTER_SPECS["general"])
    details = {k: str(v).strip() for k, v in (extra_details or {}).items() if str(v).strip()}
    dt = letter_date.strip() or date.today().strftime("%d-%m-%Y")
    req_type = details.get("request_type") or spec.request_types[0]

    detail_lines: list[str] = []
    for f in spec.fields:
        if f.key == "request_type":
            continue
        val = details.get(f.key)
        if val:
            lbl = f.label_kn if language == "kn" else f.label
            detail_lines.append(f"- {lbl}: {val}")
    known_keys = {f.key for f in spec.fields}
    for k, v in details.items():
        if k not in known_keys and v:
            detail_lines.append(f"- {k.replace('_', ' ').title()}: {v}")

    if language == "kn":
        contact_line = f"ಮೊಬೈಲ್: {phone}" if phone else ""
        if email:
            contact_line += f" | ಇ-ಮೇಲ್: {email}" if contact_line else f"ಇ-ಮೇಲ್: {email}"
        details_block = "\n".join(detail_lines)
        encl_block = "\n".join(f"{i}. {e}" for i, e in enumerate(spec.enclosures, 1))
        parts = [
            "ಇವರಿಂದ,",
            full_name,
            address,
            contact_line,
            "",
            f"ದಿನಾಂಕ: {dt}",
            f"ಸ್ಥಳ: {place or 'ಮಂಗಳೂರು'}",
            "",
            "ಇವರಿಗೆ,",
            spec.recipient_title + ",",
            spec.recipient_address,
            "",
            f"ವಿಷಯ: {spec.label_kn} — {req_type} ಕುರಿತು ಮನವಿ.",
            "",
            "ಮಾನ್ಯರೇ,",
            "",
            f"ಮೇಲ್ಕಂಡ ವಿಷಯಕ್ಕೆ ಸಂಬಂಧಿಸಿದಂತೆ, ನಾನು {full_name}, {address} ನಿವಾಸಿಯಾಗಿದ್ದು, "
            f"{spec.label_kn} ({req_type}) ಸೇವೆಗೆ ಸಂಬಂಧಿಸಿದಂತೆ ಈ ಮೂಲಕ ಗೌರವಪೂರ್ವಕವಾಗಿ ಅರ್ಜಿ ಸಲ್ಲಿಸುತ್ತಿದ್ದೇನೆ.",
            "",
            f"ವಿವರಗಳು / ಕಾರಣ: {reason}" if reason else "",
            "",
            ("ಸಂಬಂಧಿತ ಮಾಹಿತಿ:\n" + details_block) if details_block else "",
            "",
            "ದಯವಿಟ್ಟು ನನ್ನ ಅರ್ಜಿಯನ್ನು ಪರಿಶೀಲಿಸಿ ಅಗತ್ಯ ಕ್ರಮ ಕೈಗೊಳ್ಳಬೇಕೆಂದು ವಿನಂತಿಸುತ್ತೇನೆ. "
            "ಅಗತ್ಯ ದಾಖಲೆಗಳ ಪ್ರತಿಗಳನ್ನು ಈ ಅರ್ಜಿಯೊಂದಿಗೆ ಲಗತ್ತಿಸಿದ್ದೇನೆ.",
            "",
            "ಲಗತ್ತುಗಳು (Enclosures):",
            encl_block,
            "",
            "ವಂದನೆಗಳೊಂದಿಗೆ,",
            "",
            "ತಮ್ಮ ವಿಶ್ವಾಸಿ,",
            "",
            f"({full_name})",
        ]
        return "\n".join(p for p in parts if p is not None).strip()

    contact_parts = []
    if phone:
        contact_parts.append(f"Mobile: {phone}")
    if email:
        contact_parts.append(f"Email: {email}")
    contact_str = " | ".join(contact_parts)

    details_block = "\n".join(detail_lines)
    encl_block = "\n".join(f"{i}. {e}" for i, e in enumerate(spec.enclosures, 1))

    lines = [
        "From,",
        full_name,
        address,
    ]
    if contact_str:
        lines.append(contact_str)
    lines.extend([
        "",
        f"Date: {dt}",
        f"Place: {place or 'Mangaluru'}",
        "",
        "To,",
        f"{spec.recipient_title},",
        spec.recipient_address,
        "",
        f"Subject: {req_type} ({spec.label}) — Request for Necessary Action.",
        "",
        "Respected Sir / Madam,",
        "",
        f"I, {full_name}, residing at {address}, respectfully submit this application regarding "
        f"{req_type} under {spec.label} services of the Mangaluru City Corporation.",
        "",
    ])
    if reason:
        lines.extend([reason.strip(), ""])
    if details_block:
        lines.extend(["Particulars of Application:", details_block, ""])
    lines.extend([
        "I kindly request your good office to verify the submitted details and process my request "
        "at the earliest. Self-attested copies of the required supporting documents are enclosed.",
        "",
        "Enclosures:",
        encl_block,
        "",
        "Thanking you,",
        "",
        "Yours faithfully,",
        "",
        "(Signature of the Applicant)",
        f"Name: {full_name}",
    ])
    return "\n".join(lines)


def generate_letter_pdf(
    *,
    full_name: str,
    address: str,
    phone: str = "",
    email: str = "",
    place: str = "Mangaluru",
    letter_date: str = "",
    service_key: str = "general",
    reason: str = "",
    extra_details: dict[str, Any] | None = None,
    letter_text: str = "",
    language: str = "en",
) -> tuple[bytes, str]:
    """Generate a print-ready A4 PDF of the MCC application letter on verified draft paper."""
    spec = LETTER_SPECS.get(service_key, LETTER_SPECS["general"])
    is_kn = language == "kn"
    dt = letter_date.strip() or date.today().strftime("%d-%m-%Y")
    pl = place.strip() or "Mangaluru"
    details = {k: str(v).strip() for k, v in (extra_details or {}).items() if str(v).strip()}
    req_type = details.get("request_type") or spec.request_types[0]

    header = _civic_header_html(
        doc_title=(
            f"{spec.label_kn} — ಅಧಿಕೃತ ಅರ್ಜಿ ಪತ್ರ ಕರಡು"
            if is_kn
            else f"OFFICIAL APPLICATION LETTER DRAFT — {spec.label.upper()}"
        ),
        doc_subtitle=(
            "ಮುದ್ರಣ ಮತ್ತು ಸಹಿಗೆ ಸಿದ್ಧವಿರುವ ಪರಿಶೀಲಿಸಿದ ಅರ್ಜಿ ಪತ್ರ"
            if is_kn
            else "Formal Citizen Correspondence Draft Paper — Ready for Print & Applicant Signature"
        ),
        template_ref=spec.template_ref,
        source_url="https://mccportal.in",
        badge_label="VERIFIED MCC DRAFT PAPER" if not is_kn else "ಪರಿಶೀಲಿಸಿದ MCC ಕರಡು ಪತ್ರ",
        language=language,
    )

    # Render structured official letter paper, or parse custom edited letter_text cleanly
    if letter_text.strip():
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", letter_text.strip()) if p.strip()]
        # Strip trailing signature placeholder lines; rendered in formal signature block below
        cleaned_paras: list[str] = []
        for p in paragraphs:
            low_p = p.lower()
            if (
                "(signature of the applicant)" in low_p
                or "yours faithfully" in low_p
                or "ತಮ್ಮ ವಿಶ್ವಾಸಿ" in p
            ):
                continue
            cleaned_paras.append(p)
        body_html = "".join(
            "<p>" + "<br/>".join(_esc(line) for line in p.splitlines()) + "</p>"
            for p in cleaned_paras
        )
    else:
        det_rows = ""
        for f in spec.fields:
            if f.key == "request_type":
                continue
            v = details.get(f.key)
            if v:
                lbl = f.label_kn if is_kn else f.label
                det_rows += (
                    f"<tr><td class='lbl'>{_esc(lbl)}</td><td class='val'>{_esc(v)}</td></tr>"
                )
        det_table = (
            f"<table class='grid' style='margin:8px 0;'>{det_rows}</table>" if det_rows else ""
        )
        encl_items = "".join(f"<p>&#9744; &nbsp;{_esc(e)}</p>" for e in spec.enclosures)
        contact_line = " | ".join(
            p
            for p in [f"Mobile: {phone}" if phone else "", f"Email: {email}" if email else ""]
            if p
        )
        if is_kn:
            body_html = f"""
            <table style="width:100%; border-collapse:collapse; margin-bottom:10px;">
              <tr>
                <td style="width:62%; vertical-align:top;">
                  <b>ಇವರಿಂದ:</b><br/>
                  {_esc(full_name)}<br/>
                  {_esc(address)}<br/>
                  {_esc(contact_line)}
                </td>
                <td style="width:38%; vertical-align:top; text-align:right;">
                  <b>ದಿನಾಂಕ:</b> {_esc(dt)}<br/>
                  <b>ಸ್ಥಳ:</b> {_esc(pl)}
                </td>
              </tr>
            </table>
            <p>
              <b>ಇವರಿಗೆ,</b><br/>
              {_esc(spec.recipient_title)},<br/>
              {"<br/>".join(_esc(ln) for ln in spec.recipient_address.splitlines())}
            </p>
            <p style="background-color:#f4f7fc; border-left:3px solid #16336d; padding:5px 8px;">
              <b>ವಿಷಯ:</b> {_esc(spec.label_kn)} — {_esc(req_type)} ಕುರಿತು ಮನವಿ.
            </p>
            <p><b>ಮಾನ್ಯರೇ,</b></p>
            <p>
              ಮೇಲ್ಕಂಡ ವಿಷಯಕ್ಕೆ ಸಂಬಂಧಿಸಿದಂತೆ, ನಾನು <b>{_esc(full_name)}</b>, {_esc(address)} ನಿವಾಸಿ,
              ಮಂಗಳೂರು ಮಹಾನಗರ ಪಾಲಿಕೆಯ {_esc(spec.label_kn)} ಸೇವೆಯಡಿ <b>{_esc(req_type)}</b> ಕುರಿತು
              ಗೌರವಪೂರ್ವಕವಾಗಿ ಮನವಿ ಸಲ್ಲಿಸುತ್ತಿದ್ದೇನೆ.
            </p>
            {f"<p>{_esc(reason)}</p>" if reason.strip() else ""}
            {det_table}
            <p>
              ದಯವಿಟ್ಟು ಮೇಲಿನ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ ನನ್ನ ಅರ್ಜಿಯನ್ನು ಶೀಘ್ರದಲ್ಲಿ ಪ್ರಕ್ರಿಯೆಗೊಳಿಸಬೇಕೆಂದು
              ವಿನಂತಿಸುತ್ತೇನೆ. ಅಗತ್ಯ ದಾಖಲೆಗಳ ಪ್ರತಿಗಳನ್ನು ಲಗತ್ತಿಸಿದ್ದೇನೆ.
            </p>
            <div class="checklist">
              <p style="font-weight:bold; margin-bottom:3px;">ಲಗತ್ತುಗಳು (Enclosures):</p>
              {encl_items}
            </div>
            <p style="margin-top:8px;">ವಂದನೆಗಳೊಂದಿಗೆ,</p>
            """
        else:
            body_html = f"""
            <table style="width:100%; border-collapse:collapse; margin-bottom:10px;">
              <tr>
                <td style="width:62%; vertical-align:top;">
                  <b>From:</b><br/>
                  {_esc(full_name)}<br/>
                  {_esc(address)}<br/>
                  {_esc(contact_line)}
                </td>
                <td style="width:38%; vertical-align:top; text-align:right;">
                  <b>Date:</b> {_esc(dt)}<br/>
                  <b>Place:</b> {_esc(pl)}
                </td>
              </tr>
            </table>
            <p>
              <b>To,</b><br/>
              {_esc(spec.recipient_title)},<br/>
              {"<br/>".join(_esc(ln) for ln in spec.recipient_address.splitlines())}
            </p>
            <p style="background-color:#f4f7fc; border-left:3px solid #16336d; padding:5px 8px;">
              <b>Subject:</b> {_esc(req_type)} ({_esc(spec.label)}) — Request for Action.
            </p>
            <p><b>Respected Sir / Madam,</b></p>
            <p>
              I, <b>{_esc(full_name)}</b>, residing at {_esc(address)}, respectfully submit this
              application regarding <b>{_esc(req_type)}</b> under {_esc(spec.label)} services of the
              Mangaluru City Corporation.
            </p>
            {f"<p>{_esc(reason)}</p>" if reason.strip() else ""}
            {det_table}
            <p>
              I kindly request your good office to verify the above particulars and process my
              application early. Self-attested copies of required documents are enclosed herewith.
            </p>
            <div class="checklist">
              <p style="font-weight:bold; margin-bottom:3px;">
                Enclosures (Tick attached documents):
              </p>
              {encl_items}
            </div>
            <p style="margin-top:8px;">Thanking you,</p>
            """

    sig_title = "Yours faithfully," if not is_kn else "ತಮ್ಮ ವಿಶ್ವಾಸಿ,"
    sig_caption = "Signature of the Applicant" if not is_kn else "ಅರ್ಜಿದಾರರ ಸಹಿ"
    html_doc = f"""
    <html><head>{_base_pdf_css()}</head>
    <body>
      {header}
      <div class="letter-body">
        {body_html}
      </div>
      <table class="sig-row">
        <tr>
          <td style="width:55%;">
            <b>Place:</b> {_esc(pl)}<br/>
            <b>Date:</b> {_esc(dt)}
          </td>
          <td style="width:45%; text-align:center;">
            <div style="font-weight:bold;">{sig_title}</div>
            <div style="height:36px;"></div>
            <div class="sig-box">{sig_caption}</div>
            <div style="font-size:8.6pt; color:#334155; margin-top:2px;">{_esc(full_name)}</div>
          </td>
        </tr>
      </table>
      <div class="footer-note">
        Submit at: {_esc(spec.recipient_title)}, Mangaluru City Corporation, M.G. Road, Lalbagh,
        Mangaluru - 575003. &nbsp;|&nbsp; Print this verified draft and sign before submission.
      </div>
    </body></html>
    """
    return _story_to_pdf_bytes(html_doc), f"{service_key}_application_letter.pdf"
