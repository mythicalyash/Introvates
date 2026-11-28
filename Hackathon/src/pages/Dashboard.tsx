import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  Layers,
  AlertTriangle,
  Clock,
  TrendingUp,
  ArrowRight,
  Sparkles,
  CheckCircle2,
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import { PageHeader } from '../components/PageHeader';
import { MetricCard } from '../components/MetricCard';
import { ChartCard } from '../components/ChartCard';
import {
  DASHBOARD_KPIS,
  PERFORMANCE_TREND_DATA,
  ACTIVITY_DISTRIBUTION_DATA,
  BOTTLENECK_DISTRIBUTION_DATA,
  EXPECTED_VS_ACTUAL_DATA,
  PROCESS_HEALTH_OVERVIEW,
  PROCESSES,
} from '../data/mockData';
import { useApp } from '../context/AppContext';
import { formatDurationMinutes } from '../utils/formatters';

const KPI_ICONS = [
  <Layers className="h-5 w-5" />,
  <Activity className="h-5 w-5" />,
  <AlertTriangle className="h-5 w-5" />,
  <Clock className="h-5 w-5" />,
  <TrendingUp className="h-5 w-5" />,
];

const tooltipStyle = {
  backgroundColor: '#E9E8F8',
  border: '1px solid rgba(39, 85, 153, 0.25)',
  borderRadius: '12px',
  color: '#121C2D',
  fontSize: '12px',
  boxShadow: '0 8px 24px rgba(18, 28, 45, 0.12)',
};

export const Dashboard: React.FC = () => {
  const { logs, dateRange } = useApp();
  const navigate = useNavigate();

  const recentLogs = logs.slice(0, 6);
  const topBottlenecks = PROCESSES[0].bottleneckMetrics.slice(0, 3);
  const previewInsight = PROCESSES[0].aiInsights[0];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Welcome back to Introvates AI"
        subtitle="Your business processes, visualized and optimized."
        badge={`DEMO DATA • ${dateRange}`}
        actions={
          <button
            onClick={() => navigate('/process-details')}
            className="inline-flex items-center gap-2 rounded-xl bg-[#F5B69E] border border-[#D96D47]/40 px-4 py-2 text-xs font-bold text-[#121C2D] shadow-peach hover:bg-[#EC9372] transition-colors"
          >
            <span>Open Intelligence Center</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        }
      />

      {/* Five KPI Cards */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        {DASHBOARD_KPIS.map((kpi, idx) => (
          <MetricCard
            key={kpi.id}
            index={idx}
            label={kpi.label}
            value={kpi.value}
            trend={kpi.trend}
            trendUp={kpi.trendUp}
            subtitle={kpi.subtitle}
            accent={kpi.accent}
            icon={KPI_ICONS[idx]}
            demoLabel
          />
        ))}
      </section>

      {/* Primary Analytics Charts */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Process Performance Line Chart */}
        <ChartCard
          title="Process Performance Trend"
          subtitle="Average cycle time (hours) vs SLA target across order processing"
          badge="DEMO DATA"
          className="lg:col-span-7"
        >
          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={PERFORMANCE_TREND_DATA}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(39, 85, 153, 0.12)" />
                <XAxis dataKey="date" stroke="#4A5973" fontSize={11} />
                <YAxis stroke="#4A5973" fontSize={11} unit="h" />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: '12px', color: '#121C2D' }} />
                <Line
                  type="monotone"
                  dataKey="avgTime"
                  name="Actual Avg Time (h)"
                  stroke="#275599"
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: '#275599' }}
                  activeDot={{ r: 6, fill: '#D96D47' }}
                />
                <Line
                  type="monotone"
                  dataKey="expectedTime"
                  name="Expected SLA (h)"
                  stroke="#D96D47"
                  strokeWidth={2}
                  strokeDasharray="5 5"
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        {/* Bottleneck Distribution Chart */}
        <ChartCard
          title="Bottleneck Delay Distribution"
          subtitle="Share of total process wait time by root-cause cluster"
          badge="DEMO DATA"
          className="lg:col-span-5"
        >
          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={BOTTLENECK_DISTRIBUTION_DATA}
                  cx="50%"
                  cy="48%"
                  innerRadius={58}
                  outerRadius={88}
                  paddingAngle={4}
                  dataKey="value"
                >
                  {BOTTLENECK_DISTRIBUTION_DATA.map((entry, idx) => (
                    <Cell key={idx} fill={entry.color} stroke="#E9E8F8" strokeWidth={2} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(value: number) => [`${value}% of total delay`, 'Share']}
                />
                <Legend wrapperStyle={{ fontSize: '11px', color: '#121C2D' }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        {/* Activity Distribution Bar Chart */}
        <ChartCard
          title="Activity Execution Volume"
          subtitle="Total logged occurrences per operational stage"
          badge="DEMO DATA"
          className="lg:col-span-6"
        >
          <div className="h-[250px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={ACTIVITY_DISTRIBUTION_DATA}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(39, 85, 153, 0.12)" />
                <XAxis dataKey="activity" stroke="#4A5973" fontSize={11} />
                <YAxis stroke="#4A5973" fontSize={11} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="count" name="Executions" fill="#3974C6" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        {/* Expected vs Actual Processing Time Comparison */}
        <ChartCard
          title="Expected vs Actual Processing Time"
          subtitle="Stage-by-stage duration comparison (hours)"
          badge="DEMO DATA"
          className="lg:col-span-6"
        >
          <div className="h-[250px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={EXPECTED_VS_ACTUAL_DATA}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(39, 85, 153, 0.12)" />
                <XAxis dataKey="stage" stroke="#4A5973" fontSize={11} />
                <YAxis stroke="#4A5973" fontSize={11} unit="h" />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: '12px', color: '#121C2D' }} />
                <Bar dataKey="expected" name="Expected (h)" fill="#5D97E3" radius={[5, 5, 0, 0]} />
                <Bar dataKey="actual" name="Actual (h)" fill="#F5B69E" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </section>

      {/* Additional Sections: Health, Top Bottlenecks, AI Insight Preview */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Process Health Overview */}
        <div className="glass-card rounded-2xl p-5 lg:col-span-4">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-bold text-[#121C2D]">Process Health Overview</h3>
            <span className="demo-badge">DEMO</span>
          </div>
          <div className="space-y-3.5">
            {PROCESS_HEALTH_OVERVIEW.map((proc) => (
              <div
                key={proc.id}
                onClick={() => navigate('/process-details')}
                className="cursor-pointer rounded-xl border border-[#275599]/15 bg-white/75 p-3.5 hover:border-[#275599]/40 transition-colors"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-[#121C2D]">{proc.name}</span>
                  <span className="font-mono font-bold text-[#275599]">{proc.health}%</span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[#C8DFF8]">
                  <div
                    className={`h-full rounded-full ${
                      proc.health >= 80
                        ? 'bg-emerald-600'
                        : proc.health >= 65
                        ? 'bg-[#3974C6]'
                        : 'bg-[#D96D47]'
                    }`}
                    style={{ width: `${proc.health}%` }}
                  />
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-[#4A5973]">
                  <span>{proc.department}</span>
                  <span>{proc.cases} cases</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Top Bottlenecks */}
        <div className="glass-card rounded-2xl p-5 lg:col-span-4">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-bold text-[#121C2D]">Top Bottlenecks</h3>
            <span className="demo-badge">DEMO</span>
          </div>
          <div className="space-y-3">
            {topBottlenecks.map((b, i) => (
              <div
                key={b.activity}
                className="rounded-xl border border-[#D96D47]/35 bg-[#F5B69E]/25 p-3.5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#121C2D]">
                    {i + 1}. {b.activity}
                  </span>
                  <span className="rounded-full bg-[#F5B69E] px-2 py-0.5 text-[10px] font-bold text-[#121C2D]">
                    {b.delayShare}% of delay
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-[#4A5973]">
                  <span>Avg Wait: <strong className="text-[#121C2D]">{b.avgWaitHours}h</strong></span>
                  <span>Rework Rate: <strong className="text-[#121C2D]">{b.reworkRate}%</strong></span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* AI-Generated Insight Preview */}
        <div className="glass-card rounded-2xl p-5 lg:col-span-4 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[#D96D47]" />
                <h3 className="text-sm font-bold text-[#121C2D]">AI Insight Preview</h3>
              </div>
              <span className="demo-badge">DEMO</span>
            </div>

            <p className="text-sm font-bold text-[#121C2D] leading-snug">
              "{previewInsight.summary}"
            </p>

            <div className="mt-3 rounded-xl bg-white/80 border border-[#275599]/10 p-3 text-xs text-[#32425C]">
              <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase text-emerald-700 mb-1">
                <CheckCircle2 className="h-3 w-3" /> Evidence
              </span>
              <p>{previewInsight.statements[0].text}</p>
            </div>

            <div className="mt-2.5 text-xs text-[#4A5973]">
              <strong className="text-[#275599]">Recommendation:</strong>{' '}
              {previewInsight.recommendation}
            </div>
          </div>

          <button
            onClick={() => navigate('/process-details')}
            className="mt-4 w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#275599] py-2 text-xs font-semibold text-white hover:bg-[#1E3F73] transition-colors"
          >
            <span>Explore Full AI Analysis & Simulator</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </section>

      {/* Recent Process Activity Table */}
      <section className="glass-card rounded-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-bold text-[#121C2D]">Recent Process Activity</h3>
              <span className="demo-badge">DEMO DATA</span>
            </div>
            <p className="text-xs text-[#4A5973] mt-0.5">
              Latest event log entries from Order-to-Cash operations
            </p>
          </div>
          <button
            onClick={() => navigate('/logs')}
            className="text-xs font-bold text-[#275599] hover:underline inline-flex items-center gap-1"
          >
            View All Logs <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="overflow-x-auto rounded-xl border border-[#275599]/15 bg-white/75">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#275599]/10 bg-[#8DB9F0]/25 text-[11px] font-bold uppercase tracking-wider text-[#1E3F73]">
                <th className="px-4 py-3">Case ID</th>
                <th className="px-4 py-3">Activity</th>
                <th className="px-4 py-3">Department</th>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#275599]/10">
              {recentLogs.map((row) => (
                <tr key={row.id} className="hover:bg-[#8DB9F0]/15">
                  <td className="px-4 py-2.5 font-mono font-semibold text-[#275599]">{row.caseId}</td>
                  <td className="px-4 py-2.5 font-semibold text-[#121C2D]">{row.activityName}</td>
                  <td className="px-4 py-2.5 text-[#32425C]">{row.department}</td>
                  <td className="px-4 py-2.5 font-mono text-[#4A5973]">{row.timestamp}</td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                        row.status === 'Bottleneck'
                          ? 'bg-[#F5B69E] text-[#121C2D]'
                          : row.status === 'Delayed'
                          ? 'bg-[#F5B69E]/45 text-[#943F22]'
                          : row.status === 'Rework'
                          ? 'bg-[#8DB9F0]/45 text-[#1E3F73]'
                          : 'bg-emerald-100 text-emerald-800'
                      }`}
                    >
                      {row.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono font-semibold text-[#121C2D]">
                    {formatDurationMinutes(row.durationMinutes)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
