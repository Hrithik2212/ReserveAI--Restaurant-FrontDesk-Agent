import React, { useCallback, useEffect, useState } from 'react';
import {
  X,
  Settings,
  Brain,
  Trash2,
  RefreshCw,
  Loader2,
  MapPin,
  UtensilsCrossed,
  Heart,
  Users,
} from 'lucide-react';
import { AuthUser, MemoryItem, PeerCardSummary } from '../types/chat';
import { deleteMemory, fetchMemories } from '../api/client';
import { formatClockTime, formatDateSeparator } from '../utils/istTime';

type SettingsModalProps = {
  open: boolean;
  user: AuthUser;
  onClose: () => void;
};

type SettingsTab = 'memory';

function formatCategoryLabel(category: string): string {
  return category
    .replace(/[_-]+/g, ' ')
    .trim()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatCompanionItem(item: unknown): string | null {
  if (typeof item === 'string') return item.trim() || null;
  if (item && typeof item === 'object') {
    const obj = item as Record<string, unknown>;
    const name = typeof obj.name === 'string' ? obj.name : typeof obj.subject === 'string' ? obj.subject : '';
    const notes = Array.isArray(obj.restrictions)
      ? obj.restrictions.join(', ')
      : typeof obj.note === 'string'
        ? obj.note
        : typeof obj.diet === 'string'
          ? obj.diet
          : '';
    if (name && notes) return `${name}: ${notes}`;
    return name || notes || null;
  }
  return null;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({ open, user, onClose }) => {
  const [activeTab] = useState<SettingsTab>('memory');
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [peerCard, setPeerCard] = useState<PeerCardSummary>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const loadMemories = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchMemories(user.userId);
      setMemories(data.memories ?? []);
      setPeerCard(data.peer_card ?? {});
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load stored memories.');
    } finally {
      setLoading(false);
    }
  }, [user.userId]);

  useEffect(() => {
    if (!open) {
      setConfirmId(null);
      return;
    }
    void loadMemories();
  }, [open, loadMemories]);

  if (!open) return null;

  const handleConfirmDelete = async (memoryId: string) => {
    setDeletingId(memoryId);
    setError(null);
    try {
      await deleteMemory(user.userId, memoryId);
      setMemories((prev) => prev.filter((m) => m.id !== memoryId));
      setConfirmId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete memory.');
    } finally {
      setDeletingId(null);
    }
  };

  const preferredAreas = Array.isArray(peerCard.preferred_areas) ? peerCard.preferred_areas : [];
  const dietarySummary = Array.isArray(peerCard.dietary_summary) ? peerCard.dietary_summary : [];
  const favoriteDishes = Array.isArray(peerCard.favorite_dishes) ? peerCard.favorite_dishes : [];
  const companions = Array.isArray(peerCard.companions_diet)
    ? peerCard.companions_diet.map(formatCompanionItem).filter((x): x is string => Boolean(x))
    : [];

  const hasPeerCardSummary =
    Boolean(peerCard.home_city) ||
    preferredAreas.length > 0 ||
    dietarySummary.length > 0 ||
    favoriteDishes.length > 0 ||
    companions.length > 0;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-oven-dark/35 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-modal-title"
        className="w-full max-w-xl max-h-[85vh] bg-white rounded-3xl border border-charcoal/10 shadow-float flex flex-col overflow-hidden animate-pop-in"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 pt-5 pb-4 flex items-start justify-between border-b border-charcoal/6 shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-surface-user border border-user-border flex items-center justify-center text-brick">
              <Settings className="w-4 h-4" />
            </div>
            <div>
              <h2
                id="settings-modal-title"
                className="text-base font-semibold text-charcoal leading-tight"
              >
                Settings
              </h2>
              <p className="text-xs text-muted mt-0.5">
                {user.name} · {user.phone}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="p-1.5 rounded-full text-muted hover:text-charcoal hover:bg-surface-alt transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Section Tabs */}
        <div className="px-6 py-2.5 border-b border-charcoal/6 bg-dough/60 flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium transition ${
                activeTab === 'memory'
                  ? 'bg-white text-brick border border-charcoal/10 shadow-card'
                  : 'text-muted hover:text-charcoal'
              }`}
            >
              <Brain className="w-3.5 h-3.5" />
              Memory
              {!loading && (
                <span className="ml-0.5 px-1.5 py-0.5 rounded-full bg-surface-user text-[10px] font-semibold text-brick tabular-nums">
                  {memories.length}
                </span>
              )}
            </button>
          </div>
          <button
            type="button"
            onClick={() => void loadMemories()}
            disabled={loading}
            className="inline-flex items-center gap-1 text-[11.5px] font-medium text-muted hover:text-charcoal disabled:opacity-50 transition"
            title="Refresh memories"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 overflow-y-auto thin-scroll p-6 space-y-5">
          {error && (
            <div className="px-3.5 py-2.5 rounded-xl bg-surface-user border border-user-border text-xs text-brick">
              {error}
            </div>
          )}

          {/* Stored Memories */}
          <div className="space-y-3">
            <div>
              <h3 className="text-xs font-display uppercase tracking-[0.11em] text-muted">
                Stored Memories
              </h3>
              <p className="text-xs text-muted mt-1 leading-relaxed">
                Details GoodFoods Hearth remembers from your chats to personalize recommendations.
                Delete anything you do not want kept.
              </p>
            </div>

            {loading ? (
              <div className="py-10 flex flex-col items-center justify-center gap-2 text-muted">
                <Loader2 className="w-5 h-5 animate-spin text-brick" />
                <span className="text-xs">Loading stored memories…</span>
              </div>
            ) : memories.length === 0 ? (
              <div className="py-10 px-4 rounded-2xl bg-dough border border-charcoal/8 text-center">
                <Brain className="w-6 h-6 text-muted/60 mx-auto mb-2" />
                <p className="text-sm font-medium text-charcoal">No memories stored yet</p>
                <p className="text-xs text-muted mt-1">
                  Preferences and dietary notes you share in chat will appear here.
                </p>
              </div>
            ) : (
              <ul className="space-y-2.5">
                {memories.map((mem) => {
                  const isConfirming = confirmId === mem.id;
                  const isDeleting = deletingId === mem.id;
                  const dateLabel = formatDateSeparator(mem.created_at);
                  const timeLabel = formatClockTime(mem.created_at);

                  return (
                    <li
                      key={mem.id}
                      className="rounded-2xl bg-dough border border-charcoal/8 p-3.5 transition hover:border-charcoal/15"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0 flex-1 space-y-1.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="px-2 py-0.5 rounded-full bg-surface-user border border-user-border text-[10.5px] font-medium text-brick">
                              {formatCategoryLabel(mem.category)}
                            </span>
                            <span className="px-2 py-0.5 rounded-full bg-white border border-charcoal/8 text-[10.5px] font-medium text-charcoal">
                              {mem.subject}
                            </span>
                            <span className="text-[10.5px] text-muted tabular-nums">
                              {dateLabel === 'Today' ? timeLabel : `${dateLabel} · ${timeLabel}`}
                            </span>
                          </div>
                          <p className="text-[13px] text-charcoal leading-relaxed break-words">
                            {mem.content}
                          </p>
                        </div>

                        <div className="shrink-0 flex items-center gap-1.5 pt-0.5">
                          {isConfirming ? (
                            <>
                              <button
                                type="button"
                                disabled={isDeleting}
                                onClick={() => void handleConfirmDelete(mem.id)}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-brick hover:bg-brick-bg text-white text-[11px] font-medium disabled:opacity-60 transition"
                              >
                                {isDeleting ? (
                                  <Loader2 className="w-3 h-3 animate-spin" />
                                ) : (
                                  'Delete'
                                )}
                              </button>
                              <button
                                type="button"
                                disabled={isDeleting}
                                onClick={() => setConfirmId(null)}
                                className="px-2 py-1 rounded-lg text-[11px] font-medium text-muted hover:text-charcoal hover:bg-surface-alt transition"
                              >
                                Cancel
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirmId(mem.id)}
                              aria-label="Delete memory"
                              title="Delete memory"
                              className="p-1.5 rounded-lg text-muted hover:text-brick hover:bg-surface-user/70 transition"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {/* Read-only Peer Card Summary */}
          {hasPeerCardSummary && (
            <div className="pt-4 border-t border-charcoal/8 space-y-2.5">
              <div>
                <h3 className="text-xs font-display uppercase tracking-[0.11em] text-muted">
                  Profile Summary (Read-only)
                </h3>
                <p className="text-[11.5px] text-muted mt-0.5">
                  High-level dining profile derived from your account and past visits.
                </p>
              </div>
              <div className="rounded-2xl bg-surface-alt/70 border border-charcoal/6 p-3.5 space-y-2 text-xs text-charcoal">
                {peerCard.home_city && (
                  <div className="flex items-start gap-2">
                    <MapPin className="w-3.5 h-3.5 text-brick shrink-0 mt-0.5" />
                    <span>
                      <span className="font-medium">City:</span> {peerCard.home_city}
                      {preferredAreas.length > 0 ? ` · ${preferredAreas.join(', ')}` : ''}
                    </span>
                  </div>
                )}
                {dietarySummary.length > 0 && (
                  <div className="flex items-start gap-2">
                    <UtensilsCrossed className="w-3.5 h-3.5 text-brick shrink-0 mt-0.5" />
                    <span>
                      <span className="font-medium">Dietary:</span> {dietarySummary.join(', ')}
                    </span>
                  </div>
                )}
                {companions.length > 0 && (
                  <div className="flex items-start gap-2">
                    <Users className="w-3.5 h-3.5 text-brick shrink-0 mt-0.5" />
                    <span>
                      <span className="font-medium">Companions:</span> {companions.join('; ')}
                    </span>
                  </div>
                )}
                {favoriteDishes.length > 0 && (
                  <div className="flex items-start gap-2">
                    <Heart className="w-3.5 h-3.5 text-brick shrink-0 mt-0.5" />
                    <span>
                      <span className="font-medium">Favorites:</span> {favoriteDishes.join(', ')}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-charcoal/6 bg-white shrink-0 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-charcoal hover:bg-oven-dark text-white text-sm font-medium px-5 py-2 transition"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
