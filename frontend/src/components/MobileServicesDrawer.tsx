import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import type { ServiceItem } from "../api/client";
import type { UiStrings } from "../i18n";

interface MobileServicesDrawerProps {
  open: boolean;
  onClose: () => void;
  services: ServiceItem[];
  strings: UiStrings;
  onSelectService: (service: ServiceItem) => void;
}

export function MobileServicesDrawer({
  open,
  onClose,
  services,
  strings,
  onSelectService,
}: MobileServicesDrawerProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      id="mobile-services-drawer"
      aria-label={strings.supportedServicesHeading}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === dialogRef.current) {
          onClose();
        }
      }}
      className="m-0 h-full max-h-none w-[min(20rem,85vw)] max-w-none border-r border-border bg-paper p-0 text-ink backdrop:bg-ink/40"
    >
      <div className="flex h-full flex-col overflow-y-auto p-4">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <h2 className="font-serif text-base font-semibold text-ink">
            {strings.supportedServicesHeading}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={strings.menuClose}
            autoFocus
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-civic border border-border bg-surface text-ink hover:bg-surface-muted"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <ul className="mt-3 divide-y divide-border border-b border-border">
          {services.map((svc) => (
            <li key={svc.key}>
              <button
                type="button"
                onClick={() => {
                  onSelectService(svc);
                  onClose();
                }}
                className="flex min-h-[44px] w-full items-center py-2.5 text-left text-base font-medium text-ink transition-colors hover:text-primary"
              >
                <span>{svc.label}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </dialog>
  );
}
