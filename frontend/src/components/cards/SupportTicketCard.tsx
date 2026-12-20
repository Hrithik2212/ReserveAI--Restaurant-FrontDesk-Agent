import React from 'react';
import { Headphones, Clock, CheckCircle2 } from 'lucide-react';
import { SupportTicketCardData } from '../../types/chat';

type SupportTicketCardProps = {
  card: SupportTicketCardData;
};

export const SupportTicketCard: React.FC<SupportTicketCardProps> = ({ card }) => (
  <div className="mt-2.5 rounded-2xl bg-white border border-charcoal/12 shadow-card overflow-hidden max-w-[360px]">
    <div className="px-4 py-2.5 bg-surface-alt border-b border-charcoal/8 flex items-center justify-between gap-2">
      <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-charcoal">
        <Headphones className="w-3.5 h-3.5 text-charcoal" />
        Staff Relay · {card.ticketId}
      </span>
      <span className="inline-flex items-center gap-1 text-[10.5px] font-medium text-muted">
        <Clock className="w-3 h-3" />
        {card.slaText}
      </span>
    </div>
    <div className="p-4 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold text-charcoal">{card.outlet}</p>
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-charcoal/5 text-[10.5px] font-medium text-charcoal">
          <CheckCircle2 className="w-3 h-3 text-charcoal/70" />
          {card.status}
        </span>
      </div>
      <p className="text-xs text-muted leading-relaxed">{card.summary}</p>
    </div>
  </div>
);
