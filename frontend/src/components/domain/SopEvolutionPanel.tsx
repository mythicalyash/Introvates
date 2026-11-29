import { useEffect, useState } from 'react'
import {
  ArrowRight,
  Check,
  GitCommitHorizontal,
  RotateCcw,
  ShieldBan,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import type { SopActionResponse } from '../../api/types'
import { useDomainContext } from '../../contexts/DomainContext'
import { useKpis } from '../../hooks/useMetricsHooks'
import {
  useSopCandidates,
  useSopDiff,
  useSopMutations,
  useSopVersions,
} from '../../hooks/useSopHooks'
import { formatCurrency, formatUtcTimestamp } from '../../utils/format'
import { Badge, ConformanceBadge, EpistemicBadge } from '../ui/Badge'
import { Card } from '../ui/Card'
import { ErrorState } from '../ui/ErrorState'
import { useMoneyAssumptionGate } from './CostAssumptionChip'

const CONFORMANCE_KEYS = [
  'STANDARD',
  'AUTHORIZED_ALTERNATIVE',
  'DEVIATING',
  'INCOMPLETE',
]

export function SopEvolutionPanel() {
  const { activeDomain } = useDomainContext()
  const [sopScope, setSopScope] = useState<'combined' | 'loaded' | 'unseen'>(
    'combined',
  )
  const [rejectTarget, setRejectTarget] = useState<string | null>(null)
  const [rejectReason, setRejectReason] = useState('')
  const [fromVer, setFromVer] = useState('v1')
  const [toVer, setToVer] = useState('')
  const [lastTransition, setLastTransition] = useState<{
    domain: string
    payload: SopActionResponse
  } | null>(null)

  const kpisQuery = useKpis()
  const sopCandidatesQuery = useSopCandidates(sopScope)
  const sopVersionsQuery = useSopVersions()
  const sopDiffQuery = useSopDiff(fromVer, toVer || undefined)
  const { adopt, reject, revert } = useSopMutations()
  const moneyGate = useMoneyAssumptionGate()

  useEffect(() => {
    setRejectTarget(null)
    setRejectReason('')
    setFromVer('v1')
    setToVer('')
    setLastTransition((prev) =>
      prev && prev.domain === activeDomain ? prev : null,
    )
  }, [activeDomain])

  const kpis = kpisQuery.data
  const sopCandData = sopCandidatesQuery.data
  const sopVersions = sopVersionsQuery.data
  const sopDiff = sopDiffQuery.data

  const activeVersionRecord =
    sopVersions && sopVersions.versions.length > 0
      ? sopVersions.versions[sopVersions.versions.length - 1]
      : undefined
  const combinedLiveCounts = activeVersionRecord?.combined_conformance_counts ?? (
    kpis
      ? {
          STANDARD: kpis.conformance_summary.standard_count,
          AUTHORIZED_ALTERNATIVE:
            kpis.conformance_summary.authorized_alternative_count,
          DEVIATING: kpis.conformance_summary.deviating_count,
          INCOMPLETE: kpis.conformance_summary.incomplete_count,
        }
      : null
  )
  const liveStd = combinedLiveCounts?.STANDARD ?? 0
  const liveAlt = combinedLiveCounts?.AUTHORIZED_ALTERNATIVE ?? 0
  const liveDev = combinedLiveCounts?.DEVIATING ?? 0
  const liveInc = combinedLiveCounts?.INCOMPLETE ?? 0
  const liveCompleteTotal = liveStd + liveAlt + liveDev
  const liveConformanceRate =
    liveCompleteTotal > 0 ? ((liveStd + liveAlt) / liveCompleteTotal) * 100 : null

  const adoptVersionCount = (sopVersions?.versions ?? []).filter(
    (v) => v.action === 'adopt',
  ).length
  const nextVersionLabel = `v${adoptVersionCount + 2}`

  const handleAdopt = (candidateId: string) => {
    const domSnapshot = activeDomain ?? ''
    adopt.mutate(
      { candidate_id: candidateId },
      {
        onSuccess: (res) => {
          setToVer('')
          setLastTransition({ domain: domSnapshot, payload: res })
        },
      },
    )
  }

  const handleRejectSubmit = (candidateId: string) => {
    if (!rejectReason.trim()) return
    const domSnapshot = activeDomain ?? ''
    reject.mutate(
      { candidate_id: candidateId, reason: rejectReason.trim() },
      {
        onSuccess: (res) => {
          setRejectTarget(null)
          setRejectReason('')
          setLastTransition({ domain: domSnapshot, payload: res })
        },
      },
    )
  }

  const handleRevert = (targetVersion?: string) => {
    const domSnapshot = activeDomain ?? ''
    revert.mutate(
      {
        target_version: targetVersion,
        reason: targetVersion
          ? `User reverted SOP overlay to ${targetVersion}`
          : 'User reverted last SOP overlay version',
      },
      {
        onSuccess: (res) => {
          setToVer('')
          setLastTransition({ domain: domSnapshot, payload: res })
        },
      },
    )
  }

  const activeTransition =
    lastTransition && lastTransition.domain === activeDomain
      ? lastTransition.payload
      : null

  return (
    <Card
      title="SOP Evolution & Desire-Path Governance"
      subtitle={
        sopCandData
          ? `${sopCandData.support_rule} ${sopCandData.ranking_rule}`
          : 'Unauthorized-but-compliant fast paths ranked for explicit adoption into SOP v(n+1) or guardrail rejection.'
      }
      epistemicType={sopCandData?.epistemic_type}
      sampleSize={sopCandData?.candidates.length}
      isLoading={sopCandidatesQuery.isLoading}
      error={sopCandidatesQuery.error}
      onRetry={() => void sopCandidatesQuery.refetch()}
      headerRight={
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {sopCandData ? (
            <Badge tone="dark" className="font-mono">
              Active SOP {sopCandData.active_sop_version}
            </Badge>
          ) : null}
          <select
            value={sopScope}
            onChange={(e) =>
              setSopScope(e.target.value as 'combined' | 'loaded' | 'unseen')
            }
            aria-label="Desire path scan scope"
            className="rounded-lg border border-border bg-bg-app px-2.5 py-1 text-xs"
          >
            <option value="combined">Scope: combined</option>
            <option value="loaded">Scope: loaded</option>
            <option value="unseen">Scope: unseen</option>
          </select>
        </div>
      }
    >
      {sopCandData ? (
        <div className="space-y-5 text-xs">
          {(adopt.error || reject.error || revert.error) && (
            <ErrorState error={adopt.error ?? reject.error ?? revert.error} />
          )}

          {/* Live Domain Conformance Counts Strip (Refetched after Adopt / Revert) */}
          {combinedLiveCounts ? (
            <div
              data-testid="sop-live-conformance-strip"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-bg-app/60 px-4 py-3"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-text-primary">
                  Current Classified Cases ({sopCandData.active_sop_version}):
                </span>
                <Link
                  to="/cases?conformance=STANDARD"
                  className="hover:opacity-80"
                >
                  <Badge tone="teal">STANDARD: {liveStd}</Badge>
                </Link>
                <Link
                  to="/cases?conformance=AUTHORIZED_ALTERNATIVE"
                  className="hover:opacity-80"
                >
                  <Badge tone="green">
                    AUTHORIZED_ALTERNATIVE: {liveAlt}
                  </Badge>
                </Link>
                <Link
                  to="/cases?conformance=DEVIATING"
                  className="hover:opacity-80"
                >
                  <Badge tone="danger">DEVIATING: {liveDev}</Badge>
                </Link>
                <Link
                  to="/cases?conformance=INCOMPLETE"
                  className="hover:opacity-80"
                >
                  <Badge tone="grey">INCOMPLETE: {liveInc}</Badge>
                </Link>
              </div>
              <span className="text-[11px] text-text-secondary tabular-nums">
                {activeVersionRecord?.unseen_conformance_counts
                  ? 'Loaded + unseen combined · '
                  : ''}
                Complete conformance rate:{' '}
                {liveConformanceRate !== null
                  ? `${liveConformanceRate.toFixed(1)}%`
                  : '—'}
              </span>
            </div>
          ) : null}

          {/* Explicit Before -> After Re-classification Banner after Adopt / Revert */}
          {activeTransition ? (
            <div
              data-testid="sop-reclassification-banner"
              className="space-y-2.5 rounded-2xl border border-teal/50 bg-teal-light/30 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 font-semibold text-teal">
                  <Sparkles className="h-4 w-4" />
                  <span>
                    SOP Transition Applied: {activeTransition.action.toUpperCase()}{' '}
                    ({activeTransition.previous_sop_version ?? '—'} →{' '}
                    {activeTransition.active_sop_version})
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <Link
                    to="/cases?conformance=AUTHORIZED_ALTERNATIVE"
                    className="rounded-lg border border-teal/40 bg-bg-card px-2.5 py-1 text-[11px] font-medium text-teal hover:bg-teal-light"
                  >
                    Inspect Authorized Alternative Cases →
                  </Link>
                </div>
              </div>

              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {CONFORMANCE_KEYS.map((cls) => {
                  const beforeCnt =
                    activeTransition.before_conformance_counts[cls] ?? 0
                  const afterCnt =
                    activeTransition.after_conformance_counts[cls] ?? 0
                  const diff = afterCnt - beforeCnt
                  return (
                    <div
                      key={cls}
                      className="flex items-center justify-between rounded-xl border border-border bg-bg-card px-3 py-2 tabular-nums"
                    >
                      <ConformanceBadge status={cls} />
                      <div className="flex items-center gap-1.5 text-xs">
                        <span className="text-text-muted">{beforeCnt}</span>
                        <ArrowRight className="h-3 w-3 text-text-muted" />
                        <span className="font-semibold text-text-primary">
                          {afterCnt}
                        </span>
                        {diff !== 0 ? (
                          <span
                            className={
                              cls === 'DEVIATING'
                                ? diff < 0
                                  ? 'font-semibold text-teal'
                                  : 'font-semibold text-danger'
                                : diff > 0
                                  ? 'font-semibold text-teal'
                                  : 'font-semibold text-text-secondary'
                            }
                          >
                            ({diff > 0 ? `+${diff}` : diff})
                          </span>
                        ) : null}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          ) : null}

          <div className="flex flex-wrap gap-2 text-[11px]">
            {Object.entries(sopCandData.excluded_variant_counts).map(
              ([reason, cnt]) => (
                <Badge key={reason} tone="neutral">
                  Excluded ({reason.replace(/_/g, ' ')}): {cnt}
                </Badge>
              ),
            )}
          </div>

          {/* Eligible Candidate Cards */}
          {sopCandData.candidates.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-bg-app/50 p-4 text-text-secondary">
              No eligible unwritten best-practice candidates meet support
              threshold ({sopCandData.min_support_threshold} cases) in scope{' '}
              <span className="font-mono">{sopCandData.scope}</span>.
              {sopCandData.below_threshold_candidates.length > 0
                ? ` (${sopCandData.below_threshold_candidates.length} observed compliant fast-path(s) are listed below support threshold.)`
                : ' Upload an unseen batch with fast compliant traces to evaluate promotion.'}
            </div>
          ) : (
            <div className="space-y-3">
              {sopCandData.candidates.map((cand) => {
                const gatedSavings =
                  moneyGate.hasExplicitRate && moneyGate.casesPerYear
                    ? (cand.median_minutes_saved_per_case / 60) *
                      (cand.frequency /
                        Math.max(kpis?.cycle_time.n ?? cand.frequency, 1)) *
                      (moneyGate.casesPerYear ??
                        cand.projected_benefit.annual_equivalent_cases) *
                      (moneyGate.explicitRatePerHour ?? 0)
                    : moneyGate.hasExplicitRate
                      ? cand.projected_benefit.annual_cost_savings
                      : null

                return (
                  <div
                    key={cand.candidate_id}
                    data-testid={`sop-candidate-${cand.candidate_id}`}
                    className="space-y-3 rounded-2xl border border-primary/45 bg-primary-light/15 p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone="amber">#{cand.rank ?? 1}</Badge>
                          <Badge tone="teal">
                            {cand.confidence} conf · n={cand.frequency}
                          </Badge>
                          <EpistemicBadge
                            epistemicType={cand.epistemic_type}
                            n={cand.evidence.sample_size_n}
                          />
                          <span className="font-mono text-[11px] text-text-muted">
                            {cand.candidate_id}
                          </span>
                        </div>
                        <p className="text-sm font-semibold text-text-primary">
                          Unwritten best practice detected: path{' '}
                          <span className="text-primary-dark">
                            {cand.path.join(' → ')}
                          </span>{' '}
                          used in {cand.frequency} cases, 0 control skips,
                          median {cand.median_minutes_saved_per_case.toFixed(1)}{' '}
                          minutes faster
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          disabled={adopt.isPending}
                          onClick={() => handleAdopt(cand.candidate_id)}
                          data-testid={`adopt-${cand.candidate_id}`}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-teal px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:opacity-90 disabled:opacity-50"
                        >
                          <Check className="h-3.5 w-3.5" />
                          Adopt into SOP {nextVersionLabel}
                        </button>
                        <button
                          type="button"
                          onClick={() => setRejectTarget(cand.candidate_id)}
                          data-testid={`reject-${cand.candidate_id}`}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-danger/50 bg-bg-card px-3.5 py-2 text-xs font-medium text-red-800 transition hover:bg-danger-light/40"
                        >
                          <ShieldBan className="h-3.5 w-3.5" />
                          Reject & enforce guardrail
                        </button>
                      </div>
                    </div>

                    <p className="text-text-secondary">{cand.summary}</p>

                    <div className="flex flex-wrap items-center gap-4 text-[11px] text-text-secondary tabular-nums">
                      <span>
                        cases × saved:{' '}
                        <strong className="text-text-primary">
                          {cand.cases_x_minutes_saved.toFixed(1)}m
                        </strong>
                      </span>
                      <span>
                        Median 95% CI: [
                        {cand.median_saved_ci_95
                          .map((x) => x.toFixed(1))
                          .join(', ')}
                        ]m
                      </span>
                      <span>
                        Est. annual hours:{' '}
                        {cand.projected_benefit.annual_hours_saved.toFixed(1)}{' '}
                        hrs/yr
                      </span>
                      <span>
                        Est. savings:{' '}
                        {gatedSavings !== null ? (
                          <strong className="text-primary-dark">
                            {formatCurrency(gatedSavings)}/yr (assumption)
                          </strong>
                        ) : (
                          <span className="italic text-amber-800">
                            set hourly rate chip to value currency
                          </span>
                        )}
                      </span>
                    </div>

                    {cand.evidence.example_case_ids.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[10px] text-text-muted">
                          Evidence cases:
                        </span>
                        {cand.evidence.example_case_ids
                          .slice(0, 6)
                          .map((cid) => (
                            <Link
                              key={cid}
                              to={`/cases?caseId=${encodeURIComponent(cid)}`}
                              className="rounded bg-bg-card px-1.5 py-0.5 font-mono text-[10px] ring-1 ring-border hover:ring-primary"
                            >
                              {cid}
                            </Link>
                          ))}
                      </div>
                    ) : null}

                    <p className="text-[11px] italic text-text-muted">
                      Caveat: {cand.caveat}
                    </p>

                    {rejectTarget === cand.candidate_id ? (
                      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-danger/40 bg-bg-card p-3">
                        <input
                          type="text"
                          value={rejectReason}
                          onChange={(e) => setRejectReason(e.target.value)}
                          placeholder="Guardrail rejection reason (required)"
                          className="min-w-64 flex-1 rounded-lg border border-border bg-bg-app px-2.5 py-1.5 text-xs"
                        />
                        <button
                          type="button"
                          disabled={!rejectReason.trim() || reject.isPending}
                          onClick={() => handleRejectSubmit(cand.candidate_id)}
                          className="rounded-lg bg-danger px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                        >
                          Confirm Guardrail
                        </button>
                        <button
                          type="button"
                          onClick={() => setRejectTarget(null)}
                          className="rounded-lg border border-border px-2.5 py-1.5 text-xs"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : null}
                  </div>
                )
              })}
            </div>
          )}

          {/* Below-threshold & Rejected Guardrails visibility */}
          {sopCandData.below_threshold_candidates.length > 0 ? (
            <div className="space-y-2 rounded-xl border border-border bg-bg-app/40 p-3">
              <div className="text-[11px] font-semibold text-text-secondary">
                Below Support Threshold (n &lt; {sopCandData.min_support_threshold}{' '}
                cases — observational only)
              </div>
              {sopCandData.below_threshold_candidates.map((bt) => (
                <div
                  key={bt.candidate_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-bg-card px-3 py-2 text-[11px]"
                >
                  <span className="text-text-primary">
                    {bt.path.join(' → ')}
                  </span>
                  <div className="flex items-center gap-2">
                    <Badge tone="amber">
                      n={bt.frequency} · {bt.median_minutes_saved_per_case.toFixed(1)}
                      m faster · Insufficient evidence
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          ) : null}

          {sopCandData.rejected_candidates.length > 0 ? (
            <div className="space-y-2 rounded-xl border border-danger/30 bg-danger-light/20 p-3">
              <div className="text-[11px] font-semibold text-red-900">
                Rejected Guardrails ({sopCandData.rejected_candidates.length})
              </div>
              {sopCandData.rejected_candidates.map((rc) => (
                <div
                  key={rc.candidate_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-bg-card px-3 py-2 text-[11px]"
                >
                  <div>
                    <span className="font-medium text-text-primary">
                      {rc.path.join(' → ')}
                    </span>
                    {rc.guardrail ? (
                      <div className="text-text-secondary">
                        Guardrail reason: {rc.guardrail.reason}
                      </div>
                    ) : null}
                  </div>
                  <Badge tone="danger">Guardrail enforced (DEVIATING)</Badge>
                </div>
              ))}
            </div>
          ) : null}

          {/* Version History & Diff + Revert */}
          {sopVersions ? (
            <div className="grid gap-4 pt-2 lg:grid-cols-2">
              <div className="space-y-2.5 rounded-xl border border-border bg-bg-app/50 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="flex items-center gap-1.5 font-semibold text-text-primary">
                    <GitCommitHorizontal className="h-4 w-4 text-primary-dark" />
                    SOP Version History ({sopVersions.versions.length})
                  </h4>
                  {sopVersions.active_sop_version !== 'v1' ? (
                    <button
                      type="button"
                      disabled={revert.isPending}
                      onClick={() => handleRevert()}
                      data-testid="sop-revert-button"
                      className="inline-flex items-center gap-1 rounded-lg border border-primary/50 bg-bg-card px-2.5 py-1 text-[11px] font-semibold text-amber-950 transition hover:bg-primary-light/30 disabled:opacity-50"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Revert to Previous
                    </button>
                  ) : null}
                </div>
                <div className="max-h-52 space-y-2 overflow-y-auto">
                  {sopVersions.versions.map((ver, idx) => (
                    <div
                      key={`${ver.version}-${idx}`}
                      className="rounded-lg border border-border bg-bg-card p-2.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <span className="font-mono font-semibold text-text-primary">
                            {ver.version}
                          </span>
                          {ver.version === sopVersions.active_sop_version ? (
                            <Badge tone="teal">Active</Badge>
                          ) : null}
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Badge tone="neutral">{ver.action}</Badge>
                          {(ver.action === 'baseline' || ver.action === 'adopt') &&
                          ver.version !== sopVersions.active_sop_version &&
                          sopVersions.active_sop_version !== 'v1' ? (
                            <button
                              type="button"
                              disabled={revert.isPending}
                              onClick={() => handleRevert(ver.version)}
                              className="rounded border border-border px-1.5 py-0.5 text-[10px] text-text-secondary hover:border-primary hover:text-text-primary"
                            >
                              Restore {ver.version}
                            </button>
                          ) : null}
                        </div>
                      </div>
                      <div className="mt-1 text-[11px] text-text-secondary">
                        {formatUtcTimestamp(ver.created_at_utc)}
                        {ver.reason ? ` · ${ver.reason}` : ''}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {sopDiff ? (
                <div className="space-y-2.5 rounded-xl border border-border bg-bg-app/50 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="font-semibold text-text-primary">
                      SOP Version Diff ({sopDiff.from_version} →{' '}
                      {sopDiff.to_version})
                    </h4>
                    <div className="flex items-center gap-1 text-[11px]">
                      <select
                        value={fromVer}
                        onChange={(e) => setFromVer(e.target.value)}
                        aria-label="Compare from SOP version"
                        className="rounded border border-border bg-bg-card px-1.5 py-0.5"
                      >
                        {sopVersions.versions.map((v) => (
                          <option key={v.version} value={v.version}>
                            {v.version}
                          </option>
                        ))}
                      </select>
                      <span>→</span>
                      <select
                        value={toVer || sopDiff.to_version}
                        onChange={(e) => setToVer(e.target.value)}
                        aria-label="Compare to SOP version"
                        className="rounded border border-border bg-bg-card px-1.5 py-0.5"
                      >
                        {sopVersions.versions.map((v) => (
                          <option key={v.version} value={v.version}>
                            {v.version}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(sopDiff.conformance_count_deltas).map(
                      ([cls, delta]) => (
                        <Badge
                          key={cls}
                          tone={
                            delta > 0
                              ? 'teal'
                              : delta < 0
                                ? 'danger'
                                : 'neutral'
                          }
                        >
                          {cls}: {delta > 0 ? `+${delta}` : delta}
                        </Badge>
                      ),
                    )}
                  </div>
                  <pre className="max-h-40 overflow-auto rounded-lg border border-border bg-bg-card p-2.5 text-[10px] text-text-secondary whitespace-pre-wrap">
                    {sopDiff.changelog_md}
                  </pre>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </Card>
  )
}
