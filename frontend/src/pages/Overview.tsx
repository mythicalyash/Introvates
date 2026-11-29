import { useState, type FormEvent } from 'react'
import { Pencil } from 'lucide-react'
import { ArcGaugeCard } from '../components/charts/ArcGaugeCard'
import { BottleneckAnalysisCard } from '../components/charts/BottleneckAnalysisCard'
import { BottleneckStripCard } from '../components/charts/BottleneckStripCard'
import { HealthRadarCard } from '../components/charts/HealthRadarCard'
import { OutcomeDonutCard } from '../components/charts/OutcomeDonutCard'
import { PathSpeedComparisonCard } from '../components/charts/PathSpeedComparisonCard'
import { VolumeWaitHeatmapCard } from '../components/charts/VolumeWaitHeatmapCard'
import { Badge } from '../components/ui/Badge'
import { useUpdateAssumptions } from '../hooks/useAssumptionsHooks'
import {
  useBottlenecks,
  useDeviations,
  useVariants,
} from '../hooks/useFlowHooks'
import {
  useHealthRadar,
  useKpis,
  useVolumeHeatmap,
} from '../hooks/useMetricsHooks'
import {
  formatCurrency,
  formatDurationSplit,
  formatMinutes,
  formatMinutesCompact,
  formatNumber,
  formatPercent,
} from '../utils/format'

export function Overview() {
  const [heatmapMetric, setHeatmapMetric] = useState<'case_starts' | 'avg_wait'>(
    'case_starts',
  )
  const [editingRate, setEditingRate] = useState(false)
  const [rateDraft, setRateDraft] = useState('')

  const kpisQuery = useKpis()
  const radarQuery = useHealthRadar()
  const trendsQuery = useTrends()
  const bottlenecksQuery = useBottlenecks()
  const heatmapQuery = useVolumeHeatmap('weekday_hour', heatmapMetric)
  const updateAssumptions = useUpdateAssumptions()

  const kpis = kpisQuery.data
  const radar = radarQuery.data
  const variants = variantsQuery.data
  const deviations = deviationsQuery.data
  const bottlenecks = bottlenecksQuery.data
  const heatmap = heatmapQuery.data

  // Card 1: Conformance rate %
  const confRatePct =
    kpis?.conformance_summary.conformant_rate_complete !== null &&
    kpis?.conformance_summary.conformant_rate_complete !== undefined
      ? kpis.conformance_summary.conformant_rate_complete * 100
      : null
  const sopDim = radar?.dimensions.find((d) => d.key === 'sop_conformance')
  const confBaseRatio =
    sopDim?.baseline_value !== null && sopDim?.baseline_value !== undefined
      ? sopDim.baseline_value / 100
      : null
  const confCompleteTotal = kpis
    ? kpis.conformance_summary.standard_count +
      kpis.conformance_summary.authorized_alternative_count +
      kpis.conformance_summary.deviating_count
    : 0
  const confDelta =
    confRatePct !== null && confBaseRatio !== null
      ? confRatePct - confBaseRatio * 100
      : null

  // Card 2: Rework rate %
  const reworkRatePct =
    kpis !== undefined ? kpis.rework_summary.rework_rate * 100 : null
  const ftrDim = radar?.dimensions.find((d) => d.key === 'first_time_right')
  const reworkBaseRatio =
    ftrDim?.baseline_value !== null && ftrDim?.baseline_value !== undefined
      ? Math.max(0, 1 - ftrDim.baseline_value / 100)
      : null
  const reworkDelta =
    reworkRatePct !== null && reworkBaseRatio !== null
      ? reworkRatePct - reworkBaseRatio * 100
      : null
  const cleanCaseCount = kpis
    ? Math.max(0, kpis.rework_summary.n_evaluated_cases - kpis.rework_summary.n_rework_cases)
    : 0

  // Card 3: Median cycle time vs target (explicit SLA target, or baseline median tagged assumption)
  const medianMin = kpis?.cycle_time.median_elapsed_minutes ?? null
  const medianDisplay = formatDurationSplit(medianMin)
  const explicitSla = kpis?.sla_metrics.sla_target_minutes ?? null
  const baselineMedian = kpis?.cycle_time.standard_p50_minutes ?? null
  const hasExplicitSla = explicitSla !== null
  const activeTarget = hasExplicitSla ? explicitSla : baselineMedian
  const cycleGaugeMax = kpis
    ? Math.max(
        kpis.cycle_time.max_elapsed_minutes ?? 0,
        kpis.cycle_time.p90_elapsed_minutes ?? 0,
        activeTarget ?? 0,
        medianMin ?? 0,
        1,
      )
    : 1
  const cycleTargetRatio =
    activeTarget !== null && cycleGaugeMax > 0
      ? Math.min(1, activeTarget / cycleGaugeMax)
      : null

  // Card 4: Process debt = cost of waiting
  const waitCost =
    kpis?.cost_metrics.estimated_delay_cost ??
    kpis?.cost_metrics.projected_wait_debt ??
    null
  const effectiveRate = kpis?.cost_metrics.effective_cost_rate_per_hour ?? null
  const effectiveRateSource =
    kpis?.cost_metrics.effective_cost_rate_source ?? 'assumption'
  const totalWaitMin =
    kpis?.cost_metrics.total_wait_minutes ??
    kpis?.time_split.total_wait_minutes ??
    0
  const totalProcMin = kpis?.time_split.total_processing_minutes ?? 0
  const totalEffortMin = totalWaitMin + totalProcMin
  const waitEffortPct =
    totalEffortMin > 0 ? (totalWaitMin / totalEffortMin) * 100 : 0
  const activeEffortPct =
    totalEffortMin > 0 ? (totalProcMin / totalEffortMin) * 100 : 0
  const activeCost =
    kpis?.cost_metrics.estimated_processing_cost ??
    (effectiveRate !== null ? (totalProcMin / 60) * effectiveRate : null)
  const totalEffortCostMax =
    effectiveRate !== null && totalEffortMin > 0
      ? (totalEffortMin / 60) * effectiveRate
      : waitCost !== null
        ? waitCost
        : 1

  const openRateEditor = () => {
    setRateDraft(
      effectiveRate !== null && effectiveRate !== undefined
        ? String(effectiveRate)
        : '',
    )
    setEditingRate((v) => !v)
  }

  const handleSaveRate = (e: FormEvent) => {
    e.preventDefault()
    const num = Number(rateDraft)
    if (!Number.isFinite(num) || num < 0) return
    updateAssumptions.mutate(
      { hourly_cost_rate: num, cost_rate_per_hour: num },
      { onSuccess: () => setEditingRate(false) },
    )
  }

  return (
    <div className="space-y-6">
      {kpis?.evidence_summary?.insufficient_evidence ? (
        <div
          data-testid="overview-insufficient-evidence-banner"
          className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-300/80 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-950"
        >
          <div className="flex items-center gap-2">
            <Badge tone="amber">Insufficient evidence</Badge>
            <span>{kpis.evidence_summary.evidence_note}</span>
          </div>
          <Badge tone="neutral">Mode: {kpis.evidence_summary.mode}</Badge>
        </div>
      ) : null}

      {/* Row 1: Four Top KPI Summary Cards */}
      <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
        <ArcGaugeCard
          title="Conformance Rate"
          value={confRatePct}
          min={0}
          max={100}
          unit="%"
          formatValue={(v) => v.toFixed(1)}
          targetRatio={confBaseRatio}
          targetLabel={
            confBaseRatio !== null
              ? `Baseline ${(confBaseRatio * 100).toFixed(1)}%`
              : undefined
          }
          statusPill={
            confDelta !== null
              ? {
                  label:
                    confDelta >= 0
                      ? 'At/above baseline'
                      : `${Math.abs(confDelta).toFixed(1)} pts below baseline`,
                  tone: confDelta >= 0 ? 'teal' : 'amber',
                }
              : null
          }
          visual={{
            kind: 'segmented_bar',
            directionLabel: 'Higher is better · 0%–100%',
            targetPercent: confBaseRatio !== null ? confBaseRatio * 100 : null,
            targetText:
              confBaseRatio !== null
                ? `Baseline ${(confBaseRatio * 100).toFixed(1)}%`
                : undefined,
            segments: kpis
              ? [
                  {
                    label: 'Std',
                    detail: String(kpis.conformance_summary.standard_count),
                    percent:
                      confCompleteTotal > 0
                        ? (kpis.conformance_summary.standard_count /
                            confCompleteTotal) *
                          100
                        : 0,
                    colorClass: 'bg-teal',
                  },
                  {
                    label: 'Alt',
                    detail: String(
                      kpis.conformance_summary.authorized_alternative_count,
                    ),
                    percent:
                      confCompleteTotal > 0
                        ? (kpis.conformance_summary.authorized_alternative_count /
                            confCompleteTotal) *
                          100
                        : 0,
                    colorClass: 'bg-primary',
                  },
                  {
                    label: 'Dev',
                    detail: String(kpis.conformance_summary.deviating_count),
                    percent:
                      confCompleteTotal > 0
                        ? (kpis.conformance_summary.deviating_count /
                            confCompleteTotal) *
                          100
                        : 0,
                    colorClass: 'bg-danger',
                  },
                ]
              : [],
          }}
          isLoading={kpisQuery.isLoading}
          error={kpisQuery.error}
          onRetry={() => void kpisQuery.refetch()}
          chip={
            <Badge tone="teal">
              {kpis?.conformance_summary.epistemic_type ?? 'computed statistic'}
            </Badge>
          }
          secondaryText={
            kpis ? (
              <span>
                {kpis.conformance_summary.standard_count +
                  kpis.conformance_summary.authorized_alternative_count}{' '}
                of {confCompleteTotal} cases followed approved paths (n=
                {kpis.cycle_time.n})
              </span>
            ) : null
          }
          info={{
            formula: '100 * (standard_count + authorized_alternative_count) / n_complete',
            epistemicType:
              kpis?.conformance_summary.epistemic_type ?? 'computed statistic',
            n: kpis?.cycle_time.n ?? 0,
            inputs: [
              {
                label: 'Standard cases',
                value: String(kpis?.conformance_summary.standard_count ?? '—'),
              },
              {
                label: 'Authorized alt',
                value: String(
                  kpis?.conformance_summary.authorized_alternative_count ?? '—',
                ),
              },
              {
                label: 'Deviating cases',
                value: String(kpis?.conformance_summary.deviating_count ?? '—'),
              },
              {
                label: 'Evaluated complete n',
                value: String(kpis?.cycle_time.n ?? '—'),
              },
            ],
            evidenceTo: '/cases?conformance=DEVIATING',
            evidenceLabel: 'Open deviating cases evidence list',
          }}
        />

        <ArcGaugeCard
          title="Rework Rate"
          value={reworkRatePct}
          min={0}
          max={100}
          unit="%"
          invertZones
          formatValue={(v) => v.toFixed(1)}
          targetRatio={reworkBaseRatio}
          targetLabel={
            reworkBaseRatio !== null
              ? `Baseline ${(reworkBaseRatio * 100).toFixed(1)}%`
              : undefined
          }
          statusPill={
            reworkDelta !== null
              ? {
                  label:
                    reworkDelta <= 0
                      ? 'At/below baseline'
                      : `+${reworkDelta.toFixed(1)} pts vs baseline`,
                  tone: reworkDelta <= 0 ? 'teal' : 'danger',
                }
              : reworkRatePct !== null
                ? {
                    label:
                      reworkRatePct <= 0
                        ? 'Zero repeat work'
                        : 'Repeat loops observed',
                    tone: reworkRatePct <= 0 ? 'teal' : 'amber',
                  }
                : null
          }
          visual={{
            kind: 'segmented_bar',
            directionLabel: 'Lower is better · 0%–100%',
            targetPercent: reworkBaseRatio !== null ? reworkBaseRatio * 100 : null,
            targetText:
              reworkBaseRatio !== null
                ? `Baseline ${(reworkBaseRatio * 100).toFixed(1)}%`
                : undefined,
            segments: kpis
              ? [
                  {
                    label: 'Rework',
                    detail: String(kpis.rework_summary.n_rework_cases),
                    percent: reworkRatePct ?? 0,
                    colorClass: 'bg-danger',
                  },
                  {
                    label: 'No repeat',
                    detail: String(cleanCaseCount),
                    percent: Math.max(0, 100 - (reworkRatePct ?? 0)),
                    colorClass: 'bg-teal-light',
                    dotClass: 'bg-teal',
                  },
                ]
              : [],
          }}
          isLoading={kpisQuery.isLoading}
          error={kpisQuery.error}
          onRetry={() => void kpisQuery.refetch()}
          chip={
            <Badge tone="amber">
              {kpis?.rework_summary.epistemic_type ?? 'computed statistic'}
            </Badge>
          }
          secondaryText={
            kpis ? (
              <span>
                {kpis.rework_summary.n_rework_cases} /{' '}
                {kpis.rework_summary.n_evaluated_cases} cases · avg{' '}
                {formatMinutes(
                  kpis.rework_summary.mean_extra_minutes_per_rework_case,
                )}{' '}
                extra
              </span>
            ) : null
          }
          info={{
            formula: '100 * n_rework_cases / n_evaluated_cases',
            epistemicType:
              kpis?.rework_summary.epistemic_type ?? 'computed statistic',
            n: kpis?.rework_summary.n_evaluated_cases ?? 0,
            inputs: [
              {
                label: 'Cases with repeat loops',
                value: String(kpis?.rework_summary.n_rework_cases ?? '—'),
              },
              {
                label: 'Evaluated complete n',
                value: String(kpis?.rework_summary.n_evaluated_cases ?? '—'),
              },
              {
                label: 'Total extra rework time',
                value: formatMinutesCompact(
                  kpis?.rework_summary.total_extra_minutes,
                ),
              },
            ],
            evidenceTo: '/cases?finding=REWORK_LOOP',
            evidenceLabel: 'Open rework-loop cases evidence list',
          }}
        />

        <ArcGaugeCard
          title="Median Cycle Time vs Target"
          value={medianMin}
          min={0}
          max={cycleGaugeMax}
          unit={medianDisplay.unit}
          subValue={medianDisplay.exactMinutes}
          invertZones
          formatValue={(v) => formatDurationSplit(v).primary}
          targetRatio={cycleTargetRatio}
          targetLabel={
            activeTarget !== null
              ? `Target ${formatMinutesCompact(activeTarget)}`
              : undefined
          }
          statusPill={
            medianMin !== null && activeTarget !== null
              ? {
                  label:
                    medianMin <= activeTarget
                      ? 'Within target'
                      : activeTarget > 0
                        ? `${formatNumber(medianMin / activeTarget, 1)}× target`
                        : 'Above target',
                  tone: medianMin <= activeTarget ? 'teal' : 'danger',
                }
              : null
          }
          visual={{
            kind: 'comparison_bars',
            directionLabel: 'Lower is better · Target vs typical & tail',
            rows: kpis
              ? [
                  ...(activeTarget !== null
                    ? [
                        {
                          label: hasExplicitSla ? 'SLA target' : 'Baseline p50',
                          value: activeTarget,
                          displayValue: formatMinutes(activeTarget),
                          colorClass: 'bg-teal',
                        },
                      ]
                    : []),
                  {
                    label: 'Median (p50)',
                    value: medianMin,
                    displayValue: formatMinutes(medianMin),
                    colorClass:
                      medianMin !== null &&
                      activeTarget !== null &&
                      medianMin > activeTarget
                        ? 'bg-danger'
                        : 'bg-teal',
                  },
                  {
                    label: 'Slowest 10%',
                    value: kpis.cycle_time.p90_elapsed_minutes,
                    displayValue: formatMinutes(kpis.cycle_time.p90_elapsed_minutes),
                    colorClass: 'bg-primary',
                  },
                ]
              : [],
          }}
          isLoading={kpisQuery.isLoading}
          error={kpisQuery.error}
          onRetry={() => void kpisQuery.refetch()}
          chip={
            activeTarget !== null ? (
              <Badge tone={hasExplicitSla ? 'teal' : 'amber'}>
                {hasExplicitSla
                  ? `SLA: ${formatMinutes(activeTarget)}`
                  : `assumption · baseline ${formatMinutes(activeTarget)}`}
              </Badge>
            ) : (
              <Badge tone="neutral">No target</Badge>
            )
          }
          secondaryText={
            kpis ? (
              <span>
                Longest case {formatMinutes(kpis.cycle_time.max_elapsed_minutes)}{' '}
                (n={kpis.cycle_time.n})
              </span>
            ) : null
          }
          info={{
            formula: 'median(end_ts - start_ts in UTC minutes) vs target',
            epistemicType: hasExplicitSla
              ? 'assumption'
              : (kpis?.cycle_time.epistemic_type ?? 'computed statistic'),
            n: kpis?.cycle_time.n ?? 0,
            inputs: [
              {
                label: 'Observed median elapsed',
                value: formatMinutesCompact(
                  kpis?.cycle_time.median_elapsed_minutes,
                ),
              },
              {
                label: hasExplicitSla
                  ? 'SLA target assumption'
                  : 'Baseline median (fallback chip)',
                value: formatMinutesCompact(activeTarget),
              },
              {
                label: 'Observed p90 elapsed',
                value: formatMinutesCompact(kpis?.cycle_time.p90_elapsed_minutes),
              },
            ],
            note: hasExplicitSla
              ? kpis?.sla_metrics.note
              : 'Workbook defines no explicit SLA target; comparing against baseline standard median tagged as assumption.',
            evidenceTo: '/cases?sort_by=elapsed_minutes&sort_dir=desc',
            evidenceLabel: 'Open slowest cases evidence list',
          }}
        />

        <div className="relative">
          <ArcGaugeCard
            title="Process Debt (Cost of Waiting)"
            value={waitCost}
            min={0}
            max={totalEffortCostMax}
            unit="cost units"
            invertZones
            animatedCountUp
            formatValue={(v) => formatCurrency(v)}
            statusPill={
              kpis?.time_split.mean_wait_share !== null &&
              kpis?.time_split.mean_wait_share !== undefined
                ? {
                    label: `${formatPercent(kpis.time_split.mean_wait_share)} wait share`,
                    tone: 'amber',
                  }
                : null
            }
            visual={{
              kind: 'split_bar',
              directionLabel: 'Queue wait cost vs active work cost',
              segments: [
                {
                  label: 'Queue Wait',
                  percent: waitEffortPct,
                  detail:
                    waitCost !== null
                      ? formatCurrency(waitCost)
                      : formatMinutes(totalWaitMin),
                  colorClass: 'bg-primary',
                },
                {
                  label: 'Active Work',
                  percent: activeEffortPct,
                  detail:
                    activeCost !== null
                      ? formatCurrency(activeCost)
                      : formatMinutes(totalProcMin),
                  colorClass: 'bg-teal',
                },
              ],
            }}
            isLoading={kpisQuery.isLoading}
            error={kpisQuery.error}
            onRetry={() => void kpisQuery.refetch()}
            chip={
              <button
                type="button"
                onClick={openRateEditor}
                data-testid="edit-rate-chip"
                className="inline-flex items-center gap-1 rounded-full border border-primary/40 bg-primary-light/45 px-2.5 py-0.5 text-[11px] font-medium text-amber-950 transition hover:bg-primary-light"
              >
                <span>
                  {effectiveRate !== null
                    ? `${effectiveRate}/hr · ${effectiveRateSource}`
                    : 'Set rate (assumption)'}
                </span>
                <Pencil className="h-2.5 w-2.5" />
              </button>
            }
            secondaryText={
              kpis ? (
                <span>
                  {formatMinutesCompact(totalWaitMin)} queue wait vs{' '}
                  {formatMinutesCompact(totalProcMin)} active (n=
                  {kpis.time_split.n})
                </span>
              ) : null
            }
            info={{
              formula: '(total_wait_minutes / 60.0) * effective_cost_rate_per_hour',
              epistemicType: 'assumption',
              n: kpis?.time_split.n ?? 0,
              inputs: [
                {
                  label: 'Total queue wait time',
                  value: formatMinutesCompact(totalWaitMin),
                },
                {
                  label: 'Effective hourly rate',
                  value:
                    effectiveRate !== null
                      ? `${effectiveRate}/hr (${effectiveRateSource})`
                      : 'Unset',
                },
                {
                  label: 'Wait share',
                  value: formatPercent(kpis?.time_split.mean_wait_share),
                },
              ],
              note: kpis?.cost_metrics.note,
              evidenceTo: '/process-map',
              evidenceLabel: 'Inspect delay hotspots on Process Map',
            }}
          />

          {editingRate ? (
            <form
              onSubmit={handleSaveRate}
              className="mt-2 flex items-center gap-2 rounded-xl border border-primary/50 bg-bg-card p-2.5 text-xs shadow-md"
            >
              <input
                type="number"
                min={0}
                step="any"
                value={rateDraft}
                onChange={(e) => setRateDraft(e.target.value)}
                aria-label="Hourly cost rate assumption"
                className="w-24 rounded-lg border border-border bg-bg-app px-2 py-1 text-xs"
              />
              <span className="text-[11px] text-text-secondary">/hr</span>
              <button
                type="submit"
                disabled={updateAssumptions.isPending}
                className="ml-auto rounded-lg bg-primary px-2.5 py-1 text-[11px] font-semibold text-stone-950 hover:bg-primary-dark hover:text-white disabled:opacity-50"
              >
                {updateAssumptions.isPending ? 'Saving...' : 'Apply'}
              </button>
            </form>
          ) : null}
        </div>
      </div>

      {/* Row 2: Health Radar, Outcome Donut, Weekday x Hour Heatmap */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <HealthRadarCard
            radar={radar}
            isLoading={radarQuery.isLoading}
            error={radarQuery.error}
            onRetry={() => void radarQuery.refetch()}
          />
        </div>

        <div className="lg:col-span-4">
          <OutcomeDonutCard
            conformanceSummary={kpis?.conformance_summary}
            isLoading={kpisQuery.isLoading}
            error={kpisQuery.error}
            onRetry={() => void kpisQuery.refetch()}
          />
        </div>

        <div className="lg:col-span-4">
          <VolumeWaitHeatmapCard
            heatmap={heatmap}
            metric={heatmapMetric}
            onMetricChange={setHeatmapMetric}
            isLoading={heatmapQuery.isLoading}
            error={heatmapQuery.error}
            onRetry={() => void heatmapQuery.refetch()}
          />
        </div>
      </div>

      {/* Row 3: Path Speed Comparison (Fast vs. Broken) */}
      <PathSpeedComparisonCard
        kpis={kpis}
        variants={variants}
        deviations={deviations}
        isLoading={
          kpisQuery.isLoading ||
          variantsQuery.isLoading ||
          deviationsQuery.isLoading
        }
        error={variantsQuery.error ?? deviationsQuery.error ?? kpisQuery.error}
        onRetry={() => {
          void variantsQuery.refetch()
          void deviationsQuery.refetch()
          void kpisQuery.refetch()
        }}
      />

      {/* Row 4: Top-3 Bottleneck Strip linking to Process Map */}
      <BottleneckStripCard
        bottlenecks={bottlenecks?.bottlenecks}
        epistemicType={bottlenecks?.epistemic_type}
        isLoading={bottlenecksQuery.isLoading}
        error={bottlenecksQuery.error}
        onRetry={() => void bottlenecksQuery.refetch()}
      />

      {/* Row 5: Full Bottleneck Analysis Box (wait vs active, transitions, rework, controls, actors) */}
      <BottleneckAnalysisCard
        bottlenecksData={bottlenecks}
        kpis={kpis}
        isLoading={bottlenecksQuery.isLoading || kpisQuery.isLoading}
        error={bottlenecksQuery.error ?? kpisQuery.error}
        onRetry={() => {
          void bottlenecksQuery.refetch()
          void kpisQuery.refetch()
        }}
      />
    </div>
  )
}
