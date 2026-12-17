import { Building2, MessageSquare, MessageSquarePlus, Trash2 } from "lucide-react";
import type { ServiceItem } from "../api/client";
import type { UiStrings } from "../i18n";

export interface ChatHistoryItem {
  id: string;
  title: string;
}

interface ServiceSidebarProps {
  services: ServiceItem[];
  strings: UiStrings;
  onSelectService: (service: ServiceItem) => void;
  onNewChat: () => void;
  disabled?: boolean;
  chatHistory?: ChatHistoryItem[];
  activeSessionId?: string;
  onSelectChat?: (sessionId: string) => void;
  onDeleteChat?: (sessionId: string) => void;
}

export function ServiceSidebar({
  services,
  strings,
  onSelectService,
  onNewChat,
  disabled,
  chatHistory = [],
  activeSessionId,
  onSelectChat,
  onDeleteChat,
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
          className="mt-3.5 inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-civic bg-primary px-3 text-sm font-medium text-white shadow-sm transition-all hover:bg-primary-hover hover:shadow disabled:opacity-50"
        >
          <MessageSquarePlus className="h-4 w-4 text-white" aria-hidden="true" />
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
                  className="flex min-h-[42px] w-full items-center gap-2.5 rounded-civic px-2.5 py-2 text-left text-sm font-medium text-ink transition-colors hover:bg-primary-tint/70 hover:text-primary"
                >
                  <Building2 className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                  <span>{svc.label}</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        {chatHistory.length > 0 && onSelectChat && (
          <div className="mt-6 border-t border-border pt-4">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
              Recent Chats
            </h2>
            <ul className="mt-2.5 space-y-1">
              {chatHistory.map((item) => {
                const isActive = item.id === activeSessionId;
                return (
                  <li key={item.id} className="group flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => onSelectChat(item.id)}
                      disabled={disabled}
                      className={`flex min-h-[40px] min-w-0 flex-1 items-center gap-2 rounded-civic px-2.5 py-1.5 text-left text-sm transition-colors ${
                        isActive
                          ? "bg-primary-tint font-medium text-primary"
                          : "text-ink hover:bg-surface-muted hover:text-primary"
                      }`}
                    >
                      <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-70" aria-hidden="true" />
                      <span className="truncate">{item.title}</span>
                    </button>
                    {onDeleteChat && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteChat(item.id);
                        }}
                        disabled={disabled}
                        aria-label={`Delete chat ${item.title}`}
                        title="Delete chat"
                        className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-civic text-ink-muted opacity-0 transition-opacity hover:bg-surface-muted hover:text-ink group-hover:opacity-100 focus:opacity-100 disabled:opacity-30"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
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
