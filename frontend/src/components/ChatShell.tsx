import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  MessageCircle,
  Search,
  FileText,
  Lightbulb,
  CheckSquare,
  LayoutGrid,
  Plus,
  RotateCcw,
  Settings,
  LogOut,
  Menu,
  ArrowRight,
  Clock,
  Cpu,
  ChevronDown,
} from 'lucide-react';
import {
  AuthUser,
  ChatTurn,
  ConversationThread,
  ModelsCatalogResponse,
  ScenarioKey,
} from '../types/chat';
import {
  buildInitialThreads,
  QUICK_CHIP_PROMPTS,
  SCENARIO_META,
  STARTER_OPTIONS,
} from '../data/mockScenarios';
import {
  createLiveConversation,
  fetchConversationDetail,
  fetchConversations,
  fetchModelsCatalog,
  sendChatMessage,
} from '../api/client';
import {
  formatDateSeparator,
  groupByKolkataDate,
  makeKolkataIso,
  nowKolkataIso,
} from '../utils/istTime';
import { DateSeparator } from './DateSeparator';
import { ChatTurnGroup } from './ChatTurnGroup';
import { ComposerBar } from './ComposerBar';
import { HistoryDrawer } from './HistoryDrawer';
import { IMessagePromptPopup } from './IMessagePromptPopup';
import { BrandLogo } from './BrandLogo';
import { IMessageQRModal } from './IMessageQRModal';
import { SettingsModal } from './SettingsModal';

type ChatShellProps = {
  user: AuthUser;
  onLogout: () => void;
};

const buildDemoThreads = (): ConversationThread[] =>
  buildInitialThreads().map((t) => ({ ...t, isDemo: true }));

export const ChatShell: React.FC<ChatShellProps> = ({ user, onLogout }) => {
  const [liveThreads, setLiveThreads] = useState<ConversationThread[]>([]);
  const [demoThreads] = useState<ConversationThread[]>(() => buildDemoThreads());
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [scenarioMenuOpen, setScenarioMenuOpen] = useState(false);
  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const [showIMessagePopup, setShowIMessagePopup] = useState(false);
  const [qrModalOpen, setQrModalOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [sending, setSending] = useState(false);
  const [loadingThreads, setLoadingThreads] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);

  const [modelsCatalog, setModelsCatalog] = useState<ModelsCatalogResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<{ provider: string; model: string } | null>(
    null
  );

  // Staggered multi-bubble replay state (for previewing turn pacing)
  const [replayState, setReplayState] = useState<{
    active: boolean;
    visibleTurnIndex: number;
    visibleBubbleCount: number;
  }>({ active: false, visibleTurnIndex: 999, visibleBubbleCount: 999 });

  const scrollEndRef = useRef<HTMLDivElement | null>(null);

  const allThreads = useMemo(
    () => [...liveThreads, ...demoThreads],
    [liveThreads, demoThreads]
  );

  const activeThread = useMemo(
    () => allThreads.find((t) => t.id === activeThreadId) ?? null,
    [allThreads, activeThreadId]
  );

  // Load persisted conversations & available LLM models on mount / user switch.
  useEffect(() => {
    let cancelled = false;
    setLoadingThreads(true);
    setApiError(null);

    Promise.all([
      fetchConversations(user.userId),
      fetchModelsCatalog().catch(() => null),
    ])
      .then(async ([convs, catalog]) => {
        if (cancelled) return;
        setLiveThreads(convs);
        if (catalog) {
          setModelsCatalog(catalog);
          setSelectedModel({
            provider: catalog.defaultProvider,
            model: catalog.defaultModel,
          });
        }
        if (convs.length > 0) {
          const first = await fetchConversationDetail(convs[0].id).catch(() => convs[0]);
          if (cancelled) return;
          setLiveThreads((prev) => prev.map((t) => (t.id === first.id ? first : t)));
          setActiveThreadId(first.id);
        } else {
          setActiveThreadId(null);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setApiError(
          err instanceof Error
            ? `Could not connect to backend: ${err.message}`
            : 'Could not connect to backend.'
        );
      })
      .finally(() => {
        if (!cancelled) setLoadingThreads(false);
      });

    return () => {
      cancelled = true;
    };
  }, [user.userId]);

  // Auto-scroll when turns, sending indicator, or active thread change
  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [
    activeThreadId,
    activeThread?.turns.length,
    sending,
    replayState.visibleTurnIndex,
    replayState.visibleBubbleCount,
  ]);

  // Replay timer stepping through each bubble inside each turn
  useEffect(() => {
    if (!replayState.active || !activeThread) return;
    const turns = activeThread.turns;
    const currentTurn = turns[replayState.visibleTurnIndex];

    if (!currentTurn) {
      setReplayState((s) => ({ ...s, active: false }));
      return;
    }

    const timer = window.setTimeout(
      () => {
        if (replayState.visibleBubbleCount < currentTurn.bubbles.length) {
          setReplayState((s) => ({
            ...s,
            visibleBubbleCount: s.visibleBubbleCount + 1,
          }));
        } else if (replayState.visibleTurnIndex < turns.length - 1) {
          setReplayState({
            active: true,
            visibleTurnIndex: replayState.visibleTurnIndex + 1,
            visibleBubbleCount: 1,
          });
        } else {
          setReplayState((s) => ({ ...s, active: false }));
        }
      },
      currentTurn.sender === 'agent' ? 680 : 480
    );

    return () => window.clearTimeout(timer);
  }, [replayState, activeThread]);

  const startReplay = () => {
    if (!activeThread || activeThread.turns.length === 0) return;
    setReplayState({ active: true, visibleTurnIndex: 0, visibleBubbleCount: 1 });
  };

  const selectThread = async (threadId: string) => {
    setReplayState({ active: false, visibleTurnIndex: 999, visibleBubbleCount: 999 });
    setActiveThreadId(threadId);
    setApiError(null);
    const isLive = liveThreads.some((t) => t.id === threadId);
    if (isLive) {
      try {
        const detail = await fetchConversationDetail(threadId);
        setLiveThreads((prev) => prev.map((t) => (t.id === detail.id ? detail : t)));
      } catch (err) {
        setApiError(err instanceof Error ? err.message : 'Failed to load conversation.');
      }
    }
  };

  const openScenario = (key: ScenarioKey) => {
    const match = demoThreads.find((t) => t.scenarioKey === key);
    if (match) {
      setReplayState({ active: false, visibleTurnIndex: 999, visibleBubbleCount: 999 });
      setActiveThreadId(match.id);
    }
    setScenarioMenuOpen(false);
  };

  const handleSendMessage = async (text: string) => {
    if (sending) return;
    setApiError(null);
    setSending(true);
    setReplayState({ active: false, visibleTurnIndex: 999, visibleBubbleCount: 999 });

    const optimisticId = `opt-u-${Date.now()}`;
    const optimisticTurn: ChatTurn = {
      id: optimisticId,
      sender: 'user',
      bubbles: [
        {
          id: `opt-ub-${Date.now()}`,
          text,
          createdAt: nowKolkataIso(),
          receipt: 'sent',
        },
      ],
    };

    let targetId = activeThread && !activeThread.isDemo ? activeThread.id : null;

    try {
      if (!targetId) {
        const created = await createLiveConversation(user.userId, 'New conversation');
        targetId = created.id;
        setLiveThreads((prev) => [{ ...created, turns: [optimisticTurn] }, ...prev]);
        setActiveThreadId(targetId);
      } else {
        setLiveThreads((prev) =>
          prev.map((t) =>
            t.id === targetId
              ? { ...t, lastUpdatedAt: nowKolkataIso(), turns: [...t.turns, optimisticTurn] }
              : t
          )
        );
      }

      const resp = await sendChatMessage(targetId, text, {
        channel: 'web',
        provider: selectedModel?.provider,
        model: selectedModel?.model,
      });

      setLiveThreads((prev) => {
        const updated = prev.map((t) => {
          if (t.id !== targetId) return t;
          const replaced = t.turns.map((turn) =>
            turn.id === optimisticId ? resp.userMessage : turn
          );
          return {
            ...t,
            title: resp.conversation.title,
            subtitle: resp.conversation.subtitle,
            mode: resp.conversation.mode,
            lastUpdatedAt: resp.conversation.lastUpdatedAt,
            turns: [...replaced, resp.agentTurn],
          };
        });
        // Keep most recently updated thread at the top.
        return [...updated].sort(
          (a, b) =>
            new Date(b.lastUpdatedAt).getTime() - new Date(a.lastUpdatedAt).getTime()
        );
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to send message.';
      setApiError(msg);
      if (targetId) {
        const errTurn: ChatTurn = {
          id: `err-${Date.now()}`,
          sender: 'agent',
          mode: 'support',
          bubbles: [
            {
              id: `err-b-${Date.now()}`,
              text: `Hit a snag reaching the front desk (${msg}). Mind trying once more?`,
              createdAt: nowKolkataIso(),
            },
          ],
        };
        setLiveThreads((prev) =>
          prev.map((t) =>
            t.id === targetId ? { ...t, turns: [...t.turns, errTurn] } : t
          )
        );
      }
    } finally {
      setSending(false);
    }
  };

  const handleCardAction = (label: string) => {
    void handleSendMessage(label);
  };

  const handleInsertPreviewCard = (
    kind: 'date_mcq' | 'confirm_mcq' | 'google_review' | 'thought' | 'support_ticket'
  ) => {
    const prompts: Record<typeof kind, string> = {
      date_mcq: 'Show me available slots in Indiranagar for 4 guests',
      confirm_mcq: 'Hold a table for 4 at Indiranagar at 20:00 tomorrow under ' + user.name,
      google_review: 'The pizza and tiramisu at Church Street were amazing last visit!',
      thought: 'What wood-fired dishes are safe for someone who is lactose intolerant?',
      support_ticket: 'Our pizza arrived cold and we waited 30 minutes at Indiranagar',
    };
    void handleSendMessage(prompts[kind]);
  };

  const groupedTurns = useMemo(() => {
    if (!activeThread) return [];
    const turns = replayState.active
      ? activeThread.turns.slice(0, replayState.visibleTurnIndex + 1)
      : activeThread.turns;
    return groupByKolkataDate(
      turns,
      (t) => t.bubbles[0]?.createdAt ?? makeKolkataIso(0, 12, 0),
      (t) => t.id
    );
  }, [activeThread, replayState]);

  const activeModelLabel = selectedModel
    ? selectedModel.model.includes('/')
      ? selectedModel.model.split('/', 2)[1]
      : selectedModel.model
    : 'Default model';

  const railButtons = [
    {
      icon: MessageCircle,
      label: 'New live chat',
      action: () => {
        setReplayState({ active: false, visibleTurnIndex: 999, visibleBubbleCount: 999 });
        setActiveThreadId(null);
      },
      active: activeThread === null,
    },
    { icon: Search, label: 'Search chats & flows', action: () => setDrawerOpen(true) },
    {
      icon: FileText,
      label: 'Preview: Review Funnel',
      action: () => openScenario('post_visit_review'),
      active: activeThread?.isDemo && activeThread?.scenarioKey === 'post_visit_review',
    },
    {
      icon: Lightbulb,
      label: 'Preview: Menu Launch',
      action: () => openScenario('menu_launch'),
      active: activeThread?.isDemo && activeThread?.scenarioKey === 'menu_launch',
    },
    {
      icon: CheckSquare,
      label: 'Preview: Pre-Arrival',
      action: () => openScenario('pre_arrival'),
      active: activeThread?.isDemo && activeThread?.scenarioKey === 'pre_arrival',
    },
    {
      icon: LayoutGrid,
      label: 'Static Demo Previews',
      action: () => setScenarioMenuOpen((o) => !o),
    },
    {
      icon: Plus,
      label: 'New chat',
      action: () => {
        setReplayState({ active: false, visibleTurnIndex: 999, visibleBubbleCount: 999 });
        setActiveThreadId(null);
      },
    },
  ];

  return (
    <div className="h-screen w-screen flex bg-dough overflow-hidden relative">
      {/* Slim vertical icon rail */}
      <nav className="hidden md:flex w-[56px] shrink-0 flex-col items-center justify-between py-4 bg-white border-r border-charcoal/[0.06] z-20">
        <div className="flex flex-col items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveThreadId(null)}
            title="GoodFoods Hearth"
            className="mb-3 w-8 h-8 rounded-full overflow-hidden flex items-center justify-center hover:scale-105 transition"
          >
            <img
              src="/assets/brikoven/brand/icon_stamp.png"
              alt="GoodFoods Hearth"
              className="w-7 h-7 object-contain"
            />
          </button>

          {railButtons.map((btn, i) => {
            const Icon = btn.icon;
            return (
              <button
                key={i}
                type="button"
                title={btn.label}
                aria-label={btn.label}
                onClick={btn.action}
                className={`w-9 h-9 rounded-full flex items-center justify-center transition ${
                  btn.active
                    ? 'bg-surface-alt text-brick'
                    : 'text-muted hover:text-charcoal hover:bg-surface-alt/80'
                }`}
              >
                <Icon className="w-[18px] h-[18px]" strokeWidth={1.7} />
              </button>
            );
          })}
        </div>

        <div className="flex flex-col items-center gap-2">
          <button
            type="button"
            title="Replay multi-bubble pacing"
            aria-label="Replay multi-bubble pacing"
            onClick={startReplay}
            className="w-9 h-9 rounded-full flex items-center justify-center text-muted hover:text-charcoal hover:bg-surface-alt/80 transition"
          >
            <RotateCcw className="w-[17px] h-[17px]" strokeWidth={1.7} />
          </button>
          <button
            type="button"
            title="Settings & memory"
            aria-label="Settings"
            onClick={() => setSettingsOpen(true)}
            className="w-9 h-9 rounded-full flex items-center justify-center text-muted hover:text-charcoal hover:bg-surface-alt/80 transition"
          >
            <Settings className="w-[17px] h-[17px]" strokeWidth={1.7} />
          </button>
          <button
            type="button"
            title={`Sign out (${user.name})`}
            aria-label="Sign out"
            onClick={onLogout}
            className="w-9 h-9 rounded-full flex items-center justify-center text-muted hover:text-brick hover:bg-surface-user/60 transition"
          >
            <LogOut className="w-[17px] h-[17px]" strokeWidth={1.7} />
          </button>
        </div>
      </nav>

      {/* Main chat stage */}
      <div className="flex-1 flex flex-col relative min-w-0">
        {/* Top floating pill bar */}
        <header className="relative z-20 flex items-center justify-between px-4 sm:px-6 py-3.5 pointer-events-none">
          <div className="flex items-center gap-2 pointer-events-auto">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex items-center gap-2 bg-white border border-charcoal/8 rounded-full px-3.5 py-2 shadow-pill hover:bg-surface-alt/60 transition text-[13px] font-medium text-charcoal"
            >
              <Menu className="w-3.5 h-3.5 text-charcoal" />
              <span>Chats</span>
              <span className="w-1.5 h-1.5 rounded-full bg-brick" />
            </button>

            <span className="hidden lg:inline-flex items-center gap-1.5 bg-white/80 border border-charcoal/6 rounded-full px-3 py-1.5 text-[11.5px] text-muted">
              <span className="font-medium text-charcoal">{user.name}</span>
              <span>· {user.embersPoints} pts</span>
            </span>
          </div>

          <div className="flex items-center gap-2 pointer-events-auto relative">
            {/* Live Model Switcher Pill (test mid-conversation swaps!) */}
            {modelsCatalog && modelsCatalog.providers.length > 0 && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setModelMenuOpen((o) => !o)}
                  title="Switch LLM provider/model mid-conversation"
                  className="inline-flex items-center gap-1.5 bg-white border border-charcoal/8 rounded-full px-3 py-2 shadow-pill hover:bg-surface-alt/70 transition text-[12px] font-medium text-charcoal"
                >
                  <Cpu className="w-3.5 h-3.5 text-brick" />
                  <span className="max-w-[140px] truncate">{activeModelLabel}</span>
                  <ChevronDown className="w-3 h-3 text-muted" />
                </button>

                {modelMenuOpen && (
                  <div className="absolute right-0 top-11 z-40 w-72 bg-white border border-charcoal/10 rounded-2xl shadow-float p-2 animate-pop-in">
                    <div className="px-2.5 py-1.5 flex items-center justify-between border-b border-charcoal/[0.06] mb-1">
                      <span className="text-[10px] font-display uppercase tracking-[0.12em] text-muted">
                        Switch Model Mid-Chat
                      </span>
                      <button
                        type="button"
                        onClick={() => setModelMenuOpen(false)}
                        className="text-[11px] text-muted hover:text-charcoal"
                      >
                        Close
                      </button>
                    </div>
                    <div className="max-h-72 overflow-y-auto thin-scroll space-y-2">
                      {modelsCatalog.providers.map((group) => (
                        <div key={group.provider}>
                          <p className="px-2.5 py-1 text-[10px] font-display uppercase tracking-[0.1em] text-muted">
                            {group.displayName}
                          </p>
                          <div className="space-y-0.5">
                            {group.models.map((opt) => {
                              const isCurrent =
                                selectedModel?.provider === opt.provider &&
                                selectedModel?.model === opt.model;
                              return (
                                <button
                                  key={`${opt.provider}:${opt.model}`}
                                  type="button"
                                  onClick={() => {
                                    setSelectedModel({
                                      provider: opt.provider,
                                      model: opt.model,
                                    });
                                    setModelMenuOpen(false);
                                  }}
                                  className={`w-full text-left px-2.5 py-1.5 rounded-xl text-[12px] transition flex items-center justify-between gap-2 ${
                                    isCurrent
                                      ? 'bg-surface-user text-brick font-medium'
                                      : 'text-charcoal hover:bg-surface-alt'
                                  }`}
                                >
                                  <span className="truncate font-mono text-[11px]">
                                    {opt.model}
                                  </span>
                                  {isCurrent && (
                                    <span className="w-1.5 h-1.5 rounded-full bg-brick shrink-0" />
                                  )}
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              aria-label="Settings"
              title="Settings & memory"
              className="md:hidden inline-flex items-center justify-center bg-white border border-charcoal/8 rounded-full p-2 shadow-pill hover:bg-surface-alt/70 transition text-charcoal"
            >
              <Settings className="w-3.5 h-3.5 text-charcoal" />
            </button>

            <button
              type="button"
              onClick={() => {
                setShowIMessagePopup(false);
                setQrModalOpen(true);
              }}
              className="inline-flex items-center gap-2 bg-white border border-charcoal/8 rounded-full px-3.5 py-2 shadow-pill hover:bg-surface-user/60 transition text-[13px] font-medium text-charcoal"
            >
              <MessageCircle className="w-3.5 h-3.5 text-brick" />
              <span className="hidden sm:inline">iMessage</span>
            </button>
          </div>
        </header>

        {/* Scenario quick-switcher popover from rail grid icon */}
        {scenarioMenuOpen && (
          <div className="fixed left-[68px] top-24 z-40 w-72 bg-white border border-charcoal/10 rounded-2xl shadow-float p-2 animate-pop-in">
            <div className="px-2.5 py-1.5 flex items-center justify-between">
              <span className="text-[10px] font-display uppercase tracking-[0.12em] text-muted">
                Static Demo Previews
              </span>
              <button
                type="button"
                onClick={() => setScenarioMenuOpen(false)}
                className="text-[11px] text-muted hover:text-charcoal"
              >
                Close
              </button>
            </div>
            <div className="space-y-1">
              {SCENARIO_META.map((sc) => (
                <button
                  key={sc.key}
                  type="button"
                  onClick={() => openScenario(sc.key)}
                  className="w-full text-left px-3 py-2 rounded-xl hover:bg-surface-alt transition"
                >
                  <p className="text-xs font-semibold text-charcoal">{sc.title}</p>
                  <p className="text-[11px] text-muted mt-0.5 leading-snug">{sc.description}</p>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Scrollable conversation area */}
        <main className="flex-1 overflow-y-auto thin-scroll px-4 sm:px-6 pb-4">
          <div className="max-w-[740px] mx-auto pt-2 pb-6">
            {apiError && (
              <div className="mb-3 px-3.5 py-2 rounded-2xl bg-surface-user border border-user-border text-xs text-brick">
                {apiError}
              </div>
            )}

            {loadingThreads ? (
              <div className="py-16 text-center text-sm text-muted">
                Loading your conversations…
              </div>
            ) : activeThread === null ? (
              /* Welcome / New Chat landing view */
              <div className="py-8 sm:py-12 space-y-8 animate-pop-in">
                <div className="text-center space-y-3">
                  <BrandLogo size="lg" showStamp className="mx-auto" />
                  <h1 className="font-serif text-[28px] sm:text-[32px] leading-tight text-charcoal">
                    Hi {user.name}, what can we keep warm?
                  </h1>
                  <p className="text-sm text-muted max-w-md mx-auto">
                    Book a table across 60+ outlets, check lactose or allergy-safe picks, or send a
                    note straight to the kitchen.
                  </p>
                </div>

                {/* Live quick prompt starters */}
                <div className="grid sm:grid-cols-2 gap-2.5">
                  {STARTER_OPTIONS.slice(0, 4).map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => void handleSendMessage(opt.description)}
                      className="group text-left bg-white border border-charcoal/8 hover:border-brick/40 rounded-2xl p-4 shadow-card hover:shadow-pill transition flex items-start justify-between gap-3"
                    >
                      <div>
                        <p className="text-sm font-semibold text-charcoal">{opt.label}</p>
                        <p className="text-xs text-muted mt-1">{opt.description}</p>
                      </div>
                      <ArrowRight className="w-4 h-4 text-muted group-hover:text-brick group-hover:translate-x-0.5 transition shrink-0 mt-0.5" />
                    </button>
                  ))}
                </div>

                {/* Past Live History quick preview */}
                {liveThreads.length > 0 && (
                  <div className="space-y-2.5">
                    <div className="flex items-center gap-1.5 text-[11px] font-display uppercase tracking-[0.11em] text-muted px-1">
                      <Clock className="w-3.5 h-3.5" />
                      Pick up where you left off
                    </div>
                    <div className="space-y-2">
                      {liveThreads.slice(0, 3).map((th) => (
                        <button
                          key={th.id}
                          type="button"
                          onClick={() => void selectThread(th.id)}
                          className="w-full flex items-center justify-between gap-3 bg-surface-alt/70 hover:bg-surface-alt border border-charcoal/6 rounded-2xl px-4 py-3 text-left transition"
                        >
                          <div className="min-w-0">
                            <p className="text-[13px] font-semibold text-charcoal truncate">
                              {th.title}
                            </p>
                            <p className="text-xs text-muted truncate">{th.subtitle}</p>
                          </div>
                          <span className="text-[11px] text-muted shrink-0">
                            {formatDateSeparator(th.lastUpdatedAt)}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              /* Active thread view */
              <>
                {/* Subtle centered context pill */}
                <div className="flex justify-center mb-3">
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-surface-alt/80 border border-charcoal/6 text-[11px] text-muted">
                    <img
                      src="/assets/brikoven/brand/icon_stamp.png"
                      alt=""
                      className="w-3.5 h-3.5 object-contain"
                    />
                    <span className="font-medium text-charcoal">{activeThread.title}</span>
                    {activeThread.isDemo ? (
                      <span className="px-1.5 py-0.5 rounded bg-white text-[10px] font-medium text-muted border border-charcoal/6">
                        Static preview
                      </span>
                    ) : (
                      <span className="px-1.5 py-0.5 rounded bg-white text-[10px] font-medium text-brick border border-charcoal/6">
                        {activeThread.mode === 'support' ? 'Support Mode' : 'Live'}
                      </span>
                    )}
                  </div>
                </div>

                {/* Quick scenario preview chips (when browsing demos) */}
                {activeThread.isDemo && (
                  <div className="flex gap-1.5 overflow-x-auto no-scrollbar pb-2 mb-1 justify-start sm:justify-center">
                    {QUICK_CHIP_PROMPTS.map((chip) => {
                      const isCurrent = activeThread.scenarioKey === chip.scenarioKey;
                      return (
                        <button
                          key={chip.label}
                          type="button"
                          onClick={() => openScenario(chip.scenarioKey)}
                          className={`shrink-0 px-3 py-1 rounded-full text-[11.5px] font-medium border transition ${
                            isCurrent
                              ? 'bg-surface-user border-user-border text-brick'
                              : 'bg-white border-charcoal/8 text-muted hover:text-charcoal hover:border-charcoal/20'
                          }`}
                        >
                          {chip.label}
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Turns grouped with WhatsApp-style date separators */}
                {groupedTurns.map((entry) => {
                  if (entry.kind === 'separator') {
                    return <DateSeparator key={entry.key} label={entry.label} />;
                  }
                  const turnIndex = activeThread.turns.findIndex(
                    (t) => t.id === entry.item.id
                  );
                  const isReplayingThisTurn =
                    replayState.active && turnIndex === replayState.visibleTurnIndex;
                  const visibleCount = isReplayingThisTurn
                    ? replayState.visibleBubbleCount
                    : undefined;
                  const showTyping =
                    isReplayingThisTurn &&
                    entry.item.sender === 'agent' &&
                    replayState.visibleBubbleCount < entry.item.bubbles.length;

                  return (
                    <ChatTurnGroup
                      key={entry.key}
                      turn={entry.item}
                      visibleBubbleCount={visibleCount}
                      showTypingAfter={showTyping}
                      onCardAction={handleCardAction}
                    />
                  );
                })}

                {/* Live typing indicator while waiting on agent */}
                {sending && (
                  <div className="flex flex-col items-start mb-4 animate-bubble-in">
                    <div className="inline-flex items-center gap-1.5 px-4 py-3 rounded-[18px] rounded-bl-[6px] bg-surface-agent border border-charcoal/[0.04]">
                      <span className="w-1.5 h-1.5 rounded-full bg-muted typing-dot" />
                      <span className="w-1.5 h-1.5 rounded-full bg-muted typing-dot" />
                      <span className="w-1.5 h-1.5 rounded-full bg-muted typing-dot" />
                    </div>
                  </div>
                )}
              </>
            )}

            <div ref={scrollEndRef} />
          </div>
        </main>

        {/* Floating pill composer */}
        <ComposerBar
          onSend={(txt) => void handleSendMessage(txt)}
          onInsertPreviewCard={handleInsertPreviewCard}
          disabled={sending}
        />
      </div>

      {/* Dismissible landing pop-up prompting iMessage */}
      <IMessagePromptPopup
        open={showIMessagePopup}
        onConnect={() => {
          setShowIMessagePopup(false);
          setQrModalOpen(true);
        }}
        onDismiss={() => setShowIMessagePopup(false)}
      />

      {/* QR Code modal */}
      <IMessageQRModal open={qrModalOpen} onClose={() => setQrModalOpen(false)} />

      {/* Settings & Memory modal */}
      <SettingsModal open={settingsOpen} user={user} onClose={() => setSettingsOpen(false)} />

      {/* Left slide-out Chats & Static Demo Previews drawer */}
      <HistoryDrawer
        open={drawerOpen}
        threads={allThreads}
        activeThreadId={activeThreadId}
        onClose={() => setDrawerOpen(false)}
        onSelectThread={(id) => void selectThread(id)}
        onSelectScenario={openScenario}
        onNewChat={() => {
          setReplayState({ active: false, visibleTurnIndex: 999, visibleBubbleCount: 999 });
          setActiveThreadId(null);
        }}
      />
    </div>
  );
};
