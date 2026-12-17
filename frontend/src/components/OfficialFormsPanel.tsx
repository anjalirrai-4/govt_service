import { useState } from "react";
import { CheckCircle2, Download, FileCheck2, FileText, Loader2, Sparkles } from "lucide-react";
import { downloadBlankFormPdf, type FormRef } from "../api/client";
import type { UiLang, UiStrings } from "../i18n";

interface OfficialFormsPanelProps {
  forms: FormRef[];
  assistPrompt?: string | null;
  isLatest: boolean;
  disabled?: boolean;
  lang: UiLang;
  strings: UiStrings;
  onSelectAssistChoice: (choiceText: string) => void;
  onOpenLetterModalForService?: (serviceKey: string) => void;
}

export function OfficialFormsPanel({
  forms,
  assistPrompt,
  isLatest,
  disabled,
  lang,
  strings,
  onSelectAssistChoice,
}: OfficialFormsPanelProps) {
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  if (forms.length === 0) return null;

  async function handleDownloadBlank(formId: string) {
    setErr(null);
    setDownloadingId(formId);
    try {
      await downloadBlankFormPdf(formId, lang);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not download PDF form.");
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <div className="mt-4 rounded-civic border border-primary/25 bg-primary-tint/35 p-4">
      <div className="flex items-center gap-2">
        <FileCheck2 className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
        <h3 className="text-xs font-semibold uppercase tracking-wider text-primary">
          {strings.officialFormsHeading}
        </h3>
      </div>

      <ul className="mt-2.5 space-y-2">
        {forms.map((f) => (
          <li
            key={f.form_id}
            className="flex flex-col gap-2 rounded-civic border border-border bg-surface px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-ink">{f.title}</span>
                <span
                  className={`inline-flex items-center gap-1 rounded-civic px-1.5 py-0.5 text-[11px] font-medium ${
                    f.is_official_govt_pdf
                      ? "bg-primary-tint text-primary"
                      : "bg-surface-muted text-ink-muted"
                  }`}
                >
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  {f.is_official_govt_pdf ? strings.officialGovtBadge : strings.verifiedDraftBadge}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-ink-muted">{f.subtitle}</p>
            </div>
            <button
              type="button"
              onClick={() => void handleDownloadBlank(f.form_id)}
              disabled={downloadingId === f.form_id}
              className="inline-flex min-h-[38px] shrink-0 items-center justify-center gap-1.5 rounded-civic border border-primary/40 bg-paper px-3 text-xs font-medium text-primary transition-colors hover:border-primary hover:bg-primary-tint disabled:opacity-50"
            >
              {downloadingId === f.form_id ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{strings.downloadBlankPdf}</span>
            </button>
          </li>
        ))}
      </ul>

      {err ? (
        <p className="mt-2 text-xs font-medium text-error-ink">{err}</p>
      ) : null}

      {isLatest && assistPrompt ? (
        <div className="mt-3 border-t border-primary/20 pt-3">
          <p className="text-sm font-medium text-ink">{assistPrompt}</p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={disabled}
              onClick={() => onSelectAssistChoice("Yes, help me fill the form")}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-civic bg-primary px-3.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-primary-hover disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{strings.assistYesForm}</span>
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onSelectAssistChoice("Yes, draft an application letter")}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-civic border border-primary bg-surface px-3.5 text-xs font-medium text-primary transition-colors hover:bg-primary-tint disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{strings.assistYesLetter}</span>
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onSelectAssistChoice("No, I'll fill it myself")}
              className="inline-flex min-h-[40px] items-center rounded-civic border border-border bg-paper px-3.5 text-xs font-medium text-ink-muted transition-colors hover:bg-surface-muted hover:text-ink disabled:opacity-50"
            >
              {strings.assistNoThanks}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
