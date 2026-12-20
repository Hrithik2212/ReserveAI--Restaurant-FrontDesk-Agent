import React, { useState } from 'react';
import { Calendar, Check } from 'lucide-react';
import { ChoiceMcqCardData, ConfirmMcqCardData, DateMcqCardData } from '../../types/chat';
import { InlineCalendar } from './InlineCalendar';
import { makeKolkataIso } from '../../utils/istTime';

type McqCardProps = {
  card: DateMcqCardData | ConfirmMcqCardData | ChoiceMcqCardData;
  onAction: (label: string, meta?: { kind: string; value: string }) => void;
};

export const McqCard: React.FC<McqCardProps> = ({ card, onAction }) => {
  const [selectedDateOpt, setSelectedDateOpt] = useState<'today' | 'tomorrow' | 'calendar' | undefined>(
    card.type === 'date_mcq' ? card.selected : undefined
  );
  const [showCalendar, setShowCalendar] = useState(false);
  const [pickedIso, setPickedIso] = useState<string | undefined>(
    card.type === 'date_mcq' ? card.pickedDateIso : undefined
  );
  const [pickedLabel, setPickedLabel] = useState<string | undefined>(undefined);

  const [confirmChoice, setConfirmChoice] = useState<'yes' | 'no' | undefined>(
    card.type === 'confirm_mcq' ? card.choice : undefined
  );
  const [choiceId, setChoiceId] = useState<string | undefined>(
    card.type === 'choice_mcq' ? card.selectedId : undefined
  );

  if (card.type === 'date_mcq') {
    const rowClass = (active: boolean) =>
      [
        'w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-[13px] transition text-left border',
        active
          ? 'bg-surface-user border-brick/45 text-charcoal font-medium'
          : 'bg-white/75 border-dashed border-charcoal/20 text-charcoal hover:bg-white hover:border-brick/40',
      ].join(' ');

    return (
      <div className="mt-2.5 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <p className="text-[13px] font-medium text-charcoal">{card.title}</p>
          {card.subtitle && <span className="text-[11px] text-muted">{card.subtitle}</span>}
        </div>

        <div className="space-y-1.5">
          <button
            type="button"
            className={rowClass(selectedDateOpt === 'today')}
            onClick={() => {
              setSelectedDateOpt('today');
              setShowCalendar(false);
              onAction('Today works for me.', { kind: 'date', value: makeKolkataIso(0, 20, 0) });
            }}
          >
            <span>Today</span>
            {selectedDateOpt === 'today' && <Check className="w-4 h-4 text-brick shrink-0" />}
          </button>

          <button
            type="button"
            className={rowClass(selectedDateOpt === 'tomorrow')}
            onClick={() => {
              setSelectedDateOpt('tomorrow');
              setShowCalendar(false);
              onAction('Tomorrow works for me.', { kind: 'date', value: makeKolkataIso(1, 20, 0) });
            }}
          >
            <span>Tomorrow</span>
            {selectedDateOpt === 'tomorrow' && <Check className="w-4 h-4 text-brick shrink-0" />}
          </button>

          <button
            type="button"
            className={rowClass(selectedDateOpt === 'calendar')}
            onClick={() => {
              setSelectedDateOpt('calendar');
              setShowCalendar((s) => !s);
            }}
          >
            <span className="inline-flex items-center gap-2">
              <Calendar className="w-3.5 h-3.5 text-brick" />
              {pickedLabel ? `Selected: ${pickedLabel}` : 'Select on calendar'}
            </span>
            {pickedLabel && <Check className="w-4 h-4 text-brick shrink-0" />}
          </button>
        </div>

        {showCalendar && (
          <InlineCalendar
            selectedIso={pickedIso}
            onSelectDate={(iso, label) => {
              setPickedIso(iso);
              setPickedLabel(label);
              setShowCalendar(false);
              onAction(`Let's do ${label}.`, { kind: 'date', value: iso });
            }}
          />
        )}
      </div>
    );
  }

  if (card.type === 'confirm_mcq') {
    return (
      <div className="space-y-3">
        <div>
          <p className="text-[14px] font-semibold text-charcoal leading-snug">{card.title}</p>
          {card.subtitle && <p className="text-xs text-muted mt-0.5">{card.subtitle}</p>}
        </div>

        {card.details && card.details.length > 0 && (
          <div className="grid grid-cols-2 gap-x-4 gap-y-2 rounded-xl bg-white/80 border border-charcoal/8 px-3 py-2.5 text-xs">
            {card.details.map((d) => (
              <div key={d.label}>
                <p className="text-[10px] uppercase tracking-[0.06em] text-muted">{d.label}</p>
                <p className="font-medium text-charcoal mt-0.5">{d.value}</p>
              </div>
            ))}
          </div>
        )}

        <div className="space-y-1.5">
          <button
            type="button"
            onClick={() => {
              setConfirmChoice('yes');
              onAction(card.yesLabel, { kind: 'confirm', value: 'yes' });
            }}
            className={[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-[13px] font-medium border transition',
              confirmChoice === 'yes'
                ? 'bg-brick text-white border-brick'
                : 'bg-white border-dashed border-brick/40 text-brick hover:bg-surface-user/70',
            ].join(' ')}
          >
            <span>{card.yesLabel}</span>
            {confirmChoice === 'yes' && <Check className="w-4 h-4 shrink-0" />}
          </button>

          <button
            type="button"
            onClick={() => {
              setConfirmChoice('no');
              onAction(card.noLabel, { kind: 'confirm', value: 'no' });
            }}
            className={[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-[13px] border transition',
              confirmChoice === 'no'
                ? 'bg-charcoal text-white border-charcoal font-medium'
                : 'bg-white/75 border-dashed border-charcoal/20 text-charcoal hover:bg-white',
            ].join(' ')}
          >
            <span>{card.noLabel}</span>
            {confirmChoice === 'no' && <Check className="w-4 h-4 shrink-0" />}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mt-2.5 space-y-2">
      <p className="text-[13px] font-medium text-charcoal">{card.title}</p>
      <div className="space-y-1.5">
        {card.options.map((opt) => {
          const active = choiceId === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => {
                setChoiceId(opt.id);
                onAction(opt.label, { kind: 'choice', value: opt.id });
              }}
              className={[
                'w-full flex items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl text-left border transition',
                active
                  ? 'bg-surface-user border-brick/45 text-charcoal'
                  : 'bg-white/75 border-dashed border-charcoal/20 text-charcoal hover:bg-white hover:border-brick/40',
              ].join(' ')}
            >
              <div>
                <p className="text-[13px] font-medium leading-tight">{opt.label}</p>
                {opt.hint && <p className="text-[11px] text-muted mt-0.5">{opt.hint}</p>}
              </div>
              {active && <Check className="w-4 h-4 text-brick shrink-0" />}
            </button>
          );
        })}
      </div>
    </div>
  );
};
