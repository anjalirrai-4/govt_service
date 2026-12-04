import { MessageSquarePlus } from "lucide-react";
import type { ServiceItem } from "../api/client";
import type { UiStrings } from "../i18n";

interface ServiceSidebarProps {
  services: ServiceItem[];
  strings: UiStrings;
  onSelectService: (service: ServiceItem) => void;
  onNewChat: () => void;
  disabled?: boolean;
}

export function ServiceSidebar({
  services,
  strings,
  onSelectService,
  onNewChat,
  disabled,
}: ServiceSidebarProps) {
  return (
    <aside
      aria-label={strings.supportedServicesHeading}
      className="hidden border-r border-border bg-surface md:flex md:h-full md:w-[248px] md:shrink-0 md:flex-col"
    >
      <div className="border-b border-border px-4 py-4">
        <h1 className="font-serif text-base font-semibold leading-snug text-ink">
          {strings.appTitle}
        </h1>
        <p className="text-xs text-ink-muted">{strings.appSubtitle}</p>

        <button
          type="button"
          onClick={onNewChat}
          disabled={disabled}
          className="mt-3.5 inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-civic border border-border bg-paper px-3 text-sm font-medium text-ink transition-colors hover:border-primary hover:bg-primary-tint disabled:opacity-50"
        >
          <MessageSquarePlus className="h-4 w-4 text-primary" aria-hidden="true" />
          <span>{strings.newChat}</span>
        </button>
      </div>

      <nav
        aria-label={strings.supportedServicesHeading}
        className="flex-1 overflow-x-hidden px-4 py-4"
      >
        <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
          {strings.supportedServicesHeading}
        </h2>
        {services.length === 0 ? (
          <p className="mt-2 text-sm text-ink-muted">{strings.servicesEmpty}</p>
        ) : (
          <ul className="mt-2.5 space-y-1">
            {services.map((svc) => (
              <li key={svc.key}>
                <button
                  type="button"
                  onClick={() => onSelectService(svc)}
                  className="flex min-h-[44px] w-full items-center rounded-civic px-2.5 py-2 text-left text-sm font-medium text-ink transition-colors hover:bg-surface-muted hover:text-primary"
                >
                  <span>{svc.label}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </nav>

      <div className="border-t border-border bg-surface-muted/70 px-4 py-3 text-xs text-ink-muted">
        <div className="flex items-start gap-2">
          <span
            aria-hidden="true"
            className="mt-1.5 inline-block h-2 w-2 shrink-0 rounded-full bg-accent"
          />
          <span>{strings.notice}</span>
        </div>
      </div>
    </aside>
  );
}
