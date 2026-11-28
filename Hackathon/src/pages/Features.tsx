import React from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Cpu,
  GitBranch,
  GitCompare,
  AlertTriangle,
  ShieldCheck,
  Sparkles,
  ArrowRight,
  CheckCircle2,
  HelpCircle,
  XCircle,
} from 'lucide-react';
import { PageHeader } from '../components/PageHeader';
import { WorkflowDiagram } from '../components/WorkflowDiagram';
import { PROCESSES } from '../data/mockData';

const FEATURES = [
  {
    id: 'f1',
    num: '01',
    title: 'Process Discovery',
    subtitle: 'Automated Workflow Reconstruction',
    description:
      'Automatically reconstruct end-to-end operational workflows directly from raw ERP, CRM, and ticketing activity logs without manual flowcharting.',
    icon: Cpu,
    accent: 'text-[#1E3F73] border-[#3974C6]/30 bg-[#8DB9F0]/45',
    preview: (
      <div className="mt-4 rounded-xl bg-white/80 border border-[#275599]/10 p-3 font-mono text-[11px] text-[#121C2D] space-y-1.5">
        <div className="flex items-center justify-between text-[#4A5973]">
          <span>CASE_ID: ORD-8841</span>
          <span className="font-semibold text-[#275599]">4 events stitched</span>
        </div>
        <div className="flex items-center gap-1.5 flex-wrap text-[10px] font-semibold">
          <span className="rounded bg-[#8DB9F0]/45 px-2 py-0.5 text-[#1E3F73]">Intake</span>
          <span>→</span>
          <span className="rounded bg-[#8DB9F0]/45 px-2 py-0.5 text-[#1E3F73]">Credit</span>
          <span>→</span>
          <span className="rounded bg-[#F5B69E] px-2 py-0.5 text-[#121C2D]">Approval</span>
          <span>→</span>
          <span className="rounded bg-emerald-100 px-2 py-0.5 text-emerald-800">Dispatch</span>
        </div>
      </div>
    ),
  },
  {
    id: 'f2',
    num: '02',
    title: 'Workflow Visualization',
    subtitle: 'Interactive Directed Process Graphs',
    description:
      'Explore live node-and-edge process maps showing transition frequencies, department handoffs, and average execution times per step.',
    icon: GitBranch,
    accent: 'text-[#1E3F73] border-[#3974C6]/30 bg-[#8DB9F0]/45',
    preview: (
      <div className="mt-4 grid grid-cols-3 gap-2 text-center text-[11px]">
        <div className="rounded-lg bg-white/80 border border-[#275599]/10 p-2">
          <p className="font-mono font-bold text-[#121C2D]">1,240</p>
          <p className="text-[10px] text-[#4A5973]">Cases</p>
        </div>
        <div className="rounded-lg bg-white/80 border border-[#275599]/10 p-2">
          <p className="font-mono font-bold text-[#275599]">6</p>
          <p className="text-[10px] text-[#4A5973]">Active Nodes</p>
        </div>
        <div className="rounded-lg bg-white/80 border border-[#275599]/10 p-2">
          <p className="font-mono font-bold text-[#943F22]">34.6h</p>
          <p className="text-[10px] text-[#4A5973]">Mean Cycle</p>
        </div>
      </div>
    ),
  },
  {
    id: 'f3',
    num: '03',
    title: 'Expected vs Actual Comparison',
    subtitle: 'Conformance & Drift Detection',
    description:
      'Compare planned SOP workflows against actual execution traces. Instantly highlight missing, additional, repeated, and reordered activities.',
    icon: GitCompare,
    accent: 'text-[#1E3F73] border-[#3974C6]/30 bg-[#8DB9F0]/45',
    preview: (
      <div className="mt-4 flex flex-wrap gap-1.5 text-[10px] font-semibold">
        <span className="rounded-full bg-[#F5B69E]/55 border border-[#D96D47]/40 px-2.5 py-1 text-[#121C2D]">
          +1 Unplanned Step
        </span>
        <span className="rounded-full bg-[#8DB9F0]/45 border border-[#3974C6]/30 px-2.5 py-1 text-[#1E3F73]">
          13.8% Repeated
        </span>
        <span className="rounded-full bg-white/80 border border-slate-300 px-2.5 py-1 text-[#4A5973]">
          5% Skipped SLA
        </span>
      </div>
    ),
  },
  {
    id: 'f4',
    num: '04',
    title: 'Bottleneck Detection',
    subtitle: 'Queue & Rework Pinpointing',
    description:
      'Isolate long waiting times, slow manual handoffs, and repeated rework loops that silently inflate operational cycle times.',
    icon: AlertTriangle,
    accent: 'text-[#943F22] border-[#D96D47]/35 bg-[#F5B69E]/45',
    preview: (
      <div className="mt-4 rounded-xl bg-[#F5B69E]/30 border border-[#D96D47]/35 p-3 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-bold text-[#121C2D]">Manager Approval</span>
          <span className="font-mono font-bold text-[#943F22]">12.6h wait</span>
        </div>
        <div className="mt-2 h-1.5 w-full rounded-full bg-white/80 overflow-hidden">
          <div className="h-full w-[78%] bg-[#D96D47] rounded-full" />
        </div>
      </div>
    ),
  },
  {
    id: 'f5',
    num: '05',
    title: 'Smart Deviation Analysis',
    subtitle: 'Tri-State Impact Classification',
    description:
      'Not all deviations are bad. Introvates AI classifies every workflow variance as Harmful, Beneficial, or Uncertain based on cycle time and compliance impact.',
    icon: ShieldCheck,
    accent: 'text-emerald-800 border-emerald-300 bg-emerald-100',
    preview: (
      <div className="mt-4 grid grid-cols-3 gap-2 text-[10px] font-bold">
        <div className="flex items-center justify-center gap-1 rounded-lg bg-[#F5B69E]/55 border border-[#D96D47]/35 py-1.5 text-[#943F22]">
          <XCircle className="h-3 w-3" /> Harmful
        </div>
        <div className="flex items-center justify-center gap-1 rounded-lg bg-emerald-100 border border-emerald-300 py-1.5 text-emerald-800">
          <CheckCircle2 className="h-3 w-3" /> Beneficial
        </div>
        <div className="flex items-center justify-center gap-1 rounded-lg bg-[#8DB9F0]/45 border border-[#3974C6]/30 py-1.5 text-[#1E3F73]">
          <HelpCircle className="h-3 w-3" /> Uncertain
        </div>
      </div>
    ),
  },
  {
    id: 'f6',
    num: '06',
    title: 'AI Recommendations',
    subtitle: 'Evidence-Backed Optimization',
    description:
      'Generate transparent recommendations with explicit separation between observed Evidence, analytical Inference, and policy Assumptions.',
    icon: Sparkles,
    accent: 'text-[#943F22] border-[#D96D47]/35 bg-[#F5B69E]/45',
    preview: (
      <div className="mt-4 rounded-xl bg-white/80 border border-[#275599]/15 p-3 text-[11px] text-[#32425C]">
        <span className="text-[#275599] font-bold">Simulated Impact:</span> Auto-approving low-risk orders saves{' '}
        <strong className="text-[#121C2D]">11.2h</strong> per case.
      </div>
    ),
  },
];

export const Features: React.FC = () => {
  const navigate = useNavigate();
  const sampleProcess = PROCESSES[0];

  return (
    <div className="space-y-8">
      <PageHeader
        title="Intelligence that transforms the way businesses operate."
        subtitle="Discover, analyze and optimize every step of your operational workflows."
        badge="CAPABILITIES OVERVIEW"
        actions={
          <button
            onClick={() => navigate('/process-details')}
            className="inline-flex items-center gap-2 rounded-xl bg-[#F5B69E] border border-[#D96D47]/40 px-4 py-2 text-xs font-bold text-[#121C2D] shadow-peach hover:bg-[#EC9372] transition-colors"
          >
            <span>Launch Process Intelligence Center</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        }
      />

      {/* Six Capability Cards */}
      <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {FEATURES.map((feat, idx) => {
          const Icon = feat.icon;
          return (
            <motion.div
              key={feat.id}
              initial={{ opacity: 0, y: 18 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.2 }}
              transition={{ duration: 0.35, delay: idx * 0.06 }}
              className="glass-card glass-card-hover rounded-2xl p-6 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-4">
                  <div className={`flex h-11 w-11 items-center justify-center rounded-xl border ${feat.accent}`}>
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="font-mono text-xs font-bold text-[#4A5973]">
                    FEATURE {feat.num}
                  </span>
                </div>

                <h3 className="text-lg font-bold text-[#121C2D]">{feat.title}</h3>
                <p className="text-xs font-semibold text-[#275599] mt-0.5">{feat.subtitle}</p>
                <p className="mt-2.5 text-xs sm:text-sm text-[#32425C] leading-relaxed">
                  {feat.description}
                </p>
              </div>

              {feat.preview}
            </motion.div>
          );
        })}
      </section>

      {/* Large Interactive React Flow Visualization */}
      <section className="glass-card rounded-2xl p-5 sm:p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-bold text-[#121C2D]">
                Interactive Process Discovery Sandbox
              </h2>
              <span className="demo-badge">LIVE REACT FLOW</span>
            </div>
            <p className="text-xs text-[#4A5973] mt-1">
              Pan, zoom, and inspect reconstructed nodes for{' '}
              <strong className="text-[#121C2D]">{sampleProcess.name}</strong>. Warm peach nodes indicate detected bottlenecks.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => navigate('/logs')}
              className="rounded-xl border border-[#275599]/20 bg-white/80 px-3.5 py-2 text-xs font-semibold text-[#121C2D] hover:bg-white transition-colors"
            >
              Upload Your CSV
            </button>
            <button
              onClick={() => navigate('/process-details')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#275599] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#1E3F73] transition-colors"
            >
              <span>Inspect Deep Analytics</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <WorkflowDiagram
          nodes={sampleProcess.actualNodes}
          edges={sampleProcess.actualEdges}
          heightClass="h-[430px]"
        />
      </section>
    </div>
  );
};
