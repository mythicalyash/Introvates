import React, { useMemo, useState, useEffect } from 'react';
import {
  GitBranch,
  GitCompare,
  AlertTriangle,
  ShieldAlert,
  Sparkles,
  Sliders,
  RotateCcw,
  CheckCircle2,
  XCircle,
  HelpCircle,
  Clock,
  Activity,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { PageHeader } from '../components/PageHeader';
import { WorkflowDiagram } from '../components/WorkflowDiagram';
import { AIInsightCard } from '../components/AIInsightCard';
import { PROCESSES } from '../data/mockData';
import { DeviationCategory } from '../types';
import { formatHours } from '../utils/formatters';

const DEVIATION_BADGE: Record<
  DeviationCategory,
  { label: string; style: string; icon: React.ReactNode }
> = {
  harmful: {
    label: 'Harmful',
    style: 'bg-[#F5B69E]/60 text-[#943F22] border-[#D96D47]/45',
    icon: <XCircle className="h-3 w-3" />,
  },
  beneficial: {
    label: 'Beneficial',
    style: 'bg-emerald-100 text-emerald-800 border-emerald-300',
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  uncertain: {
    label: 'Uncertain',
    style: 'bg-[#8DB9F0]/45 text-[#1E3F73] border-[#3974C6]/35',
    icon: <HelpCircle className="h-3 w-3" />,
  },
};

export const ProcessDetails: React.FC = () => {
  const [selectedProcessId, setSelectedProcessId] = useState(PROCESSES[0].id);
  const [deviationFilter, setDeviationFilter] = useState<'all' | DeviationCategory>('all');

  const process = useMemo(
    () => PROCESSES.find((p) => p.id === selectedProcessId) ?? PROCESSES[0],
    [selectedProcessId]
  );

  const [simDurations, setSimDurations] = useState<Record<string, number>>({});

  useEffect(() => {
    const initial: Record<string, number> = {};
    process.simulatorActivities.forEach((act) => {
      initial[act.id] = act.currentHours;
    });
    setSimDurations(initial);
  }, [process]);

  const currentTotalHours = useMemo(
    () => process.simulatorActivities.reduce((sum, a) => sum + a.currentHours, 0),
    [process]
  );

  const proposedTotalHours = useMemo(
    () =>
      process.simulatorActivities.reduce(
        (sum, a) => sum + (simDurations[a.id] ?? a.currentHours),
        0
      ),
    [process, simDurations]
  );

  const timeSavedHours = Math.max(0, currentTotalHours - proposedTotalHours);
  const improvementPercent =
    currentTotalHours > 0 ? ((currentTotalHours - proposedTotalHours) / currentTotalHours) * 100 : 0;

  const resetSimulator = () => {
    const initial: Record<string, number> = {};
    process.simulatorActivities.forEach((act) => {
      initial[act.id] = act.currentHours;
    });
    setSimDurations(initial);
  };

  const filteredDeviations = useMemo(() => {
    if (deviationFilter === 'all') return process.deviations;
    return process.deviations.filter((d) => d.classification === deviationFilter);
  }, [process, deviationFilter]);

  return (
    <div className="space-y-8">
      <PageHeader
        title="Process Intelligence Center"
        subtitle="Deep-dive workflow reconstruction, conformance comparison, deviation classification, and improvement simulation."
        badge="DEMO ANALYTICS"
        actions={
          <div className="flex items-center gap-2">
            <label htmlFor="process-selector" className="text-xs font-semibold text-[#121C2D]">
              Select Process:
            </label>
            <select
              id="process-selector"
              value={selectedProcessId}
              onChange={(e) => setSelectedProcessId(e.target.value)}
              className="rounded-xl border border-[#275599]/25 bg-[#E9E8F8] px-3.5 py-2 text-xs font-bold text-[#121C2D] focus:border-[#275599] focus:outline-none shadow-sm"
            >
              {PROCESSES.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.id} — {p.name}
                </option>
              ))}
            </select>
          </div>
        }
      />

      {/* Selected Process Overview Strip */}
      <section className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3.5">
        {[
          { label: 'Process ID', value: process.id, mono: true },
          { label: 'Process Name', value: process.name },
          { label: 'Department', value: process.department },
          { label: 'Total Cases', value: process.totalCases.toLocaleString(), mono: true },
          { label: 'Avg Completion Time', value: `${process.avgCompletionHours}h`, mono: true, highlight: 'text-[#275599]' },
          { label: 'Process Efficiency', value: `${process.efficiencyScore}%`, mono: true, highlight: 'text-emerald-700' },
        ].map((item) => (
          <div key={item.label} className="glass-card rounded-xl p-3.5">
            <span className="text-[11px] font-medium text-[#4A5973]">{item.label}</span>
            <p
              className={`mt-1 text-sm font-bold truncate ${
                item.mono ? 'font-mono' : ''
              } ${item.highlight ?? 'text-[#121C2D]'}`}
              title={item.value}
            >
              {item.value}
            </p>
          </div>
        ))}
      </section>

      {/* Section A: Actual Workflow */}
      <section className="glass-card rounded-2xl p-5 sm:p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#8DB9F0]/45 border border-[#3974C6]/30 text-[#1E3F73]">
              <GitBranch className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-[#121C2D]">
                Section A: Actual Discovered Workflow
              </h2>
              <p className="text-xs text-[#4A5973]">
                Reconstructed sequence with average processing times, occurrence counts, and bottleneck highlights.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3 text-[11px] font-medium text-[#4A5973]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#F5B69E] ring-1 ring-[#D96D47]" /> Bottleneck
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#EC9372]" /> Unplanned
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#3974C6]" /> Repeated
            </span>
          </div>
        </div>

        <WorkflowDiagram
          nodes={process.actualNodes}
          edges={process.actualEdges}
          heightClass="h-[390px]"
        />
      </section>

      {/* Section B: Expected vs Actual Side-by-Side */}
      <section className="glass-card rounded-2xl p-5 sm:p-6">
        <div className="flex items-center gap-2.5 mb-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#8DB9F0]/45 border border-[#3974C6]/30 text-[#1E3F73]">
            <GitCompare className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-base font-bold text-[#121C2D]">
              Section B: Expected vs Actual Workflow Comparison
            </h2>
            <p className="text-xs text-[#4A5973]">
              Side-by-side conformance view highlighting missing, additional, repeated, and reordered steps.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
          <div className="rounded-2xl border border-emerald-300 bg-white/75 p-4">
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-bold text-emerald-800">
                Expected SOP Workflow ({process.expectedStepsCount} Standard Steps)
              </span>
              <span className="rounded-full bg-emerald-100 border border-emerald-300 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                Baseline SLA
              </span>
            </div>
            <WorkflowDiagram
              nodes={process.expectedNodes}
              edges={process.expectedEdges}
              heightClass="h-[300px]"
              compact
            />
          </div>

          <div className="rounded-2xl border border-[#D96D47]/40 bg-white/75 p-4">
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-bold text-[#943F22]">
                Actual Execution Trace ({process.actualNodes.length} Observed Nodes)
              </span>
              <span className="rounded-full bg-[#F5B69E]/60 border border-[#D96D47]/40 px-2 py-0.5 text-[10px] font-bold text-[#121C2D]">
                Drift Detected
              </span>
            </div>
            <WorkflowDiagram
              nodes={process.actualNodes}
              edges={process.actualEdges}
              heightClass="h-[300px]"
              compact
            />
          </div>
        </div>
      </section>

      {/* Section C: Bottleneck Analysis */}
      <section className="glass-card rounded-2xl p-5 sm:p-6">
        <div className="flex items-center gap-2.5 mb-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#F5B69E]/55 border border-[#D96D47]/35 text-[#943F22]">
            <AlertTriangle className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-base font-bold text-[#121C2D]">Section C: Bottleneck Analysis</h2>
            <p className="text-xs text-[#4A5973]">
              Slowest activities, average waiting time vs active processing time, and rework rates.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-7 h-[270px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={process.bottleneckMetrics}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(39, 85, 153, 0.12)" />
                <XAxis dataKey="activity" stroke="#4A5973" fontSize={11} />
                <YAxis stroke="#4A5973" fontSize={11} unit="h" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#E9E8F8',
                    border: '1px solid rgba(39, 85, 153, 0.25)',
                    borderRadius: '12px',
                    color: '#121C2D',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', color: '#121C2D' }} />
                <Bar dataKey="avgWaitHours" name="Avg Wait Time (h)" fill="#F5B69E" radius={[5, 5, 0, 0]} />
                <Bar dataKey="avgProcessHours" name="Active Work (h)" fill="#3974C6" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="lg:col-span-5 space-y-3">
            {process.bottleneckMetrics.map((m) => (
              <div
                key={m.activity}
                className="rounded-xl border border-[#275599]/15 bg-white/80 p-3.5"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-[#121C2D]">{m.activity}</span>
                  <span className="font-mono text-[#943F22] font-bold">
                    {m.delayShare}% of total delay
                  </span>
                </div>
                <div className="mt-2 grid grid-cols-3 gap-2 text-[11px] text-[#4A5973]">
                  <div>
                    Wait: <strong className="text-[#121C2D]">{m.avgWaitHours}h</strong>
                  </div>
                  <div>
                    Work: <strong className="text-[#121C2D]">{m.avgProcessHours}h</strong>
                  </div>
                  <div>
                    Rework: <strong className="text-[#275599]">{m.reworkRate}%</strong>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Section D: Deviation Analysis */}
      <section className="glass-card rounded-2xl p-5 sm:p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#F5B69E]/55 border border-[#D96D47]/35 text-[#943F22]">
              <ShieldAlert className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-[#121C2D]">Section D: Smart Deviation Analysis</h2>
              <p className="text-xs text-[#4A5973]">
                Classifies operational deviations as Harmful, Beneficial, or Uncertain.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {(['all', 'harmful', 'beneficial', 'uncertain'] as const).map((cat) => (
              <button
                key={cat}
                onClick={() => setDeviationFilter(cat)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold capitalize transition-colors ${
                  deviationFilter === cat
                    ? 'bg-[#275599] text-white'
                    : 'bg-white/80 text-[#4A5973] hover:text-[#121C2D] border border-[#275599]/15'
                }`}
              >
                {cat}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredDeviations.map((dev) => {
            const cat = DEVIATION_BADGE[dev.classification];
            return (
              <div
                key={dev.id}
                className="rounded-xl border border-[#275599]/15 bg-white/80 p-4 flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-[11px] font-mono font-bold text-[#275599]">{dev.type}</span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold ${cat.style}`}
                    >
                      {cat.icon}
                      {cat.label}
                    </span>
                  </div>
                  <h4 className="mt-1.5 text-sm font-bold text-[#121C2D]">{dev.title}</h4>
                  <p className="mt-1 text-xs text-[#4A5973] leading-relaxed">{dev.description}</p>
                </div>

                <div className="mt-3 pt-3 border-t border-[#275599]/10 flex items-center justify-between text-[11px]">
                  <span className="text-[#4A5973]">
                    Freq: <strong className="font-mono text-[#121C2D]">{dev.frequency}</strong> ({dev.frequencyPercent}%)
                  </span>
                  <span className="text-[#4A5973]">
                    Impact: <strong className="text-[#275599]">{dev.impact}</strong>
                  </span>
                  <span
                    className={`font-bold ${
                      dev.severity === 'High'
                        ? 'text-[#943F22]'
                        : dev.severity === 'Medium'
                        ? 'text-amber-700'
                        : 'text-emerald-700'
                    }`}
                  >
                    {dev.severity}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Section E: AI Insights */}
      <section className="space-y-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#E9E8F8] border border-[#275599]/25 text-[#275599]">
            <Sparkles className="h-4 w-4 text-[#D96D47]" />
          </div>
          <div>
            <h2 className="text-base font-bold text-[#121C2D]">
              Section E: AI Insights & Epistemic Breakdown
            </h2>
            <p className="text-xs text-[#1E3354] font-medium">
              Every AI statement is explicitly labeled as Evidence, Inference, or Assumption.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {process.aiInsights.map((insight) => (
            <AIInsightCard key={insight.id} insight={insight} />
          ))}
        </div>
      </section>

      {/* Section F: Process Improvement Simulator */}
      <section className="glass-card rounded-2xl p-5 sm:p-6 border border-[#275599]/25">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#F5B69E]/55 border border-[#D96D47]/35 text-[#943F22]">
              <Sliders className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base font-bold text-[#121C2D]">
                  Section F: Process Improvement Simulator
                </h2>
                <span className="demo-badge">SIMULATED ESTIMATES</span>
              </div>
              <p className="text-xs text-[#4A5973]">
                Adjust activity durations below to simulate automation or policy changes. Results are simulated estimates, not guaranteed SLA outcomes.
              </p>
            </div>
          </div>

          <button
            onClick={resetSimulator}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#275599]/20 bg-white/80 px-3 py-1.5 text-xs font-semibold text-[#121C2D] hover:bg-white self-start sm:self-auto"
          >
            <RotateCcw className="h-3.5 w-3.5 text-[#275599]" />
            Reset Baseline
          </button>
        </div>

        {/* Live KPI Output */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
          <div className="rounded-xl bg-white/85 border border-[#275599]/15 p-4">
            <span className="text-xs text-[#4A5973] flex items-center gap-1.5 font-medium">
              <Clock className="h-3.5 w-3.5 text-[#4A5973]" /> Current Process Time
            </span>
            <p className="mt-1.5 text-2xl font-bold font-mono text-[#121C2D]">
              {formatHours(currentTotalHours)}
            </p>
          </div>
          <div className="rounded-xl bg-white/85 border border-[#3974C6]/35 p-4">
            <span className="text-xs text-[#4A5973] flex items-center gap-1.5 font-medium">
              <Activity className="h-3.5 w-3.5 text-[#275599]" /> Proposed Process Time (Simulated)
            </span>
            <p className="mt-1.5 text-2xl font-bold font-mono text-[#275599]">
              {formatHours(proposedTotalHours)}
            </p>
          </div>
          <div className="rounded-xl bg-emerald-50 border border-emerald-300 p-4">
            <span className="text-xs text-emerald-800 font-medium">Potential Time Saved (Simulated)</span>
            <p className="mt-1.5 text-2xl font-bold font-mono text-emerald-700">
              {formatHours(timeSavedHours)}
            </p>
          </div>
          <div className="rounded-xl bg-[#F5B69E]/35 border border-[#D96D47]/40 p-4">
            <span className="text-xs text-[#943F22] font-semibold">Percentage Improvement (Simulated)</span>
            <p className="mt-1.5 text-2xl font-bold font-mono text-[#121C2D]">
              {improvementPercent >= 0 ? `+${improvementPercent.toFixed(1)}%` : `${improvementPercent.toFixed(1)}%`}
            </p>
          </div>
        </div>

        {/* Sliders */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {process.simulatorActivities.map((act) => {
            const val = simDurations[act.id] ?? act.currentHours;
            return (
              <div
                key={act.id}
                className={`rounded-xl border p-4 bg-white/80 ${
                  act.isBottleneck ? 'border-[#D96D47]/45' : 'border-[#275599]/15'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-[#121C2D]">{act.name}</span>
                      {act.isBottleneck && (
                        <span className="rounded bg-[#F5B69E] px-1.5 py-0.5 text-[9px] font-bold text-[#121C2D]">
                          BOTTLENECK
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] text-[#4A5973]">{act.department}</span>
                  </div>
                  <div className="text-right font-mono text-xs">
                    <span className="text-[#275599] font-bold">{val.toFixed(1)}h</span>
                    <span className="text-[#64748B] block text-[10px]">
                      Baseline: {act.currentHours.toFixed(1)}h
                    </span>
                  </div>
                </div>

                <input
                  type="range"
                  min={act.minHours}
                  max={act.maxHours}
                  step={0.1}
                  value={val}
                  onChange={(e) =>
                    setSimDurations((prev) => ({
                      ...prev,
                      [act.id]: parseFloat(e.target.value),
                    }))
                  }
                  className="flow-slider w-full"
                  aria-label={`Adjust duration for ${act.name}`}
                />
                <div className="mt-1 flex justify-between text-[10px] font-mono text-[#64748B]">
                  <span>{act.minHours}h</span>
                  <span>{act.maxHours}h</span>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
};
