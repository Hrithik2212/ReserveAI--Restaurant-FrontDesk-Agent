import React, { useState } from 'react';
import {
  Plus,
  Mic,
  ArrowUp,
  Calendar,
  CheckSquare,
  Star,
  Sparkles,
  Headphones,
} from 'lucide-react';

type ComposerBarProps = {
  onSend: (text: string) => void;
  onInsertPreviewCard: (
    kind: 'date_mcq' | 'confirm_mcq' | 'google_review' | 'thought' | 'support_ticket'
  ) => void;
  disabled?: boolean;
};

export const ComposerBar: React.FC<ComposerBarProps> = ({
  onSend,
  onInsertPreviewCard,
  disabled = false,
}) => {
  const [value, setValue] = useState('');
  const [menuOpen, setMenuOpen] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (disabled) return;
    const trimmed = value.trim();
    if (!trimmed) return;
    onSend(trimmed);
    setValue('');
  };

  const quickCards = [
    { kind: 'date_mcq' as const, label: 'Date picker card', icon: Calendar },
    { kind: 'confirm_mcq' as const, label: 'Confirm booking card', icon: CheckSquare },
    { kind: 'google_review' as const, label: 'Google review card', icon: Star },
    { kind: 'thought' as const, label: 'Thought / reviewing order', icon: Sparkles },
    { kind: 'support_ticket' as const, label: 'Support relay card', icon: Headphones },
  ];

  return (
    <div className="relative px-4 sm:px-6 pb-5 pt-2 bg-gradient-to-t from-dough via-dough/95 to-transparent">
      <div className="max-w-[740px] mx-auto relative">
        {menuOpen && (
          <div className="absolute bottom-14 left-0 w-60 bg-white border border-charcoal/10 rounded-2xl shadow-float p-1.5 z-30 animate-pop-in">
            <p className="px-3 py-1.5 text-[10px] font-display uppercase tracking-[0.1em] text-muted">
              Preview card in chat
            </p>
            {quickCards.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.kind}
                  type="button"
                  onClick={() => {
                    onInsertPreviewCard(item.kind);
                    setMenuOpen(false);
                  }}
                  className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium text-charcoal hover:bg-surface-alt transition text-left"
                >
                  <Icon className="w-3.5 h-3.5 text-brick shrink-0" />
                  {item.label}
                </button>
              );
            })}
          </div>
        )}

        <form
          onSubmit={handleSubmit}
          className="flex items-center gap-2 bg-white border border-charcoal/10 rounded-full px-3 py-2 shadow-float focus-within:border-brick/40 transition"
        >
          <button
            type="button"
            onClick={() => setMenuOpen((o) => !o)}
            aria-label="Insert preview card"
            className={`w-8 h-8 rounded-full flex items-center justify-center transition shrink-0 ${
              menuOpen
                ? 'bg-surface-user text-brick rotate-45'
                : 'text-muted hover:text-charcoal hover:bg-surface-alt'
            }`}
          >
            <Plus className="w-4 h-4" />
          </button>

          <input
            type="text"
            value={value}
            disabled={disabled}
            onChange={(e) => setValue(e.target.value)}
            placeholder={disabled ? 'Waiting for reply…' : 'Message GoodFoods Hearth...'}
            className="flex-1 bg-transparent outline-none text-[14px] text-charcoal placeholder:text-muted/65 px-1 disabled:opacity-60"
          />

          {value.trim() ? (
            <button
              type="submit"
              disabled={disabled}
              aria-label="Send message"
              className="w-8 h-8 rounded-full bg-brick hover:bg-brick-bg disabled:opacity-50 text-white flex items-center justify-center transition shrink-0"
            >
              <ArrowUp className="w-4 h-4" />
            </button>
          ) : (
            <button
              type="button"
              disabled={disabled}
              onClick={() => onSend('Can you suggest something wood-fired for tonight?')}
              aria-label="Quick voice prompt"
              title="Tap for a sample message"
              className="w-8 h-8 rounded-full text-muted hover:text-charcoal hover:bg-surface-alt disabled:opacity-50 flex items-center justify-center transition shrink-0"
            >
              <Mic className="w-4 h-4" />
            </button>
          )}
        </form>
      </div>
    </div>
  );
};
