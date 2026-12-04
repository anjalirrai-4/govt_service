import { useEffect } from "react";
import { Square, Volume2 } from "lucide-react";
import type { UiStrings } from "../i18n";

interface ClarifyPromptProps {
  reply: string;
  options: string[];
  isLatest: boolean;
  disabled: boolean;
  strings: UiStrings;
  onSelectOption: (option: string) => void;
  isPlaying?: boolean;
  onToggleSpeak?: () => void;
}

export function ClarifyPrompt({
  reply,
  options,
  isLatest,
  disabled,
  strings,
  onSelectOption,
  isPlaying,
  onToggleSpeak,
}: ClarifyPromptProps) {
  const questionLine = reply.split("\n")[0] ?? reply;

  useEffect(() => {
    if (!isLatest || disabled || options.length === 0) return;

    function handleKeyDown(e: KeyboardEvent) {
      const active = document.activeElement;
      if (
        active &&
        (active.tagName === "TEXTAREA" ||
          active.tagName === "INPUT" ||
          (active as HTMLElement).isContentEditable)
      ) {
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const num = Number.parseInt(e.key, 10);
      if (num >= 1 && num <= Math.min(4, options.length)) {
        e.preventDefault();
        onSelectOption(options[num - 1]);
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isLatest, disabled, options, onSelectOption]);

  return (
    <article className="civic-fade-in rounded-sheet border border-border bg-surface p-5">
      <div className="flex items-start justify-between gap-3">
        <p className="font-medium text-ink">{questionLine}</p>
        {onToggleSpeak ? (
          <button
            type="button"
            onClick={onToggleSpeak}
            className="inline-flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-civic border border-border bg-paper px-3 text-sm font-medium text-ink hover:border-primary hover:bg-primary-tint"
          >
            {isPlaying ? (
              <Square className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
            ) : (
              <Volume2 className="h-4 w-4 text-primary" aria-hidden="true" />
            )}
            <span>{isPlaying ? strings.voiceStop : strings.voiceListen}</span>
          </button>
        ) : null}
      </div>

      {options.length > 0 ? (
        <div className="mt-3.5 space-y-2">
          <div className="flex flex-wrap gap-2">
            {options.slice(0, 4).map((opt, idx) => (
              <button
                key={opt}
                type="button"
                disabled={!isLatest || disabled}
                onClick={() => onSelectOption(opt)}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-civic border border-primary/40 bg-paper px-3.5 py-2 text-left text-sm font-medium text-ink hover:border-primary hover:bg-primary-tint disabled:cursor-not-allowed disabled:opacity-50"
              >
                <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-civic bg-primary text-xs font-semibold text-white">
                  {idx + 1}
                </span>
                <span>{opt}</span>
              </button>
            ))}
          </div>
          {isLatest ? (
            <p className="text-xs text-ink-muted">{strings.clarifyHint}</p>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
