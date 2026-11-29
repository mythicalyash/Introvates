import { useEffect, useState } from 'react'
import { Crosshair, FlaskConical, X } from 'lucide-react'
import { useCaseDetail } from '../../hooks/useCaseHooks'
import { useMlScores, useMlStatus } from '../../hooks/useMlHooks'
import { formatUtcTimestamp } from '../../utils/format'
import { Badge, EpistemicBadge } from '../ui/Badge'
import { ErrorState } from '../ui/ErrorState'
import { Skeleton } from '../ui/Skeleton'
import { computeCaseBadges } from './caseBadges'
import { formatEventChipMeta, formatFindingForDisplay } from './findingDisplay'
import { ResourceSwimlaneTimeline } from './ResourceSwimlaneTimeline'

export function CaseDetailDrawer({
  caseId,
  onClose,
}: {
  caseId: string | null
  onClose: () => void
}) {
  const detailQuery = useCaseDetail(caseId)
  const mlStatusQuery = useMlStatus()
  const mlEnabled = Boolean(mlStatusQuery.data?.enabled)
  const mlScoresQuery = useMlScores(Boolean(caseId && mlEnabled), 'loaded')
  const [highlightedIds, setHighlightedIds] = useState<string[]>([])
  const [highlightLabel, setHighlightLabel] = useState<string | null>(null)
  const [activeFindingIdx, setActiveFindingIdx] = useState<number | null>(null)
  const [showMlDetail, setShowMlDetail] = useState(false)

  useEffect(() => {
    setHighlightedIds([])
    setHighlightLabel(null)
    setActiveFindingIdx(null)
    setShowMlDetail(false)
  }, [caseId])

  useEffect(() => {
    if (!caseId) return
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        onClose()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [caseId, onClose])

  if (!caseId) return null

  const detail = detailQuery.data
  const highlightedSet = new Set(highlightedIds)
  const eventById = new Map(
    (detail?.events ?? []).map((ev) => [ev.event_id, ev]),
  )
  const mlScore = mlEnabled
    ? mlScoresQuery.data?.scores.find((s) => s.case_id === detail?.case_id) ?? null
    : null

  const toggleHighlight = (eids: string[], label: string, fIdx?: number) => {
    if (fIdx !== undefined && activeFindingIdx === fIdx) {
      setActiveFindingIdx(null)
      setHighlightedIds([])
      setHighlightLabel(null)
      return
    }
    setActiveFindingIdx(fIdx ?? null)
    setHighlightedIds(eids)
    setHighlightLabel(label)
  }

  const caseBadges = detail
    ? computeCaseBadges({
        conformance: detail.conformance.conformance,
        impact: detail.conformance.impact,
        status: detail.trace.status,
        finding_types: detail.conformance.findings.map((f) => f.finding_type),
        needs_human_approval: detail.conformance.needs_human_approval,
      })
    : []

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-stone-950/35 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={`Case forensics for ${caseId}`}
    >
      <div
        className="h-full w-full max-w-3xl overflow-y-auto bg-bg-card p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between border-b border-border pb-4">
          <div>
            <h2 className="text-base font-semibold text-text-primary">
              Case Forensics — <span className="font-mono">{caseId}</span>
            </h2>
            <p className="mt-0.5 text-xs text-text-secondary">
              Resource swimlane, SOP path diff, evidence-highlighted findings, engine trace, and API narrative
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close case details"
            className="rounded-lg border border-border p-1.5 text-text-secondary hover:text-text-primary"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-5 space-y-5">
          {detailQuery.isLoading ? (
            <Skeleton rows={6} />
          ) : detailQuery.error ? (
            <ErrorState
              error={detailQuery.error}
              onRetry={() => void detailQuery.refetch()}
            />
          ) : detail ? (
            <>
              {/* (4) Exact Ordered Path, Elapsed Minutes, Longest Wait & Badges */}
              <div className="space-y-3 rounded-2xl border border-border bg-bg-app/75 p-4 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  {caseBadges.map((b) => (
                    <Badge key={b.key} tone={b.tone}>
                      {b.label}
                    </Badge>
                  ))}
                  <Badge tone="neutral">{detail.conformance.conformance}</Badge>
                  {mlScore ? (
                    <button
                      type="button"
                      onClick={() => setShowMlDetail((v) => !v)}
                      title="Experimental secondary GRU sequence autoencoder score; click to inspect reconstruction error"
                      className="inline-flex cursor-pointer items-center gap-1"
                    >
                      <Badge
                        tone={mlScore.ml_flagged ? 'purple' : 'neutral'}
                        className="border-dashed"
                      >
                        <FlaskConical className="h-3 w-3" />
                        <span>
                          ML second opinion:{' '}
                          {mlScore.ml_flagged ? 'Flagged' : 'Normal'}
                        </span>
                        <span className="ml-0.5 rounded bg-black/10 px-1 py-0 text-[9px] uppercase tracking-wide">
                          Experimental
                        </span>
                      </Badge>
                    </button>
                  ) : null}
                  <span className="ml-auto font-mono text-sm font-semibold tabular-nums text-text-primary">
                    {detail.trace.elapsed_minutes} min
                  </span>
                </div>

                {mlScore && showMlDetail ? (
                  <div className="rounded-xl border border-dashed border-purple-300 bg-purple-50/55 p-3 text-[11px] text-purple-950">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">
                        ML Second Opinion Readout (Experimental · Read-Only)
                      </span>
                      <div className="flex items-center gap-1.5">
                        <Badge tone="purple">{mlScore.agreement_label ?? 'scored'}</Badge>
                        <EpistemicBadge epistemicType={mlScore.epistemic_type} />
                      </div>
                    </div>
                    <p className="mt-1 text-text-secondary">
                      Sequence reconstruction NLL{' '}
                      <span className="font-mono font-semibold text-text-primary tabular-nums">
                        {mlScore.recon_error.toFixed(4)}
                      </span>{' '}
                      vs frozen p90 cutoff{' '}
                      <span className="font-mono font-semibold text-text-primary tabular-nums">
                        {mlScore.frozen_threshold.toFixed(4)}
                      </span>{' '}
                      (normal cohort percentile:{' '}
                      <span className="font-mono tabular-nums">
                        {(mlScore.percentile_rank * 100).toFixed(0)}%
                      </span>
                      ).
                    </p>
                    {mlScore.top_anomalous_steps.length > 0 ? (
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <span className="text-text-secondary">Top unexpected step(s):</span>
                        {mlScore.top_anomalous_steps.map((st) => (
                          <Badge key={`${st.position}-${st.activity}`} tone="neutral">
                            #{st.position} {st.activity} (NLL {st.token_nll.toFixed(2)})
                          </Badge>
                        ))}
                      </div>
                    ) : null}
                    <p className="mt-1.5 text-[10px] text-text-secondary">
                      Secondary neural signal trained on public conformant sequences; never alters conformance rules, KPIs, or benchmarks.
                    </p>
                  </div>
                ) : null}

                <div className="grid gap-2 text-[11px] sm:grid-cols-2">
                  <div className="rounded-xl border border-border bg-bg-card px-3 py-2">
                    <div className="text-[10px] uppercase tracking-wide text-text-muted">
                      Exact Elapsed Span
                    </div>
                    <div className="mt-0.5 font-mono font-medium text-text-primary tabular-nums">
                      {detail.trace.elapsed_minutes} minutes
                    </div>
                    <div className="mt-0.5 font-mono text-[10px] text-text-secondary">
                      {formatUtcTimestamp(detail.trace.start_ts)} →{' '}
                      {formatUtcTimestamp(detail.trace.end_ts)}
                    </div>
                  </div>

                  <div className="rounded-xl border border-border bg-bg-card px-3 py-2">
                    <div className="text-[10px] uppercase tracking-wide text-text-muted">
                      Longest Wait (Engine Output)
                    </div>
                    {detail.trace.longest_wait ? (
                      <button
                        type="button"
                        onClick={() =>
                          toggleHighlight(
                            detail.trace.longest_wait?.event_ids ?? [],
                            `Longest wait (${detail.trace.longest_wait?.minutes}m)`,
                          )
                        }
                        className="mt-0.5 flex items-center gap-1.5 text-left font-mono font-medium text-primary-dark hover:underline"
                      >
                        <Crosshair className="h-3 w-3 shrink-0" />
                        <span>
                          {detail.trace.longest_wait.from_activity ??
                            'opened_at'}{' '}
                          → {detail.trace.longest_wait.to_activity} (
                          {detail.trace.longest_wait.minutes} min)
                        </span>
                      </button>
                    ) : (
                      <div className="mt-0.5 text-text-muted">None</div>
                    )}
                  </div>
                </div>

                <div>
                  <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wide text-text-muted">
                    Ordered Path ({detail.trace.ordered_path.length} steps)
                  </div>
                  <div className="flex flex-wrap items-center gap-1">
                    {detail.trace.ordered_path.map((step, idx) => (
                      <span
                        key={`${step}-${idx}`}
                        className="inline-flex items-center gap-1"
                      >
                        <span className="rounded-md border border-border bg-bg-card px-2 py-0.5 text-[11px] font-medium text-text-primary">
                          <span className="mr-1 text-[10px] text-text-muted tabular-nums">
                            {idx + 1}.
                          </span>
                          {step}
                        </span>
                        {idx < detail.trace.ordered_path.length - 1 ? (
                          <span className="text-text-muted">→</span>
                        ) : null}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              {/* (1) Resource Swimlane Timeline */}
              <ResourceSwimlaneTimeline
                detail={detail}
                highlightedEventIds={highlightedSet}
                highlightLabel={highlightLabel}
                onClearHighlight={() => {
                  setHighlightedIds([])
                  setHighlightLabel(null)
                  setActiveFindingIdx(null)
                }}
                onSelectSegment={(eids, lbl) => toggleHighlight(eids, lbl)}
              />

              {/* (3) Findings List with click-to-highlight evidence */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-text-secondary">
                    Evidence-Backed Findings ({detail.conformance.findings.length})
                  </h4>
                  {highlightedIds.length > 0 ? (
                    <button
                      type="button"
                      onClick={() => {
                        setHighlightedIds([])
                        setHighlightLabel(null)
                        setActiveFindingIdx(null)
                      }}
                      className="text-[11px] font-medium text-primary-dark hover:underline"
                    >
                      Clear timeline highlight
                    </button>
                  ) : null}
                </div>

                {detail.conformance.findings.length === 0 ? (
                  <div className="rounded-xl border border-border bg-bg-app/50 p-3 text-xs text-text-secondary">
                    Zero structural conformance or queue-delay findings flagged for this case.
                  </div>
                ) : (
                  detail.conformance.findings.map((f, idx) => {
                    const isActive = activeFindingIdx === idx
                    const simple = formatFindingForDisplay(f)
                    return (
                      <div
                        key={idx}
                        onClick={() =>
                          toggleHighlight(f.event_ids, simple.label, idx)
                        }
                        className={`cursor-pointer rounded-xl border p-3.5 text-xs transition ${
                          isActive
                            ? 'border-primary-dark bg-primary-light/25 ring-2 ring-primary/40'
                            : 'border-border bg-bg-app/50 hover:border-primary/60'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <Badge
                              tone={
                                f.finding_type === 'SKIPPED_MANDATORY_CONTROL'
                                  ? 'danger'
                                  : f.finding_type === 'UNAUTHORIZED_FAST_PATH'
                                    ? 'purple'
                                    : 'amber'
                              }
                            >
                              {simple.label}
                            </Badge>
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-primary-dark">
                              <Crosshair className="h-3 w-3" />
                              {isActive
                                ? 'Highlighted on timeline'
                                : 'Highlight on timeline'}
                            </span>
                          </div>
                          <span className="text-[11px] text-text-muted">
                            {f.event_ids.length} log row(s)
                          </span>
                        </div>
                        <p className="mt-1.5 font-medium text-text-primary">
                          {simple.reason}
                        </p>
                        <div className="mt-1 grid gap-1 text-[11px] text-text-secondary sm:grid-cols-2">
                          <span>
                            {simple.expectedLabel}: {simple.expectedValue}
                          </span>
                          <span>
                            {simple.observedLabel}: {simple.observedValue}
                          </span>
                        </div>
                        <div className="mt-2 space-y-1">
                          <div className="text-[10px] text-text-muted">
                            Proof from event log (click a row ID to highlight):
                          </div>
                          <div className="flex flex-wrap gap-1">
                            {f.event_ids.map((eid) => {
                              const chip = formatEventChipMeta(
                                eid,
                                eventById.get(eid),
                              )
                              return (
                                <button
                                  key={eid}
                                  type="button"
                                  title={chip.tooltip}
                                  onClick={(e) => {
                                    e.stopPropagation()
                                    toggleHighlight([eid], chip.tooltip)
                                  }}
                                  className={`rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                                    highlightedSet.has(eid)
                                      ? 'border-primary-dark bg-primary text-stone-950 font-semibold'
                                      : 'border-border bg-bg-card text-text-secondary hover:border-primary'
                                  }`}
                                >
                                  {chip.chipText}
                                </button>
                              )
                            })}
                          </div>
                        </div>
                      </div>
                    )
                  })
                )}
              </div>

              {/* (2) Standard-vs-Observed Path Diff */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-text-secondary">
                    Standard vs Observed Path Diff
                  </h4>
                  {detail.standard_vs_observed_diff.target_route ? (
                    <Badge tone="neutral">
                      Target: {detail.standard_vs_observed_diff.target_route}
                    </Badge>
                  ) : null}
                </div>
                <div className="overflow-x-auto rounded-xl border border-border">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-stone-50/70 text-[11px] text-text-secondary">
                      <tr>
                        <th className="px-3 py-2">#</th>
                        <th className="px-3 py-2">Expected SOP</th>
                        <th className="px-3 py-2">Observed</th>
                        <th className="px-3 py-2">Diff Op</th>
                        <th className="px-3 py-2">Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/70">
                      {detail.standard_vs_observed_diff.steps.map((st) => (
                        <tr
                          key={st.index}
                          onClick={() =>
                            st.event_ids.length > 0 &&
                            toggleHighlight(
                              st.event_ids,
                              st.observed_activity ?? 'Step',
                            )
                          }
                          className={
                            st.event_ids.length > 0
                              ? 'cursor-pointer hover:bg-bg-app/70'
                              : ''
                          }
                        >
                          <td className="px-3 py-1.5 tabular-nums text-text-muted">
                            {st.index + 1}
                          </td>
                          <td className="px-3 py-1.5">
                            {st.expected_activity ?? '—'}
                          </td>
                          <td className="px-3 py-1.5 font-medium">
                            {st.observed_activity ?? '—'}
                          </td>
                          <td className="px-3 py-1.5">
                            <Badge
                              tone={
                                st.op === 'match'
                                  ? 'teal'
                                  : st.op === 'missing'
                                    ? 'danger'
                                    : 'amber'
                              }
                            >
                              {st.op}
                            </Badge>
                          </td>
                          <td className="px-3 py-1.5 font-mono text-[10px] text-text-muted">
                            {st.event_ids.join(', ') || '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* (5) API Narrative & Chronological Events */}
              <div className="space-y-3 rounded-2xl border border-border bg-bg-app/60 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="font-semibold text-text-primary">
                    {detail.narrative.headline}
                  </h4>
                  <div className="flex flex-wrap gap-1">
                    {detail.narrative.facts.map((fact) => (
                      <EpistemicBadge
                        key={fact.key}
                        epistemicType={fact.epistemic_type}
                        n={fact.n}
                      />
                    ))}
                  </div>
                </div>
                <div className="space-y-1.5 text-text-secondary leading-relaxed">
                  {detail.narrative.paragraphs.map((p, idx) => {
                    const text =
                      p.startsWith('Detected ') &&
                      detail.conformance.findings.length > 0
                        ? `Found ${detail.conformance.findings.length} issue(s): ${detail.conformance.findings
                            .map((f) => formatFindingForDisplay(f).reason)
                            .join(' ')}`
                        : p
                    return <p key={idx}>{text}</p>
                  })}
                </div>
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-text-secondary">
                  Observed Event Log ({detail.events.length})
                </h4>
                <div className="max-h-60 overflow-y-auto rounded-xl border border-border">
                  <table className="w-full text-left text-[11px]">
                    <thead className="border-b border-border bg-stone-50/70 text-text-secondary">
                      <tr>
                        <th className="px-2.5 py-1.5">Event ID</th>
                        <th className="px-2.5 py-1.5">Activity</th>
                        <th className="px-2.5 py-1.5">Lifecycle</th>
                        <th className="px-2.5 py-1.5">Actor</th>
                        <th className="px-2.5 py-1.5">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/70">
                      {detail.events.map((ev) => {
                        const isHi = highlightedSet.has(ev.event_id)
                        return (
                          <tr
                            key={ev.event_id}
                            onClick={() =>
                              toggleHighlight([ev.event_id], `Event ${ev.event_id}`)
                            }
                            className={`cursor-pointer transition ${
                              isHi ? 'bg-primary-light/45 font-medium' : 'hover:bg-bg-app'
                            }`}
                          >
                            <td className="px-2.5 py-1.5 font-mono">
                              {ev.event_id}
                            </td>
                            <td className="px-2.5 py-1.5">{ev.activity}</td>
                            <td className="px-2.5 py-1.5 text-text-secondary">
                              {ev.lifecycle ?? '—'}
                            </td>
                            <td className="px-2.5 py-1.5 font-mono text-text-secondary">
                              {ev.resource ?? '—'}
                            </td>
                            <td className="px-2.5 py-1.5 font-mono text-text-secondary">
                              {formatUtcTimestamp(ev.timestamp)}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  )
}
