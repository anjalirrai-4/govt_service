import { ChevronDown, ChevronRight, ExternalLink } from "lucide-react";
import type { SourceRef } from "../api/client";
import type { UiStrings } from "../i18n";

interface SourcesListProps {
  messageId: string;
  sources: SourceRef[];
  strings: UiStrings;
  expanded: boolean;
  onToggleExpanded: (next: boolean) => void;
}

export function SourcesList({
  messageId,
  sources,
  strings,
  expanded,
  onToggleExpanded,
}: SourcesListProps) {
  if (sources.length === 0) return null;

  return (
    <section
      aria-label={strings.sourcesHeading}
      className="mt-5 border-t border-border pt-3.5"
    >
      <button
        type="button"
        onClick={() => onToggleExpanded(!expanded)}
        aria-expanded={expanded}
        className="inline-flex min-h-[36px] items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink-muted hover:text-primary"
      >
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        <span>
          {strings.sourcesHeading} ({sources.length})
        </span>
      </button>

      {expanded ? (
        <ol className="mt-2.5 space-y-2 rounded-civic border border-border bg-paper/70 p-3 text-xs text-ink-muted">
          {sources.map((src, idx) => {
            const num = idx + 1;
            return (
              <li
                key={src.id}
                id={`src-${messageId}-${num}`}
                className="flex flex-wrap items-baseline gap-x-2 gap-y-1 leading-relaxed"
              >
                <span className="font-semibold text-primary">[{num}]</span>
                <span className="font-medium text-ink">{src.title}</span>
                {src.page ? (
                  <span>
                    ({strings.pagePrefix} {src.page})
                  </span>
                ) : null}
                {src.url ? (
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-primary underline decoration-primary/50 underline-offset-2 hover:text-primary-hover"
                  >
                    <span className="break-all">{src.url}</span>
                    <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                  </a>
                ) : null}
                {src.fetched_at ? (
                  <span>
                    ({strings.retrievedPrefix} {src.fetched_at})
                  </span>
                ) : null}
                {src.stale ? (
                  <span className="inline-block rounded-civic border border-accent bg-amber-bg px-1.5 py-0.5 text-[11px] font-medium text-accent">
                    {strings.staleBadge}
                  </span>
                ) : null}
              </li>
            );
          })}
        </ol>
      ) : null}
    </section>
  );
}
