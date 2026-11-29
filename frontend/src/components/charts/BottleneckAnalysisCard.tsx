import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Flame,
  Repeat,
  ShieldAlert,
  Users,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import type { BottlenecksData, KpisData } from '../../api/types'
import {
  formatMinutes,
  formatMinutesCompact,
  formatPercent,
} from '../../utils/format'
import { Badge } from '../ui/Badge'
import { Card } from '../ui/Card'

type AnalysisTab = 'transitions' | 'actors' | 'entry_waits'

export function BottleneckAnalysisCard({
  bottlenecksData,
  kpis,
  isLoading,
  error,
  onRetry,
}: {
  bottlenecksData: BottlenecksData | undefined
  kpis: KpisData | undefined
  isLoading: boolean
  error: unknown
  onRetry: () => void
}) {
  const [tab, setTab] = useState<AnalysisTab>('transitions')

  const bottlenecks = useMemo(
    () => bottlenecksData?.bottlenecks ?? [],
    [bottlenecksData?.bottlenecks],
  )
  const actorWorkloads = useMemo(
    () =>
      [...(bottlenecksData?.actor_workloads ?? [])].sort(
        (a, b) =>
          b.total_incoming_wait_minutes - a.total_incoming_wait_minutes ||
          a.actor_id.localeCompare(b.actor_id),
      ),
    [bottlenecksData?.actor_workloads],
  )
  const handoffs = useMemo(
    () => bottlenecksData?.handoffs ?? [],
    [bottlenecksData?.handoffs],
  )
  const startNodeWaits = useMemo(
    () => bottlenecksData?.start_node_waits ?? [],
    [bottlenecksData?.start_node_waits],
  )

  const maxDelay = useMemo(
    () =>
      bottlenecks.reduce(
        (acc, b) => (b.total_delay_minutes > acc ? b.total_delay_minutes : acc),
        0,
      ) || 1,
    [bottlenecks],
  )

  const totalWaitMin = kpis?.time_split.total_wait_minutes ?? 0
  const totalProcMin = kpis?.time_split.total_processing_minutes ?? 0
  const waitShare = kpis?.time_split.mean_wait_share ?? null
  const activeShare = waitShare !== null ? Math.max(0, 1 - waitShare) : null
  const nComplete = kpis?.time_split.n ?? kpis?.case_counts.n_complete_cases ?? 0

  const repeatEntries = useMemo(
    () =>
      Object.entries(kpis?.rework_summary.per_activity_repeat_counts ?? {}).sort(
        (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
      ),
    [kpis?.rework_summary.per_activity_repeat_counts],
  )

  const findingCounts = kpis?.findings_summary.by_finding_type ?? {}
  const skippedCtrlCount = findingCounts.SKIPPED_MANDATORY_CONTROL ?? 0
  const repeatedApprCount = findingCounts.REPEATED_APPROVAL ?? 0
  const queueDelayCount = findingCounts.QUEUE_DELAY ?? 0
  const reworkLoopCount = findingCounts.REWORK_LOOP ?? 0

  return (
    <Card
      title="Bottleneck Analysis"
      subtitle="Waiting vs active processing decomposition, ranked transition queues, repeat work, and missing controls associated with observed delays."
      epistemicType={bottlenecksData?.epistemic_type ?? kpis?.time_split.epistemic_type}
      sampleSize={kpis?.case_counts.n_total_cases ?? bottlenecksData?.meta.n_cases}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isEmpty={!bottlenecksData && !kpis}
      headerRight={
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/process-map"
            className="inline-flex items-center gap-1 rounded-full border border-border bg-bg-app px-3 py-1 text-xs font-medium text-text-primary transition hover:border-primary"
          >
            Process Map <ArrowRight className="h-3 w-3" />
          </Link>
          <Link
            to="/optimize"
            className="inline-flex items-center gap-1 rounded-full bg-primary px-3 py-1 text-xs font-semibold text-stone-950 transition hover:bg-primary-dark hover:text-white"
          >
            Simulate Fixes <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      }
    >
      <div data-testid="bottleneck-analysis-box" className="space-y-5">
        {/* 1. Wait vs Processing, Repeat Work, and Missing Controls Summary Grid */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-border bg-bg-app/60 p-3 text-xs">
            <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-text-secondary">
              <span>Total Queue Wait</span>
              <Clock className="h-3.5 w-3.5 text-primary-dark" />
            </div>
            <div className="mt-1 text-lg font-light tabular-nums text-text-primary">
              {formatMinutesCompact(totalWaitMin)}
            </div>
            <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
              {waitShare !== null ? `${formatPercent(waitShare)} of total span` : '—'} (n={nComplete})
            </div>
          </div>

          <div className="rounded-xl border border-border bg-bg-app/60 p-3 text-xs">
            <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-text-secondary">
              <span>Active Processing</span>
              <Flame className="h-3.5 w-3.5 text-teal" />
            </div>
            <div className="mt-1 text-lg font-light tabular-nums text-text-primary">
              {formatMinutesCompact(totalProcMin)}
            </div>
            <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
              {activeShare !== null ? `${formatPercent(activeShare)} active touch` : '—'} (n={nComplete})
            </div>
          </div>

          <div className="rounded-xl border border-border bg-bg-app/60 p-3 text-xs">
            <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-text-secondary">
              <span>Repeat Work (Rework)</span>
              <Repeat className="h-3.5 w-3.5 text-amber-700" />
            </div>
            <div className="mt-1 text-lg font-light tabular-nums text-text-primary">
              {kpis ? `${kpis.rework_summary.n_rework_cases} cases` : '—'}
            </div>
            <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
              {kpis
                ? `${formatMinutesCompact(kpis.rework_summary.total_extra_minutes)} extra (${reworkLoopCount} loops)`
                : '—'}
            </div>
          </div>

          <div className="rounded-xl border border-border bg-bg-app/60 p-3 text-xs">
            <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-text-secondary">
              <span>Missing Controls & Alerts</span>
              <ShieldAlert className="h-3.5 w-3.5 text-danger" />
            </div>
            <div className="mt-1 text-lg font-light tabular-nums text-text-primary">
              {skippedCtrlCount} skips
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-text-secondary tabular-nums">
              <Link
                to="/cases?finding=SKIPPED_MANDATORY_CONTROL"
                className="font-medium text-danger hover:underline"
              >
                {skippedCtrlCount} control skips
              </Link>
              <span>·</span>
              <Link
                to="/cases?finding=QUEUE_DELAY"
                className="font-medium text-primary-dark hover:underline"
              >
                {queueDelayCount} queue delays
              </Link>
              {repeatedApprCount > 0 ? (
                <>
                  <span>·</span>
                  <span>{repeatedApprCount} repeat appr</span>
                </>
              ) : null}
            </div>
          </div>
        </div>

        {/* 2. Stacked Wait vs Active Time Proportion Bar + Repeat Activities Chips */}
        <div className="rounded-xl border border-border bg-bg-app/40 p-3 text-xs">
          <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium text-text-primary">
              Cycle Time Split (Wait vs Active Processing across n={nComplete} completed cases)
            </span>
            <span className="text-[11px] tabular-nums text-text-secondary">
              Wait {formatPercent(waitShare)} · Active {formatPercent(activeShare)}
            </span>
          </div>
          <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-stone-200">
            <div
              className="bg-primary transition-all"
              style={{
                width: `${waitShare !== null ? Math.round(waitShare * 100) : 0}%`,
              }}
              title={`Waiting time: ${formatMinutesCompact(totalWaitMin)}`}
            />
            <div
              className="bg-teal transition-all"
              style={{
                width: `${activeShare !== null ? Math.round(activeShare * 100) : 0}%`,
              }}
              title={`Active processing time: ${formatMinutesCompact(totalProcMin)}`}
            />
          </div>

          {repeatEntries.length > 0 ? (
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-border/60 pt-2">
              <span className="text-[11px] font-medium text-text-secondary">
                Repeated activities:
              </span>
              {repeatEntries.map(([act, count]) => (
                <Link
                  key={act}
                  to={`/cases?finding=REWORK_LOOP&search=${encodeURIComponent(act)}`}
                  className="inline-flex items-center gap-1 rounded-full border border-amber-300/80 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-950 hover:border-amber-500"
                >
                  <span>{act}</span>
                  <span className="rounded bg-amber-200/80 px-1 text-[10px] tabular-nums">
                    +{count}
                  </span>
                </Link>
              ))}
            </div>
          ) : null}
        </div>

        {/* 3. Tab Switcher for Full Bottleneck Tables */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div
            role="tablist"
            aria-label="Bottleneck analysis view"
            className="inline-flex rounded-xl border border-border bg-bg-app p-1 text-xs"
          >
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'transitions'}
              onClick={() => setTab('transitions')}
              className={`rounded-lg px-3 py-1 transition ${
                tab === 'transitions'
                  ? 'bg-primary font-semibold text-stone-950 shadow-xs'
                  : 'text-text-secondary hover:text-text-primary'
              }`}
            >
              Transitions ({bottlenecks.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'actors'}
              onClick={() => setTab('actors')}
              className={`inline-flex items-center gap-1 rounded-lg px-3 py-1 transition ${
                tab === 'actors'
                  ? 'bg-primary font-semibold text-stone-950 shadow-xs'
                  : 'text-text-secondary hover:text-text-primary'
              }`}
            >
              <Users className="h-3 w-3" />
              Actors & Handoffs ({actorWorkloads.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'entry_waits'}
              onClick={() => setTab('entry_waits')}
              className={`rounded-lg px-3 py-1 transition ${
                tab === 'entry_waits'
                  ? 'bg-primary font-semibold text-stone-950 shadow-xs'
                  : 'text-text-secondary hover:text-text-primary'
              }`}
            >
              Entry Waits ({startNodeWaits.length})
            </button>
          </div>
          <span className="text-[11px] text-text-muted">
            Ranked by total accumulated wait (frequency × mean wait)
          </span>
        </div>

        {/* 4. Tab Content */}
        {tab === 'transitions' ? (
          bottlenecks.length === 0 ? (
            <div className="rounded-xl border border-border bg-bg-app/50 p-4 text-xs text-text-secondary">
              No transition wait intervals observed in this dataset.
            </div>
          ) : (
            <div className="max-h-80 overflow-x-auto overflow-y-auto rounded-xl border border-border">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 z-10 border-b border-border bg-bg-app text-[11px] uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="px-3 py-2 font-medium">#</th>
                    <th className="px-3 py-2 font-medium">Transition</th>
                    <th className="px-2 py-2 font-medium text-right">Freq (n)</th>
                    <th className="px-2 py-2 font-medium text-right">Mean Wait</th>
                    <th className="px-2 py-2 font-medium text-right">p90 Wait</th>
                    <th className="px-2 py-2 font-medium text-right">Baseline p90</th>
                    <th className="px-3 py-2 font-medium">Total Delay</th>
                    <th className="px-3 py-2 font-medium">Evidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70 bg-bg-card tabular-nums">
                  {bottlenecks.map((b) => {
                    const exceedsBaseline =
                      b.baseline_p90_wait_minutes !== null &&
                      b.p90_wait_minutes > b.baseline_p90_wait_minutes
                    const delayPct = Math.max(
                      4,
                      Math.min(100, (b.total_delay_minutes / maxDelay) * 100),
                    )
                    return (
                      <tr
                        key={`${b.rank}-${b.from_activity}-${b.to_activity}`}
                        className="hover:bg-bg-app/50"
                      >
                        <td className="px-3 py-2 font-mono font-semibold text-text-secondary">
                          #{b.rank}
                        </td>
                        <td className="px-3 py-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Link
                              to={`/process-map?from=${encodeURIComponent(b.from_activity)}&to=${encodeURIComponent(b.to_activity)}`}
                              className="font-medium text-text-primary hover:text-primary-dark hover:underline"
                            >
                              {b.from_activity} → {b.to_activity}
                            </Link>
                            {exceedsBaseline ? (
                              <Badge tone="danger">Exceeds p90</Badge>
                            ) : null}
                            {b.insufficient_evidence ? (
                              <Badge tone="amber">
                                <AlertTriangle className="h-2.5 w-2.5" />
                                Insufficient evidence
                              </Badge>
                            ) : null}
                          </div>
                        </td>
                        <td className="px-2 py-2 text-right">{b.frequency}</td>
                        <td className="px-2 py-2 text-right">
                          {formatMinutesCompact(b.mean_wait_minutes)}
                        </td>
                        <td className="px-2 py-2 text-right font-medium text-text-primary">
                          {formatMinutesCompact(b.p90_wait_minutes)}
                        </td>
                        <td className="px-2 py-2 text-right text-text-secondary">
                          {formatMinutesCompact(b.baseline_p90_wait_minutes)}
                        </td>
                        <td className="min-w-36 px-3 py-2">
                          <div className="flex items-center gap-2">
                            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-stone-200">
                              <div
                                className={`h-full rounded-full ${
                                  exceedsBaseline ? 'bg-danger' : 'bg-primary'
                                }`}
                                style={{ width: `${delayPct}%` }}
                              />
                            </div>
                            <span className="w-16 text-right font-semibold text-primary-dark">
                              {formatMinutes(b.total_delay_minutes)}
                            </span>
                          </div>
                        </td>
                        <td className="px-3 py-2">
                          <div className="flex flex-wrap gap-1">
                            {b.example_case_ids.slice(0, 2).map((cid) => (
                              <Link
                                key={cid}
                                to={`/cases?caseId=${encodeURIComponent(cid)}`}
                                className="rounded bg-bg-app px-1.5 py-0.5 font-mono text-[10px] ring-1 ring-border hover:ring-primary"
                              >
                                {cid}
                              </Link>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )
        ) : tab === 'actors' ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="max-h-72 overflow-y-auto rounded-xl border border-border">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-bg-app text-[11px] uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="px-3 py-2 font-medium">Actor</th>
                    <th className="px-2 py-2 font-medium text-right">Steps</th>
                    <th className="px-2 py-2 font-medium text-right">Mean Proc</th>
                    <th className="px-3 py-2 font-medium text-right">Incoming Wait</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70 bg-bg-card tabular-nums">
                  {actorWorkloads.map((aw) => (
                    <tr key={aw.actor_id} title={aw.note}>
                      <td className="px-3 py-2 font-mono font-medium text-text-primary">
                        {aw.actor_id}
                      </td>
                      <td className="px-2 py-2 text-right">{aw.step_count}</td>
                      <td className="px-2 py-2 text-right">
                        {formatMinutesCompact(aw.mean_processing_minutes)}
                      </td>
                      <td className="px-3 py-2 text-right font-medium text-primary-dark">
                        {formatMinutesCompact(aw.total_incoming_wait_minutes)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="max-h-72 overflow-y-auto rounded-xl border border-border">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-bg-app text-[11px] uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="px-3 py-2 font-medium">Resource Handoff</th>
                    <th className="px-2 py-2 font-medium text-right">Freq</th>
                    <th className="px-2 py-2 font-medium text-right">Mean Wait</th>
                    <th className="px-3 py-2 font-medium text-right">p90 Wait</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70 bg-bg-card tabular-nums">
                  {handoffs.map((h) => (
                    <tr key={`${h.from_actor}-${h.to_actor}`} title={h.note}>
                      <td className="px-3 py-2 font-mono text-text-primary">
                        {h.from_actor} → {h.to_actor}
                      </td>
                      <td className="px-2 py-2 text-right">{h.frequency}</td>
                      <td className="px-2 py-2 text-right">
                        {formatMinutesCompact(h.mean_wait_minutes)}
                      </td>
                      <td className="px-3 py-2 text-right font-medium text-primary-dark">
                        {formatMinutesCompact(h.p90_wait_minutes)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : startNodeWaits.length === 0 ? (
          <div className="rounded-xl border border-border bg-bg-app/50 p-4 text-xs text-text-secondary">
            No entry anchor waits recorded (e.g., event-log-only dataset without opened timestamps).
          </div>
        ) : (
          <div className="max-h-72 overflow-y-auto rounded-xl border border-border">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-bg-app text-[11px] uppercase tracking-wide text-text-secondary">
                <tr>
                  <th className="px-3 py-2 font-medium">Entry Step</th>
                  <th className="px-2 py-2 font-medium text-right">Freq (n)</th>
                  <th className="px-2 py-2 font-medium text-right">Mean Initial Wait</th>
                  <th className="px-2 py-2 font-medium text-right">p90 Wait</th>
                  <th className="px-3 py-2 font-medium text-right">Total Delay</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70 bg-bg-card tabular-nums">
                {startNodeWaits.map((s) => (
                  <tr key={s.activity}>
                    <td className="px-3 py-2 font-medium text-text-primary">
                      {s.activity}
                    </td>
                    <td className="px-2 py-2 text-right">{s.frequency}</td>
                    <td className="px-2 py-2 text-right">
                      {formatMinutesCompact(s.mean_wait_minutes)}
                    </td>
                    <td className="px-2 py-2 text-right">
                      {formatMinutesCompact(s.p90_wait_minutes)}
                    </td>
                    <td className="px-3 py-2 text-right font-semibold text-primary-dark">
                      {formatMinutes(s.total_delay_minutes)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Card>
  )
}
