import React, { useState } from 'react';
import { Copy, Check, ExternalLink, Star } from 'lucide-react';
import { GoogleReviewCardData } from '../../types/chat';

type GoogleReviewCardProps = {
  card: GoogleReviewCardData;
};

export const GoogleReviewCard: React.FC<GoogleReviewCardProps> = ({ card }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(card.draftSnippet);
    } catch {
      // ignore restricted clipboard errors
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="mt-2.5 rounded-2xl bg-white border border-charcoal/10 shadow-card overflow-hidden max-w-[380px]">
      <div className="px-4 py-3 border-b border-charcoal/6 flex items-center justify-between gap-2">
        <div>
          <p className="text-[11px] font-display uppercase tracking-[0.09em] text-muted">
            share_google_review
          </p>
          <p className="text-sm font-semibold text-charcoal mt-0.5">{card.outlet}</p>
        </div>
        <div className="flex items-center gap-0.5 text-amber-500">
          {Array.from({ length: card.ratingPreview }).map((_, idx) => (
            <Star key={idx} className="w-3.5 h-3.5 fill-current" />
          ))}
        </div>
      </div>

      <div className="p-4 space-y-3">
        <div className="rounded-xl bg-dough border border-dashed border-charcoal/15 p-3">
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-[10.5px] font-medium text-muted">Drafted from your note</span>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-brick hover:text-brick-bg transition"
            >
              {copied ? (
                <>
                  <Check className="w-3 h-3" /> Copied
                </>
              ) : (
                <>
                  <Copy className="w-3 h-3" /> Copy snippet
                </>
              )}
            </button>
          </div>
          <p className="text-xs leading-relaxed text-charcoal">{card.draftSnippet}</p>
        </div>

        <a
          href={card.mapsUrl}
          target="_blank"
          rel="noreferrer"
          className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-brick hover:bg-brick-bg text-white text-xs font-medium py-2.5 px-4 transition"
        >
          {card.ctaLabel}
          <ExternalLink className="w-3.5 h-3.5" />
        </a>
      </div>
    </div>
  );
};
