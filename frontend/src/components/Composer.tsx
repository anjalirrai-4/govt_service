import { useEffect, useRef, useState } from "react";
import { Mic, Send, Square } from "lucide-react";
import type { UiStrings } from "../i18n";

interface ComposerProps {
  strings: UiStrings;
  disabled: boolean;
  recording: boolean;
  elapsedSec: number;
  transcribing: boolean;
  liveTranscript?: string;
  onToggleVoice: () => void;
  onSend: (message: string) => void;
  prefillText?: string | null;
  onPrefillConsumed?: () => void;
}

export function Composer({
  strings,
  disabled,
  recording,
  elapsedSec,
  transcribing,
  liveTranscript,
  onToggleVoice,
  onSend,
  prefillText,
  onPrefillConsumed,
}: ComposerProps) {
  const [value, setValue] = useState("");
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (!prefillText) return;
    setValue((prev) => (prev.trim() ? `${prev.trim()} ${prefillText}` : prefillText));
    onPrefillConsumed?.();
  }, [prefillText, onPrefillConsumed]);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = value.trim();
    if (!trimmed || disabled || recording) return;
    setValue("");
    onSend(trimmed);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      // IME safety: avoid premature submit during Kannada / Unicode composition
      if (e.nativeEvent.isComposing || e.keyCode === 229) {
        return;
      }
      formRef.current?.requestSubmit();
    }
  }

  const timer = `0:${String(elapsedSec).padStart(2, "0")}`;

  return (
    <form
      ref={formRef}
      onSubmit={handleSubmit}
      className="shrink-0 border-t border-border bg-paper px-4 py-3 sm:px-6"
    >
      {recording || transcribing ? (
        <div className="mx-auto mb-2 flex max-w-[740px] items-center justify-between rounded-civic border border-accent bg-amber-bg px-3 py-1.5 text-sm font-medium text-ink">
          <span>
            {transcribing
              ? strings.voiceTranscribing
              : `${strings.voiceListening} (${timer}) — ${strings.voiceStopAndSend}`}
          </span>
        </div>
      ) : null}

      <div className="mx-auto flex max-w-[740px] items-end gap-2 rounded-sheet border border-border bg-surface p-2 shadow-sm transition-shadow focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/15">
        <button
          type="button"
          onClick={onToggleVoice}
          disabled={disabled && !recording}
          aria-label={recording ? strings.voiceStopAndSend : strings.voiceTapToSpeak}
          aria-pressed={recording}
          className={`inline-flex min-h-[48px] min-w-[48px] shrink-0 items-center justify-center gap-2 rounded-civic border px-3.5 py-2.5 text-sm font-semibold transition-colors disabled:opacity-50 ${
            recording
              ? "border-accent bg-accent text-white"
              : "border-primary bg-primary text-white hover:bg-primary-hover"
          }`}
        >
          {recording ? (
            <>
              <Square className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">{timer}</span>
            </>
          ) : (
            <Mic className="h-5 w-5" aria-hidden="true" />
          )}
        </button>

        <label htmlFor="query-input" className="visually-hidden">
          {strings.inputLabel}
        </label>
        <textarea
          id="query-input"
          rows={2}
          value={recording && liveTranscript ? liveTranscript : value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled || recording}
          placeholder={strings.inputPlaceholder}
          className="min-h-[48px] flex-1 resize-y rounded-civic border border-border bg-paper px-3.5 py-2.5 text-base text-ink placeholder:text-ink-muted disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={disabled || recording || !value.trim()}
          className="inline-flex min-h-[48px] items-center gap-2 rounded-civic border border-border bg-surface-muted px-4 py-2.5 text-sm font-semibold text-ink hover:border-primary hover:bg-primary-tint disabled:cursor-not-allowed disabled:opacity-60 enabled:border-primary enabled:bg-primary enabled:text-white enabled:hover:bg-primary-hover"
        >
          <Send className="h-4 w-4" aria-hidden="true" />
          <span className="hidden sm:inline">{strings.send}</span>
        </button>
      </div>
    </form>
  );
}
