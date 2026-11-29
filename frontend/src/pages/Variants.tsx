import { useState } from 'react'
import {
  AlertTriangle,
  ArrowUpRight,
  Filter,
  Network,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { SopEvolutionPanel } from '../components/domain/SopEvolutionPanel'
import {
  Badge,
  ConformanceBadge,
  type BadgeTone,
} from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { useDeviations, useVariants } from '../hooks/useFlowHooks'
import { useKpis } from '../hooks/useMetricsHooks'
import {
  formatMinutesCompact,
  formatPercent,
} from '../utils/format'

function conformanceBarClass(status: string): string {
  const norm = status.toUpperCase()
  if (norm === 'STANDARD') return 'bg-teal'
  if (norm === 'AUTHORIZED_ALTERNATIVE') return 'bg-emerald-500'
  if (norm === 'DEVIATING') return 'bg-danger'
  return 'bg-stone-400'
}

function impactTone(impact: string): BadgeTone {
  const norm = impact.toLowerCase()
  if (norm === 'harmful') return 'danger'
  if (norm === 'beneficial') return 'green'
  if (norm === 'candidate_beneficial') return 'purple'
  if (norm === 'investigate') return 'amber'
  return 'neutral'
}

function formatImpactLabel(impact: string): string {
  if (impact === 'candidate_beneficial') return 'candidate'
  return impact.replace(/_/g, ' ')
}

export function Variants() {
  const [includeInsufficient, setIncludeInsufficient] = useState(true)

  const variantsQuery = useVariants(includeInsufficient)
  const deviationsQuery = useDeviations()
  const kpisQuery = useKpis()

  const variantsData = variantsQuery.data
  const deviationsData = deviationsQuery.data
  const rework = kpisQuery.data?.rework_summary

  const maxVariantShare =
    variantsData && variantsData.variants.length > 0
      ? Math.max(...variantsData.variants.map((item) => item.share_of_cases), 0.0001)
      : 1

  return (
    <div className="space-y-6">
      {/* Ranked Variant Bars */}
      <Card
        title="Observed Process Variants"
        subtitle={
          variantsData
            ? `Ranked by frequency · variants below support threshold (${variantsData.min_variant_cases_threshold} cases) carry an Insufficient evidence tag.`
            : 'Trace path frequency, median elapsed turnaround, and conformance classification.'
        }
        epistemicType={variantsData?.epistemic_type}
        sampleSize={variantsData?.variants.length}
        isLoading={variantsQuery.isLoading}
        error={variantsQuery.error}
        onRetry={() => void variantsQuery.refetch()}
        isEmpty={!variantsData || variantsData.variants.length === 0}
        headerRight={
          <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-text-secondary">
            <input
              type="checkbox"
              checked={includeInsufficient}
              onChange={(e) => setIncludeInsufficient(e.target.checked)}
              className="rounded border-border text-primary focus:ring-primary"
            />
            Show insufficient-evidence variants
          </label>
        }
      >
        {variantsData ? (
          <div className="space-y-3">
            {variantsData.variants.map((v) => {
              const barPct = Math.max(
                4,
                Math.min(100, (v.share_of_cases / maxVariantShare) * 100),
              )
              return (
                <div
                  key={v.variant_id}
                  className="rounded-xl border border-border bg-bg-app/50 p-3.5 text-xs transition hover:border-border-strong"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-text-primary">
                        {v.variant_id}
                      </span>
                      <ConformanceBadge status={v.conformance} />
                      {v.insufficient_evidence ? (
                        <Badge tone="amber">
                          <AlertTriangle className="h-3 w-3" />
                          Insufficient evidence
                        </Badge>
                      ) : null}
                    </div>

                    <div className="flex flex-wrap items-center gap-3 tabular-nums text-text-secondary">
                      <span>
                        <strong className="text-text-primary">
                          {formatPercent(v.share_of_cases)}
                        </strong>{' '}
                        share ({v.frequency} cases)
                      </span>
                      <span>
                        Median{' '}
                        <strong className="text-text-primary">
                          {formatMinutesCompact(v.median_elapsed_minutes)}
                        </strong>
                      </span>
                      <span>
                        Mean {formatMinutesCompact(v.mean_elapsed_minutes)}
                      </span>
                    </div>
                  </div>

                  {/* Proportional Share Bar */}
                  <div className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-stone-200/80">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${conformanceBarClass(
                        v.conformance,
                      )}`}
                      style={{ width: `${barPct}%` }}
                      title={`${v.variant_id}: ${formatPercent(v.share_of_cases)} (${v.frequency} cases)`}
                    />
                  </div>

                  {/* Path Sequence */}
                  <div className="mt-2.5 flex flex-wrap items-center gap-1">
                    {v.path.map((step, idx) => (
                      <span
                        key={`${v.variant_id}-${idx}`}
                        className="inline-flex items-center gap-1"
                      >
                        <span className="rounded-md border border-border bg-bg-card px-2 py-0.5 text-[11px] text-text-primary">
                          {step}
                        </span>
                        {idx < v.path.length - 1 ? (
                          <span className="text-text-muted">→</span>
                        ) : null}
                      </span>
                    ))}
                  </div>

                  {/* Click-through Links & Examples */}
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2.5 text-[11px] text-text-secondary">
                    <div className="flex flex-wrap items-center gap-2">
                      <span>{v.evidence_note}</span>
                      {v.example_case_ids.slice(0, 3).map((cid) => (
                        <Link
                          key={cid}
                          to={`/cases?caseId=${encodeURIComponent(cid)}`}
                          className="rounded bg-bg-card px-1.5 py-0.5 font-mono text-[10px] text-text-primary ring-1 ring-border hover:ring-primary"
                        >
                          {cid}
                        </Link>
                      ))}
                    </div>

                    <div className="flex items-center gap-2">
                      <Link
                        to={`/cases?conformance=${encodeURIComponent(v.conformance)}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-card px-2.5 py-1 text-[11px] font-medium text-text-primary transition hover:border-primary hover:text-primary-dark"
                      >
                        <Filter className="h-3 w-3" />
                        Filter Cases
                      </Link>
                      <Link
                        to={`/process-map?variant=${encodeURIComponent(v.variant_id)}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-teal/40 bg-teal-light/40 px-2.5 py-1 text-[11px] font-medium text-teal transition hover:bg-teal-light"
                      >
                        <Network className="h-3 w-3" />
                        Process Map
                        <ArrowUpRight className="h-3 w-3" />
                      </Link>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        ) : null}
      </Card>

      {/* Deviation Taxonomy Table + Rework & Impact Classification */}
      <div className="grid gap-5 lg:grid-cols-12">
        <Card
          className="lg:col-span-8"
          title="Deviation Taxonomy"
          subtitle="Observed associations between deviation finding types, extra turnaround time vs baseline median, and impact classification."
          epistemicType={deviationsData?.epistemic_type}
          sampleSize={deviationsData?.by_finding_type.length}
          isLoading={deviationsQuery.isLoading}
          error={deviationsQuery.error}
          onRetry={() => void deviationsQuery.refetch()}
        >
          {deviationsData ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Finding Type</th>
                    <th className="px-3 py-2 font-medium text-right">
                      Cases (Hits)
                    </th>
                    <th className="px-3 py-2 font-medium text-right">
                      Mean Extra Min
                    </th>
                    <th className="px-3 py-2 font-medium">Impact Chips</th>
                    <th className="py-2 pl-3 font-medium text-right">
                      Drill Down
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {deviationsData.by_finding_type.map((ft) => {
                    const impactEntries = Object.entries(ft.impact_counts ?? {})
                    const delta = ft.delta_vs_baseline_median_minutes
                    return (
                      <tr
                        key={ft.finding_type}
                        className="align-top transition hover:bg-bg-app/70"
                      >
                        <td className="py-3 pr-3">
                          <Link
                            to={`/cases?finding=${encodeURIComponent(ft.finding_type)}`}
                            className="font-mono font-semibold text-text-primary hover:text-primary-dark hover:underline"
                          >
                            {ft.finding_type}
                          </Link>
                          <p className="mt-0.5 max-w-sm text-[11px] leading-snug text-text-secondary">
                            {ft.note}
                          </p>
                        </td>

                        <td className="px-3 py-3 text-right tabular-nums">
                          <div className="font-semibold text-text-primary">
                            {ft.distinct_cases}
                          </div>
                          <div className="text-[11px] text-text-muted">
                            {ft.finding_occurrences} hits
                          </div>
                        </td>

                        <td className="px-3 py-3 text-right tabular-nums">
                          {delta !== null ? (
                            <span
                              className={
                                delta > 0
                                  ? 'font-semibold text-danger'
                                  : 'font-semibold text-teal'
                              }
                            >
                              {delta > 0 ? '+' : ''}
                              {delta.toFixed(1)}m
                            </span>
                          ) : (
                            <span className="text-text-muted">—</span>
                          )}
                          <div className="text-[11px] text-text-muted">
                            mean {formatMinutesCompact(ft.mean_elapsed_minutes)}
                          </div>
                        </td>

                        <td className="px-3 py-3">
                          {impactEntries.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {impactEntries.map(([imp, cnt]) => (
                                <Badge key={imp} tone={impactTone(imp)}>
                                  {formatImpactLabel(imp)}: {cnt}
                                </Badge>
                              ))}
                            </div>
                          ) : (
                            <Badge tone="neutral">No affected cases</Badge>
                          )}
                        </td>

                        <td className="py-3 pl-3 text-right">
                          <div className="inline-flex items-center justify-end gap-1.5">
                            <Link
                              to={`/cases?finding=${encodeURIComponent(ft.finding_type)}`}
                              className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-card px-2 py-1 text-[11px] font-medium text-text-primary hover:border-primary hover:text-primary-dark"
                            >
                              Cases
                            </Link>
                            <Link
                              to="/process-map"
                              className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-card px-2 py-1 text-[11px] font-medium text-text-secondary hover:border-teal hover:text-teal"
                            >
                              Map
                            </Link>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          ) : null}
        </Card>

        <Card
          className="lg:col-span-4"
          title="Rework & Impact Classification"
          epistemicType={rework?.epistemic_type}
          sampleSize={rework?.n_evaluated_cases}
          isLoading={kpisQuery.isLoading || deviationsQuery.isLoading}
          error={kpisQuery.error ?? deviationsQuery.error}
          onRetry={() => {
            void kpisQuery.refetch()
            void deviationsQuery.refetch()
          }}
        >
          <div className="space-y-4 text-xs">
            {rework ? (
              <div className="space-y-2 rounded-xl border border-border bg-bg-app/60 p-3.5">
                <div className="flex items-baseline justify-between">
                  <span className="font-medium text-text-primary">
                    Rework Rate
                  </span>
                  <span className="text-lg font-light tabular-nums text-primary-dark">
                    {formatPercent(rework.rework_rate)} ({rework.n_rework_cases}/
                    {rework.n_evaluated_cases})
                  </span>
                </div>
                <div className="text-[11px] text-text-secondary tabular-nums">
                  Mean extra time per rework case:{' '}
                  {formatMinutesCompact(
                    rework.mean_extra_minutes_per_rework_case,
                  )}
                </div>
                {Object.keys(rework.per_activity_repeat_counts).length > 0 ? (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {Object.entries(rework.per_activity_repeat_counts).map(
                      ([act, cnt]) => (
                        <Badge key={act} tone="amber">
                          {act}: {cnt} repeats
                        </Badge>
                      ),
                    )}
                  </div>
                ) : null}
              </div>
            ) : null}

            {deviationsData ? (
              <div className="space-y-2">
                <h4 className="font-semibold text-text-primary">
                  Impact Groups
                </h4>
                {deviationsData.by_impact.map((imp) => (
                  <div
                    key={imp.impact}
                    className="flex items-center justify-between rounded-lg border border-border bg-bg-app/40 px-3 py-2"
                  >
                    <Badge tone={impactTone(imp.impact)}>
                      {formatImpactLabel(imp.impact)}
                    </Badge>
                    <span className="tabular-nums text-text-secondary">
                      {imp.case_count} cases · med{' '}
                      {formatMinutesCompact(imp.median_elapsed_minutes)}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        </Card>
      </div>

      {/* Human-in-the-loop SOP Evolution (Desire Paths) */}
      <SopEvolutionPanel />
    </div>
  )
}
