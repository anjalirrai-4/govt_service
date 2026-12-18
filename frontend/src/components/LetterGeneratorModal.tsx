import { useState } from "react";
import { Download, FileText, Loader2, X } from "lucide-react";
import { generateApplicationLetter, type LetterQuestion, type ServiceItem } from "../api/client";
import type { UiLang } from "../i18n";

interface LetterGeneratorModalProps {
  open: boolean;
  onClose: () => void;
  services: ServiceItem[];
  lang: UiLang;
}

export function LetterGeneratorModal({
  open,
  onClose,
  services,
}: LetterGeneratorModalProps) {
  const [fullName, setFullName] = useState("");
  const [address, setAddress] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [serviceKey, setServiceKey] = useState(services[0]?.key || "birth_certificate");
  const [letterLang, setLetterLang] = useState<"en" | "kn">("en");
  const [reason, setReason] = useState("");
  const [questions, setQuestions] = useState<LetterQuestion[]>([]);
  const [extraDetails, setExtraDetails] = useState<Record<string, string>>({});
  const [letterText, setLetterText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!fullName.trim() || !address.trim() || !reason.trim()) {
      setError("Please fill in your name, address, and reason for the letter.");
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
        service_key: serviceKey,
        reason: reason.trim(),
        language: letterLang,
        extra_details: questions.length > 0 ? extraDetails : undefined,
      });
      if (resp.status === "needs_info" && resp.questions?.length) {
        setQuestions(resp.questions);
        setLetterText("");
      } else {
        setQuestions([]);
        setLetterText(resp.letter_text || "");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate letter.");
    } finally {
      setLoading(false);
    }
  }

  function handleDownloadWord() {
    if (!letterText.trim()) return;
    const escaped = letterText
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/\n/g, "<br/>");
    const html = `
      <html xmlns:o="urn:schemas-microsoft-com:office:office"
            xmlns:w="urn:schemas-microsoft-com:office:word"
            xmlns="http://www.w3.org/TR/REC-html40">
      <head><meta charset="utf-8"><title>Application Letter</title></head>
      <body style="font-family: 'Times New Roman', serif; font-size: 12pt; line-height: 1.6; margin: 1in;">
        <div>${escaped}</div>
      </body>
      </html>
    `;
    const blob = new Blob([html], { type: "application/msword;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${serviceKey}_application_letter.doc`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="AI Application Letter Generator"
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-xs"
    >
      <div className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-sheet border border-border bg-paper shadow-xl">
        <div className="flex items-center justify-between border-b border-border bg-surface px-5 py-3.5">
          <div className="flex items-center gap-2">
            <FileText className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="font-serif text-base font-semibold text-ink">
              AI Application Letter Generator
            </h2>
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
                1. Personal Details
              </h3>
              <div className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink">Full Name *</label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g., Ramesh Shetty"
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink">Address *</label>
                  <textarea
                    rows={2}
                    required
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="House/Flat No, Street, Mangaluru - 575001"
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-ink">Phone</label>
                    <input
                      type="text"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="98XXXXXXXX"
                      className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-ink">Email</label>
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="name@email.com"
                      className="w-full rounded-civic border border-border bg-paper px-2.5 py-1.5 text-sm text-ink focus:border-primary focus:outline-none"
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* Box 2: Letter Details */}
            <div className="rounded-civic border border-border bg-surface p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                2. Letter Details
              </h3>
              <div className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink">MCC Service *</label>
                  <select
                    value={serviceKey}
                    onChange={(e) => setServiceKey(e.target.value)}
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  >
                    {services.length > 0 ? (
                      services.map((s) => (
                        <option key={s.key} value={s.key}>
                          {s.label}
                        </option>
                      ))
                    ) : (
                      <>
                        <option value="birth_certificate">Birth certificate</option>
                        <option value="death_certificate">Death certificate</option>
                        <option value="property_tax">Property tax</option>
                        <option value="trade_licence">Trade licence</option>
                      </>
                    )}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink">Letter Language</label>
                  <select
                    value={letterLang}
                    onChange={(e) => setLetterLang(e.target.value as "en" | "kn")}
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  >
                    <option value="en">English (Default)</option>
                    <option value="kn">Kannada (ಕನ್ನಡ)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink">
                    Reason &amp; Details *
                  </label>
                  <textarea
                    rows={5}
                    required
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="Describe why you need this letter (e.g., applying for a duplicate birth certificate for school admission)..."
                    className="w-full rounded-civic border border-border bg-paper px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none"
                  />
                </div>
              </div>
            </div>
          </div>

          {questions.length > 0 && (
            <div className="rounded-civic border border-primary/40 bg-primary-tint/50 p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-primary">
                3. Additional Details Needed
              </h3>
              <div className="grid gap-3 sm:grid-cols-2">
                {questions.map((q) => (
                  <div key={q.key}>
                    <label className="mb-1 block text-xs font-medium text-ink">
                      {q.label} *
                    </label>
                    <input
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
            <div className="rounded-civic border border-amber-border bg-amber-bg px-3 py-2 text-sm text-amber-ink">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-end gap-2">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex min-h-[40px] items-center gap-2 rounded-civic bg-primary px-4 text-sm font-medium text-white hover:bg-primary/90 disabled:opacity-50"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
              <span>{loading ? "Generating..." : "Generate Letter"}</span>
            </button>
            {letterText && (
              <button
                type="button"
                onClick={handleDownloadWord}
                className="inline-flex min-h-[40px] items-center gap-2 rounded-civic border border-primary bg-primary-tint px-4 text-sm font-medium text-primary hover:bg-primary/10"
              >
                <Download className="h-4 w-4" />
                <span>Download Word (.doc)</span>
              </button>
            )}
          </div>

          {letterText && (
            <div className="rounded-civic border border-border bg-surface p-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Generated Letter Preview
              </h3>
              <pre className="whitespace-pre-wrap font-serif text-sm leading-relaxed text-ink">
                {letterText}
              </pre>
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
