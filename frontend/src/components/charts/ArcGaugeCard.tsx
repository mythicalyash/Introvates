import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Info, ArrowUpRight, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, EpistemicBadge, type BadgeTone } from '../ui/Badge'
import { ErrorState } from '../ui/ErrorState'
import { Skeleton } from '../ui/Skeleton'

export interface GaugeInfoPopover {
  formula: string
  inputs: Array<{ label: string; value: string }>
  n: number
  epistemicType: string
  evidenceTo: string
  evidenceLabel: string
  note?: string
}

export interface VisualSegment {
  label: string
  percent: number
  colorClass: string
  dotClass?: string
  detail?: string
}

export interface ComparisonRow {
  label: string
  value: number | null
  displayValue: string
  colorClass: string
}

export type KpiVisualConfig =
  | {
      kind: 'segmented_bar'
      directionLabel: string
      segments: VisualSegment[]
      targetPercent?: number | null
      targetText?: string
    }
  | {
      kind: 'comparison_bars'
      directionLabel: string
      rows: ComparisonRow[]
    }
  | {
      kind: 'split_bar'
      directionLabel: string
      segments: VisualSegment[]
    }

export interface KpiStatusPill {
  label: string
  tone: BadgeTone
}

function useAnimatedValue(
  target: number | null,
  enabled: boolean,
): number | null {
  const [display, setDisplay] = useState<number | null>(target)
  const prevRef = useRef<number>(0)

  useEffect(() => {
    if (target === null || Number.isNaN(target)) {
      setDisplay(null)
      return
    }
    if (!enabled) {
      setDisplay(target)
      prevRef.current = target
      return
    }

    const startVal = 0
    const durationMs = 650
    let rafId = 0
    const t0 = performance.now()

    const tick = (now: number) => {
      const progress = Math.min(1, (now - t0) / durationMs)
      const eased = 1 - Math.pow(1 - progress, 3)
      const current = startVal + (target - startVal) * eased
      setDisplay(current)
      if (progress < 1) {
        rafId = requestAnimationFrame(tick)
      } else {
        prevRef.current = target
      }
    }

    rafId = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(rafId)
  }, [target, enabled])

  return display
}

function clampPercent(pct: number): number {
  return Math.max(0, Math.min(100, pct))
}

function SegmentedBarVisual({
  directionLabel,
  segments,
  targetPercent,
  targetText,
  ariaLabel,
}: {
  directionLabel: string
  segments: VisualSegment[]
  targetPercent?: number | null
  targetText?: string
  ariaLabel: string
}) {
  const hasTarget =
    targetPercent !== null &&
    targetPercent !== undefined &&
    Number.isFinite(targetPercent)
  // Keep 0% and 100% baseline markers inside the visible track instead of clipping edges.
  const pinPos = hasTarget ? Math.min(99.2, Math.max(0.8, targetPercent)) : 0

  return (
    <div className="mt-3 space-y-2">
      <div className="flex items-center justify-between gap-2 text-[11px] text-text-secondary">
        <span>{directionLabel}</span>
        {targetText ? (
          <span className="font-medium text-text-primary tabular-nums">
            {targetText}
          </span>
        ) : null}
      </div>

      <div
        className="relative py-1"
        role="img"
        aria-label={ariaLabel}
      >
        <div className="flex h-3 w-full overflow-hidden rounded-full bg-stone-100 ring-1 ring-inset ring-stone-200/80">
          {segments.map((seg) => {
            const widthPct = clampPercent(seg.percent)
            if (widthPct <= 0) return null
            return (
              <div
                key={seg.label}
                style={{ width: `${widthPct}%` }}
                className={`h-full transition-all duration-300 ${seg.colorClass}`}
                title={`${seg.label}: ${widthPct.toFixed(1)}%${seg.detail ? ` (${seg.detail})` : ''}`}
              />
            )
          })}
        </div>

        {hasTarget ? (
          <div
            style={{ left: `${pinPos}%` }}
            title={targetText ?? 'Baseline'}
            className="pointer-events-none absolute top-0 h-5 w-0.5 -translate-x-1/2 rounded-full bg-stone-900 shadow-xs"
          />
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-text-secondary tabular-nums">
        {segments.map((seg) => (
          <span key={seg.label} className="inline-flex items-center gap-1.5">
            <span
              className={`h-2 w-2 shrink-0 rounded-full ${seg.dotClass ?? seg.colorClass}`}
            />
            <span>
              {seg.detail ? `${seg.detail} ${seg.label}` : seg.label}
            </span>
          </span>
        ))}
      </div>
    </div>
  )
}

function ComparisonBarsVisual({
  directionLabel,
  rows,
  ariaLabel,
}: {
  directionLabel: string
  rows: ComparisonRow[]
  ariaLabel: string
}) {
  const maxVal =
    rows.reduce(
      (acc, r) => (r.value !== null && r.value > acc ? r.value : acc),
      0,
    ) || 1

  return (
    <div className="mt-3 space-y-2" role="img" aria-label={ariaLabel}>
      <div className="text-[11px] text-text-secondary">{directionLabel}</div>
      <div className="space-y-1.5">
        {rows.map((row) => {
          const rawRatio =
            row.value !== null && row.value > 0
              ? clampPercent((row.value / maxVal) * 100)
              : 0
          return (
            <div key={row.label} className="flex items-center gap-2 text-[11px]">
              <span className="w-20 shrink-0 truncate font-medium text-text-secondary">
                {row.label}
              </span>
              <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-stone-100">
                {row.value !== null && row.value > 0 ? (
                  <div
                    style={{ width: `${rawRatio}%` }}
                    className={`h-full min-w-[6px] rounded-full transition-all duration-300 ${row.colorClass}`}
                  />
                ) : null}
              </div>
              <span className="w-24 shrink-0 text-right font-medium tabular-nums text-text-primary">
                {row.displayValue}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function SplitBarVisual({
  directionLabel,
  segments,
  ariaLabel,
}: {
  directionLabel: string
  segments: VisualSegment[]
  ariaLabel: string
}) {
  return (
    <div className="mt-3 space-y-2" role="img" aria-label={ariaLabel}>
      <div className="text-[11px] text-text-secondary">{directionLabel}</div>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-stone-100 ring-1 ring-inset ring-stone-200/80">
        {segments.map((seg) => {
          const widthPct = clampPercent(seg.percent)
          if (widthPct <= 0) return null
          return (
            <div
              key={seg.label}
              style={{ width: `${widthPct}%` }}
              className={`h-full transition-all duration-300 ${seg.colorClass}`}
              title={`${seg.label}: ${widthPct.toFixed(1)}%`}
            />
          )
        })}
      </div>
      <div className="grid grid-cols-2 gap-2 text-[11px] tabular-nums">
        {segments.map((seg) => (
          <div
            key={seg.label}
            className="flex items-center justify-between gap-1 rounded-lg bg-bg-app/80 px-2 py-1"
          >
            <span className="inline-flex min-w-0 items-center gap-1.5 text-text-secondary">
              <span
                className={`h-2 w-2 shrink-0 rounded-full ${seg.dotClass ?? seg.colorClass}`}
              />
              <span className="truncate">{seg.label}</span>
            </span>
            <span className="shrink-0 font-semibold text-text-primary">
              {seg.detail ?? `${clampPercent(seg.percent).toFixed(1)}%`}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export interface ArcGaugeCardProps {
  title: string
  value: number | null
  min: number
  max: number
  unit: string
  formatValue: (v: number) => string
  invertZones?: boolean
  targetRatio?: number | null
  targetLabel?: string
  animatedCountUp?: boolean
  subValue?: string | null
  statusPill?: KpiStatusPill | null
  visual?: KpiVisualConfig
  chip?: ReactNode
  secondaryText?: ReactNode
  info: GaugeInfoPopover
  isLoading?: boolean
  error?: unknown
  onRetry?: () => void
}

/**
 * Easy-to-read KPI summary card with plain-language direction cues,
 * horizontal breakdown/comparison bars, sample size context, and evidence popover.
 */
export function ArcGaugeCard({
  title,
  value,
  min,
  max,
  unit,
  formatValue,
  invertZones = false,
  targetRatio = null,
  targetLabel,
  animatedCountUp = false,
  subValue,
  statusPill,
  visual,
  chip,
  secondaryText,
  info,
  isLoading = false,
  error,
  onRetry,
}: ArcGaugeCardProps) {
  const [infoOpen, setInfoOpen] = useState(false)
  const cardRef = useRef<HTMLDivElement | null>(null)
  const animated = useAnimatedValue(value, animatedCountUp)

  useEffect(() => {
    if (!infoOpen) return
    const onDocClick = (e: MouseEvent) => {
      if (cardRef.current && !cardRef.current.contains(e.target as Node)) {
        setInfoOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [infoOpen])

  const span = max - min
  const clampedRatio =
    value !== null && span > 0
      ? Math.max(0, Math.min(1, (value - min) / span))
      : 0

  const renderedVal =
    animated !== null ? formatValue(animated) : 'Unset'

  const ariaSummary = `${title}: ${renderedVal}${unit && value !== null ? ` ${unit}` : ''}`

  const fallbackBarColor = invertZones ? 'bg-primary' : 'bg-teal'
  const fallbackTargetPct =
    targetRatio !== null && targetRatio >= 0 && targetRatio <= 1
      ? targetRatio * 100
      : null

  return (
    <section
      ref={cardRef}
      className="relative flex flex-col justify-between rounded-2xl border border-border bg-bg-card p-5 shadow-[0_1px_2px_rgba(28,25,23,0.04)]"
    >
      <div>
        <header className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-xs font-semibold tracking-tight text-text-primary">
              {title}
            </h2>
            {chip || statusPill ? (
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                {chip}
                {statusPill ? (
                  <Badge tone={statusPill.tone}>{statusPill.label}</Badge>
                ) : null}
              </div>
            ) : null}
          </div>

          <button
            type="button"
            onClick={() => setInfoOpen((prev) => !prev)}
            aria-label={`Inspect formula and evidence for ${title}`}
            aria-expanded={infoOpen}
            className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-border bg-bg-app text-text-secondary transition hover:border-primary hover:text-text-primary"
          >
            <Info className="h-3.5 w-3.5" />
          </button>
        </header>

        {isLoading ? (
          <div className="mt-4">
            <Skeleton rows={3} compact />
          </div>
        ) : error ? (
          <div className="mt-4">
            <ErrorState error={error} onRetry={onRetry} />
          </div>
        ) : (
          <div className="mt-4">
            <div className="flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5">
              <span
                data-testid={`gauge-value-${title}`}
                className="text-3xl font-semibold tracking-tight tabular-nums text-text-primary"
              >
                {renderedVal}
              </span>
              {unit && value !== null ? (
                <span className="text-xs font-medium text-text-secondary">
                  {unit}
                </span>
              ) : null}
              {subValue && value !== null ? (
                <span className="text-xs font-medium tabular-nums text-text-muted">
                  {subValue}
                </span>
              ) : null}
            </div>

            {visual?.kind === 'segmented_bar' ? (
              <SegmentedBarVisual
                directionLabel={visual.directionLabel}
                segments={visual.segments}
                targetPercent={visual.targetPercent}
                targetText={visual.targetText}
                ariaLabel={ariaSummary}
              />
            ) : visual?.kind === 'comparison_bars' ? (
              <ComparisonBarsVisual
                directionLabel={visual.directionLabel}
                rows={visual.rows}
                ariaLabel={ariaSummary}
              />
            ) : visual?.kind === 'split_bar' ? (
              <SplitBarVisual
                directionLabel={visual.directionLabel}
                segments={visual.segments}
                ariaLabel={ariaSummary}
              />
            ) : (
              <SegmentedBarVisual
                directionLabel={invertZones ? 'Lower is better' : 'Higher is better'}
                segments={[
                  {
                    label: title,
                    percent: clampedRatio * 100,
                    colorClass: fallbackBarColor,
                  },
                ]}
                targetPercent={fallbackTargetPct}
                targetText={targetLabel}
                ariaLabel={ariaSummary}
              />
            )}
          </div>
        )}
      </div>

      {!isLoading && !error && secondaryText ? (
        <div className="mt-3 border-t border-border/70 pt-2.5 text-[11px] text-text-secondary tabular-nums">
          {secondaryText}
        </div>
      ) : null}

      {infoOpen ? (
        <div
          role="dialog"
          aria-label={`${title} formula and evidence`}
          className="absolute right-3 top-12 z-40 w-80 rounded-2xl border border-border bg-bg-card p-4 text-xs shadow-xl"
        >
          <div className="flex items-start justify-between gap-2 border-b border-border pb-2">
            <div>
              <div className="font-semibold text-text-primary">{title}</div>
              <div className="mt-1">
                <EpistemicBadge epistemicType={info.epistemicType} n={info.n} />
              </div>
            </div>
            <button
              type="button"
              onClick={() => setInfoOpen(false)}
              className="rounded p-1 text-text-muted hover:text-text-primary"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="mt-3 space-y-2.5">
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wide text-text-muted">
                Formula
              </div>
              <div className="mt-0.5 rounded-lg bg-bg-app px-2.5 py-1.5 font-mono text-[11px] text-text-primary">
                {info.formula}
              </div>
            </div>

            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wide text-text-muted">
                Observed Inputs (n={info.n.toLocaleString()})
              </div>
              <dl className="mt-1 space-y-1 rounded-lg border border-border bg-bg-app/50 p-2 text-[11px]">
                {info.inputs.map((inp) => (
                  <div key={inp.label} className="flex justify-between gap-2">
                    <dt className="text-text-secondary">{inp.label}</dt>
                    <dd className="font-mono font-medium text-text-primary tabular-nums">
                      {inp.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>

            {info.note ? (
              <p className="text-[11px] text-text-secondary">{info.note}</p>
            ) : null}

            <Link
              to={info.evidenceTo}
              onClick={() => setInfoOpen(false)}
              className="inline-flex items-center gap-1 font-medium text-primary-dark hover:underline"
            >
              {info.evidenceLabel}
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      ) : null}
    </section>
  )
}
