import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Sparkles, CheckCircle2 } from 'lucide-react';
import { ThoughtTrace } from '../types/chat';

type ThoughtPillProps = {
  thought: ThoughtTrace;
  modelLabel?: string;
};

export const ThoughtPill: React.FC<ThoughtPillProps> = ({ thought, modelLabel }) => {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="mb-1.5 max-w-[92%] sm:max-w-[560px]">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full text-[12px] text-muted hover:text-charcoal hover:bg-surface-alt/90 transition"
      >
        {thought.status === 'thinking' ? (
          <span className="w-2 h-2 rounded-full bg-brick animate-gentle-pulse shrink-0" />
        ) : (
          <Sparkles className="w-3.5 h-3.5 text-brick/80 shrink-0" />
        )}
        <span className="font-medium leading-none">{thought.label}</span>
        {thought.durationLabel && (
          <span className="text-[11px] text-muted/70 tabular-nums">{thought.durationLabel}</span>
        )}
        {expanded ? (
          <ChevronDown className="w-3.5 h-3.5 text-muted/70" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5 text-muted/70" />
        )}
      </button>

      {expanded && (
        <div className="mt-1.5 ml-1 p-3 rounded-2xl bg-white border border-charcoal/8 shadow-card space-y-2.5 animate-bubble-in">
          {modelLabel && (
            <div className="pb-1.5 border-b border-charcoal/[0.06] flex items-center justify-between text-[10.5px] text-muted">
              <span className="uppercase tracking-[0.08em] font-display">Model</span>
              <span className="font-mono text-charcoal bg-surface-alt px-1.5 py-0.5 rounded">
                {modelLabel}
              </span>
            </div>
          )}
          {thought.steps.map((step, i) => (
            <div key={i} className="flex items-start gap-2.5 text-xs">
              <CheckCircle2 className="w-3.5 h-3.5 text-brick/75 mt-0.5 shrink-0" />
              <div className="space-y-0.5">
                <span className="font-mono text-[11px] font-medium text-charcoal bg-surface-alt px-1.5 py-0.5 rounded">
                  {step.tool}
                </span>
                <p className="text-muted leading-relaxed">{step.note}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
