import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type {
  DeviationsData,
  KpisData,
  VariantsData,
} from '../../api/types'
import { formatMinutesCompact } from '../../utils/format'
import { getFindingLabel } from '../domain/findingDisplay'
import { Badge } from '../ui/Badge'
import { Card } from '../ui/Card'

type ComparisonMode = 'groups' | 'variants'

interface SpeedBarRow {
  key: string
  label: string
  sublabel: string
  badgeLabel: string
  badgeTone: 'teal' | 'green' | 'amber' | 'danger' | 'purple' | 'neutral'
  barColor: string
  minutes: number
  secondaryMinutes?: number | null
  secondaryLabel?: string
  caseCount: number
  to?: string
}

const FINDING_BAR_STYLE: Record<
  string,
  { badgeTone: SpeedBarRow['badgeTone']; barColor: string; badgeLabel: string }
> = {
  SKIPPED_MANDATORY_CONTROL: {
    badgeTone: 'danger',
    barColor: '#EF4444',
    badgeLabel: 'Broken (skipped step)',
  },
  UNAUTHORIZED_FAST_PATH: {
    badgeTone: 'purple',
    barColor: '#8B5CF6',
    badgeLabel: 'Unapproved shortcut',
  },
  REWORK_LOOP: {
    badgeTone: 'amber',
    barColor: '#F59E0B',
    badgeLabel: 'Rework',
  },
  REPEATED_APPROVAL: {
    badgeTone: 'amber',
    barColor: '#F59E0B',
    badgeLabel: 'Repeated approval',
  },
  QUEUE_DELAY: {
    badgeTone: 'amber',
    barColor: '#EA580C',
    badgeLabel: 'Delayed',
  },
  OUT_OF_ORDER: {
    badgeTone: 'amber',
    barColor: '#D97706',
    badgeLabel: 'Out of order',
  },
  EXTRA_ACTIVITY: {
    badgeTone: 'neutral',
    barColor: '#78716C',
    badgeLabel: 'Extra step',
  },
  UNKNOWN_ACTIVITY: {
    badgeTone: 'neutral',
    barColor: '#78716C',
    badgeLabel: 'Unseen step',
  },
}

const CONFORMANCE_STYLE: Record<
  string,
  { label: string; tone: SpeedBarRow['badgeTone']; barColor: string }
> = {
  AUTHORIZED_ALTERNATIVE: {
    label: 'Approved Shortcut',
    tone: 'green',
    barColor: '#10B981',
  },
  STANDARD: {
    label: 'Standard Path',
    tone: 'teal',
    barColor: '#0D9488',
  },
  DEVIATING: {
    label: 'Deviating / Broken',
    tone: 'amber',
    barColor: '#F59E0B',
  },
}

export function PathSpeedComparisonCard({
  kpis,
  variants,
  deviations,
  isLoading,
  error,
  onRetry,
}: {
  kpis: KpisData | undefined
  variants: VariantsData | undefined
  deviations: DeviationsData | undefined
  isLoading: boolean
  error: unknown
  onRetry: () => void
}) {
  const navigate = useNavigate()
  const [mode, setMode] = useState<ComparisonMode>('groups')

  const variantList = variants?.variants ?? []
  const standardVariants = variantList.filter(
    (v) => v.conformance === 'STANDARD' && v.mean_elapsed_minutes !== null,
  )
  const shortcutVariants = variantList.filter(
    (v) =>
      v.conformance === 'AUTHORIZED_ALTERNATIVE' &&
      v.mean_elapsed_minutes !== null,
  )

  const weightedMean = (
    items: Array<{ frequency: number; mean_elapsed_minutes: number | null }>,
  ): { mean: number | null; n: number } => {
    let totalW = 0
    let totalSum = 0
    for (const item of items) {
      if (item.mean_elapsed_minutes !== null && item.frequency > 0) {
        totalW += item.frequency
        totalSum += item.mean_elapsed_minutes * item.frequency
      }
    }
    return {
      mean: totalW > 0 ? totalSum / totalW : null,
      n: totalW,
    }
  }

  const standardAgg = weightedMean(standardVariants)
  const shortcutAgg = weightedMean(shortcutVariants)
  const referenceMinutes =
    standardAgg.mean ?? kpis?.cycle_time.standard_p50_minutes ?? null

  const groupRows: SpeedBarRow[] = []

  if (shortcutAgg.mean !== null && shortcutAgg.n > 0) {
    groupRows.push({
      key: 'authorized_shortcut',
      label: 'Approved Shortcut',
      sublabel:
        shortcutVariants.length === 1
          ? shortcutVariants[0].path.join(' → ')
          : `${shortcutVariants.length} approved shortcut paths`,
      badgeLabel: 'Fastest valid path',
      badgeTone: 'green',
      barColor: '#10B981',
      minutes: shortcutAgg.mean,
      secondaryMinutes: shortcutVariants[0]?.median_elapsed_minutes ?? null,
      secondaryLabel: 'median',
      caseCount: shortcutAgg.n,
      to: '/cases?conformance=AUTHORIZED_ALTERNATIVE',
    })
  }

  if (standardAgg.mean !== null && standardAgg.n > 0) {
    groupRows.push({
      key: 'standard_sop',
      label: 'Standard Path',
      sublabel:
        standardVariants.length === 1
          ? standardVariants[0].path.join(' → ')
          : `${standardVariants.length} standard paths`,
      badgeLabel: 'Normal baseline',
      badgeTone: 'teal',
      barColor: '#0D9488',
      minutes: standardAgg.mean,
      secondaryMinutes: kpis?.cycle_time.standard_p50_minutes ?? null,
      secondaryLabel: 'median',
      caseCount: standardAgg.n,
      to: '/cases?conformance=STANDARD',
    })
  }

  const activeFindings = (deviations?.by_finding_type ?? [])
    .filter((f) => f.distinct_cases > 0 && f.mean_elapsed_minutes !== null)
    .slice()
    .sort((a, b) => {
      const ma = a.mean_elapsed_minutes ?? 0
      const mb = b.mean_elapsed_minutes ?? 0
      if (ma !== mb) return ma - mb
      return a.finding_type.localeCompare(b.finding_type)
    })

  for (const f of activeFindings) {
    const style = FINDING_BAR_STYLE[f.finding_type] ?? {
      badgeTone: 'amber' as const,
      barColor: '#F59E0B',
      badgeLabel: 'Issue',
    }
    groupRows.push({
      key: `finding-${f.finding_type}`,
      label: getFindingLabel(f.finding_type),
      sublabel:
        f.finding_type === 'SKIPPED_MANDATORY_CONTROL'
          ? 'Looks shorter only because a required step was skipped'
          : `Cases with ${getFindingLabel(f.finding_type).toLowerCase()}`,
      badgeLabel: style.badgeLabel,
      badgeTone: style.badgeTone,
      barColor: style.barColor,
      minutes: f.mean_elapsed_minutes ?? 0,
      caseCount: f.distinct_cases,
      to: `/cases?finding=${encodeURIComponent(f.finding_type)}`,
    })
  }

  const variantRows: SpeedBarRow[] = variantList
    .filter((v) => v.median_elapsed_minutes !== null && v.frequency > 0)
    .slice()
    .sort((a, b) => {
      const ma = a.median_elapsed_minutes ?? 0
      const mb = b.median_elapsed_minutes ?? 0
      if (ma !== mb) return ma - mb
      if (b.frequency !== a.frequency) return b.frequency - a.frequency
      return a.variant_id.localeCompare(b.variant_id)
    })
    .map((v) => {
      const st = CONFORMANCE_STYLE[v.conformance] ?? {
        label: v.conformance,
        tone: 'neutral' as const,
        barColor: '#78716C',
      }
      return {
        key: v.variant_id,
        label: `${v.variant_id} · ${st.label}`,
        sublabel: v.path.join(' → '),
        badgeLabel: st.label,
        badgeTone: st.tone,
        barColor: st.barColor,
        minutes: v.median_elapsed_minutes ?? 0,
        secondaryMinutes: v.mean_elapsed_minutes,
        secondaryLabel: 'avg',
        caseCount: v.frequency,
        to: `/cases?conformance=${encodeURIComponent(v.conformance)}`,
      }
    })

  const rows = mode === 'groups' ? groupRows : variantRows
  const maxMinutes = Math.max(
    1,
    referenceMinutes ?? 0,
    ...rows.map((r) => r.minutes),
  )
  const totalSampleN =
    kpis?.cycle_time.n ?? variants?.meta.n_cases ?? rows.reduce((s, r) => s + r.caseCount, 0)

  const refPct =
    referenceMinutes !== null && maxMinutes > 0
      ? Math.min(100, (referenceMinutes / maxMinutes) * 100)
      : null

  return (
    <Card
      title="Path Speed Comparison (Fast vs. Broken)"
      subtitle={
        mode === 'groups'
          ? 'Average case duration by path outcome & bottleneck vs. Standard Path; click any bar to inspect those cases.'
          : 'Typical (median) duration for every completed step-by-step path, ordered fastest to slowest.'
      }
      epistemicType={deviations?.epistemic_type ?? variants?.epistemic_type ?? 'computed statistic'}
      sampleSize={totalSampleN}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isEmpty={rows.length === 0}
      emptyTitle="No completed path speeds available"
      headerRight={
        <div
          className="inline-flex rounded-full border border-border bg-bg-app p-0.5 text-[11px]"
          role="tablist"
          aria-label="Path comparison view"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'groups'}
            onClick={() => setMode('groups')}
            className={`cursor-pointer rounded-full px-3 py-1 font-medium transition ${
              mode === 'groups'
                ? 'bg-rail text-white shadow-xs'
                : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            Fast vs. Broken
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'variants'}
            onClick={() => setMode('variants')}
            className={`cursor-pointer rounded-full px-3 py-1 font-medium transition ${
              mode === 'variants'
                ? 'bg-rail text-white shadow-xs'
                : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            By Exact Path ({variantRows.length})
          </button>
        </div>
      }
    >
      <div className="space-y-3">
        {referenceMinutes !== null ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/80 bg-bg-app/60 px-3 py-2 text-[11px] text-text-secondary">
            <span>
              Dashed reference line ={' '}
              <strong className="font-semibold text-text-primary">
                Standard Path ({formatMinutesCompact(referenceMinutes)})
              </strong>
              . Bars ending to the left finish faster; bars extending past it run slower.
            </span>
            <span className="text-[10px] text-text-muted">
              Associated durations only (n={totalSampleN} completed cases)
            </span>
          </div>
        ) : null}

        <div className="space-y-2.5">
          {rows.map((row) => {
            const widthPct = Math.max(
              3,
              Math.min(100, (row.minutes / maxMinutes) * 100),
            )
            const deltaMin =
              referenceMinutes !== null ? row.minutes - referenceMinutes : null
            const deltaPct =
              referenceMinutes !== null && referenceMinutes > 0 && deltaMin !== null
                ? (deltaMin / referenceMinutes) * 100
                : null

            let deltaBadge: { text: string; tone: SpeedBarRow['badgeTone'] } | null =
              null
            if (deltaMin !== null && deltaPct !== null && row.key !== 'standard_sop') {
              if (Math.abs(deltaMin) < 1) {
                deltaBadge = { text: 'Same as Standard', tone: 'neutral' }
              } else if (deltaMin < 0) {
                deltaBadge = {
                  text: `${Math.abs(Math.round(deltaPct))}% faster (${formatMinutesCompact(Math.abs(deltaMin))} less)`,
                  tone:
                    row.key === 'finding-SKIPPED_MANDATORY_CONTROL'
                      ? 'danger'
                      : 'green',
                }
              } else {
                deltaBadge = {
                  text: `${Math.round(deltaPct)}% slower (+${formatMinutesCompact(deltaMin)})`,
                  tone: 'amber',
                }
              }
            }

            return (
              <button
                key={row.key}
                type="button"
                onClick={() => row.to && navigate(row.to)}
                className="group block w-full cursor-pointer rounded-xl border border-border/80 bg-bg-app/45 px-3.5 py-2.5 text-left transition hover:border-primary/70 hover:bg-bg-app"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-text-primary group-hover:text-primary-dark">
                      {row.label}
                    </span>
                    <Badge tone={row.badgeTone}>{row.badgeLabel}</Badge>
                    {deltaBadge ? (
                      <Badge tone={deltaBadge.tone}>{deltaBadge.text}</Badge>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-3 text-xs tabular-nums">
                    <span className="text-[11px] text-text-muted">
                      n={row.caseCount} cases
                    </span>
                    <span className="font-mono font-semibold text-text-primary">
                      {formatMinutesCompact(row.minutes)}
                    </span>
                  </div>
                </div>

                <div className="relative mt-2 h-3 w-full overflow-hidden rounded-full bg-stone-200/80">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${widthPct}%`,
                      backgroundColor: row.barColor,
                    }}
                  />
                  {refPct !== null ? (
                    <div
                      aria-hidden="true"
                      className="absolute inset-y-0 border-l-2 border-dashed border-stone-800/70"
                      style={{ left: `${refPct}%` }}
                    />
                  ) : null}
                </div>

                <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-secondary">
                  <span className="truncate" title={row.sublabel}>
                    {row.sublabel}
                  </span>
                  {row.secondaryMinutes !== null &&
                  row.secondaryMinutes !== undefined ? (
                    <span className="shrink-0 font-mono text-[10px] text-text-muted tabular-nums">
                      {row.secondaryLabel}: {formatMinutesCompact(row.secondaryMinutes)}
                    </span>
                  ) : null}
                </div>
              </button>
            )
          })}
        </div>
      </div>
    </Card>
  )
}
