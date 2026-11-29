import { useEffect, useState, type FormEvent } from 'react'
import { CheckCircle2, Save } from 'lucide-react'
import type { AssumptionsPatchPayload } from '../api/types'
import { BatchUploadPanel } from '../components/domain/BatchUploadPanel'
import { Badge, SourceTagBadge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { ErrorState } from '../components/ui/ErrorState'
import { QualityReportPanel } from '../components/ui/QualityReportPanel'
import {
  useAssumptions,
  useUpdateAssumptions,
} from '../hooks/useAssumptionsHooks'
import { useDomains } from '../hooks/useDomains'

export function Settings() {
  const { currentDomain } = useDomains()
  const assumptionsQuery = useAssumptions()
  const updateMutation = useUpdateAssumptions()

  const data = assumptionsQuery.data

  const [costRate, setCostRate] = useState('')
  const [casesPerYear, setCasesPerYear] = useState('')
  const [slaTarget, setSlaTarget] = useState('')
  const [autoSpeedup, setAutoSpeedup] = useState('')
  const [waitPct, setWaitPct] = useState<'p90' | 'p75'>('p90')
  const [medianScope, setMedianScope] = useState<'standard_only' | 'all_complete'>(
    'standard_only',
  )
  const [minTransitions, setMinTransitions] = useState('')
  const [minVariantShare, setMinVariantShare] = useState('')
  const [allowMissingApproval, setAllowMissingApproval] = useState(true)
  const [approvalActivities, setApprovalActivities] = useState<string[]>([])
  const [savedBanner, setSavedBanner] = useState(false)

  useEffect(() => {
    if (!data?.assumptions) return
    const a = data.assumptions
    const rate = a.cost_rate_per_hour ?? a.hourly_cost_rate
    setCostRate(rate !== null && rate !== undefined ? String(rate) : '')
    setCasesPerYear(
      a.cases_per_year !== null && a.cases_per_year !== undefined
        ? String(a.cases_per_year)
        : '',
    )
    setSlaTarget(
      a.sla_target_minutes !== null && a.sla_target_minutes !== undefined
        ? String(a.sla_target_minutes)
        : '',
    )
    setAutoSpeedup(
      a.automation_speedup_pct !== undefined
        ? String(a.automation_speedup_pct)
        : '',
    )
    setWaitPct(a.wait_delay_percentile ?? 'p90')
    setMedianScope(a.baseline_median_scope ?? 'standard_only')
    setMinTransitions(
      a.min_transition_samples !== undefined
        ? String(a.min_transition_samples)
        : '',
    )
    setMinVariantShare(
      a.min_variant_share !== undefined ? String(a.min_variant_share) : '',
    )
    setAllowMissingApproval(Boolean(a.allow_missing_approval_activities))
    setApprovalActivities(a.approval_activities ?? [])
    setSavedBanner(false)
  }, [data])

  const toggleApproval = (act: string) => {
    setApprovalActivities((prev) =>
      prev.includes(act) ? prev.filter((x) => x !== act) : [...prev, act],
    )
  }

  const handleSave = (e: FormEvent) => {
    e.preventDefault()
    setSavedBanner(false)

    const patch: AssumptionsPatchPayload = {
      approval_activities: approvalActivities,
      allow_missing_approval_activities: allowMissingApproval,
      wait_delay_percentile: waitPct,
      baseline_median_scope: medianScope,
      cost_rate_per_hour: costRate.trim() === '' ? null : Number(costRate),
      hourly_cost_rate: costRate.trim() === '' ? null : Number(costRate),
      cases_per_year:
        casesPerYear.trim() === '' ? null : Math.round(Number(casesPerYear)),
      sla_target_minutes:
        slaTarget.trim() === '' ? null : Number(slaTarget),
    }

    if (autoSpeedup.trim() !== '') {
      patch.automation_speedup_pct = Number(autoSpeedup)
    }
    if (minTransitions.trim() !== '') {
      patch.min_transition_samples = Math.round(Number(minTransitions))
    }
    if (minVariantShare.trim() !== '') {
      patch.min_variant_share = Number(minVariantShare)
    }

    updateMutation.mutate(patch, {
      onSuccess: () => setSavedBanner(true),
    })
  }

  return (
    <div className="space-y-6">
      {/* Editable Assumptions */}
      <Card
        title="Editable Domain Assumptions"
        subtitle="Changes trigger deterministic re-evaluation against frozen baseline statistics (never altering historical raw events)."
        epistemicType="assumption"
        isLoading={assumptionsQuery.isLoading}
        error={assumptionsQuery.error}
        onRetry={() => void assumptionsQuery.refetch()}
      >
        {data ? (
          <form onSubmit={handleSave} className="space-y-5 text-xs">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  Hourly Cost Rate
                </span>
                <input
                  type="number"
                  min={0}
                  step="any"
                  value={costRate}
                  onChange={(e) => setCostRate(e.target.value)}
                  placeholder="Unset (nullable)"
                  className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  Cases per Year
                </span>
                <input
                  type="number"
                  min={1}
                  step={1}
                  value={casesPerYear}
                  onChange={(e) => setCasesPerYear(e.target.value)}
                  placeholder="Derived from log span"
                  className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  SLA Target (minutes)
                </span>
                <input
                  type="number"
                  min={1}
                  step="any"
                  value={slaTarget}
                  onChange={(e) => setSlaTarget(e.target.value)}
                  placeholder="Unset (nullable)"
                  className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  Automation Speedup (%)
                </span>
                <input
                  type="number"
                  min={1}
                  max={100}
                  step="any"
                  value={autoSpeedup}
                  onChange={(e) => setAutoSpeedup(e.target.value)}
                  className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  Wait Delay Percentile
                </span>
                <select
                  value={waitPct}
                  onChange={(e) =>
                    setWaitPct(e.target.value as 'p90' | 'p75')
                  }
                  className="rounded-xl border border-border bg-bg-app px-3 py-2 text-xs"
                >
                  <option value="p90">p90</option>
                  <option value="p75">p75</option>
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  Baseline Median Scope
                </span>
                <select
                  value={medianScope}
                  onChange={(e) =>
                    setMedianScope(
                      e.target.value as 'standard_only' | 'all_complete',
                    )
                  }
                  className="rounded-xl border border-border bg-bg-app px-3 py-2 text-xs"
                >
                  <option value="standard_only">standard_only</option>
                  <option value="all_complete">all_complete</option>
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  Min Transition Samples
                </span>
                <input
                  type="number"
                  min={1}
                  step={1}
                  value={minTransitions}
                  onChange={(e) => setMinTransitions(e.target.value)}
                  className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                />
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-text-primary">
                  Min Variant Share (0–1)
                </span>
                <input
                  type="number"
                  min={0.001}
                  max={1}
                  step="0.01"
                  value={minVariantShare}
                  onChange={(e) => setMinVariantShare(e.target.value)}
                  className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                />
              </label>
            </div>

            <div className="space-y-2 rounded-xl border border-border bg-bg-app/60 p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-text-primary">
                  Approval Activities (from API domain vocabulary)
                </span>
                <label className="inline-flex items-center gap-1.5 text-[11px] text-text-secondary">
                  <input
                    type="checkbox"
                    checked={allowMissingApproval}
                    onChange={(e) => setAllowMissingApproval(e.target.checked)}
                    className="rounded border-border"
                  />
                  Allow missing approval activities
                </label>
              </div>
              <div className="flex flex-wrap gap-2">
                {data.known_activities.map((act) => {
                  const checked = approvalActivities.includes(act)
                  return (
                    <label
                      key={act}
                      className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] transition ${
                        checked
                          ? 'border-primary bg-primary-light/35 font-medium text-stone-950'
                          : 'border-border bg-bg-card text-text-secondary'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleApproval(act)}
                        className="sr-only"
                      />
                      {act}
                    </label>
                  )
                })}
              </div>
            </div>

            {updateMutation.error ? (
              <ErrorState error={updateMutation.error} />
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-3">
              {savedBanner ? (
                <span className="inline-flex items-center gap-1.5 text-xs font-medium text-teal">
                  <CheckCircle2 className="h-4 w-4" />
                  Assumptions updated and domain metrics recalculated (analysis_id:{' '}
                  <span className="font-mono">{data.meta.analysis_id}</span>).
                </span>
              ) : (
                <span className="text-[11px] text-text-muted">
                  Analysis ID: <span className="font-mono">{data.meta.analysis_id}</span>
                </span>
              )}

              <button
                type="submit"
                disabled={updateMutation.isPending}
                className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-stone-950 shadow-xs transition hover:bg-primary-dark hover:text-white disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                {updateMutation.isPending ? 'Saving...' : 'Save Assumptions'}
              </button>
            </div>
          </form>
        ) : null}
      </Card>

      {/* Profile Field Sources & Workbook Policies */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card
          title="Profile Field Provenance"
          subtitle="Explicit source attribution per rule field (workbook cell range, inferred, assumption, or missing)."
          epistemicType="observed fact"
          isLoading={assumptionsQuery.isLoading}
          error={assumptionsQuery.error}
        >
          {data ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Profile Field</th>
                    <th className="px-3 py-2 font-medium">Source Tag</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {Object.entries(data.profile_sources).map(([field, src]) => (
                    <tr key={field}>
                      <td className="py-2 pr-3 font-mono text-[11px] text-text-primary">
                        {field}
                      </td>
                      <td className="px-3 py-2">
                        <SourceTagBadge source={src} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </Card>

        <Card
          title="Workbook Policy Rules & Known Activities"
          subtitle="Parsed directly from the domain workbook without domain-specific literals."
          epistemicType="observed fact"
          isLoading={assumptionsQuery.isLoading}
        >
          {data ? (
            <div className="space-y-4 text-xs">
              <div className="space-y-2">
                {data.policy_rules.map((pr, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl border border-border bg-bg-app/60 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Badge tone="teal">
                        {String(pr.rule_id ?? `Rule ${idx + 1}`)}
                      </Badge>
                      <span className="font-mono text-[10px] text-text-muted">
                        {String(pr.cell_ref ?? '')}
                      </span>
                    </div>
                    <p className="mt-1.5 text-text-primary">
                      {String(pr.description ?? '')}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </Card>
      </div>

      {/* Domain Data Quality Report */}
      {currentDomain?.quality_summary ? (
        <Card
          title="Domain Ingestion Data-Quality Report"
          subtitle={`Canonical mapping and validation summary for ${currentDomain.source_file}.`}
          epistemicType="observed fact"
        >
          <QualityReportPanel
            quality={
              currentDomain.quality_summary as unknown as Parameters<
                typeof QualityReportPanel
              >[0]['quality']
            }
          />
        </Card>
      ) : null}

      {/* Upload Flow with Low-Confidence Column Mapping Confirmation */}
      <BatchUploadPanel compactTitle="Upload Event Log with Column-Mapping Confirmation" />
    </div>
  )
}
