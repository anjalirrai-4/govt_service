import { useEffect, useState } from "react";
import { CheckCircle2, Download, FileText, Loader2, Printer, X } from "lucide-react";
import {
  downloadLetterPdf,
  fetchFormsCatalog,
  generateApplicationLetter,
  type LetterQuestion,
  type LetterSpecItem,
  type ServiceItem,
} from "../api/client";
import type { UiLang } from "../i18n";

interface LetterGeneratorModalProps {
  open: boolean;
  onClose: () => void;
  services: ServiceItem[];
  lang: UiLang;
  initialServiceKey?: string;
}

const FALLBACK_LETTER_SPECS: Record<string, LetterSpecItem> = {
  birth_certificate: {
    service_key: "birth_certificate",
    label: "Birth Certificate",
    label_kn: "ಜನನ ಪ್ರಮಾಣಪತ್ರ",
    recipient_title: "The Registrar of Births and Deaths (Health Officer)",
    recipient_address:
      "Birth & Death Registration Section, Health Wing\nMangaluru City Corporation (Mahanagara Palike)\nM.G. Road, Lalbagh, Mangaluru - 575003",
    template_ref: "MCC/HLTH/BC-LETTER-V1",
    request_types: [
      "Issue of Duplicate / Certified Birth Certificate",
      "Child Name Inclusion in Birth Register",
      "Correction of Details in Birth Certificate",
      "Delayed Birth Registration",
    ],
    enclosures: [
      "Copy of Hospital Birth Notification / Discharge Summary",
      "Copies of Aadhaar Cards of both Parents",
    ],
    fields: [
      { key: "request_type", label: "Type of Request", field_type: "select", required: true, placeholder: "", options: ["Issue of Duplicate / Certified Birth Certificate", "Child Name Inclusion in Birth Register", "Correction of Details in Birth Certificate", "Delayed Birth Registration"] },
      { key: "child_name", label: "Child's Full Name", field_type: "text", required: true, placeholder: "e.g., Aarav Ramesh Shetty", options: [] },
      { key: "date_of_birth", label: "Date of Birth", field_type: "date", required: true, placeholder: "DD-MM-YYYY", options: [] },
      { key: "place_of_birth", label: "Place of Birth (Hospital / Home)", field_type: "text", required: true, placeholder: "KMC Hospital, Attavar, Mangaluru", options: [] },
      { key: "father_name", label: "Father's Full Name", field_type: "text", required: true, placeholder: "Father's full name", options: [] },
      { key: "mother_name", label: "Mother's Full Name", field_type: "text", required: true, placeholder: "Mother's full name", options: [] },
    ],
  },
};

export function LetterGeneratorModal({
  open,
  onClose,
  services,
  lang,
  initialServiceKey,
}: LetterGeneratorModalProps) {
  const isKn = lang === "kn";
  const [letterSpecs, setLetterSpecs] = useState<Record<string, LetterSpecItem>>(FALLBACK_LETTER_SPECS);
  const [fullName, setFullName] = useState("");
  const [address, setAddress] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [place, setPlace] = useState("Mangaluru");
  const [letterDate, setLetterDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [serviceKey, setServiceKey] = useState(
    initialServiceKey || services[0]?.key || "birth_certificate"
  );
<<<<<<< HEAD
  const [letterLang, setLetterLang] = useState<"en" | "kn">("en");
=======
>>>>>>> 563fcfd4930922cc227bea76b07456cbd2b7abd5
  const [reason, setReason] = useState("");
  const [questions, setQuestions] = useState<LetterQuestion[]>([]);
  const [extraDetails, setExtraDetails] = useState<Record<string, string>>({});
  const [letterText, setLetterText] = useState("");
  const [enclosures, setEnclosures] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    fetchFormsCatalog()
      .then((data) => {
        if (data.letters && Object.keys(data.letters).length > 0) {
          setLetterSpecs(data.letters);
        }
      })
      .catch(() => {
        // keep fallback specs
      });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (initialServiceKey) {
      setServiceKey(initialServiceKey);
    }
  }, [initialServiceKey]);

  if (!open) return null;

  const activeSpec = letterSpecs[serviceKey] ?? letterSpecs.general ?? Object.values(letterSpecs)[0];

  function handleServiceChange(nextKey: string) {
    setServiceKey(nextKey);
    setQuestions([]);
    setExtraDetails({});
    setLetterText("");
    setEnclosures([]);
    setError(null);
  }

  function formatDateForLetter(iso: string): string {
    const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    return m ? `${m[3]}-${m[2]}-${m[1]}` : iso;
  }

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!fullName.trim() || !address.trim()) {
      setError(
        isKn
          ? "ದಯವಿಟ್ಟು ನಿಮ್ಮ ಪೂರ್ಣ ಹೆಸರು ಮತ್ತು ವಿಳಾಸವನ್ನು ನಮೂದಿಸಿ."
          : "Please fill in your full name and residential address."
      );
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const resp = await generateApplicationLetter({
        full_name: fullName.trim(),
        address: address.trim(),
        phone: phone.trim(),
        email: email.trim(),
        place: place.trim() || "Mangaluru",
        letter_date: formatDateForLetter(letterDate),
        service_key: serviceKey,
        reason: reason.trim(),
<<<<<<< HEAD
        language: letterLang,
=======
        language: lang,
>>>>>>> 563fcfd4930922cc227bea76b07456cbd2b7abd5
        extra_details: extraDetails,
      });
      if (resp.status === "needs_info" && resp.questions?.length) {
        setQuestions(resp.questions);
        setLetterText("");
      } else {
        setQuestions([]);
        setLetterText(resp.letter_text || "");
        setEnclosures(resp.enclosures ?? activeSpec?.enclosures ?? []);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate letter.");
    } finally {
      setLoading(false);
    }
  }

  async function handleDownloadPdf() {
    if (!fullName.trim() || !address.trim()) {
      setError("Please fill in your full name and residential address first.");
      return;
    }
    setError(null);
    setDownloadingPdf(true);
    try {
      await downloadLetterPdf({
        full_name: fullName.trim(),
        address: address.trim(),
        phone: phone.trim(),
        email: email.trim(),
        place: place.trim() || "Mangaluru",
        letter_date: formatDateForLetter(letterDate),
        service_key: serviceKey,
        reason: reason.trim(),
        language: letterLang,
        extra_details: extraDetails,
        letter_text: letterText.trim(),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate PDF.");
    } finally {
      setDownloadingPdf(false);
    }
  }
73
 

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="letter-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-xs"
    >
      <div className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-sheet border border-border bg-paper shadow-xl">
        <div className="flex items-center justify-between border-b border-border bg-surface px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <FileText className="h-5 w-5 text-primary" aria-hidden="true" />
            <div>
              <h2 id="letter-modal-title" className="font-serif text-base font-semibold text-ink">
                {isKn ? "ಅಧಿಕೃತ MCC ಅರ್ಜಿ ಪತ್ರ ಕರಡು ತಯಾರಕ" : "MCC Verified Application Letter Draft"}
              </h2>
              {activeSpec ? (
                <p className="flex items-center gap-1 text-[11px] text-primary">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  <span>
                    Verified Template: {activeSpec.template_ref} &middot; Print &amp; Sign Ready PDF
                  </span>
                </p>
              ) : null}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="inline-flex h-8 w-8 items-center justify-center rounded-civic text-ink-muted hover:bg-surface-muted hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleGenerate} className="flex-1 space-y-4 overflow-y-auto p-5">
          <div className="grid gap-4 md:grid-cols-2">
            {/* Box 1: Personal Details */}
            <div className="rounded-civic border border-border bg-surface p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                {isKn ? "1. ಅರ್ಜಿದಾರರ ವಿವರಗಳು (From)" : "1. Applicant Details (From)"}
              </h3>
              <div className="space-y-3">
                <div>
                  <label htmlFor="lt-full-name" className="mb-1 block text-xs font-medium text-ink">
                    {isKn ? "ಪೂರ್ಣ ಹೆಸರು *" : "Full Name *"}
                  </label>
                  <input
                    id="lt-full-name"
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g., Ramesh Shetty"
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="lt-address" className="mb-1 block text-xs font-medium text-ink">
                    {isKn ? "ವಾಸಸ್ಥಳ ವಿಳಾಸ *" : "Residential Address *"}
                  </label>
                  <textarea
                    id="lt-address"
                    rows={2}
                    required
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Door No, Street, Locality, Mangaluru - 575003"
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="lt-phone" className="mb-1 block text-xs font-medium text-ink">
                      {isKn ? "ಮೊಬೈಲ್" : "Mobile"}
                    </label>
                    <input
                      id="lt-phone"
                      type="tel"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="98XXXXXXXX"
                      className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                    />
                  </div>
                  <div>
                    <label htmlFor="lt-email" className="mb-1 block text-xs font-medium text-ink">
                      {isKn ? "ಇ-ಮೇಲ್" : "Email"}
                    </label>
                    <input
                      id="lt-email"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="name@email.com"
                      className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="lt-place" className="mb-1 block text-xs font-medium text-ink">
                      {isKn ? "ಸ್ಥಳ" : "Place"}
                    </label>
                    <input
                      id="lt-place"
                      type="text"
                      value={place}
                      onChange={(e) => setPlace(e.target.value)}
                      className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                    />
                  </div>
                  <div>
                    <label htmlFor="lt-date" className="mb-1 block text-xs font-medium text-ink">
                      {isKn ? "ದಿನಾಂಕ" : "Date"}
                    </label>
                    <input
                      id="lt-date"
                      type="date"
                      value={letterDate}
                      onChange={(e) => setLetterDate(e.target.value)}
                      className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* Box 2: MCC Service & Recipient */}
            <div className="rounded-civic border border-border bg-surface p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                {isKn ? "2. ಇಲಾಖೆ ಮತ್ತು ಅರ್ಜಿಯ ವಿವರ" : "2. MCC Department & Reason"}
              </h3>
              <div className="space-y-3">
                <div>
                  <label htmlFor="lt-service" className="mb-1 block text-xs font-medium text-ink">
                    {isKn ? "MCC ಸೇವೆ *" : "MCC Service *"}
                  </label>
                  <select
                    id="lt-service"
                    value={serviceKey}
                    onChange={(e) => handleServiceChange(e.target.value)}
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  >
                    {services.map((s) => (
                      <option key={s.key} value={s.key}>
                        {s.label}
                      </option>
                    ))}
                    <option value="general">
                      {isKn ? "ಸಾಮಾನ್ಯ MCC ಅರ್ಜಿ (ಆಯುಕ್ತರು)" : "General MCC Application (Commissioner)"}
                    </option>
                  </select>
                </div>

                {activeSpec ? (
                  <div className="rounded-civic border border-border bg-paper px-3 py-2 text-xs text-ink-muted">
                    <span className="font-semibold text-ink">To: </span>
                    {activeSpec.recipient_title},{" "}
                    {activeSpec.recipient_address.replace(/\n/g, ", ")}
                  </div>
                ) : null}

                <div>
<<<<<<< HEAD
                  <label htmlFor="lt-lang" className="mb-1 block text-xs font-medium text-ink">
                    {isKn ? "ಪತ್ರದ ಭಾಷೆ" : "Letter Language"}
                  </label>
                  <select
                    id="lt-lang"
                    value={letterLang}
                    onChange={(e) => setLetterLang(e.target.value as "en" | "kn")}
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  >
                    <option value="en">English (Default)</option>
                    <option value="kn">Kannada (ಕನ್ನಡ)</option>
                  </select>
                </div>
                <div>
=======
>>>>>>> 563fcfd4930922cc227bea76b07456cbd2b7abd5
                  <label htmlFor="lt-reason" className="mb-1 block text-xs font-medium text-ink">
                    {isKn ? "ಹೆಚ್ಚುವರಿ ವಿವರಗಳು / ಕಾರಣ" : "Additional Reason / Context"}
                  </label>
                  <textarea
                    id="lt-reason"
                    rows={4}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="Briefly explain your request (e.g., applying for child's name inclusion and certified copy for school admission)..."
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Box 3: Service-Specific Accurate Fields */}
          {activeSpec && activeSpec.fields.length > 0 ? (
            <div className="rounded-civic border border-border bg-surface p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                {isKn
                  ? `3. ${activeSpec.label_kn} ಅಗತ್ಯ ವಿವರಗಳು`
                  : `3. ${activeSpec.label} Required Details`}
              </h3>
              <div className="grid gap-3 sm:grid-cols-2">
                {activeSpec.fields.map((fld) => {
                  const id = `lt-fld-${fld.key}`;
                  const val = extraDetails[fld.key] || "";
                  return (
                    <div key={fld.key}>
                      <label htmlFor={id} className="mb-1 block text-xs font-medium text-ink">
                        {isKn && fld.label_kn ? fld.label_kn : fld.label}
                        {fld.required ? " *" : ""}
                      </label>
                      {fld.field_type === "select" && fld.options.length > 0 ? (
                        <select
                          id={id}
                          required={fld.required}
                          value={val}
                          onChange={(e) =>
                            setExtraDetails((prev) => ({ ...prev, [fld.key]: e.target.value }))
                          }
                          className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                        >
                          <option value="">-- Select --</option>
                          {fld.options.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <input
                          id={id}
                          type={fld.field_type === "date" ? "text" : "text"}
                          required={fld.required}
                          value={val}
                          placeholder={fld.placeholder}
                          onChange={(e) =>
                            setExtraDetails((prev) => ({ ...prev, [fld.key]: e.target.value }))
                          }
                          className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                        />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : null}

          {questions.length > 0 && (
            <div className="rounded-civic border border-primary/40 bg-primary-tint/50 p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-primary">
                Additional Clarifying Details
              </h3>
              <div className="grid gap-3 sm:grid-cols-2">
                {questions.map((q) => (
                  <div key={q.key}>
                    <label htmlFor={`lt-q-${q.key}`} className="mb-1 block text-xs font-medium text-ink">
                      {q.label} *
                    </label>
                    <input
                      id={`lt-q-${q.key}`}
                      type="text"
                      required
                      value={extraDetails[q.key] || ""}
                      onChange={(e) =>
                        setExtraDetails((prev) => ({ ...prev, [q.key]: e.target.value }))
                      }
                      className="w-full rounded-civic border border-border bg-paper px-3 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          {error && (
            <div role="alert" className="rounded-civic border border-amber-border bg-amber-bg px-3 py-2 text-sm text-amber-ink">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
            <p className="flex items-center gap-1.5 text-xs text-ink-muted">
              <Printer className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>
                {isKn
                  ? "PDF ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ, ಪ್ರಿಂಟ್ ತೆಗೆದು ಸಹಿ ಮಾಡಿ ಸಲ್ಲಿಸಿ."
                  : "Verified draft PDF includes official address, enclosures & signature block — just print and sign."}
              </span>
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="submit"
                disabled={loading || downloadingPdf}
                className="inline-flex min-h-[40px] items-center gap-2 rounded-civic border border-primary bg-surface px-4 text-sm font-medium text-primary hover:bg-primary-tint disabled:opacity-50"
              >
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
                <span>{loading ? "Drafting..." : isKn ? "ಕರಡು ಪೂರ್ವವೀಕ್ಷಣೆ" : "Preview Draft"}</span>
              </button>
              <button
                type="button"
                onClick={() => void handleDownloadPdf()}
                disabled={loading || downloadingPdf}
                className="inline-flex min-h-[40px] items-center gap-2 rounded-civic bg-primary px-4 text-sm font-medium text-white shadow-xs hover:bg-primary-hover disabled:opacity-50"
              >
                {downloadingPdf ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Download className="h-4 w-4" />
                )}
                <span>
                  {downloadingPdf
                    ? "Preparing PDF..."
                    : isKn
                      ? "ಮುದ್ರಣ PDF ಡೌನ್‌ಲೋಡ್"
                      : "Download Print-Ready PDF"}
                </span>
              </button>
            </div>
          </div>

          {letterText && (
            <div className="rounded-civic border border-border bg-surface p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  Generated Draft Preview (Editable before PDF export)
                </h3>
                {enclosures.length > 0 ? (
                  <span className="text-[11px] font-medium text-primary">
                    {enclosures.length} Verified Enclosures Included
                  </span>
                ) : null}
              </div>
              <textarea
                rows={12}
                value={letterText}
                onChange={(e) => setLetterText(e.target.value)}
                aria-label="Editable application letter preview"
                className="w-full rounded-civic border border-border bg-paper p-3 font-serif text-sm leading-relaxed text-ink focus:border-primary focus:outline-none"
              />
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
