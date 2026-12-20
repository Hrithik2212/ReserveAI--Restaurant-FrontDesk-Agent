import React from 'react';
import { CheckCheck, Headphones } from 'lucide-react';
import { ChatTurn, InteractiveCard, MessageBubble } from '../types/chat';
import { formatClockTime } from '../utils/istTime';
import { ThoughtPill } from './ThoughtPill';
import { MarkdownText } from './MarkdownText';
import { McqCard } from './cards/McqCard';
import { AttachmentDocCard } from './cards/AttachmentDocCard';
import { DishCarouselCard } from './cards/DishCarouselCard';
import { BookingPassCard } from './cards/BookingPassCard';
import { GoogleReviewCard } from './cards/GoogleReviewCard';
import { OfferCard } from './cards/OfferCard';
import { SupportTicketCard } from './cards/SupportTicketCard';

type ChatTurnGroupProps = {
  turn: ChatTurn;
  visibleBubbleCount?: number; // used during staggered Replay animation
  showTypingAfter?: boolean;
  onCardAction: (label: string, meta?: { kind: string; value: string }) => void;
};

function renderCard(
  card: InteractiveCard,
  onCardAction: (label: string, meta?: { kind: string; value: string }) => void
) {
  switch (card.type) {
    case 'date_mcq':
    case 'confirm_mcq':
    case 'choice_mcq':
      return <McqCard card={card} onAction={onCardAction} />;
    case 'attachment_doc':
      return <AttachmentDocCard card={card} />;
    case 'dish_carousel':
      return <DishCarouselCard card={card} onAction={onCardAction} />;
    case 'booking_pass':
      return <BookingPassCard card={card} />;
    case 'google_review':
      return <GoogleReviewCard card={card} />;
    case 'offer_card':
      return <OfferCard card={card} />;
    case 'support_ticket':
      return <SupportTicketCard card={card} />;
    default:
      return null;
  }
}

function getBubbleRadius(
  isUser: boolean,
  index: number,
  total: number
): string {
  if (total === 1) {
    return isUser ? 'rounded-[18px] rounded-br-[6px]' : 'rounded-[18px] rounded-bl-[6px]';
  }
  const isFirst = index === 0;
  const isLast = index === total - 1;
  if (isUser) {
    if (isFirst) return 'rounded-[18px] rounded-br-[6px]';
    if (isLast) return 'rounded-[18px] rounded-tr-[6px] rounded-br-[6px]';
    return 'rounded-[18px] rounded-r-[6px]';
  }
  if (isFirst) return 'rounded-[18px] rounded-bl-[6px]';
  if (isLast) return 'rounded-[18px] rounded-tl-[6px] rounded-bl-[6px]';
  return 'rounded-[18px] rounded-l-[6px]';
}

export const ChatTurnGroup: React.FC<ChatTurnGroupProps> = ({
  turn,
  visibleBubbleCount,
  showTypingAfter = false,
  onCardAction,
}) => {
  const isUser = turn.sender === 'user';
  const isSupport = turn.mode === 'support';
  const bubblesToShow: MessageBubble[] =
    typeof visibleBubbleCount === 'number'
      ? turn.bubbles.slice(0, visibleBubbleCount)
      : turn.bubbles;

  return (
    <div
      className={`flex flex-col ${isUser ? 'items-end' : 'items-start'} mb-4`}
    >
      {/* Subtle Support Mode label (calm, zero emoji) */}
      {!isUser && isSupport && (
        <div className="mb-1 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-surface-alt border border-charcoal/10 text-[10.5px] font-medium text-charcoal">
          <Headphones className="w-3 h-3" />
          Support Mode
        </div>
      )}

      {/* Collapsible agent reasoning / thought indicator */}
      {!isUser && turn.thought && (
        <ThoughtPill
          thought={turn.thought}
          modelLabel={
            turn.provider && turn.modelId
              ? `${turn.provider} · ${turn.modelId}`
              : turn.modelId
          }
        />
      )}

      {/* Consecutive multi-bubble stack */}
      <div
        className={`flex flex-col gap-1.5 w-full ${
          isUser ? 'items-end' : 'items-start'
        }`}
      >
        {bubblesToShow.map((bubble, idx) => {
          const isWideCard =
            bubble.card?.type === 'dish_carousel' ||
            bubble.card?.type === 'google_review' ||
            bubble.card?.type === 'booking_pass' ||
            bubble.card?.type === 'attachment_doc' ||
            bubble.card?.type === 'offer_card' ||
            bubble.card?.type === 'support_ticket';

          const radiusClass = getBubbleRadius(isUser, idx, bubblesToShow.length);
          const timeLabel = formatClockTime(bubble.createdAt);

          return (
            <div
              key={bubble.id}
              className={`relative min-w-0 animate-bubble-in ${
                isWideCard
                  ? 'max-w-[94%] sm:max-w-[82%]'
                  : 'max-w-[86%] sm:max-w-[74%]'
              }`}
            >
              <div
                className={[
                  'px-3.5 py-2.5 text-[14px] leading-[1.48] border',
                  radiusClass,
                  isUser
                    ? 'bg-surface-user border-user-border text-charcoal'
                    : 'bg-surface-agent border-charcoal/[0.04] text-charcoal',
                ].join(' ')}
              >
                {bubble.text &&
                  (isUser ? (
                    <p className="whitespace-pre-wrap break-words">{bubble.text}</p>
                  ) : (
                    <MarkdownText content={bubble.text} />
                  ))}

                {bubble.card && renderCard(bubble.card, onCardAction)}

                {/* WhatsApp-style compact timestamp + read ticks */}
                <div
                  className={`mt-1 flex items-center gap-1 text-[10px] leading-none select-none ${
                    isUser ? 'justify-end text-muted/85' : 'justify-end text-muted/75'
                  }`}
                >
                  <span className="tabular-nums">{timeLabel}</span>
                  {isUser && (
                    <CheckCheck
                      className={`w-3.5 h-3.5 ${
                        bubble.receipt === 'read' ? 'text-brick' : 'text-muted/60'
                      }`}
                    />
                  )}
                </div>
              </div>

              {/* Native iMessage-style tapback badge */}
              {bubble.tapback && (
                <span
                  aria-label={`Reaction ${bubble.tapback}`}
                  className={`absolute -bottom-2.5 ${
                    isUser ? 'left-2' : 'right-2'
                  } min-w-6 h-6 px-1 rounded-full bg-white border border-charcoal/10 shadow-card flex items-center justify-center text-[12px] leading-none`}
                >
                  {bubble.tapback}
                </span>
              )}
            </div>
          );
        })}

        {/* Typing indicator between staggered multi-bubble replies */}
        {showTypingAfter && !isUser && (
          <div className="inline-flex items-center gap-1 px-4 py-3 rounded-[18px] rounded-bl-[6px] bg-surface-agent border border-charcoal/[0.04] animate-bubble-in">
            <span className="w-1.5 h-1.5 rounded-full bg-muted typing-dot" />
            <span className="w-1.5 h-1.5 rounded-full bg-muted typing-dot" />
            <span className="w-1.5 h-1.5 rounded-full bg-muted typing-dot" />
          </div>
        )}
      </div>
    </div>
  );
};
