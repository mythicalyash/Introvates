import React from 'react';
import { Sparkles, CheckCircle2, Lightbulb, HelpCircle, ArrowRight } from 'lucide-react';
import { AIInsight, EpistemicLabel } from '../types';

interface AIInsightCardProps {
  insight: AIInsight;
}

const LABEL_STYLES: Record<
  EpistemicLabel,
  { badge: string; icon: React.ReactNode }
> = {
  Evidence: {
    badge: 'bg-emerald-100 text-emerald-800 border-emerald-300',
    icon: <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700 shrink-0" />,
  },
  Inference: {
    badge: 'bg-[#8DB9F0]/45 text-[#1E3F73] border-[#3974C6]/35',
    icon: <Lightbulb className="h-3.5 w-3.5 text-[#275599] shrink-0" />,
  },
  Assumption: {
    badge: 'bg-[#F5B69E]/45 text-[#943F22] border-[#D96D47]/35',
    icon: <HelpCircle className="h-3.5 w-3.5 text-[#943F22] shrink-0" />,
  },
};

export const AIInsightCard: React.FC<AIInsightCardProps> = ({ insight }) => {
  return (
    <div className="glass-card glass-card-hover rounded-2xl p-5 border border-[#275599]/20">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#8DB9F0]/45 border border-[#3974C6]/30 text-[#1E3F73]">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h4 className="text-base font-bold text-[#121C2D]">{insight.title}</h4>
              <span className="demo-badge">Simulated AI</span>
            </div>
            <p className="mt-1 text-sm text-[#32425C] font-medium">{insight.summary}</p>
          </div>
        </div>

        <div className="flex sm:flex-col items-center sm:items-end gap-2 shrink-0">
          <span className="rounded-lg bg-[#8DB9F0]/40 border border-[#3974C6]/25 px-2.5 py-1 text-xs font-semibold text-[#1E3F73]">
            {insight.confidence}% Confidence
          </span>
          <span className="text-xs font-bold text-emerald-700">{insight.impactEstimate}</span>
        </div>
      </div>

      {/* Epistemic breakdown: Evidence, Inference, Assumption */}
      <div className="mt-4 space-y-2.5">
        {insight.statements.map((stmt) => {
          const style = LABEL_STYLES[stmt.label];
          return (
            <div
              key={stmt.id}
              className="rounded-xl bg-white/75 border border-[#275599]/10 p-3 flex flex-col sm:flex-row sm:items-start gap-2.5"
            >
              <span
                className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold shrink-0 w-fit ${style.badge}`}
              >
                {style.icon}
                {stmt.label}
              </span>
              <div className="flex-1 min-w-0">
                <p className="text-xs sm:text-sm text-[#121C2D] leading-relaxed">{stmt.text}</p>
                {stmt.reference && (
                  <p className="mt-1 text-[11px] font-mono text-[#64748B]">
                    Ref: {stmt.reference}
                  </p>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Recommendation */}
      <div className="mt-4 rounded-xl bg-[#F5B69E]/35 border border-[#D96D47]/35 p-3.5 flex items-start gap-2.5">
        <ArrowRight className="h-4 w-4 text-[#943F22] mt-0.5 shrink-0" />
        <div>
          <span className="text-[11px] font-bold uppercase tracking-wider text-[#943F22]">
            Recommended Action
          </span>
          <p className="mt-0.5 text-xs sm:text-sm font-semibold text-[#121C2D]">
            {insight.recommendation}
          </p>
        </div>
      </div>
    </div>
  );
};
