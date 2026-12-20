import React, { useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { getKolkataTodayParts } from '../../utils/istTime';

type InlineCalendarProps = {
  selectedIso?: string;
  onSelectDate: (iso: string, label: string) => void;
};

const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

export const InlineCalendar: React.FC<InlineCalendarProps> = ({ selectedIso, onSelectDate }) => {
  const today = useMemo(() => getKolkataTodayParts(), []);
  const [viewYear, setViewYear] = useState(today.year);
  const [viewMonth, setViewMonth] = useState(today.monthIndex);

  const firstDayOfMonth = new Date(viewYear, viewMonth, 1).getDay();
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();

  const todayKey = `${today.year}-${String(today.monthIndex + 1).padStart(2, '0')}-${String(today.day).padStart(2, '0')}`;
  const selectedKey = selectedIso ? selectedIso.slice(0, 10) : '';

  const cells: (number | null)[] = [];
  for (let i = 0; i < firstDayOfMonth; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);

  const goPrev = () => {
    if (viewMonth === 0) {
      setViewYear((y) => y - 1);
      setViewMonth(11);
    } else {
      setViewMonth((m) => m - 1);
    }
  };

  const goNext = () => {
    if (viewMonth === 11) {
      setViewYear((y) => y + 1);
      setViewMonth(0);
    } else {
      setViewMonth((m) => m + 1);
    }
  };

  return (
    <div className="mt-2.5 p-3 rounded-xl bg-white border border-charcoal/10 shadow-card animate-bubble-in">
      <div className="flex items-center justify-between mb-2.5">
        <span className="text-xs font-semibold text-charcoal">
          {MONTHS[viewMonth]} {viewYear}
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={goPrev}
            aria-label="Previous month"
            className="p-1 rounded-lg hover:bg-surface-alt text-muted hover:text-charcoal transition"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={goNext}
            aria-label="Next month"
            className="p-1 rounded-lg hover:bg-surface-alt text-muted hover:text-charcoal transition"
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-7 gap-1 mb-1">
        {WEEKDAYS.map((w) => (
          <div key={w} className="text-center text-[10px] font-medium text-muted/80 py-0.5">
            {w}
          </div>
        ))}
      </div>

      <div className="grid grid-cols-7 gap-1">
        {cells.map((day, idx) => {
          if (day === null) return <div key={`empty-${idx}`} />;
          const key = `${viewYear}-${String(viewMonth + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
          const isPast = key < todayKey;
          const isToday = key === todayKey;
          const isSelected = key === selectedKey;

          return (
            <button
              key={key}
              type="button"
              disabled={isPast}
              onClick={() => {
                const iso = `${key}T20:00:00+05:30`;
                const shortMonth = MONTHS[viewMonth].slice(0, 3);
                onSelectDate(iso, `${day} ${shortMonth}`);
              }}
              className={[
                'h-7 w-full rounded-lg text-[11px] font-medium transition',
                isPast
                  ? 'text-muted/35 cursor-not-allowed'
                  : isSelected
                    ? 'bg-brick text-white shadow-sm'
                    : isToday
                      ? 'bg-surface-user text-brick border border-user-border'
                      : 'text-charcoal hover:bg-surface-alt',
              ].join(' ')}
            >
              {day}
            </button>
          );
        })}
      </div>
    </div>
  );
};
