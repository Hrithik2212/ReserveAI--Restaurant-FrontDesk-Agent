import React from 'react';
import { FileText } from 'lucide-react';
import { AttachmentDocCardData } from '../../types/chat';

type AttachmentDocCardProps = {
  card: AttachmentDocCardData;
};

export const AttachmentDocCard: React.FC<AttachmentDocCardProps> = ({ card }) => (
  <div className="mt-2.5 rounded-2xl bg-white border border-charcoal/10 overflow-hidden shadow-card max-w-[360px]">
    {card.previewHeader && (
      <div className="px-3.5 py-3 bg-dough border-b border-charcoal/6 space-y-1">
        <p className="text-[12px] font-semibold text-charcoal leading-tight">
          {card.previewHeader}
        </p>
        {card.previewSubheader && (
          <p className="text-[11px] text-muted leading-snug">{card.previewSubheader}</p>
        )}
        {card.metaLines.length > 0 && (
          <div className="pt-1 space-y-0.5">
            {card.metaLines.map((line, i) => (
              <p key={i} className="text-[10.5px] text-muted/85 leading-snug">
                {line}
              </p>
            ))}
          </div>
        )}
      </div>
    )}
    <div className="px-3.5 py-2.5 flex items-center gap-3">
      <div className="w-9 h-9 rounded-lg bg-surface-alt flex flex-col items-center justify-center text-charcoal shrink-0 border border-charcoal/6">
        <FileText className="w-3.5 h-3.5 text-brick" />
        <span className="text-[8px] font-display font-semibold tracking-wider uppercase leading-none mt-0.5">
          {card.badge}
        </span>
      </div>
      <div className="min-w-0">
        <p className="text-[13px] font-semibold text-charcoal truncate">{card.title}</p>
        <p className="text-[11px] text-muted truncate">{card.subtitle}</p>
      </div>
    </div>
  </div>
);
