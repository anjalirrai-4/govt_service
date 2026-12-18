import { useState } from "react";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  CheckSquare,
  ExternalLink,
  FileCheck2,
  Link2,
  ListOrdered,
  Receipt,
  Square,
  Volume2,
} from "lucide-react";
import type { FormRef, ReplyType, SourceRef } from "../api/client";
import type { UiLang, UiStrings } from "../i18n";
import {
  parseServiceSheet,
  type ServiceSheetItem,
  type ServiceSheetSection,
} from "../utils/parseServiceSheet";
import { OfficialFormsPanel } from "./OfficialFormsPanel";
import { SourcesList } from "./SourcesList";

interface ServiceSheetMessageProps {
  messageId: string;
  reply: string;
  type: ReplyType;
  sources: SourceRef[];
  forms?: FormRef[];
  assistPrompt?: string | null;
  isLatest?: boolean;
  disabled?: boolean;
  lang: UiLang;
  strings: UiStrings;
  isPlaying?: boolean;
  onToggleSpeak?: () => void;
  onSelectAssistChoice?: (choiceText: string) => void;
}

const URL_SPLIT_RE = /(https?:\/\/[^\s)\]]+)/g;
const BOLD_SPLIT_RE = /(\*\*[^*]+\*\*)/g;

function TextWithBold({ text }: { text: string }) {
  const segments = text.split(BOLD_SPLIT_RE);
  return (
    <>
      {segments.map((seg, i) =>
        seg.startsWith("**") && seg.endsWith("**") && seg.length > 4 ? (
          <strong key={i} className="font-semibold text-ink">
            {seg.slice(2, -2)}
          </strong>
        ) : (
          <span key={i}>{seg}</span>
        )
      )}
    </>
  );
}

function TextWithLinks({ text }: { text: string }) {
  const parts = text.split(URL_SPLIT_RE);
  return (
    <>
      {parts.map((part, idx) =>
        /^https?:\/\//.test(part) ? (
          <a
            key={idx}
            href={part}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-primary underline decoration-primary/50 underline-offset-2 hover:text-primary-hover"
          >
            <span className="break-all">{part}</span>
            <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          </a>
        ) : (
          <TextWithBold key={idx} text={part} />
        )
      )}
    </>
  );
}

function CitationMarkers({
  messageId,
  citations,
  onOpenSources,
}: {
  messageId: string;
  citations: number[];
  onOpenSources: () => void;
}) {
  if (citations.length === 0) return null;
  return (
    <span className="ml-1 inline-flex gap-0.5 align-baseline">
      {citations.map((n) => (
        <a
          key={n}
          href={`#src-${messageId}-${n}`}
          onClick={(e) => {
            e.preventDefault();
            onOpenSources();
            window.setTimeout(() => {
              document
                .getElementById(`src-${messageId}-${n}`)
                ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
            }, 30);
          }}
          className="rounded-civic bg-primary-tint/80 px-1 py-0.5 text-[11px] font-medium text-primary hover:bg-primary hover:text-white"
        >
          [{n}]
        </a>
      ))}
    </span>
  );
}

function NotVerifiedNote({
  strings,
  detail,
}: {
  strings: UiStrings;
  detail?: string;
}) {
  return (
    <div className="rounded-civic border border-amber-border bg-amber-bg px-3.5 py-2.5 text-sm text-amber-ink">
      <div className="flex items-start gap-2">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div>
          <p className="font-semibold">{strings.notVerifiedLabel}</p>
          <p className="mt-0.5">{detail ?? strings.notVerifiedConfirm}</p>
        </div>
      </div>
    </div>
  );
}

function SectionIcon({ kind }: { kind: ServiceSheetSection["kind"] }) {
  const cls = "h-4 w-4 shrink-0 text-primary";
  switch (kind) {
    case "department":
      return <Building2 className={cls} aria-hidden="true" />;
    case "documents":
      return <FileCheck2 className={cls} aria-hidden="true" />;
    case "procedure":
      return <ListOrdered className={cls} aria-hidden="true" />;
    case "fees":
      return <Receipt className={cls} aria-hidden="true" />;
    case "forms":
      return <Link2 className={cls} aria-hidden="true" />;
    case "eligibility":
      return <CheckCircle2 className={cls} aria-hidden="true" />;
    default:
      return null;
  }
}

function splitFeeLabel(text: string): { label: string | null; value: string } {
  const idx = text.indexOf(":");
  if (idx > 2 && idx < 60 && !text.slice(0, idx).includes("http")) {
    return { label: text.slice(0, idx).trim(), value: text.slice(idx + 1).trim() };
  }
  return { label: null, value: text };
}

function renderSectionItems(
  kind: ServiceSheetSection["kind"],
  items: ServiceSheetItem[],
  messageId: string,
  strings: UiStrings,
  onOpenSources: () => void
) {
  const verifiedItems = items.filter((item) => !item.isNotVerified);
  const unverifiedItems = items.filter((item) => item.isNotVerified);

  return (
    <div className="space-y-2.5">
      {verifiedItems.length > 0 ? (
        kind === "procedure" ? (
          <ol className="space-y-2.5 text-ink">
            {verifiedItems.map((item, idx) => (
              <li key={idx} className="flex items-start gap-3 leading-relaxed">
                <span className="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-civic border border-border bg-paper text-xs font-semibold text-primary">
                  {idx + 1}
                </span>
                <span className="flex-1">
                  <TextWithLinks text={item.text} />
                  <CitationMarkers
                    messageId={messageId}
                    citations={item.citations}
                    onOpenSources={onOpenSources}
                  />
                </span>
              </li>
            ))}
          </ol>
        ) : kind === "documents" ? (
          <ul className="space-y-2 text-ink">
            {verifiedItems.map((item, idx) => (
              <li key={idx} className="flex items-start gap-2.5 leading-relaxed">
                <CheckSquare
                  className="mt-1 h-4 w-4 shrink-0 text-primary"
                  aria-hidden="true"
                />
                <span className="flex-1">
                  <TextWithLinks text={item.text} />
                  <CitationMarkers
                    messageId={messageId}
                    citations={item.citations}
                    onOpenSources={onOpenSources}
                  />
                </span>
              </li>
            ))}
          </ul>
        ) : kind === "fees" ? (
          <ul className="space-y-2 text-ink">
            {verifiedItems.map((item, idx) => {
              const { label, value } = splitFeeLabel(item.text);
              return (
                <li
                  key={idx}
                  className="rounded-civic border border-border bg-paper/70 px-3.5 py-2.5 leading-relaxed"
                >
                  {label ? (
                    <div className="flex flex-col gap-0.5 sm:flex-row sm:items-baseline sm:justify-between sm:gap-4">
                      <span className="text-sm font-semibold text-ink">{label}</span>
                      <span className="text-sm text-ink">
                        <TextWithLinks text={value} />
                        <CitationMarkers
                          messageId={messageId}
                          citations={item.citations}
                          onOpenSources={onOpenSources}
                        />
                      </span>
                    </div>
                  ) : (
                    <span className="text-sm">
                      <TextWithLinks text={value} />
                      <CitationMarkers
                        messageId={messageId}
                        citations={item.citations}
                        onOpenSources={onOpenSources}
                      />
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        ) : (
          <ul className="space-y-2 text-ink">
            {verifiedItems.map((item, idx) => (
              <li key={idx} className="leading-relaxed">
                <TextWithLinks text={item.text} />
                <CitationMarkers
                  messageId={messageId}
                  citations={item.citations}
                  onOpenSources={onOpenSources}
                />
              </li>
            ))}
          </ul>
        )
      ) : null}

      {unverifiedItems.map((item, idx) => (
        <NotVerifiedNote key={`uv-${idx}`} strings={strings} detail={item.text} />
      ))}
    </div>
  );
}

export function ServiceSheetMessage({
  messageId,
  reply,
  type,
  sources,
  forms = [],
  assistPrompt,
  isLatest = false,
  disabled = false,
  lang,
  strings,
  isPlaying,
  onToggleSpeak,
  onSelectAssistChoice,
}: ServiceSheetMessageProps) {
  const [sourcesOpen, setSourcesOpen] = useState(sources.length <= 3);

  const speakBtn = onToggleSpeak ? (
    <button
      type="button"
      onClick={onToggleSpeak}
      className="inline-flex min-h-[40px] shrink-0 items-center gap-1.5 rounded-civic border border-border bg-paper px-3 text-sm font-medium text-ink transition-colors hover:border-primary hover:bg-primary-tint"
    >
      {isPlaying ? (
        <Square className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
      ) : (
        <Volume2 className="h-4 w-4 text-primary" aria-hidden="true" />
      )}
      <span>{isPlaying ? strings.voiceStop : strings.voiceListen}</span>
    </button>
  ) : null;

  if (type === "chat") {
    return (
      <article className="civic-fade-in rounded-sheet border border-border bg-surface px-5 py-4 text-ink">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1 whitespace-pre-wrap text-[15px] leading-relaxed text-ink">
            <TextWithBold text={reply} />
          </div>
          {speakBtn}
        </div>
        {forms.length > 0 && onSelectAssistChoice ? (
          <OfficialFormsPanel
            forms={forms}
            assistPrompt={assistPrompt}
            isLatest={isLatest}
            disabled={disabled}
            lang={lang}
            strings={strings}
            onSelectAssistChoice={onSelectAssistChoice}
          />
        ) : null}
      </article>
    );
  }

  if (type === "not_found") {
    return (
      <article className="civic-fade-in rounded-sheet border border-amber-border bg-amber-bg p-4 text-amber-ink">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <h2 className="font-serif text-base font-semibold">{strings.notFoundTitle}</h2>
              <p className="mt-1 text-base leading-relaxed">{reply}</p>
              <p className="mt-1.5 text-sm font-medium">{strings.notVerifiedConfirm}</p>
            </div>
          </div>
          {speakBtn}
        </div>
      </article>
    );
  }

  const parsed = parseServiceSheet(reply);
  if (!parsed) {
    return (
      <article className="civic-fade-in rounded-sheet border border-border bg-surface p-5 text-ink">
        <div className="flex items-start justify-between gap-3">
          <p className="whitespace-pre-wrap leading-relaxed">{reply}</p>
          {speakBtn}
        </div>
        <SourcesList
          messageId={messageId}
          sources={sources}
          strings={strings}
          expanded={sourcesOpen}
          onToggleExpanded={setSourcesOpen}
        />
      </article>
    );
  }

  const summarySections = parsed.sections.filter((s) => s.kind === "summary");
  const detailSections = parsed.sections.filter((s) => s.kind !== "summary");

  return (
    <article className="civic-fade-in rounded-sheet border border-border border-t-2 border-t-primary bg-surface p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-serif text-xl font-semibold text-ink">{parsed.title}</h2>
        {speakBtn}
      </div>

      {summarySections.map((summarySec, idx) => (
        <div
          key={`sum-${idx}`}
          className="mt-4 rounded-civic border-l-4 border-primary bg-primary-tint/55 px-4 py-3 text-ink"
        >
          <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-primary">
            {summarySec.heading}
          </p>
          <div className="space-y-1.5 text-[15px] leading-relaxed">
            {summarySec.items.map((item, i) => (
              <p key={i}>
                <TextWithLinks text={item.text} />
                <CitationMarkers
                  messageId={messageId}
                  citations={item.citations}
                  onOpenSources={() => setSourcesOpen(true)}
                />
              </p>
            ))}
          </div>
        </div>
      ))}

      {detailSections.length > 0 ? (
        <div className="mt-4 divide-y divide-border">
          {detailSections.map((section, idx) => (
            <section key={idx} className="py-4 first:pt-2 last:pb-1">
              <h3 className="mb-2.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                <SectionIcon kind={section.kind} />
                <span>{section.heading}</span>
              </h3>
              {renderSectionItems(section.kind, section.items, messageId, strings, () =>
                setSourcesOpen(true)
              )}
            </section>
          ))}
        </div>
      ) : null}

      {forms.length > 0 && onSelectAssistChoice ? (
        <OfficialFormsPanel
          forms={forms}
          assistPrompt={assistPrompt}
          isLatest={isLatest}
          disabled={disabled}
          lang={lang}
          strings={strings}
          onSelectAssistChoice={onSelectAssistChoice}
        />
      ) : null}

      <SourcesList
        messageId={messageId}
        sources={sources}
        strings={strings}
        expanded={sourcesOpen}
        onToggleExpanded={setSourcesOpen}
      />
    </article>
  );
}
