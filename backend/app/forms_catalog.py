"""Catalog of official MCC & Karnataka eJanMa forms and verified letter draft schemas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

FieldType = Literal["text", "date", "select", "textarea", "tel", "email", "number"]


@dataclass(frozen=True)
class FormFieldSpec:
    """Definition of one field inside an official form or application letter."""

    key: str
    label: str
    label_kn: str
    field_type: FieldType = "text"
    required: bool = False
    placeholder: str = ""
    options: tuple[str, ...] = ()
    section: str = "general"


@dataclass(frozen=True)
class OfficialFormSpec:
    """Definition of an official civic form (actual govt PDF or verified MCC draft)."""

    form_id: str
    service_key: str
    title: str
    title_kn: str
    subtitle: str
    subtitle_kn: str
    source_url: str
    template_ref: str
    is_official_govt_pdf: bool
    fillable: bool
    static_filename: str | None = None
    fields: tuple[FormFieldSpec, ...] = ()
    enclosures: tuple[str, ...] = ()


@dataclass(frozen=True)
class LetterServiceSpec:
    """Accurate recipient, subject, fields, and enclosures for MCC application letters."""

    service_key: str
    label: str
    label_kn: str
    recipient_title: str
    recipient_address: str
    template_ref: str
    request_types: tuple[str, ...]
    fields: tuple[FormFieldSpec, ...]
    enclosures: tuple[str, ...]


# ---------------------------------------------------------------------------
# Official Forms Catalog
# ---------------------------------------------------------------------------

BIRTH_FORM_1_FIELDS: tuple[FormFieldSpec, ...] = (
    FormFieldSpec(
        key="date_of_birth",
        label="Date of Birth (DD-MM-YYYY)",
        label_kn="ಜನನ ದಿನಾಂಕ (DD-MM-YYYY)",
        field_type="date",
        required=True,
        placeholder="15-05-2025",
        section="legal",
    ),
    FormFieldSpec(
        key="sex",
        label="Sex of Child",
        label_kn="ಮಗುವಿನ ಲಿಂಗ",
        field_type="select",
        required=True,
        options=("Male", "Female", "Transgender Person"),
        section="legal",
    ),
    FormFieldSpec(
        key="child_name",
        label="Child's Full Name (leave blank if unnamed)",
        label_kn="ಮಗುವಿನ ಪೂರ್ಣ ಹೆಸರು (ಹೆಸರಿಲ್ಲದಿದ್ದರೆ ಖಾಲಿ ಬಿಡಿ)",
        required=False,
        placeholder="First Middle Last",
        section="legal",
    ),
    FormFieldSpec(
        key="child_aadhaar",
        label="Child's Aadhaar No. (if available)",
        label_kn="ಮಗುವಿನ ಆಧಾರ್ ಸಂಖ್ಯೆ (ಲಭ್ಯವಿದ್ದರೆ)",
        placeholder="12 digits",
        section="legal",
    ),
    FormFieldSpec(
        key="father_name",
        label="Father's Full Name",
        label_kn="ತಂದೆಯ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="First Middle Last",
        section="legal",
    ),
    FormFieldSpec(
        key="father_aadhaar",
        label="Father's Aadhaar No. (optional)",
        label_kn="ತಂದೆಯ ಆಧಾರ್ ಸಂಖ್ಯೆ",
        placeholder="12 digits",
        section="legal",
    ),
    FormFieldSpec(
        key="father_mobile",
        label="Father's Mobile No.",
        label_kn="ತಂದೆಯ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
        field_type="tel",
        placeholder="10-digit mobile",
        section="legal",
    ),
    FormFieldSpec(
        key="father_email",
        label="Father's Email ID",
        label_kn="ತಂದೆಯ ಇ-ಮೇಲ್",
        field_type="email",
        placeholder="name@example.com",
        section="legal",
    ),
    FormFieldSpec(
        key="mother_name",
        label="Mother's Full Name",
        label_kn="ತಾಯಿಯ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="First Middle Last",
        section="legal",
    ),
    FormFieldSpec(
        key="mother_aadhaar",
        label="Mother's Aadhaar No. (optional)",
        label_kn="ತಾಯಿಯ ಆಧಾರ್ ಸಂಖ್ಯೆ",
        placeholder="12 digits",
        section="legal",
    ),
    FormFieldSpec(
        key="mother_mobile",
        label="Mother's Mobile No.",
        label_kn="ತಾಯಿಯ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
        field_type="tel",
        placeholder="10-digit mobile",
        section="legal",
    ),
    FormFieldSpec(
        key="mother_email",
        label="Mother's Email ID",
        label_kn="ತಾಯಿಯ ಇ-ಮೇಲ್",
        field_type="email",
        placeholder="name@example.com",
        section="legal",
    ),
    FormFieldSpec(
        key="house_no",
        label="Parents' House No. & Locality (at time of birth)",
        label_kn="ಮನೆ ಸಂಖ್ಯೆ ಮತ್ತು ಸ್ಥಳ (ಜನನ ಸಮಯದ ವಿಳಾಸ)",
        required=True,
        placeholder="Door No. 4-12, Lalbagh",
        section="address",
    ),
    FormFieldSpec(
        key="ward_no",
        label="MCC Ward No. / Name",
        label_kn="ವಾರ್ಡ್ ಸಂಖ್ಯೆ / ಹೆಸರು",
        placeholder="Ward 28 - Mannagudda",
        section="address",
    ),
    FormFieldSpec(
        key="town_village",
        label="Town / Village",
        label_kn="ಪಟ್ಟಣ / ಗ್ರಾಮ",
        required=True,
        placeholder="Mangaluru",
        section="address",
    ),
    FormFieldSpec(
        key="taluk",
        label="Taluk",
        label_kn="ತಾಲೂಕು",
        placeholder="Mangaluru",
        section="address",
    ),
    FormFieldSpec(
        key="district",
        label="District",
        label_kn="ಜಿಲ್ಲೆ",
        placeholder="Dakshina Kannada",
        section="address",
    ),
    FormFieldSpec(
        key="state",
        label="State",
        label_kn="ರಾಜ್ಯ",
        placeholder="Karnataka",
        section="address",
    ),
    FormFieldSpec(
        key="pincode",
        label="PIN Code",
        label_kn="ಪಿನ್ ಕೋಡ್",
        required=True,
        placeholder="575003",
        section="address",
    ),
    FormFieldSpec(
        key="permanent_address_same",
        label="Permanent Address same as above?",
        label_kn="ಖಾಯಂ ವಿಳಾಸ ಮೇಲಿನಂತೆಯೇ ಇದೆಯೇ?",
        field_type="select",
        options=("Yes", "No"),
        section="address",
    ),
    FormFieldSpec(
        key="permanent_address",
        label="Permanent Address (if different)",
        label_kn="ಖಾಯಂ ವಿಳಾಸ (ಬೇರೆಯಾಗಿದ್ದರೆ)",
        field_type="textarea",
        placeholder="House No, Locality, Town, Taluk, District, PIN",
        section="address",
    ),
    FormFieldSpec(
        key="place_of_birth_type",
        label="Place of Birth Type",
        label_kn="ಜನನದ ಸ್ಥಳದ ವಿಧ",
        field_type="select",
        required=True,
        options=("Hospital / Institution", "House", "Other Place"),
        section="place",
    ),
    FormFieldSpec(
        key="place_of_birth_name",
        label="Hospital / Institution Name or House/Place Address",
        label_kn="ಆಸ್ಪತ್ರೆ / ಸಂಸ್ಥೆಯ ಹೆಸರು ಅಥವಾ ಮನೆಯ ವಿಳಾಸ",
        required=True,
        placeholder="Lady Goschen Hospital / KMC Hospital, Attavar, Mangaluru",
        section="place",
    ),
    FormFieldSpec(
        key="informant_name",
        label="Informant's Full Name",
        label_kn="ಮಾಹಿತಿದಾರರ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="First Middle Last",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_aadhaar",
        label="Informant's Aadhaar No. (optional)",
        label_kn="ಮಾಹಿತಿದಾರರ ಆಧಾರ್ ಸಂಖ್ಯೆ",
        placeholder="12 digits",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_mobile",
        label="Informant's Mobile No.",
        label_kn="ಮಾಹಿತಿದಾರರ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
        field_type="tel",
        required=True,
        placeholder="98XXXXXXXX",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_email",
        label="Informant's Email ID",
        label_kn="ಮಾಹಿತಿದಾರರ ಇ-ಮೇಲ್",
        field_type="email",
        placeholder="name@example.com",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_address",
        label="Informant's Address",
        label_kn="ಮಾಹಿತಿದಾರರ ವಿಳಾಸ",
        required=True,
        placeholder="House No, Locality, Ward, Mangaluru - 575003",
        section="informant",
    ),
    FormFieldSpec(
        key="religion",
        label="Religion of Family (Statistical)",
        label_kn="ಧರ್ಮ (ಸಾಂಖ್ಯಿಕ ಮಾಹಿತಿ)",
        field_type="select",
        options=("", "Hindu", "Muslim", "Christian", "Sikh", "Buddhist", "Jain", "Other"),
        section="statistical",
    ),
    FormFieldSpec(
        key="father_education",
        label="Father's Education Level (optional)",
        label_kn="ತಂದೆಯ ವಿದ್ಯಾರ್ಹತೆ",
        placeholder="e.g., Bachelor / Class 12",
        section="statistical",
    ),
    FormFieldSpec(
        key="mother_education",
        label="Mother's Education Level (optional)",
        label_kn="ತಾಯಿಯ ವಿದ್ಯಾರ್ಹತೆ",
        placeholder="e.g., Bachelor / Class 12",
        section="statistical",
    ),
    FormFieldSpec(
        key="father_occupation",
        label="Father's Occupation (optional)",
        label_kn="ತಂದೆಯ ಉದ್ಯೋಗ",
        placeholder="e.g., Private Employee / Self Employed",
        section="statistical",
    ),
    FormFieldSpec(
        key="mother_occupation",
        label="Mother's Occupation (optional)",
        label_kn="ತಾಯಿಯ ಉದ್ಯೋಗ",
        placeholder="e.g., Non-Worker / Private Employee",
        section="statistical",
    ),
    FormFieldSpec(
        key="delivery_attention",
        label="Medical Attention at Delivery (optional)",
        label_kn="ಪ್ರಸವದ ಸಮಯದಲ್ಲಿ ವೈದ್ಯಕೀಯ ಆರೈಕೆ",
        field_type="select",
        options=(
            "",
            "Institutional - Government",
            "Institutional - Private or Non-Government",
            "Doctor, Nurse or Trained Midwife",
            "Traditional Birth Attendant",
            "Relatives or Others",
        ),
        section="statistical",
    ),
    FormFieldSpec(
        key="delivery_method",
        label="Method of Delivery (optional)",
        label_kn="ಪ್ರಸವ ವಿಧಾನ",
        field_type="select",
        options=("", "Natural", "Caesarean", "Forceps / Vacuum"),
        section="statistical",
    ),
    FormFieldSpec(
        key="birth_weight_kg",
        label="Birth Weight in kg (optional)",
        label_kn="ಜನಿಸಿದಾಗ ತೂಕ (ಕೆ.ಜಿ.ಗಳಲ್ಲಿ)",
        placeholder="3.1",
        section="statistical",
    ),
)

DEATH_FORM_2_FIELDS: tuple[FormFieldSpec, ...] = (
    FormFieldSpec(
        key="date_of_death",
        label="Date of Death (DD-MM-YYYY)",
        label_kn="ಮರಣ ದಿನಾಂಕ (DD-MM-YYYY)",
        field_type="date",
        required=True,
        placeholder="10-05-2025",
        section="legal",
    ),
    FormFieldSpec(
        key="deceased_name",
        label="Deceased Person's Full Name",
        label_kn="ಮೃತ ವ್ಯಕ್ತಿಯ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="First Middle Last",
        section="legal",
    ),
    FormFieldSpec(
        key="deceased_aadhaar",
        label="Deceased's Aadhaar No. (if available)",
        label_kn="ಮೃತರ ಆಧಾರ್ ಸಂಖ್ಯೆ (ಲಭ್ಯವಿದ್ದರೆ)",
        placeholder="12 digits",
        section="legal",
    ),
    FormFieldSpec(
        key="deceased_dob",
        label="Deceased's Date of Birth (if available)",
        label_kn="ಮೃತರ ಜನನ ದಿನಾಂಕ",
        field_type="date",
        placeholder="DD-MM-YYYY",
        section="legal",
    ),
    FormFieldSpec(
        key="deceased_age",
        label="Age of Deceased (completed years)",
        label_kn="ಮೃತರ ವಯಸ್ಸು (ವರ್ಷಗಳು)",
        required=True,
        placeholder="72 years",
        section="legal",
    ),
    FormFieldSpec(
        key="sex",
        label="Sex of Deceased",
        label_kn="ಲಿಂಗ",
        field_type="select",
        required=True,
        options=("Male", "Female", "Transgender Person"),
        section="legal",
    ),
    FormFieldSpec(
        key="mother_name",
        label="Mother's Full Name",
        label_kn="ತಾಯಿಯ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="First Middle Last",
        section="legal",
    ),
    FormFieldSpec(
        key="father_name",
        label="Father's Full Name",
        label_kn="ತಂದೆಯ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="First Middle Last",
        section="legal",
    ),
    FormFieldSpec(
        key="spouse_name",
        label="Husband / Wife Full Name (if married)",
        label_kn="ಪತಿ / ಪತ್ನಿಯ ಹೆಸರು (ವಿವಾಹಿತರಾಗಿದ್ದರೆ)",
        placeholder="First Middle Last",
        section="legal",
    ),
    FormFieldSpec(
        key="house_no",
        label="House No. & Locality (at time of death)",
        label_kn="ಮನೆ ಸಂಖ್ಯೆ ಮತ್ತು ಸ್ಥಳ (ಮರಣ ಸಮಯದ ವಿಳಾಸ)",
        required=True,
        placeholder="Door No. 4-12, Bejai",
        section="address",
    ),
    FormFieldSpec(
        key="ward_no",
        label="MCC Ward No. / Name",
        label_kn="ವಾರ್ಡ್ ಸಂಖ್ಯೆ / ಹೆಸರು",
        placeholder="Ward 31 - Bejai",
        section="address",
    ),
    FormFieldSpec(
        key="town_village",
        label="Town / Village",
        label_kn="ಪಟ್ಟಣ / ಗ್ರಾಮ",
        required=True,
        placeholder="Mangaluru",
        section="address",
    ),
    FormFieldSpec(
        key="taluk",
        label="Taluk",
        label_kn="ತಾಲೂಕು",
        placeholder="Mangaluru",
        section="address",
    ),
    FormFieldSpec(
        key="district",
        label="District",
        label_kn="ಜಿಲ್ಲೆ",
        placeholder="Dakshina Kannada",
        section="address",
    ),
    FormFieldSpec(
        key="state",
        label="State",
        label_kn="ರಾಜ್ಯ",
        placeholder="Karnataka",
        section="address",
    ),
    FormFieldSpec(
        key="pincode",
        label="PIN Code",
        label_kn="ಪಿನ್ ಕೋಡ್",
        required=True,
        placeholder="575004",
        section="address",
    ),
    FormFieldSpec(
        key="permanent_address_same",
        label="Permanent Address same as above?",
        label_kn="ಖಾಯಂ ವಿಳಾಸ ಮೇಲಿನಂತೆಯೇ ಇದೆಯೇ?",
        field_type="select",
        options=("Yes", "No"),
        section="address",
    ),
    FormFieldSpec(
        key="place_of_death_type",
        label="Place of Death Type",
        label_kn="ಮರಣದ ಸ್ಥಳದ ವಿಧ",
        field_type="select",
        required=True,
        options=("Hospital / Institution", "House", "Other Place"),
        section="place",
    ),
    FormFieldSpec(
        key="place_of_death_name",
        label="Hospital / Institution Name or House/Place Address",
        label_kn="ಆಸ್ಪತ್ರೆ / ಸಂಸ್ಥೆಯ ಹೆಸರು ಅಥವಾ ಮನೆಯ ವಿಳಾಸ",
        required=True,
        placeholder="Father Muller Hospital, Kankanady, Mangaluru",
        section="place",
    ),
    FormFieldSpec(
        key="informant_name",
        label="Informant's Full Name",
        label_kn="ಮಾಹಿತಿದಾರರ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="First Middle Last",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_aadhaar",
        label="Informant's Aadhaar No. (optional)",
        label_kn="ಮಾಹಿತಿದಾರರ ಆಧಾರ್ ಸಂಖ್ಯೆ",
        placeholder="12 digits",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_mobile",
        label="Informant's Mobile No.",
        label_kn="ಮಾಹಿತಿದಾರರ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
        field_type="tel",
        required=True,
        placeholder="98XXXXXXXX",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_email",
        label="Informant's Email ID",
        label_kn="ಮಾಹಿತಿದಾರರ ಇ-ಮೇಲ್",
        field_type="email",
        placeholder="name@example.com",
        section="informant",
    ),
    FormFieldSpec(
        key="informant_address",
        label="Informant's Address",
        label_kn="ಮಾಹಿತಿದಾರರ ವಿಳಾಸ",
        required=True,
        placeholder="House No, Locality, Ward, Mangaluru - 575004",
        section="informant",
    ),
    FormFieldSpec(
        key="religion",
        label="Religion (Statistical)",
        label_kn="ಧರ್ಮ (ಸಾಂಖ್ಯಿಕ ಮಾಹಿತಿ)",
        field_type="select",
        options=("", "Hindu", "Muslim", "Christian", "Sikh", "Buddhist", "Jain", "Other"),
        section="statistical",
    ),
    FormFieldSpec(
        key="occupation",
        label="Occupation of Deceased (optional)",
        label_kn="ಮೃತರ ಉದ್ಯೋಗ",
        placeholder="e.g., Retired / Cultivator / Private Employee",
        section="statistical",
    ),
    FormFieldSpec(
        key="medical_attention",
        label="Medical Attention Before Death",
        label_kn="ಮರಣಕ್ಕೆ ಮುನ್ನ ಪಡೆದ ವೈದ್ಯಕೀಯ ಆರೈಕೆ",
        field_type="select",
        options=(
            "",
            "Institutional",
            "Medical attention other than institution",
            "No medical attention",
        ),
        section="statistical",
    ),
    FormFieldSpec(
        key="medically_certified",
        label="Was Cause of Death Medically Certified? (Form 4/4A)",
        label_kn="ಮರಣ ಕಾರಣಕ್ಕೆ ವೈದ್ಯಕೀಯ ಪ್ರಮಾಣಪತ್ರ ದೊರೆತಿದೆಯೇ?",
        field_type="select",
        options=("", "Yes", "No"),
        section="statistical",
    ),
    FormFieldSpec(
        key="cause_of_death",
        label="Name of Disease or Actual Cause of Death",
        label_kn="ಕಾಯಿಲೆಯ ಹೆಸರು ಅಥವಾ ಮರಣದ ಕಾರಣ",
        placeholder="As per Form-4 / Form-4A",
        section="statistical",
    ),
)

PROPERTY_TAX_SAS_FIELDS: tuple[FormFieldSpec, ...] = (
    FormFieldSpec(
        key="application_type",
        label="Application Purpose",
        label_kn="ಅರ್ಜಿಯ ಉದ್ದೇಶ",
        field_type="select",
        required=True,
        options=(
            "Annual SAS Property Tax Return / Challan",
            "New Property / Khata Registration",
            "Tax Revision / Self-Assessment Update",
        ),
        section="general",
    ),
    FormFieldSpec(
        key="assessment_year",
        label="Assessment / Financial Year",
        label_kn="ಮೌಲ್ಯಮಾಪನ ವರ್ಷ",
        required=True,
        placeholder="2026-27",
        section="general",
    ),
    FormFieldSpec(
        key="owner_name",
        label="Property Owner Full Name",
        label_kn="ಆಸ್ತಿ ಮಾಲೀಕರ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="Ramesh Shetty",
        section="part1",
    ),
    FormFieldSpec(
        key="guardian_name",
        label="Father's / Mother's / Spouse's Name",
        label_kn="ತಂದೆ / ತಾಯಿ / ಪತಿ ಅಥವಾ ಪತ್ನಿಯ ಹೆಸರು",
        required=True,
        placeholder="Suresh Shetty",
        section="part1",
    ),
    FormFieldSpec(
        key="mobile",
        label="Registered 10-Digit Mobile No.",
        label_kn="ನೋಂದಾಯಿತ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
        field_type="tel",
        required=True,
        placeholder="98XXXXXXXX",
        section="part1",
    ),
    FormFieldSpec(
        key="email",
        label="Email ID (optional)",
        label_kn="ಇ-ಮೇಲ್",
        field_type="email",
        placeholder="name@example.com",
        section="part1",
    ),
    FormFieldSpec(
        key="property_id",
        label="Existing MCC Property ID (if registered)",
        label_kn="ಪ್ರಸ್ತುತ ಆಸ್ತಿ ಸಂಖ್ಯೆ (Property ID)",
        placeholder="e.g., MCC-PT-10492",
        section="part1",
    ),
    FormFieldSpec(
        key="khata_number",
        label="Khata Number (e-Khata / A-Khata / B-Khata)",
        label_kn="ಖಾತಾ ಸಂಖ್ಯೆ",
        required=True,
        placeholder="e.g., 145/2B",
        section="part1",
    ),
    FormFieldSpec(
        key="ward_name_no",
        label="Ward Name & Number",
        label_kn="ವಾರ್ಡ್ ಹೆಸರು ಮತ್ತು ಸಂಖ್ಯೆ",
        required=True,
        placeholder="Ward 28 - Mannagudda",
        section="part1",
    ),
    FormFieldSpec(
        key="door_number",
        label="Door Number",
        label_kn="ಮನೆ / ಬಾಗಿಲು ಸಂಖ್ಯೆ (Door No.)",
        required=True,
        placeholder="4-12-89",
        section="part1",
    ),
    FormFieldSpec(
        key="survey_rs_ts_no",
        label="Survey R.S. / T.S. Number",
        label_kn="ಸರ್ವೆ R.S. / T.S. ಸಂಖ್ಯೆ",
        placeholder="R.S. No. 112/4",
        section="part1",
    ),
    FormFieldSpec(
        key="street_locality",
        label="Street Name, Locality & Village/City",
        label_kn="ರಸ್ತೆ, ಬಡಾವಣೆ ಮತ್ತು ನಗರ",
        required=True,
        placeholder="Lalbagh M.G. Road, Mangaluru",
        section="part1",
    ),
    FormFieldSpec(
        key="pincode",
        label="PIN Code",
        label_kn="ಪಿನ್ ಕೋಡ್",
        required=True,
        placeholder="575003",
        section="part1",
    ),
    FormFieldSpec(
        key="correspondence_address",
        label="Correspondence Address (if different)",
        label_kn="ಪತ್ರವ್ಯವಹಾರದ ವಿಳಾಸ (ಬೇರೆಯಾಗಿದ್ದರೆ)",
        placeholder="Same as property address",
        section="part1",
    ),
    FormFieldSpec(
        key="property_category",
        label="Property Category",
        label_kn="ಆಸ್ತಿಯ ವಿಧ",
        field_type="select",
        required=True,
        options=(
            "Residential",
            "Commercial",
            "Apartment",
            "Industrial",
            "Mixed Use",
            "Vacant Site",
        ),
        section="part2",
    ),
    FormFieldSpec(
        key="occupancy_status",
        label="Occupancy Status",
        label_kn="ಸ್ವಾಧೀನ ಸ್ಥಿತಿ",
        field_type="select",
        required=True,
        options=("Self-Occupied", "Tenanted", "Mixed (Self + Tenanted)"),
        section="part2",
    ),
    FormFieldSpec(
        key="land_area_sqft",
        label="Total Land Area (sq. ft. / cents)",
        label_kn="ಒಟ್ಟು ಭೂಮಿಯ ವಿಸ್ತೀರ್ಣ",
        placeholder="2400 sq. ft.",
        section="part2",
    ),
    FormFieldSpec(
        key="built_up_area_sqft",
        label="Built-up / Plinth Area (sq. ft.)",
        label_kn="ಕಟ್ಟಡದ ವಿಸ್ತೀರ್ಣ (ಚದರ ಅಡಿ)",
        required=True,
        placeholder="1500 sq. ft.",
        section="part3",
    ),
    FormFieldSpec(
        key="floors_count",
        label="Number of Floors & Floor Details",
        label_kn="ಮಹಡಿಗಳ ಸಂಖ್ಯೆ ಮತ್ತು ವಿವರ",
        placeholder="Ground + 1st Floor",
        section="part3",
    ),
    FormFieldSpec(
        key="construction_type",
        label="Construction Type & Building Age",
        label_kn="ಕಟ್ಟಡದ ವಿಧ ಮತ್ತು ವಯಸ್ಸು",
        placeholder="RCC / 8 years",
        section="part3",
    ),
    FormFieldSpec(
        key="special_status",
        label="Special Category (if applicable)",
        label_kn="ವಿಶೇಷ ವರ್ಗ (ಅನ್ವಯಿಸಿದರೆ)",
        field_type="select",
        options=("None", "Ex-Servicemen Property", "Exempted Property"),
        section="part1",
    ),
)

TRADE_LICENCE_APP_FIELDS: tuple[FormFieldSpec, ...] = (
    FormFieldSpec(
        key="application_type",
        label="Application Type",
        label_kn="ಅರ್ಜಿಯ ವಿಧ",
        field_type="select",
        required=True,
        options=("New Trade Licence", "Renewal of Trade Licence"),
        section="general",
    ),
    FormFieldSpec(
        key="licence_year",
        label="Financial / Licence Year",
        label_kn="ಪರವಾನಗಿ ವರ್ಷ",
        required=True,
        placeholder="2026-27",
        section="general",
    ),
    FormFieldSpec(
        key="previous_licence_no",
        label="Previous Trade Licence No. (for Renewal)",
        label_kn="ಹಿಂದಿನ ವ್ಯಾಪಾರ ಪರವಾನಗಿ ಸಂಖ್ಯೆ (ನವೀಕರಣವಾಗಿದ್ದರೆ)",
        placeholder="e.g., MCC-TL-2025-1182",
        section="general",
    ),
    FormFieldSpec(
        key="applicant_name",
        label="Applicant / Proprietor Full Name",
        label_kn="ಅರ್ಜಿದಾರರ / ಮಾಲೀಕರ ಪೂರ್ಣ ಹೆಸರು",
        required=True,
        placeholder="Ramesh Shetty",
        section="applicant",
    ),
    FormFieldSpec(
        key="mobile",
        label="Mobile No. (OTP Verified)",
        label_kn="ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
        field_type="tel",
        required=True,
        placeholder="98XXXXXXXX",
        section="applicant",
    ),
    FormFieldSpec(
        key="email",
        label="Email ID (optional)",
        label_kn="ಇ-ಮೇಲ್",
        field_type="email",
        placeholder="name@example.com",
        section="applicant",
    ),
    FormFieldSpec(
        key="aadhaar_no",
        label="Applicant Aadhaar No. (optional)",
        label_kn="ಅರ್ಜಿದಾರರ ಆಧಾರ್ ಸಂಖ್ಯೆ",
        placeholder="12 digits",
        section="applicant",
    ),
    FormFieldSpec(
        key="pan_no",
        label="Applicant / Firm PAN No.",
        label_kn="ಪ್ಯಾನ್ (PAN) ಸಂಖ್ಯೆ",
        placeholder="ABCDE1234F",
        section="applicant",
    ),
    FormFieldSpec(
        key="firm_name",
        label="Firm / Shop / Business Name",
        label_kn="ಸಂಸ್ಥೆ / ಅಂಗಡಿ / ವ್ಯಾಪಾರದ ಹೆಸರು",
        required=True,
        placeholder="Coastal Fresh Bakery",
        section="business",
    ),
    FormFieldSpec(
        key="trade_category",
        label="Trade Category",
        label_kn="ವ್ಯಾಪಾರದ ವರ್ಗ",
        field_type="select",
        required=True,
        options=(
            "Food & Beverages / Bakery / Restaurant",
            "General / Retail Shop",
            "Salon / Clinic / Healthcare",
            "Office / Commercial Service",
            "Automobile Showroom / Service Centre",
            "Lodging / Boarding / Hall",
            "Small Industry / Workshop",
        ),
        section="business",
    ),
    FormFieldSpec(
        key="trade_description",
        label="Exact Trade Activity / Sub-Category",
        label_kn="ವ್ಯಾಪಾರದ ನಿಖರ ವಿವರ",
        required=True,
        placeholder="Retail Bakery and Confectionery",
        section="business",
    ),
    FormFieldSpec(
        key="shop_address",
        label="Firm / Shop Complete Address",
        label_kn="ಅಂಗಡಿಯ ಪೂರ್ಣ ವಿಳಾಸ",
        required=True,
        placeholder="Shop No. 3, Ground Floor, Saibeen Complex, Lalbagh, Mangaluru",
        section="premises",
    ),
    FormFieldSpec(
        key="door_number",
        label="Commercial Door Number",
        label_kn="ಕಟ್ಟಡದ ಬಾಗಿಲು ಸಂಖ್ಯೆ (Door No.)",
        required=True,
        placeholder="4-12-89/3",
        section="premises",
    ),
    FormFieldSpec(
        key="ward_name_no",
        label="MCC Ward Name / No.",
        label_kn="ವಾರ್ಡ್ ಹೆಸರು / ಸಂಖ್ಯೆ",
        required=True,
        placeholder="Ward 28 - Mannagudda",
        section="premises",
    ),
    FormFieldSpec(
        key="pincode",
        label="PIN Code",
        label_kn="ಪಿನ್ ಕೋಡ್",
        required=True,
        placeholder="575003",
        section="premises",
    ),
    FormFieldSpec(
        key="shop_area_sqft",
        label="Shop / Premises Area (sq. ft.)",
        label_kn="ಅಂಗಡಿಯ ವಿಸ್ತೀರ್ಣ (ಚದರ ಅಡಿ)",
        required=True,
        placeholder="350 sq. ft.",
        section="premises",
    ),
    FormFieldSpec(
        key="premises_ownership",
        label="Premises Ownership",
        label_kn="ಸ್ಥಳದ ಮಾಲೀಕತ್ವ",
        field_type="select",
        required=True,
        options=("Owned", "Rented / Leased"),
        section="premises",
    ),
    FormFieldSpec(
        key="property_tax_receipt_no",
        label="Commercial Property Tax Receipt / ID (optional)",
        label_kn="ಆಸ್ತಿ ತೆರಿಗೆ ರಶೀದಿ ಸಂಖ್ಯೆ",
        placeholder="Up-to-date receipt number",
        section="premises",
    ),
    FormFieldSpec(
        key="gstin_udyam",
        label="GSTIN / MSME Udyam Reg. No. (if applicable)",
        label_kn="GSTIN / ಉದ್ಯಮ್ ನೋಂದಣಿ ಸಂಖ್ಯೆ",
        placeholder="Optional",
        section="business",
    ),
)


FORMS_CATALOG: dict[str, OfficialFormSpec] = {
    "birth_form_1": OfficialFormSpec(
        form_id="birth_form_1",
        service_key="birth_certificate",
        title="Birth Report — Form No. 1 (Official Karnataka eJanMa)",
        title_kn="ಜನನ ವರದಿ — ನಮೂನೆ-1 (ಅಧಿಕೃತ ಕರ್ನಾಟಕ ಇ-ಜನ್ಮ)",
        subtitle="Official statutory Birth Report form under Rule 5, RBD Act 1969",
        subtitle_kn="ಜನನ ಮತ್ತು ಮರಣ ನೋಂದಣಿ ನಿಯಮ 5 ರ ಅಡಿ ಅಧಿಕೃತ ಅರ್ಜಿ ನಮೂನೆ",
        source_url="https://ejanma.karnataka.gov.in/Documents/Forms/1_BirthReportForm_1.pdf",
        template_ref="GOV-KA/EJANMA/FORM-1",
        is_official_govt_pdf=True,
        fillable=True,
        static_filename="1_BirthReportForm_1.pdf",
        fields=BIRTH_FORM_1_FIELDS,
        enclosures=(
            "Hospital Birth Notification / Discharge Summary (or Mother's RCH Card)",
            "Aadhaar Card copies of both Parents",
            "Permanent & Present Address Proof",
            "Parents' Marriage Certificate copy (for child name inclusion / verification)",
            "Notarized Delay Affidavit (if delayed > 21 days) & JMFC Court Order (if > 1 year)",
        ),
    ),
    "death_form_2": OfficialFormSpec(
        form_id="death_form_2",
        service_key="death_certificate",
        title="Death Report — Form No. 2 (Official Karnataka eJanMa)",
        title_kn="ಮರಣ ವರದಿ — ನಮೂನೆ-2 (ಅಧಿಕೃತ ಕರ್ನಾಟಕ ಇ-ಜನ್ಮ)",
        subtitle="Official statutory Death Report form under Rule 5, RBD Act 1969",
        subtitle_kn="ಜನನ ಮತ್ತು ಮರಣ ನೋಂದಣಿ ನಿಯಮ 5 ರ ಅಡಿ ಅಧಿಕೃತ ಮರಣ ವರದಿ ನಮೂನೆ",
        source_url="https://ejanma.karnataka.gov.in/Documents/Forms/2_DeathReportForm_2.pdf",
        template_ref="GOV-KA/EJANMA/FORM-2",
        is_official_govt_pdf=True,
        fillable=True,
        static_filename="2_DeathReportForm_2.pdf",
        fields=DEATH_FORM_2_FIELDS,
        enclosures=(
            "Medical Certification of Cause of Death "
            "(Form-4 for hospital / Form-4A for home death)",
            "Identity proof of Deceased (Aadhaar / Voter ID) and Informant ID/Address proof",
            "Cremation / Burial Ground receipt or proof",
            "Notarized Delay Affidavit (if > 21 days) & JMFC Court Order (if > 1 year)",
        ),
    ),
    "mccd_form_4": OfficialFormSpec(
        form_id="mccd_form_4",
        service_key="death_certificate",
        title="MCCD Form No. 4 (Hospital Cause of Death Certificate)",
        title_kn="MCCD ನಮೂನೆ-4 (ಆಸ್ಪತ್ರೆ ಮರಣ ಕಾರಣ ಪ್ರಮಾಣಪತ್ರ)",
        subtitle=(
            "Official Medical Certificate of Cause of Death for hospital in-patients "
            "(to be certified by Doctor)"
        ),
        subtitle_kn="ಆಸ್ಪತ್ರೆ ಮರಣಗಳಿಗೆ ವೈದ್ಯರು ದೃಢೀಕರಿಸಬೇಕಾದ ಅಧಿಕೃತ ನಮೂನೆ-4",
        source_url="https://ejanma.karnataka.gov.in/Documents/Forms/4_MCCDForm_4.pdf",
        template_ref="GOV-KA/EJANMA/FORM-4",
        is_official_govt_pdf=True,
        fillable=False,
        static_filename="4_MCCDForm_4.pdf",
    ),
    "mccd_form_4a": OfficialFormSpec(
        form_id="mccd_form_4a",
        service_key="death_certificate",
        title="MCCD Form No. 4A (Non-Institutional Death Certificate)",
        title_kn="MCCD ನಮೂನೆ-4A (ಮನೆ / ಆಸ್ಪತ್ರೆಯೇತರ ಮರಣ ಪ್ರಮಾಣಪತ್ರ)",
        subtitle="Official Medical Certificate of Cause of Death for home/non-institutional deaths",
        subtitle_kn="ಮನೆ ಮರಣಗಳಿಗೆ ವೈದ್ಯರು ನೀಡುವ ಅಧಿಕೃತ ನಮೂನೆ-4A",
        source_url="https://ejanma.karnataka.gov.in/Documents/Forms/4_MCCDForm_4A.pdf",
        template_ref="GOV-KA/EJANMA/FORM-4A",
        is_official_govt_pdf=True,
        fillable=False,
        static_filename="4_MCCDForm_4A.pdf",
    ),
    "property_tax_sas": OfficialFormSpec(
        form_id="property_tax_sas",
        service_key="property_tax",
        title="MCC Property Tax SAS Form (Part 1, 2 & 3 — Verified Draft)",
        title_kn="MCC ಆಸ್ತಿ ತೆರಿಗೆ SAS ನಮೂನೆ (ಭಾಗ 1, 2 & 3 — ಪರಿಶೀಲಿಸಿದ ಕರಡು)",
        subtitle=(
            "Verified official-format Self-Assessment Scheme (SAS) application & "
            "declaration draft per MCC User Manual"
        ),
        subtitle_kn="MCC ಅಧಿಕೃತ ಕೈಪಿಡಿ ಆಧಾರಿತ ಪರಿಶೀಲಿಸಿದ ಸ್ವಯಂ ಮೌಲ್ಯಮಾಪನ (SAS) ಅರ್ಜಿ ನಮೂನೆ",
        source_url="https://www.mccpropertytax.in/WebPortal/",
        template_ref="MCC/REV/SAS-DRAFT-2026",
        is_official_govt_pdf=False,
        fillable=True,
        fields=PROPERTY_TAX_SAS_FIELDS,
        enclosures=(
            "Previous Year Property Tax Paid Receipt (for existing properties)",
            "Khata Extract / e-Khata Copy & Survey R.S./T.S. Record",
            "Registered Sale Deed / Title Deed & Encumbrance Certificate (for new registration)",
            "Applicant Identity Proof & Registered Mobile Number",
        ),
    ),
    "trade_licence_app": OfficialFormSpec(
        form_id="trade_licence_app",
        service_key="trade_licence",
        title="MCC Trade Licence Application / Renewal Form (Verified Draft)",
        title_kn="MCC ವ್ಯಾಪಾರ ಪರವಾನಗಿ ಅರ್ಜಿ / ನವೀಕರಣ ನಮೂನೆ (ಪರಿಶೀಲಿಸಿದ ಕರಡು)",
        subtitle=(
            "Verified official-format application draft matching MCC Health Wing & "
            "Trade License User Guide"
        ),
        subtitle_kn="MCC ಆರೋಗ್ಯ ವಿಭಾಗ ಮತ್ತು ವ್ಯಾಪಾರ ಪರವಾನಗಿ ಕೈಪಿಡಿ ಆಧಾರಿತ ಪರಿಶೀಲಿಸಿದ ಅರ್ಜಿ ನಮೂನೆ",
        source_url="http://mcctradelicense.com:4400/Web/",
        template_ref="MCC/HLTH/TL-DRAFT-2026",
        is_official_govt_pdf=False,
        fillable=True,
        fields=TRADE_LICENCE_APP_FIELDS,
        enclosures=(
            "Applicant Aadhaar Card and PAN Card copies",
            "Up-to-date Commercial Property Tax Paid Receipt for premises",
            "Rental / Lease Agreement and Property Owner NOC (if rented premises)",
            "Passport-size Photo of Applicant & Shop Exterior/Interior Photos",
            "Previous Trade Licence & Paid Challan (if Renewal)",
            "GSTIN / MSME Udyam / FSSAI Certificate (if applicable)",
        ),
    ),
}


_FORMS_BY_SERVICE: dict[str, tuple[OfficialFormSpec, ...]] = {}
for _spec in FORMS_CATALOG.values():
    _FORMS_BY_SERVICE[_spec.service_key] = (
        *_FORMS_BY_SERVICE.get(_spec.service_key, ()),
        _spec,
    )


def get_forms_for_service(service_key: str) -> list[OfficialFormSpec]:
    """Return official forms associated with a given MCC service in O(1)."""
    return list(_FORMS_BY_SERVICE.get(service_key, ()))


# ---------------------------------------------------------------------------
# Verified Application Letter Draft Specs
# ---------------------------------------------------------------------------

LETTER_SPECS: dict[str, LetterServiceSpec] = {
    "birth_certificate": LetterServiceSpec(
        service_key="birth_certificate",
        label="Birth Certificate",
        label_kn="ಜನನ ಪ್ರಮಾಣಪತ್ರ",
        recipient_title="The Registrar of Births and Deaths (Health Officer)",
        recipient_address=(
            "Birth & Death Registration Section, Health Wing\n"
            "Mangaluru City Corporation (Mahanagara Palike)\n"
            "M.G. Road, Lalbagh, Mangaluru - 575003"
        ),
        template_ref="MCC/HLTH/BC-LETTER-V1",
        request_types=(
            "Issue of Duplicate / Certified Birth Certificate",
            "Child Name Inclusion in Birth Register",
            "Correction of Details in Birth Certificate",
            "Delayed Birth Registration",
            "New Birth Registration (Home Birth)",
        ),
        fields=(
            FormFieldSpec(
                key="request_type",
                label="Type of Request",
                label_kn="ಅರ್ಜಿಯ ವಿಧ",
                field_type="select",
                required=True,
                options=(
                    "Issue of Duplicate / Certified Birth Certificate",
                    "Child Name Inclusion in Birth Register",
                    "Correction of Details in Birth Certificate",
                    "Delayed Birth Registration",
                    "New Birth Registration (Home Birth)",
                ),
            ),
            FormFieldSpec(
                key="child_name",
                label="Child's Full Name",
                label_kn="ಮಗುವಿನ ಪೂರ್ಣ ಹೆಸರು",
                required=True,
                placeholder="e.g., Aarav Ramesh Shetty",
            ),
            FormFieldSpec(
                key="date_of_birth",
                label="Date of Birth",
                label_kn="ಜನನ ದಿನಾಂಕ",
                field_type="date",
                required=True,
                placeholder="DD-MM-YYYY",
            ),
            FormFieldSpec(
                key="place_of_birth",
                label="Place of Birth (Hospital Name / Home Address)",
                label_kn="ಜನನ ಸ್ಥಳ (ಆಸ್ಪತ್ರೆ ಅಥವಾ ಮನೆಯ ವಿಳಾಸ)",
                required=True,
                placeholder="e.g., KMC Hospital, Attavar, Mangaluru",
            ),
            FormFieldSpec(
                key="father_name",
                label="Father's Full Name",
                label_kn="ತಂದೆಯ ಹೆಸರು",
                required=True,
                placeholder="Father's full name",
            ),
            FormFieldSpec(
                key="mother_name",
                label="Mother's Full Name",
                label_kn="ತಾಯಿಯ ಹೆಸರು",
                required=True,
                placeholder="Mother's full name",
            ),
            FormFieldSpec(
                key="registration_no",
                label="Existing Registration No. & Year (if any)",
                label_kn="ಹಿಂದಿನ ನೋಂದಣಿ ಸಂಖ್ಯೆ (ಇದ್ದರೆ)",
                placeholder="Optional (for duplicate / correction / name inclusion)",
            ),
        ),
        enclosures=(
            "Copy of Hospital Birth Notification / Discharge Summary",
            "Copies of Aadhaar Cards of both Parents",
            "Copy of Parents' Marriage Certificate (if applicable)",
            "Notarized Affidavit / JMFC Court Order (if delayed registration)",
        ),
    ),
    "death_certificate": LetterServiceSpec(
        service_key="death_certificate",
        label="Death Certificate",
        label_kn="ಮರಣ ಪ್ರಮಾಣಪತ್ರ",
        recipient_title="The Registrar of Births and Deaths (Health Officer)",
        recipient_address=(
            "Birth & Death Registration Section, Health Wing\n"
            "Mangaluru City Corporation (Mahanagara Palike)\n"
            "M.G. Road, Lalbagh, Mangaluru - 575003"
        ),
        template_ref="MCC/HLTH/DC-LETTER-V1",
        request_types=(
            "Issue of Certified / Duplicate Death Certificate",
            "New Death Registration (Home / Institutional)",
            "Delayed Death Registration",
            "Correction of Details in Death Certificate",
        ),
        fields=(
            FormFieldSpec(
                key="request_type",
                label="Type of Request",
                label_kn="ಅರ್ಜಿಯ ವಿಧ",
                field_type="select",
                required=True,
                options=(
                    "Issue of Certified / Duplicate Death Certificate",
                    "New Death Registration (Home / Institutional)",
                    "Delayed Death Registration",
                    "Correction of Details in Death Certificate",
                ),
            ),
            FormFieldSpec(
                key="deceased_name",
                label="Deceased Person's Full Name",
                label_kn="ಮೃತ ವ್ಯಕ್ತಿಯ ಪೂರ್ಣ ಹೆಸರು",
                required=True,
                placeholder="Full name of the deceased",
            ),
            FormFieldSpec(
                key="date_of_death",
                label="Date of Death",
                label_kn="ಮರಣ ದಿನಾಂಕ",
                field_type="date",
                required=True,
                placeholder="DD-MM-YYYY",
            ),
            FormFieldSpec(
                key="place_of_death",
                label="Place of Death (Hospital / Home Address)",
                label_kn="ಮರಣ ಸ್ಥಳ (ಆಸ್ಪತ್ರೆ ಅಥವಾ ಮನೆಯ ವಿಳಾಸ)",
                required=True,
                placeholder="e.g., Father Muller Hospital, Kankanady, Mangaluru",
            ),
            FormFieldSpec(
                key="relation",
                label="Applicant's Relationship to Deceased",
                label_kn="ಮೃತರೊಂದಿಗೆ ಅರ್ಜಿದಾರರ ಸಂಬಂಧ",
                required=True,
                placeholder="e.g., Son / Daughter / Spouse",
            ),
            FormFieldSpec(
                key="guardian_or_spouse",
                label="Father's / Husband's / Wife's Name of Deceased",
                label_kn="ಮೃತರ ತಂದೆ / ಪತಿ / ಪತ್ನಿಯ ಹೆಸರು",
                required=True,
                placeholder="Father or spouse name",
            ),
            FormFieldSpec(
                key="registration_no",
                label="Existing Registration No. (if any)",
                label_kn="ಹಿಂದಿನ ನೋಂದಣಿ ಸಂಖ್ಯೆ (ಇದ್ದರೆ)",
                placeholder="Optional",
            ),
        ),
        enclosures=(
            "Medical Certificate of Cause of Death (Form-4 / Form-4A)",
            "Copy of Aadhaar / ID Proof of the Deceased and Applicant",
            "Cremation / Burial Ground Receipt",
            "Notarized Affidavit / JMFC Court Order (if delayed registration)",
        ),
    ),
    "property_tax": LetterServiceSpec(
        service_key="property_tax",
        label="Property Tax",
        label_kn="ಆಸ್ತಿ ತೆರಿಗೆ",
        recipient_title="The Revenue Officer",
        recipient_address=(
            "Revenue Section (SAS Property Tax Counter)\n"
            "Mangaluru City Corporation (Mahanagara Palike)\n"
            "M.G. Road, Lalbagh, Mangaluru - 575003"
        ),
        template_ref="MCC/REV/PT-LETTER-V1",
        request_types=(
            "New Property Assessment / Khata Registration under SAS",
            "Property Tax Calculation / Revision Clarification",
            "Issue of Duplicate Property Tax Receipt / Statement",
            "Khata Transfer / Name Correction in Property Tax Records",
        ),
        fields=(
            FormFieldSpec(
                key="request_type",
                label="Type of Request",
                label_kn="ಅರ್ಜಿಯ ವಿಧ",
                field_type="select",
                required=True,
                options=(
                    "New Property Assessment / Khata Registration under SAS",
                    "Property Tax Calculation / Revision Clarification",
                    "Issue of Duplicate Property Tax Receipt / Statement",
                    "Khata Transfer / Name Correction in Property Tax Records",
                ),
            ),
            FormFieldSpec(
                key="property_id",
                label="Property ID / SAS No. (if existing)",
                label_kn="ಆಸ್ತಿ ಸಂಖ್ಯೆ (Property ID)",
                placeholder="e.g., MCC-PT-10492",
            ),
            FormFieldSpec(
                key="khata_number",
                label="Khata Number (e-Khata / A-Khata / B-Khata)",
                label_kn="ಖಾತಾ ಸಂಖ್ಯೆ",
                required=True,
                placeholder="e.g., 145/2B",
            ),
            FormFieldSpec(
                key="door_ward",
                label="Door Number & Ward Name/Number",
                label_kn="ಬಾಗಿಲು ಸಂಖ್ಯೆ ಮತ್ತು ವಾರ್ಡ್",
                required=True,
                placeholder="Door No. 4-12-89, Ward 28 (Mannagudda)",
            ),
            FormFieldSpec(
                key="survey_no",
                label="Survey R.S. / T.S. Number",
                label_kn="ಸರ್ವೆ R.S. / T.S. ಸಂಖ್ಯೆ",
                placeholder="e.g., R.S. No. 112/4",
            ),
            FormFieldSpec(
                key="property_type",
                label="Property Type & Occupancy",
                label_kn="ಆಸ್ತಿ ವಿಧ ಮತ್ತು ಬಳಕೆ",
                field_type="select",
                required=True,
                options=(
                    "Residential (Self-Occupied)",
                    "Residential (Tenanted)",
                    "Commercial",
                    "Mixed Use",
                    "Vacant Site",
                ),
            ),
        ),
        enclosures=(
            "Copy of Registered Sale Deed / Title Deed & Encumbrance Certificate",
            "Copy of Khata Extract / Survey Sketch",
            "Previous Year Property Tax Paid Receipt (if applicable)",
            "Applicant Aadhaar / Identity Proof copy",
        ),
    ),
    "trade_licence": LetterServiceSpec(
        service_key="trade_licence",
        label="Trade Licence",
        label_kn="ವ್ಯಾಪಾರ ಪರವಾನಗಿ",
        recipient_title="The Health Officer",
        recipient_address=(
            "Trade License Section (Health Wing, Ground Floor)\n"
            "Mangaluru City Corporation (Mahanagara Palike)\n"
            "M.G. Road, Lalbagh, Mangaluru - 575003"
        ),
        template_ref="MCC/HLTH/TL-LETTER-V1",
        request_types=(
            "Application for New Trade Licence",
            "Renewal of Existing Trade Licence",
            "Amendment / Address or Name Update in Trade Licence",
            "Surrender / Closure of Trade Licence",
        ),
        fields=(
            FormFieldSpec(
                key="request_type",
                label="Type of Request",
                label_kn="ಅರ್ಜಿಯ ವಿಧ",
                field_type="select",
                required=True,
                options=(
                    "Application for New Trade Licence",
                    "Renewal of Existing Trade Licence",
                    "Amendment / Address or Name Update in Trade Licence",
                    "Surrender / Closure of Trade Licence",
                ),
            ),
            FormFieldSpec(
                key="firm_name",
                label="Shop / Business / Firm Name",
                label_kn="ಅಂಗಡಿ / ಸಂಸ್ಥೆಯ ಹೆಸರು",
                required=True,
                placeholder="e.g., Coastal Fresh Bakery",
            ),
            FormFieldSpec(
                key="trade_category",
                label="Nature / Category of Trade",
                label_kn="ವ್ಯಾಪಾರದ ವಿಧ",
                required=True,
                placeholder="e.g., Bakery & Confectionery",
            ),
            FormFieldSpec(
                key="shop_address",
                label="Shop Address, Door No. & Ward",
                label_kn="ಅಂಗಡಿಯ ವಿಳಾಸ, ಬಾಗಿಲು ಸಂಖ್ಯೆ ಮತ್ತು ವಾರ್ಡ್",
                required=True,
                placeholder="Shop 3, Door No. 4-12-89, Ward 28, Lalbagh",
            ),
            FormFieldSpec(
                key="shop_area_sqft",
                label="Shop Area (sq. ft.) & Ownership",
                label_kn="ಅಂಗಡಿ ವಿಸ್ತೀರ್ಣ ಮತ್ತು ಮಾಲೀಕತ್ವ",
                required=True,
                placeholder="e.g., 350 sq. ft. (Rented)",
            ),
            FormFieldSpec(
                key="previous_licence_no",
                label="Existing / Previous Licence No. (if Renewal/Closure)",
                label_kn="ಹಿಂದಿನ ಪರವಾನಗಿ ಸಂಖ್ಯೆ (ಇದ್ದರೆ)",
                placeholder="Optional",
            ),
        ),
        enclosures=(
            "Copies of Applicant Aadhaar Card and PAN Card",
            "Up-to-date Commercial Property Tax Paid Receipt",
            "Rental / Lease Agreement & Owner NOC (if rented premises)",
            "Shop Exterior/Interior Photographs & Applicant Photo",
            "Previous Trade Licence Certificate (for Renewal / Surrender)",
        ),
    ),
    "general": LetterServiceSpec(
        service_key="general",
        label="General MCC Application",
        label_kn="ಸಾಮಾನ್ಯ MCC ಅರ್ಜಿ",
        recipient_title="The Commissioner",
        recipient_address=(
            "Mangaluru City Corporation (Mahanagara Palike)\n"
            "M.G. Road, Lalbagh, Mangaluru - 575003"
        ),
        template_ref="MCC/GEN/APP-LETTER-V1",
        request_types=("Civic Service Request / Representation",),
        fields=(
            FormFieldSpec(
                key="request_type",
                label="Subject / Request Category",
                label_kn="ವಿಷಯ / ಅರ್ಜಿಯ ವಿಧ",
                required=True,
                placeholder="e.g., Request for Municipal Service Assistance",
            ),
            FormFieldSpec(
                key="ward_no",
                label="Ward Name / Number",
                label_kn="ವಾರ್ಡ್ ಹೆಸರು / ಸಂಖ್ಯೆ",
                placeholder="e.g., Ward 28 - Mannagudda",
            ),
        ),
        enclosures=(
            "Copy of Applicant Aadhaar / Identity Proof",
            "Relevant Supporting Documents",
        ),
    ),
}
