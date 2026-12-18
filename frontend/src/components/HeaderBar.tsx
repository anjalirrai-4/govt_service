import { FileText, Menu, RotateCcw, Volume2, VolumeX } from "lucide-react";
import type { UiLang, UiStrings } from "../i18n";

interface HeaderBarProps {
  strings: UiStrings;
  lang: UiLang;
  onLangChange: (lang: UiLang) => void;
  autoSpeak: boolean;
  onToggleAutoSpeak: () => void;
  onNewChat: () => void;
  onOpenLetterGenerator: () => void;
  onOpenMobileMenu: () => void;
  mobileMenuOpen: boolean;
  disabled?: boolean;
}

export function HeaderBar({
  strings,
  lang,
  onLangChange,
  autoSpeak,
  onToggleAutoSpeak,
  onNewChat,
  onOpenLetterGenerator,
  onOpenMobileMenu,
  mobileMenuOpen,
  disabled,
}: HeaderBarProps) {
  return (
    <header className="shrink-0 border-b border-border bg-surface/95 shadow-xs backdrop-blur-xs">
      <a
        href="#main-content"
        className="visually-hidden focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-civic focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white"
      >
        {strings.skipToMain}
      </a>

      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label={strings.menuOpen}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-services-drawer"
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-civic border border-border bg-paper text-ink hover:bg-surface-muted md:hidden"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>

          <div className="md:hidden">
            <p className="font-serif text-base font-semibold leading-tight text-ink">
              {strings.appTitle}
            </p>
            <p className="text-xs text-ink-muted">{strings.appSubtitle}</p>
          </div>

          <span className="hidden text-sm font-medium text-ink-muted md:inline">
            {strings.appSubtitle}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onToggleAutoSpeak}
            aria-pressed={autoSpeak}
            className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-civic border px-3 text-sm font-medium transition-colors ${
              autoSpeak
                ? "border-primary bg-primary-tint text-primary"
                : "border-border bg-paper text-ink-muted hover:text-ink"
            }`}
          >
            {autoSpeak ? (
              <Volume2 className="h-4 w-4" aria-hidden="true" />
            ) : (
              <VolumeX className="h-4 w-4" aria-hidden="true" />
            )}
            <span>{strings.voiceAutoRead}</span>
          </button>

          <div
            role="group"
            aria-label={strings.languageLabel}
            className="inline-flex rounded-civic border border-border bg-paper p-0.5"
          >
            <button
              type="button"
              onClick={() => onLangChange("en")}
              aria-pressed={lang === "en"}
              className={`min-h-[44px] rounded-civic px-3 text-sm font-medium transition-colors ${
                lang === "en"
                  ? "bg-primary text-white"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              EN
            </button>
            <button
              type="button"
              onClick={() => onLangChange("kn")}
              aria-pressed={lang === "kn"}
              className={`min-h-[44px] rounded-civic px-3 text-sm font-medium transition-colors ${
                lang === "kn"
                  ? "bg-primary text-white"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              ಕನ್ನಡ
            </button>
          </div>

          <button
            type="button"
            onClick={onOpenLetterGenerator}
            disabled={disabled}
            title={strings.letterNavBtn}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-civic border border-border bg-paper px-3 text-xs font-medium text-ink transition-colors hover:border-primary hover:bg-primary-tint disabled:opacity-50"
          >
            <FileText className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>{strings.letterNavBtn}</span>
          </button>

          <button
            type="button"
            onClick={onNewChat}
            disabled={disabled}
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-civic border border-border bg-paper px-3 text-sm font-medium text-ink hover:bg-surface-muted disabled:opacity-50 md:hidden"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            <span>{strings.newChat}</span>
          </button>
        </div>
      </div>

      <div className="border-t border-border bg-surface-muted px-4 py-1.5 text-xs text-ink-muted md:hidden">
        <div className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="inline-block h-2 w-2 shrink-0 rounded-full bg-accent"
          />
          <span>{strings.notice}</span>
        </div>
      </div>
    </header>
  );
}
