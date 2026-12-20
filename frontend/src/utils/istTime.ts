const IST_TZ = 'Asia/Kolkata';

const timeFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: IST_TZ,
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
});

const dayKeyFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: IST_TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

const dateLabelFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: IST_TZ,
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

const shortDateFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: IST_TZ,
  weekday: 'short',
  day: 'numeric',
  month: 'short',
});

/**
 * Formats an ISO timestamp as compact WhatsApp-style clock time in Asia/Kolkata.
 * Intentionally omits any timezone label (implicit standard time).
 */
export function formatClockTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return timeFormatter.format(date).toUpperCase();
}

/**
 * Returns YYYY-MM-DD key strictly in Asia/Kolkata.
 */
export function getKolkataDayKey(dateOrIso: Date | string): string {
  const d = typeof dateOrIso === 'string' ? new Date(dateOrIso) : dateOrIso;
  return dayKeyFormatter.format(d);
}

/**
 * Returns WhatsApp-style date separator label in Asia/Kolkata:
 * "Today", "Yesterday", or "14 Dec 2026".
 */
export function formatDateSeparator(iso: string, referenceNow: Date = new Date()): string {
  const targetKey = getKolkataDayKey(iso);
  const todayKey = getKolkataDayKey(referenceNow);

  if (targetKey === todayKey) return 'Today';

  const yesterday = new Date(referenceNow.getTime() - 24 * 60 * 60 * 1000);
  if (targetKey === getKolkataDayKey(yesterday)) return 'Yesterday';

  return dateLabelFormatter.format(new Date(iso));
}

export function formatReadableDate(iso: string): string {
  return shortDateFormatter.format(new Date(iso));
}

/**
 * Builds an ISO string representing `daysOffset` from today at `hour:minute` Asia/Kolkata (+05:30).
 */
export function makeKolkataIso(daysOffset: number, hour24: number, minute: number): string {
  const now = new Date();
  const todayParts = getKolkataDayKey(now).split('-').map(Number);
  const baseUtc = Date.UTC(todayParts[0], todayParts[1] - 1, todayParts[2] + daysOffset, 0, 0, 0);
  const yyyyMmDd = new Date(baseUtc).toISOString().slice(0, 10);
  const hh = String(hour24).padStart(2, '0');
  const mm = String(minute).padStart(2, '0');
  return `${yyyyMmDd}T${hh}:${mm}:00+05:30`;
}

/**
 * Returns a Date representing today's calendar date parts in Asia/Kolkata.
 */
export function getKolkataTodayParts(): { year: number; monthIndex: number; day: number } {
  const [year, month, day] = getKolkataDayKey(new Date()).split('-').map(Number);
  return { year, monthIndex: month - 1, day };
}

export type DateGroupedEntry<T> =
  | { kind: 'separator'; key: string; label: string }
  | { kind: 'item'; key: string; item: T };

/**
 * Groups items chronologically with WhatsApp-style date separator pills.
 */
export function groupByKolkataDate<T>(
  items: T[],
  getIso: (item: T) => string,
  getKey: (item: T) => string
): DateGroupedEntry<T>[] {
  const out: DateGroupedEntry<T>[] = [];
  let lastDayKey = '';

  for (const item of items) {
    const iso = getIso(item);
    const dayKey = getKolkataDayKey(iso);
    if (dayKey !== lastDayKey) {
      lastDayKey = dayKey;
      out.push({
        kind: 'separator',
        key: `sep-${dayKey}-${getKey(item)}`,
        label: formatDateSeparator(iso),
      });
    }
    out.push({
      kind: 'item',
      key: getKey(item),
      item,
    });
  }

  return out;
}

export function nowKolkataIso(): string {
  return new Date().toISOString();
}
