import { useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, RotateCcw, SlidersHorizontal, Sparkles, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { SimulationData, SimulationPayload } from '../../api/types'
import { useDomainContext } from '../../contexts/DomainContext'
import { useDomains } from '../../hooks/useDomains'
import { useProcessGraph } from '../../hooks/useFlowHooks'
import { useSimulate } from '../../hooks/useOptimizeHooks'
import {
  formatCurrency,
  formatMinutesCompact,
} from '../../utils/format'
import { Badge, EpistemicBadge } from '../ui/Badge'
import { ErrorState } from '../ui/ErrorState'
import { Skeleton } from '../ui/Skeleton'
import {
  CostAssumptionChip,
  useMoneyAssumptionGate,
} from './CostAssumptionChip'

export type SimulatorUiMode =
  | 'scale_wait'
  | 'scale_processing'
  | 'remove'
  | 'cap_baseline'

function useTweenedNumber(target: number | null, durationMs = 280): number | null {
  const [val, setVal] = useState<number | null>(target)
  const prevRef = useRef<number>(target ?? 0)

  useEffect(() => {
    if (target === null || Number.isNaN(target)) {
      setVal(null)
      return
    }
    const startVal = prevRef.current
    if (Math.abs(target - startVal) < 1e-6) {
      setVal(target)
      prevRef.current = target
      return
    }

    const t0 = performance.now()
    let raf = 0
    const step = (now: number) => {
      const p = Math.min(1, (now - t0) / durationMs)
      const eased = 1 - Math.pow(1 - p, 3)
      const cur = startVal + (target - startVal) * eased
      setVal(cur)
      if (p < 1) {
        raf = requestAnimationFrame(step)
      } else {
        prevRef.current = target
      }
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [target, durationMs])

  return val
}

function MetricBeforeAfterRow({
  label,
  beforeVal,
  afterVal,
  afterCi,
  savedVal,
  savedCi,
  maxScale,
}: {
  label: string
  beforeVal: number
  afterVal: number
  afterCi?: number[]
  savedVal: number
  savedCi?: number[]
  maxScale: number
}) {
  const animAfter = useTweenedNumber(afterVal) ?? afterVal
  const animSaved = useTweenedNumber(savedVal) ?? savedVal

  const safeMax = Math.max(maxScale, beforeVal, 1)
  const beforePct = Math.max(0, Math.min(100, (beforeVal / safeMax) * 100))
  const afterPct = Math.max(0, Math.min(100, (animAfter / safeMax) * 100))

  const ciLo = afterCi && afterCi.length === 2 ? afterCi[0] : afterVal
  const ciHi = afterCi && afterCi.length === 2 ? afterCi[1] : afterVal
  const ciLeftPct = Math.max(0, Math.min(100, (ciLo / safeMax) * 100))
  const ciRightPct = Math.max(0, Math.min(100, (ciHi / safeMax) * 100))
  const ciWidthPct = Math.max(1, ciRightPct - ciLeftPct)

  const hasSaved = Math.abs(savedVal) > 1e-6

  return (
    <div className="space-y-1.5 rounded-xl border border-border bg-bg-card p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
        <span className="font-semibold text-text-primary">{label}</span>
        <div className="flex flex-wrap items-center gap-2.5 tabular-nums">
          <span className="text-text-secondary">
            Before{' '}
            <strong className="text-text-primary">
              {formatMinutesCompact(beforeVal)}
            </strong>
          </span>
          <span className="text-text-muted">→</span>
          <span className="text-teal font-semibold">
            After {formatMinutesCompact(animAfter)}
          </span>
          <Badge tone={hasSaved ? 'teal' : 'neutral'}>
            {hasSaved ? `-${animSaved.toFixed(1)}m` : '0.0m change'}
          </Badge>
        </div>
      </div>

      {/* Animated Bar + 95% Bootstrap CI Band + Before Reference Hairline */}
      <div className="relative h-5 w-full overflow-hidden rounded-lg bg-stone-100">
        {/* After bar */}
        <div
          className="h-full rounded-lg bg-teal/30 transition-all duration-300"
          style={{ width: `${afterPct}%` }}
        />
        {/* 95% Bootstrap CI Band around After estimate */}
        <div
          className="absolute inset-y-1 rounded border border-teal/70 bg-teal/20 transition-all duration-300"
          style={{
            left: `${ciLeftPct}%`,
            width: `${ciWidthPct}%`,
          }}
          title={`After 95% CI: [${ciLo.toFixed(1)}, ${ciHi.toFixed(1)}]m`}
        />
        {/* Before Baseline Reference Line */}
        <div
          className="absolute inset-y-0 w-0.5 bg-stone-800/80 transition-all duration-300"
          style={{ left: `min(${beforePct}%, calc(100% - 2px))` }}
          title={`Before baseline: ${beforeVal.toFixed(1)}m`}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-text-secondary tabular-nums">
        <span>
          After 95% CI: [{ciLo.toFixed(1)}, {ciHi.toFixed(1)}]m
        </span>
        {savedCi && savedCi.length === 2 ? (
          <span>
            Delta 95% CI: [{savedCi[0].toFixed(1)}, {savedCi[1].toFixed(1)}]m saved
          </span>
        ) : null}
      </div>
    </div>
  )
}

export function WhatIfSimulatorDrawer({
  open,
  initialSpec,
  onClose,
}: {
  open: boolean
  initialSpec: SimulationPayload | null
  onClose: () => void
}) {
  const { activeDomain } = useDomainContext()
  const { currentDomain } = useDomains()
  const graphQuery = useProcessGraph('observed')
  const simulate = useSimulate()
  const moneyGate = useMoneyAssumptionGate()

  const knownActivities = currentDomain?.known_activities ?? []
  const edges = useMemo(() => {
    const raw = graphQuery.data?.edges ?? []
    return [...raw].sort((a, b) => b.total_delay_minutes - a.total_delay_minutes)
  }, [graphQuery.data?.edges])

  const [targetType, setTargetType] =
    useState<SimulationPayload['target_type']>('transition')
  const [transitionKey, setTransitionKey] = useState('')
  const [activity, setActivity] = useState('')
  const [uiMode, setUiMode] = useState<SimulatorUiMode>('scale_wait')
  const [sliderPct, setSliderPct] = useState<number>(0)
  const [removeReworkOnly, setRemoveReworkOnly] = useState(false)
  const [assumptionRevision, setAssumptionRevision] = useState(0)

  // Close drawer on Escape
  useEffect(() => {
    if (!open) return
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  // Apply initial preset whenever drawer opens or recommendation changes
  useEffect(() => {
    if (!open) return
    if (initialSpec) {
      setTargetType(initialSpec.target_type ?? 'transition')
      if (
        initialSpec.target_type === 'transition' &&
        initialSpec.from_activity &&
        initialSpec.to_activity
      ) {
        setTransitionKey(
          `${initialSpec.from_activity}|||${initialSpec.to_activity}`,
        )
      }
      if (initialSpec.target_type === 'activity' && initialSpec.activity) {
        setActivity(initialSpec.activity)
      }

      if (initialSpec.action === 'cap_to_baseline_p50') {
        setUiMode('cap_baseline')
        setSliderPct(0)
        setRemoveReworkOnly(false)
      } else if (initialSpec.action === 'remove_step') {
        setUiMode('remove')
        setRemoveReworkOnly(false)
        setSliderPct(0)
      } else if (initialSpec.action === 'remove_rework_only') {
        setUiMode('remove')
        setRemoveReworkOnly(true)
        setSliderPct(0)
      } else if ((initialSpec.processing_speedup_pct ?? 0) > 0) {
        setUiMode('scale_processing')
        setSliderPct(Math.round(initialSpec.processing_speedup_pct ?? 0))
        setRemoveReworkOnly(false)
      } else {
        setUiMode('scale_wait')
        setSliderPct(Math.round(initialSpec.wait_speedup_pct ?? 0))
        setRemoveReworkOnly(false)
      }
    } else {
      setUiMode('scale_wait')
      setSliderPct(0)
      setRemoveReworkOnly(false)
    }
  }, [open, initialSpec])

  // Default target selection from live edges / activities
  useEffect(() => {
    if (
      edges.length > 0 &&
      !edges.some((e) => `${e.from_activity}|||${e.to_activity}` === transitionKey)
    ) {
      setTransitionKey(`${edges[0].from_activity}|||${edges[0].to_activity}`)
    }
  }, [edges, transitionKey])

  useEffect(() => {
    if (knownActivities.length > 0 && !knownActivities.includes(activity)) {
      setActivity(knownActivities[0])
    }
  }, [knownActivities, activity])

  // Build deterministic simulation payload from current controls
  const currentPayload = useMemo((): SimulationPayload | null => {
    if (!open || !activeDomain) return null
    const resolvedTargetType: SimulationPayload['target_type'] =
      uiMode === 'scale_processing' || uiMode === 'remove'
        ? 'activity'
        : uiMode === 'cap_baseline'
          ? 'transition'
          : targetType

    if (resolvedTargetType === 'transition') {
      const [fromAct, toAct] = transitionKey.split('|||')
      if (!toAct) return null
      return {
        action: uiMode === 'cap_baseline' ? 'cap_to_baseline_p50' : 'scale',
        target_type: 'transition',
        from_activity: fromAct || undefined,
        to_activity: toAct,
        wait_speedup_pct: uiMode === 'scale_wait' ? sliderPct : 0,
        processing_speedup_pct: 0,
      }
    }

    if (!activity) return null
    if (uiMode === 'remove') {
      return {
        action: removeReworkOnly ? 'remove_rework_only' : 'remove_step',
        target_type: 'activity',
        activity,
        wait_speedup_pct: 0,
        processing_speedup_pct: 0,
      }
    }

    return {
      action: 'scale',
      target_type: 'activity',
      activity,
      wait_speedup_pct: uiMode === 'scale_wait' ? sliderPct : 0,
      processing_speedup_pct: uiMode === 'scale_processing' ? sliderPct : 0,
    }
  }, [
    open,
    activeDomain,
    uiMode,
    targetType,
    transitionKey,
    activity,
    removeReworkOnly,
    sliderPct,
  ])

  // 250 ms debounced live POST /api/simulate replay
  useEffect(() => {
    if (!open || !currentPayload) return
    const timer = window.setTimeout(() => {
      simulate.mutate(currentPayload)
    }, 250)
    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, currentPayload, assumptionRevision])

  if (!open) return null

  const simData: SimulationData | undefined = simulate.data
  const maxBarScale = simData
    ? Math.max(
        simData.before.p90_minutes,
        simData.after.p90_ci_95?.[1] ?? simData.after.p90_minutes,
        1,
      )
    : 1

  const showMoneyValue =
    moneyGate.hasExplicitRate && simData !== undefined
  const computedHoursSaved = simData?.money_saved.annual_hours_saved ?? 0
  const effectiveCasesPerYear =
    moneyGate.casesPerYear ?? simData?.cost_assumptions.cases_per_year ?? 0
  const gatedAnnualCost =
    simData && moneyGate.hasExplicitRate
      ? (simData.delta.mean_saved_minutes / 60) *
        effectiveCasesPerYear *
        (moneyGate.explicitRatePerHour ?? simData.cost_assumptions.cost_rate_per_hour)
      : null

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-stone-950/35 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="What-If Replay Simulator"
    >
      <div
        className="h-full w-full max-w-2xl overflow-y-auto bg-bg-card p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-border pb-4">
          <div>
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="h-4 w-4 text-primary-dark" />
              <h2 className="text-base font-semibold text-text-primary">
                Case-Replay What-If Simulator
              </h2>
              {simulate.isPending ? (
                <Badge tone="amber">Simulating...</Badge>
              ) : null}
            </div>
            <p className="mt-0.5 text-xs text-text-secondary">
              250 ms debounced individual case replay with seeded 95% bootstrap confidence intervals.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close What-If Simulator"
            className="rounded-lg border border-border p-1.5 text-text-secondary hover:text-text-primary"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-5 space-y-5 text-xs">
          {/* Controls Panel */}
          <div className="space-y-4 rounded-2xl border border-border bg-bg-app/60 p-4">
            {/* Mode Switcher */}
            <div className="space-y-1.5">
              <span className="font-medium text-text-primary">
                Intervention Mode
              </span>
              <div className="grid grid-cols-3 gap-2">
                <button
                  type="button"
                  onClick={() => setUiMode('scale_wait')}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    uiMode === 'scale_wait'
                      ? 'border-primary bg-primary-light/50 text-amber-950 shadow-xs'
                      : 'border-border bg-bg-card text-text-secondary hover:text-text-primary'
                  }`}
                >
                  Scale Wait
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setTargetType('activity')
                    setUiMode('scale_processing')
                  }}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    uiMode === 'scale_processing'
                      ? 'border-teal bg-teal-light/60 text-teal shadow-xs'
                      : 'border-border bg-bg-card text-text-secondary hover:text-text-primary'
                  }`}
                >
                  Scale Processing
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setTargetType('activity')
                    setUiMode('remove')
                  }}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    uiMode === 'remove'
                      ? 'border-danger bg-danger-light/60 text-red-900 shadow-xs'
                      : 'border-border bg-bg-card text-text-secondary hover:text-text-primary'
                  }`}
                >
                  Remove Step
                </button>
              </div>
              {uiMode === 'cap_baseline' ? (
                <div className="flex items-center justify-between rounded-lg border border-teal/40 bg-teal-light/40 px-3 py-1.5 text-[11px] text-teal">
                  <span>
                    Preset active: Cap transition queue tail above baseline median down to p50.
                  </span>
                  <button
                    type="button"
                    onClick={() => setUiMode('scale_wait')}
                    className="font-semibold underline"
                  >
                    Switch to % slider
                  </button>
                </div>
              ) : null}
            </div>

            {/* Target Scope & Selector */}
            <div className="grid gap-3 sm:grid-cols-3">
              {uiMode === 'scale_wait' ? (
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-text-secondary">Scope</span>
                  <select
                    value={targetType}
                    onChange={(e) =>
                      setTargetType(
                        e.target.value as SimulationPayload['target_type'],
                      )
                    }
                    className="rounded-xl border border-border bg-bg-card px-2.5 py-2 text-xs"
                  >
                    <option value="transition">Transition Edge</option>
                    <option value="activity">Activity Step</option>
                  </select>
                </label>
              ) : (
                <div className="flex flex-col justify-end pb-2">
                  <span className="text-[11px] font-medium text-text-secondary">
                    Target Scope
                  </span>
                  <span className="font-semibold text-text-primary">
                    {uiMode === 'cap_baseline'
                      ? 'Transition Edge'
                      : 'Activity Step'}
                  </span>
                </div>
              )}

              {targetType === 'transition' &&
              (uiMode === 'scale_wait' || uiMode === 'cap_baseline') ? (
                <label className="flex flex-col gap-1 sm:col-span-2">
                  <span className="font-medium text-text-secondary">
                    Transition
                  </span>
                  <select
                    value={transitionKey}
                    onChange={(e) => setTransitionKey(e.target.value)}
                    className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                  >
                    {edges.map((ed) => {
                      const k = `${ed.from_activity}|||${ed.to_activity}`
                      return (
                        <option key={k} value={k}>
                          {ed.from_activity} → {ed.to_activity} (n={ed.frequency},
                          delay {formatMinutesCompact(ed.total_delay_minutes)})
                        </option>
                      )
                    })}
                  </select>
                </label>
              ) : (
                <label className="flex flex-col gap-1 sm:col-span-2">
                  <span className="font-medium text-text-secondary">
                    Activity
                  </span>
                  <select
                    value={activity}
                    onChange={(e) => setActivity(e.target.value)}
                    className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                  >
                    {knownActivities.map((act) => (
                      <option key={act} value={act}>
                        {act}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>

            {/* 0-100% Speedup Slider or Remove Option */}
            {uiMode === 'scale_wait' || uiMode === 'scale_processing' ? (
              <div className="space-y-2 rounded-xl border border-border bg-bg-card p-3">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-text-primary">
                    {uiMode === 'scale_wait'
                      ? 'Wait Time Reduction (%)'
                      : 'Processing Time Reduction (%)'}
                  </span>
                  <div className="flex items-center gap-2">
                    <span
                      data-testid="whatif-slider-value"
                      className="font-mono text-sm font-semibold text-primary-dark tabular-nums"
                    >
                      {sliderPct}%
                    </span>
                    {sliderPct > 0 ? (
                      <button
                        type="button"
                        onClick={() => setSliderPct(0)}
                        className="inline-flex items-center gap-1 rounded-md border border-border px-1.5 py-0.5 text-[10px] text-text-secondary hover:text-text-primary"
                      >
                        <RotateCcw className="h-2.5 w-2.5" />
                        0%
                      </button>
                    ) : null}
                  </div>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={sliderPct}
                  onChange={(e) => setSliderPct(Number(e.target.value))}
                  aria-label="Intervention reduction percentage"
                  className="w-full cursor-pointer accent-primary"
                />
                <div className="flex justify-between text-[10px] text-text-muted tabular-nums">
                  <span>0% (No change)</span>
                  <span>50%</span>
                  <span>100% (Full elimination)</span>
                </div>
              </div>
            ) : uiMode === 'remove' ? (
              <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-border bg-bg-card px-3 py-2.5 text-xs">
                <input
                  type="checkbox"
                  checked={removeReworkOnly}
                  onChange={(e) => setRemoveReworkOnly(e.target.checked)}
                  className="rounded border-border text-primary focus:ring-primary"
                />
                <span>
                  Eliminate repeat rework loops only (keep first execution of control steps)
                </span>
              </label>
            ) : null}
          </div>

          {simulate.error ? (
            <ErrorState error={simulate.error} title="Simulation replay failed" />
          ) : null}

          {!simData && simulate.isPending ? <Skeleton rows={5} /> : null}

          {simData ? (
            <div className="space-y-4">
              {/* Compliance Warning Banner when a mandatory control is removed */}
              {simData.compliance_warnings.length > 0 ? (
                <div
                  role="alert"
                  className="space-y-2 rounded-2xl border-2 border-danger/60 bg-danger-light/65 p-4 text-red-950"
                >
                  {simData.compliance_warnings.map((w, idx) => (
                    <div key={idx} className="flex items-start gap-2.5">
                      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-700" />
                      <div>
                        <div className="font-semibold">
                          {w.code}: {w.activity} ({w.control})
                        </div>
                        <p className="mt-0.5 text-xs text-red-900">
                          {w.message}
                        </p>
                        {w.cell_refs.length > 0 ? (
                          <div className="mt-1 font-mono text-[10px] text-red-800">
                            Rule refs: {w.cell_refs.join(', ')} ·{' '}
                            {w.n_affected_cases} affected cases
                          </div>
                        ) : null}
                      </div>
                    </div>
                  ))}
                </div>
              ) : null}

              {/* Epistemic + Cohort Header */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <EpistemicBadge
                  epistemicType={simData.epistemic_type}
                  n={simData.n_evaluated_complete_cases}
                />
                <span className="text-[11px] text-text-secondary tabular-nums">
                  Affected cases:{' '}
                  <strong className="text-text-primary">
                    {simData.n_affected_cases}
                  </strong>{' '}
                  / {simData.n_evaluated_complete_cases} complete (
                  {simData.n_incomplete_excluded} incomplete excluded)
                </span>
              </div>

              {/* Animated Before -> After for Mean, Median, and P90 with 95% CI Band */}
              <div className="space-y-2.5">
                <MetricBeforeAfterRow
                  label="Mean Turnaround"
                  beforeVal={simData.before.mean_minutes}
                  afterVal={simData.after.mean_minutes}
                  afterCi={simData.after.mean_ci_95}
                  savedVal={simData.delta.mean_saved_minutes}
                  savedCi={simData.delta.mean_saved_ci_95}
                  maxScale={maxBarScale}
                />
                <MetricBeforeAfterRow
                  label="Median Turnaround (p50)"
                  beforeVal={simData.before.median_minutes}
                  afterVal={simData.after.median_minutes}
                  afterCi={simData.after.median_ci_95}
                  savedVal={simData.delta.median_saved_minutes}
                  savedCi={simData.delta.median_saved_ci_95}
                  maxScale={maxBarScale}
                />
                <MetricBeforeAfterRow
                  label="Tail Turnaround (p90)"
                  beforeVal={simData.before.p90_minutes}
                  afterVal={simData.after.p90_minutes}
                  afterCi={simData.after.p90_ci_95}
                  savedVal={simData.delta.p90_saved_minutes}
                  savedCi={simData.delta.p90_saved_ci_95}
                  maxScale={maxBarScale}
                />
              </div>

              {/* Money Valuation Strictly via Editable Assumption Chip */}
              <div className="space-y-2.5 rounded-2xl border border-border bg-bg-app/60 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-text-primary">
                    Annualized Time & Assumption Valuation
                  </span>
                  <Badge tone="teal">
                    {computedHoursSaved.toFixed(1)} hrs/yr saved
                  </Badge>
                </div>

                <CostAssumptionChip
                  fallbackCasesPerYear={simData.cost_assumptions.cases_per_year}
                  onUpdated={() => setAssumptionRevision((v) => v + 1)}
                />

                {showMoneyValue && gatedAnnualCost !== null ? (
                  <div className="rounded-xl border border-border bg-bg-card p-3">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="text-lg font-light tabular-nums text-primary-dark">
                        {formatCurrency(gatedAnnualCost)} / year
                      </span>
                      <Badge tone="amber">assumption</Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-text-secondary">
                      Associated with {computedHoursSaved.toFixed(1)} hrs/yr across{' '}
                      {effectiveCasesPerYear.toLocaleString()} cases/yr under explicit rate assumption.
                    </p>
                  </div>
                ) : (
                  <div className="rounded-xl border border-dashed border-amber-400/60 bg-amber-50/60 p-3 text-[11px] text-amber-950">
                    Currency savings are hidden until an explicit hourly rate is set via the editable assumption chip above ({computedHoursSaved.toFixed(1)} hrs/yr projected).
                  </div>
                )}
              </div>

              <p className="text-[11px] italic text-text-muted">
                {simData.caveat}
              </p>

              {/* Affected Cases Evidence */}
              {simData.affected_cases_sample.length > 0 ? (
                <div className="space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[11px] font-medium text-text-secondary">
                    <Sparkles className="h-3.5 w-3.5 text-primary-dark" />
                    Top Affected Complete Cases (supporting event_ids:{' '}
                    {simData.supporting_event_ids.length})
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {simData.affected_cases_sample.map((c) => (
                      <Link
                        key={c.case_id}
                        to={`/cases?caseId=${encodeURIComponent(c.case_id)}`}
                        onClick={onClose}
                        className="rounded-lg border border-border bg-bg-card px-2 py-1 font-mono text-[10px] hover:border-primary"
                      >
                        {c.case_id} (-{c.saved_minutes.toFixed(1)}m)
                      </Link>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  )
}
