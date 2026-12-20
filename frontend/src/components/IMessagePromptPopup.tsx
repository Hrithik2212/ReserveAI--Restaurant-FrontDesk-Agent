import React from 'react';
import { MessageCircle, X, ArrowUpRight } from 'lucide-react';

type IMessagePromptPopupProps = {
  open: boolean;
  onConnect: () => void;
  onDismiss: () => void;
};

export const IMessagePromptPopup: React.FC<IMessagePromptPopupProps> = ({
  open,
  onConnect,
  onDismiss,
}) => {
  if (!open) return null;

  return (
    <div className="fixed bottom-24 right-4 sm:right-6 z-40 w-[calc(100vw-2rem)] max-w-[330px] animate-pop-in">
      <div className="bg-white border border-charcoal/10 rounded-2xl shadow-float p-4 space-y-3">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-surface-user border border-user-border flex items-center justify-center text-brick shrink-0">
              <MessageCircle className="w-4 h-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-charcoal leading-tight">
                Connect on iMessage
              </p>
              <p className="text-[11px] text-muted mt-0.5">Optional native messaging</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss iMessage prompt"
            className="text-muted hover:text-charcoal p-1 rounded-lg hover:bg-surface-alt transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <p className="text-xs leading-relaxed text-muted">
          Get table reminders, quick tapback confirmations, and receipt check-ins straight in your
          iPhone Messages inbox.
        </p>

        <div className="flex items-center gap-2 pt-0.5">
          <button
            type="button"
            onClick={onConnect}
            className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-brick hover:bg-brick-bg text-white text-xs font-medium py-2.5 px-3 transition"
          >
            Connect on iMessage
            <ArrowUpRight className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={onDismiss}
            className="rounded-xl bg-surface-alt hover:bg-charcoal/10 text-charcoal text-xs font-medium py-2.5 px-3 transition"
          >
            Later
          </button>
        </div>
      </div>
    </div>
  );
};
