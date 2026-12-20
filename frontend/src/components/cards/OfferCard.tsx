import React, { useState } from 'react';
import { Copy, Check, Tag } from 'lucide-react';
import { OfferCardData } from '../../types/chat';

type OfferCardProps = {
  card: OfferCardData;
};

export const OfferCard: React.FC<OfferCardProps> = ({ card }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(card.code);
    } catch {
      // ignore
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="mt-2.5 rounded-2xl bg-white border border-user-border shadow-card overflow-hidden max-w-[360px]">
      <div className="px-4 py-2.5 bg-surface-user/70 border-b border-user-border/70 flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-[10.5px] font-display font-semibold uppercase tracking-[0.1em] text-brick">
          <Tag className="w-3 h-3" />
          {card.tag}
        </span>
        <span className="text-[11px] font-medium text-muted">{card.validity}</span>
      </div>
      <div className="p-4 space-y-3">
        <div>
          <p className="text-sm font-semibold text-charcoal">{card.title}</p>
          <p className="text-xs text-muted leading-relaxed mt-1">{card.description}</p>
        </div>
        <div className="flex items-center justify-between gap-2 rounded-xl bg-dough border border-dashed border-brick/35 px-3 py-2">
          <span className="font-mono text-xs font-semibold text-charcoal tracking-wider">
            {card.code}
          </span>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 text-xs font-medium text-brick hover:text-brick-bg transition"
          >
            {copied ? (
              <>
                <Check className="w-3.5 h-3.5" /> Copied
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5" /> Copy
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
};
