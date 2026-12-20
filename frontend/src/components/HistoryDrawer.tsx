import React, { useState } from 'react';
import { X, Plus, MessageSquare, Sparkles, ChevronDown, ChevronRight } from 'lucide-react';
import { ConversationThread, ScenarioKey } from '../types/chat';
import { SCENARIO_META } from '../data/mockScenarios';
import { formatDateSeparator, formatClockTime } from '../utils/istTime';

type HistoryDrawerProps = {
  open: boolean;
  threads: ConversationThread[];
  activeThreadId: string | null;
  onClose: () => void;
  onSelectThread: (threadId: string) => void;
  onSelectScenario: (key: ScenarioKey) => void;
  onNewChat: () => void;
};

export const HistoryDrawer: React.FC<HistoryDrawerProps> = ({
  open,
  threads,
  activeThreadId,
  onClose,
  onSelectThread,
  onSelectScenario,
  onNewChat,
}) => {
  const [showDemos, setShowDemos] = useState(false);
  if (!open) return null;

  const liveThreads = threads.filter((t) => !t.isDemo);

  return (
    <div className="fixed inset-0 z-50 flex">
      <div
        className="fixed inset-0 bg-oven-dark/20 backdrop-blur-[1px]"
        onClick={onClose}
      />

      <aside className="relative z-10 w-[310px] max-w-[86vw] h-full bg-dough border-r border-charcoal/10 shadow-float flex flex-col animate-bubble-in">
        <div className="px-4 py-4 flex items-center justify-between border-b border-charcoal/8">
          <div className="flex items-center gap-2">
            <img
              src="/assets/brikoven/brand/icon_stamp.png"
              alt="GoodFoods Hearth"
              className="w-7 h-7 rounded-full object-contain"
            />
            <span className="font-display text-xs uppercase tracking-[0.12em] font-semibold text-charcoal">
              Chats & Flows
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close chats drawer"
            className="p-1.5 rounded-full text-muted hover:text-charcoal hover:bg-surface-alt transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-3 border-b border-charcoal/6">
          <button
            type="button"
            onClick={() => {
              onNewChat();
              onClose();
            }}
            className="w-full flex items-center justify-center gap-2 rounded-xl bg-brick hover:bg-brick-bg text-white text-xs font-medium py-2.5 px-3 transition"
          >
            <Plus className="w-4 h-4" />
            New conversation
          </button>
        </div>

        <div className="flex-1 overflow-y-auto thin-scroll p-3 space-y-5">
          {/* Live DB Conversations */}
          <div>
            <p className="px-2 mb-2 inline-flex items-center gap-1.5 text-[10px] font-display uppercase tracking-[0.12em] text-muted">
              <MessageSquare className="w-3 h-3 text-brick" />
              Your Conversations
            </p>
            {liveThreads.length === 0 ? (
              <p className="px-2 text-xs text-muted/80">
                No saved chats yet — start a new conversation below.
              </p>
            ) : (
              <div className="space-y-1">
                {liveThreads.map((thread) => {
                  const isActive = thread.id === activeThreadId;
                  const sep = formatDateSeparator(thread.lastUpdatedAt);
                  const stamp =
                    sep === 'Today' ? formatClockTime(thread.lastUpdatedAt) : sep;
                  return (
                    <button
                      key={thread.id}
                      type="button"
                      onClick={() => {
                        onSelectThread(thread.id);
                        onClose();
                      }}
                      className={`w-full text-left px-3 py-2.5 rounded-xl transition border ${
                        isActive
                          ? 'bg-white border-charcoal/10 shadow-card'
                          : 'bg-transparent border-transparent hover:bg-surface-alt'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[13px] font-medium text-charcoal truncate">
                          {thread.title}
                        </span>
                        <span className="text-[10px] text-muted shrink-0 tabular-nums">{stamp}</span>
                      </div>
                      <div className="flex items-center justify-between gap-2 mt-0.5">
                        <p className="text-[11px] text-muted truncate">{thread.subtitle}</p>
                        {thread.mode === 'support' && (
                          <span className="text-[9.5px] font-medium text-charcoal bg-surface-alt px-1.5 py-0.5 rounded shrink-0">
                            Support
                          </span>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Static Demo Previews (collapsible) */}
          <div className="pt-2 border-t border-charcoal/6">
            <button
              type="button"
              onClick={() => setShowDemos((v) => !v)}
              className="w-full px-2 mb-2 flex items-center justify-between text-[10px] font-display uppercase tracking-[0.12em] text-muted hover:text-charcoal transition"
            >
              <span className="inline-flex items-center gap-1.5">
                <Sparkles className="w-3 h-3 text-brick" />
                Static Demo Previews
              </span>
              {showDemos ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
            </button>
            {showDemos && (
              <div className="space-y-1">
                {SCENARIO_META.map((sc) => {
                  const match = threads.find((t) => t.isDemo && t.scenarioKey === sc.key);
                  const isActive = match?.id === activeThreadId;
                  return (
                    <button
                      key={sc.key}
                      type="button"
                      onClick={() => {
                        onSelectScenario(sc.key);
                        onClose();
                      }}
                      className={`w-full text-left px-3 py-2.5 rounded-xl transition border ${
                        isActive
                          ? 'bg-surface-user/80 border-user-border text-charcoal'
                          : 'bg-transparent border-transparent hover:bg-surface-alt text-charcoal'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[13px] font-medium truncate">{sc.title}</span>
                        <span className="text-[10px] font-medium text-brick bg-white px-1.5 py-0.5 rounded-md border border-charcoal/6 shrink-0">
                          {sc.tag}
                        </span>
                      </div>
                      <p className="text-[11px] text-muted mt-0.5 line-clamp-1">{sc.description}</p>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </aside>
    </div>
  );
};
