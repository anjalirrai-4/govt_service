import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Download, FileText, Loader2, Printer } from "lucide-react";
import {
  downloadFilledFormPdf,
  downloadLetterPdf,
  type AssistStateMeta,
} from "../api/client";
import type { UiLang, UiStrings } from "../i18n";

interface FormAssistMessageProps {
  reply: string;
  assistState: AssistStateMeta | null;
  draftValues: Record<string, string>;
  onUpdateDraftValue: (key: string, value: string) => void;
  isLatest: boolean;
  disabled?: boolean;
  lang: UiLang;
  strings: UiStrings;
  onSendChat: (text: string) => void;
}

export function FormAssistMessage({
  reply,
  assistState,
  draftValues,
  onUpdateDraftValue,
  isLatest,
  disabled,
  lang,
  strings,
  onSendChat,
}: FormAssistMessageProps) {
  const [expanded, setExpanded] = useState(Boolean(assistState?.ready));
  const [downloading, setDownloading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const fields = assistState?.fields ?? [];
  const requiredFields = fields.filter((f) => f.required);
  const filledRequiredCount = requiredFields.filter(
    (f) => (draftValues[f.key] || "").trim().length > 0
  ).length;
  const isAllReqFilled =
    requiredFields.length > 0 && filledRequiredCount === requiredFields.length;
  const canDownload = Boolean(assistState?.ready || isAllReqFilled);

  async function handleDownloadPdf() {
    if (!assistState) return;
    setErr(null);
    setDownloading(true);
    try {
      if (assistState.mode === "form" && assistState.form_id) {
        await downloadFilledFormPdf(assistState.form_id, draftValues, lang);
      } else {
        const extra: Record<string, string> = {};
        for (const f of fields) {
          if (!["full_name", "address", "phone", "email", "reason"].includes(f.key)) {
            if (draftValues[f.key]?.trim()) extra[f.key] = draftValues[f.key].trim();
          }
        }
        await downloadLetterPdf({
          full_name: draftValues.full_name?.trim() || "Applicant",
          address: draftValues.address?.trim() || "Mangaluru",
          phone: draftValues.phone?.trim() || "",
          email: draftValues.email?.trim() || "",
          service_key: assistState.service || "general",
          reason: draftValues.reason?.trim() || "",
          extra_details: extra,
          language: lang,
          use_ai_polish: false,
        });
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not generate PDF.");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <article className="civic-fade-in rounded-sheet border border-border border-t-2 border-t-primary bg-surface p-5">
      <div className="flex items-start gap-2.5">
        <FileText className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <div className="whitespace-pre-wrap text-[15px] leading-relaxed text-ink">
            {reply}
          </div>

          {assistState && isLatest ? (
            <div className="mt-4 rounded-civic border border-border bg-paper p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-xs font-medium text-ink-muted">
                  <CheckCircle2
                    className={`h-4 w-4 ${canDownload ? "text-primary" : "text-ink-muted"}`}
                    aria-hidden="true"
                  />
                  <span>
                    {assistState.title} ({filledRequiredCount}/{requiredFields.length} required)
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setExpanded((v) => !v)}
                    className="inline-flex min-h-[34px] items-center gap-1 rounded-civic border border-border bg-surface px-2.5 text-xs font-medium text-ink hover:bg-surface-muted"
                  >
                    <span>{strings.quickFillToggle}</span>
                    {expanded ? (
                      <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                  </button>

                  {!canDownload ? (
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() => onSendChat("cancel")}
                      className="inline-flex min-h-[34px] items-center rounded-civic border border-border bg-surface px-2.5 text-xs font-medium text-ink-muted hover:text-ink disabled:opacity-50"
                    >
                      {strings.cancelAssist}
                    </button>
                  ) : null}
                </div>
              </div>

              {expanded ? (
                <div className="mt-3 grid gap-2.5 border-t border-border pt-3 sm:grid-cols-2">
                  {fields.map((fld) => {
                    const inputId = `assist-${assistState.service}-${fld.key}`;
                    const val = draftValues[fld.key] ?? "";
                    return (
                      <div
                        key={fld.key}
                        className={fld.field_type === "textarea" ? "sm:col-span-2" : ""}
                      >
                        <label
                          htmlFor={inputId}
                          className="mb-1 block text-xs font-medium text-ink"
                        >
                          {fld.label}
                          {fld.required ? " *" : ""}
                        </label>
                        {fld.field_type === "select" && fld.options.length > 0 ? (
                          <select
                            id={inputId}
                            value={val}
                            onChange={(e) => onUpdateDraftValue(fld.key, e.target.value)}
                            className="w-full rounded-civic border border-border bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-primary focus:outline-none"
                          >
                            <option value="">-- Select --</option>
                            {fld.options.map((opt) => (
                              <option key={opt} value={opt}>
                                {opt}
                              </option>
                            ))}
                          </select>
                        ) : fld.field_type === "textarea" ? (
                          <textarea
                            id={inputId}
                            rows={2}
                            value={val}
                            placeholder={fld.placeholder}
                            onChange={(e) => onUpdateDraftValue(fld.key, e.target.value)}
                            className="w-full rounded-civic border border-border bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-primary focus:outline-none"
                          />
                        ) : (
                          <input
                            id={inputId}
                            type={
                              fld.field_type === "date"
                                ? "text"
                                : fld.field_type === "email"
                                  ? "email"
                                  : fld.field_type === "tel"
                                    ? "tel"
                                    : "text"
                            }
                            value={val}
                            placeholder={fld.placeholder}
                            onChange={(e) => onUpdateDraftValue(fld.key, e.target.value)}
                            className="w-full rounded-civic border border-border bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-primary focus:outline-none"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : null}

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
                <p className="flex items-center gap-1.5 text-xs text-ink-muted">
                  <Printer className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span>{strings.printSignNote}</span>
                </p>
                <button
                  type="button"
                  onClick={() => void handleDownloadPdf()}
                  disabled={downloading}
                  className="inline-flex min-h-[38px] items-center gap-1.5 rounded-civic bg-primary px-3.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-primary-hover disabled:opacity-50"
                >
                  {downloading ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>{strings.downloadFilledPdf}</span>
                </button>
              </div>

              {err ? (
                <p className="mt-2 text-xs font-medium text-error-ink">{err}</p>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </article>
  );
}
