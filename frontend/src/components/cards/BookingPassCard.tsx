import React from 'react';
import { Calendar, CheckCircle2, MapPin, Users, Clock } from 'lucide-react';
import { BookingPassCardData } from '../../types/chat';

type BookingPassCardProps = {
  card: BookingPassCardData;
};

export const BookingPassCard: React.FC<BookingPassCardProps> = ({ card }) => (
  <div className="mt-2.5 rounded-2xl bg-white border border-charcoal/10 overflow-hidden shadow-card max-w-[360px]">
    <div className="px-4 py-3 bg-surface-user/60 border-b border-user-border/70 flex items-center justify-between gap-2">
      <div className="flex items-center gap-2">
        <CheckCircle2 className="w-4 h-4 text-brick shrink-0" />
        <span className="text-[11px] font-display uppercase tracking-[0.1em] font-semibold text-brick">
          {card.status}
        </span>
      </div>
      <span className="font-mono text-[11px] font-medium text-charcoal bg-white px-2 py-0.5 rounded-md border border-charcoal/8">
        {card.code}
      </span>
    </div>

    <div className="p-4 space-y-3">
      <div>
        <p className="text-sm font-semibold text-charcoal">{card.outlet}</p>
        <p className="text-[11px] text-muted mt-0.5 flex items-start gap-1">
          <MapPin className="w-3 h-3 mt-0.5 shrink-0 text-brick/70" />
          <span>{card.address}</span>
        </p>
      </div>

      <div className="grid grid-cols-3 gap-2 pt-2 border-t border-charcoal/6 text-xs">
        <div className="space-y-0.5">
          <span className="inline-flex items-center gap-1 text-[10px] text-muted uppercase tracking-wide">
            <Calendar className="w-3 h-3" /> Date
          </span>
          <p className="font-medium text-charcoal">{card.dateLabel}</p>
        </div>
        <div className="space-y-0.5">
          <span className="inline-flex items-center gap-1 text-[10px] text-muted uppercase tracking-wide">
            <Clock className="w-3 h-3" /> Time
          </span>
          <p className="font-medium text-charcoal">{card.timeLabel}</p>
        </div>
        <div className="space-y-0.5">
          <span className="inline-flex items-center gap-1 text-[10px] text-muted uppercase tracking-wide">
            <Users className="w-3 h-3" /> Guests
          </span>
          <p className="font-medium text-charcoal">{card.partySize}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-charcoal/6 text-[11px] text-muted">
        <span>{card.holdWindow}</span>
        {card.dietaryNote && (
          <span className="px-2 py-0.5 rounded-full bg-surface-alt text-charcoal font-medium">
            {card.dietaryNote}
          </span>
        )}
      </div>
    </div>
  </div>
);
