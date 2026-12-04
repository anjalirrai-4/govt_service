import { Mic, Square } from "lucide-react";
import type { ServiceItem } from "../api/client";
import type { UiStrings } from "../i18n";

interface EmptyStateProps {
  strings: UiStrings;
  services: ServiceItem[];
  onSelectService: (service: ServiceItem) => void;
  recording: boolean;
  elapsedSec: number;
  onToggleVoice: () => void;
  voiceDisabled?: boolean;
}

export function EmptyState({
  strings,
  services,
  onSelectService,
  recording,
  elapsedSec,
  onToggleVoice,
  voiceDisabled,
}: EmptyStateProps) {
  const timer = `0:${String(elapsedSec).padStart(2, "0")}`;

  return (
    <section className="rounded-sheet border border-border bg-surface p-6">
      <h2 className="font-serif text-xl font-semibold text-ink">{strings.emptyHeading}</h2>
      <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">{strings.voiceEmptySub}</p>

      <div className="mt-4">
        <button
          type="button"
          onClick={onToggleVoice}
          disabled={voiceDisabled}
          className={`inline-flex min-h-[48px] w-full items-center justify-center gap-2.5 rounded-civic border px-5 py-2.5 text-base font-semibold transition-colors disabled:opacity-50 ${
            recording
              ? "border-accent bg-accent text-white"
              : "border-primary bg-primary text-white hover:bg-primary-hover"
          }`}
        >
          {recording ? (
            <>
              <Square className="h-5 w-5" aria-hidden="true" />
              <span>
                {strings.voiceListening} ({timer}) — {strings.voiceStopAndSend}
              </span>
            </>
          ) : (
            <>
              <Mic className="h-5 w-5" aria-hidden="true" />
              <span>{strings.voiceTapToSpeak}</span>
            </>
          )}
        </button>
      </div>

      {services.length > 0 ? (
        <div className="mt-5 border-t border-border pt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
            {strings.supportedServicesHeading}
          </h3>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {services.map((svc) => (
              <button
                key={svc.key}
                type="button"
                onClick={() => onSelectService(svc)}
                className="min-h-[44px] rounded-civic border border-border bg-paper px-3.5 py-2 text-left text-sm font-medium text-ink transition-colors hover:border-primary hover:bg-primary-tint"
              >
                {svc.label}
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
