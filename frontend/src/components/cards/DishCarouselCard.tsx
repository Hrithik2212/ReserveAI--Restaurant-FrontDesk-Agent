import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ShieldCheck,
  AlertCircle,
  Sparkles,
  UtensilsCrossed,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { DishCarouselCardData } from '../../types/chat';

type DishCarouselCardProps = {
  card: DishCarouselCardData;
  onAction?: (label: string, meta?: { kind: string; value: string }) => void;
};

const MISLABELED_FALLBACK_IMAGES = new Set([
  '/assets/brikoven/gallery/deli_02_img_1965.jpg', // mozzarella ball mapped to sourdough breads
  '/assets/brikoven/gallery/home_04_ram.png', // staff photo mapped to shakes
]);

export const DishCarouselCard: React.FC<DishCarouselCardProps> = ({ card, onAction }) => {
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [canScrollLeft, setCanScrollLeft] = useState(false);
  const [canScrollRight, setCanScrollRight] = useState(false);

  const updateScrollState = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    setCanScrollLeft(el.scrollLeft > 4);
    setCanScrollRight(el.scrollLeft + el.clientWidth < el.scrollWidth - 4);
  }, []);

  useEffect(() => {
    updateScrollState();
    const el = scrollRef.current;
    if (!el) return;

    const handleResize = () => updateScrollState();
    const handleWheel = (e: WheelEvent) => {
      if (el.scrollWidth <= el.clientWidth) return;
      if (Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
      const atStart = el.scrollLeft <= 0 && e.deltaY < 0;
      const atEnd = el.scrollLeft + el.clientWidth >= el.scrollWidth - 1 && e.deltaY > 0;
      if (!atStart && !atEnd) {
        e.preventDefault();
        el.scrollLeft += e.deltaY;
      }
    };

    const resizeObserver =
      typeof ResizeObserver !== 'undefined' ? new ResizeObserver(handleResize) : null;
    resizeObserver?.observe(el);

    window.addEventListener('resize', handleResize);
    el.addEventListener('scroll', updateScrollState, { passive: true });
    el.addEventListener('wheel', handleWheel, { passive: false });
    return () => {
      resizeObserver?.disconnect();
      window.removeEventListener('resize', handleResize);
      el.removeEventListener('scroll', updateScrollState);
      el.removeEventListener('wheel', handleWheel);
    };
  }, [card.items.length, updateScrollState]);

  const scrollByCards = (direction: -1 | 1) => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollBy({ left: direction * 356, behavior: 'smooth' });
  };

  // Show each shared fallback image at most once per carousel so adjacent items don't repeat the same placeholder photo.
  const imageCounts = card.items.reduce<Record<string, number>>((acc, item) => {
    if (item.image) {
      acc[item.image] = (acc[item.image] || 0) + 1;
    }
    return acc;
  }, {});
  const seenRepeatedImages = new Set<string>();

  const renderBadge = (badge: 'SAFE' | 'STAFF CHECK' | 'NEW') => {
    if (badge === 'SAFE') {
      return (
        <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-emerald-50 text-emerald-700 text-[9.5px] font-semibold tracking-wide uppercase border border-emerald-200/70">
          <ShieldCheck className="w-2.5 h-2.5" />
          Safe
        </span>
      );
    }
    if (badge === 'STAFF CHECK') {
      return (
        <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-amber-50 text-amber-800 text-[9.5px] font-semibold tracking-wide uppercase border border-amber-200/70">
          <AlertCircle className="w-2.5 h-2.5" />
          Ask kitchen
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-surface-user text-brick text-[9.5px] font-semibold tracking-wide uppercase border border-user-border">
        <Sparkles className="w-2.5 h-2.5" />
        New
      </span>
    );
  };

  return (
    <div className="mt-2.5 space-y-2">
      <div className="flex items-center justify-between gap-2">
        {card.heading ? (
          <p className="text-[11px] font-display uppercase tracking-[0.09em] text-muted">
            {card.heading}
          </p>
        ) : (
          <span />
        )}

        {(canScrollLeft || canScrollRight) && (
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => scrollByCards(-1)}
              disabled={!canScrollLeft}
              aria-label="Scroll dishes left"
              className="w-6 h-6 rounded-full bg-white border border-charcoal/12 shadow-sm flex items-center justify-center text-charcoal transition hover:border-brick/40 hover:text-brick disabled:opacity-35 disabled:cursor-default disabled:hover:border-charcoal/12 disabled:hover:text-charcoal"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => scrollByCards(1)}
              disabled={!canScrollRight}
              aria-label="Scroll dishes right"
              className="w-6 h-6 rounded-full bg-white border border-charcoal/12 shadow-sm flex items-center justify-center text-charcoal transition hover:border-brick/40 hover:text-brick disabled:opacity-35 disabled:cursor-default disabled:hover:border-charcoal/12 disabled:hover:text-charcoal"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      <div className="relative">
        <div
          ref={scrollRef}
          className="flex gap-2.5 overflow-x-auto thin-scroll pb-2 -mx-1 px-1 snap-x snap-mandatory scroll-smooth"
        >
          {card.items.map((item) => {
            const isMislabeled = Boolean(item.image && MISLABELED_FALLBACK_IMAGES.has(item.image));
            const isRepeatedImage = Boolean(item.image && imageCounts[item.image] > 1);
            let hideDuplicate = false;
            if (!isMislabeled && isRepeatedImage && item.image) {
              if (seenRepeatedImages.has(item.image)) {
                hideDuplicate = true;
              } else {
                seenRepeatedImages.add(item.image);
              }
            }
            const isBroken =
              !item.image || isMislabeled || hideDuplicate || Boolean(brokenImages[item.id]);
            const handleSelect = () => {
              onAction?.(
                `Tell me more about ${item.name} and check if it fits my dietary preferences.`,
                { kind: 'dish_select', value: item.id }
              );
            };

            return (
              <button
                key={item.id}
                type="button"
                onClick={handleSelect}
                disabled={!onAction}
                className="w-[168px] shrink-0 snap-start rounded-2xl bg-white border border-charcoal/8 overflow-hidden shadow-card flex flex-col text-left transition-all hover:border-brick/40 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-brick/40 active:scale-[0.99] disabled:cursor-default disabled:hover:border-charcoal/8 disabled:hover:shadow-card"
              >
                <div className="h-[112px] w-full bg-white flex items-center justify-center p-2 border-b border-charcoal/5">
                  {isBroken ? (
                    <div className="h-full w-full rounded-xl bg-surface-alt flex flex-col items-center justify-center gap-1 text-muted/70">
                      <UtensilsCrossed className="w-5 h-5" />
                      <span className="text-[10px] font-medium">
                        {isMislabeled || hideDuplicate ? 'No dish photo' : 'Photo unavailable'}
                      </span>
                    </div>
                  ) : (
                    <img
                      src={item.image}
                      alt={item.name}
                      className="h-full w-full object-contain"
                      loading="lazy"
                      onError={() =>
                        setBrokenImages((prev) => (prev[item.id] ? prev : { ...prev, [item.id]: true }))
                      }
                    />
                  )}
                </div>
                <div className="p-2.5 flex-1 flex flex-col gap-1 w-full">
                  <div className="flex items-start justify-between gap-1">
                    <p className="text-[12.5px] font-semibold text-charcoal leading-tight">
                      {item.name}
                    </p>
                    <span className="text-[11px] font-semibold text-brick shrink-0">{item.price}</span>
                  </div>
                  <p className="text-[11px] text-muted leading-snug line-clamp-2 flex-1">
                    {item.blurb}
                  </p>
                  <div className="pt-1 flex items-center justify-between gap-1">
                    {renderBadge(item.badge)}
                    {onAction && (
                      <span className="text-[10px] font-medium text-brick/80">Ask →</span>
                    )}
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        {/* Subtle side fades indicating more items off-screen */}
        {canScrollLeft && (
          <div className="pointer-events-none absolute inset-y-0 left-0 w-6 bg-gradient-to-r from-surface-agent to-transparent" />
        )}
        {canScrollRight && (
          <div className="pointer-events-none absolute inset-y-0 right-0 w-6 bg-gradient-to-l from-surface-agent to-transparent" />
        )}
      </div>
    </div>
  );
};
