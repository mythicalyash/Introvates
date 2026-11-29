import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Info, ArrowUpRight, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { EpistemicBadge } from '../ui/Badge'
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

function polarToCartesian(cx: number, cy: number, r: number, angleDeg: number) {
  const rad = (angleDeg * Math.PI) / 180
  return {
    x: cx + r * Math.cos(rad),
    y: cy - r * Math.sin(rad),
  }
}

function describeArc(
  cx: number,
  cy: number,
  r: number,
  startAngleDeg: number,
  endAngleDeg: number,
) {
  const start = polarToCartesian(cx, cy, r, startAngleDeg)
  const end = polarToCartesian(cx, cy, r, endAngleDeg)
  const largeArcFlag = Math.abs(startAngleDeg - endAngleDeg) > 180 ? 1 : 0
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArcFlag} 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`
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
  chip?: ReactNode
  secondaryText?: ReactNode
  info: GaugeInfoPopover
  isLoading?: boolean
  error?: unknown
  onRetry?: () => void
}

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

  // 180 deg = left, 90 deg = top, 0 deg = right
  const cx = 110
  const cy = 96
  const r = 74
  const needleAngleDeg = 180 - clampedRatio * 180
  const needleTip = polarToCartesian(cx, cy, r - 6, needleAngleDeg)
  const needleLeft = polarToCartesian(cx, cy, 5, needleAngleDeg + 90)
  const needleRight = polarToCartesian(cx, cy, 5, needleAngleDeg - 90)

  const zoneSplitA = targetRatio !== null && targetRatio > 0 && targetRatio < 1 ? targetRatio : 1 / 3
  const zoneSplitB =
    targetRatio !== null && targetRatio > 0 && targetRatio < 1
      ? Math.min(0.95, targetRatio + (1 - targetRatio) * 0.5)
      : 2 / 3

  const segColors = invertZones
    ? { left: '#0D9488', mid: '#F59E0B', right: '#F87171' }
    : { left: '#F87171', mid: '#F59E0B', right: '#0D9488' }

  const angSplitA = 180 - zoneSplitA * 180
  const angSplitB = 180 - zoneSplitB * 180

  const targetPtOuter =
    targetRatio !== null && targetRatio >= 0 && targetRatio <= 1
      ? polarToCartesian(cx, cy, r + 9, 180 - targetRatio * 180)
      : null
  const targetPtInner =
    targetRatio !== null && targetRatio >= 0 && targetRatio <= 1
      ? polarToCartesian(cx, cy, r - 9, 180 - targetRatio * 180)
      : null

  const renderedVal =
    animated !== null ? formatValue(animated) : 'Unset'

  return (
    <section
      ref={cardRef}
      className="relative flex flex-col justify-between rounded-2xl border border-border bg-bg-card p-5 shadow-[0_1px_2px_rgba(28,25,23,0.04)]"
    >
      <header className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="text-xs font-semibold tracking-tight text-text-primary">
            {title}
          </h2>
          {chip ? <div className="mt-1">{chip}</div> : null}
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
        <div className="mt-3">
          <Skeleton rows={3} compact />
        </div>
      ) : error ? (
        <div className="mt-3">
          <ErrorState error={error} onRetry={onRetry} />
        </div>
      ) : (
        <div className="mt-1 flex flex-col items-center">
          <svg
            viewBox="0 0 220 112"
            className="h-28 w-full max-w-[220px] overflow-visible"
            role="img"
            aria-label={`${title}: ${renderedVal} ${unit}`}
          >
            {/* Track background */}
            <path
              d={describeArc(cx, cy, r, 180, 0)}
              fill="none"
              stroke="#E5E3DF"
              strokeWidth={12}
              strokeLinecap="round"
            />
            {/* Zone 1 */}
            <path
              d={describeArc(cx, cy, r, 180, angSplitA)}
              fill="none"
              stroke={segColors.left}
              strokeWidth={10}
              strokeLinecap="butt"
              opacity={0.88}
            />
            {/* Zone 2 */}
            <path
              d={describeArc(cx, cy, r, angSplitA, angSplitB)}
              fill="none"
              stroke={segColors.mid}
              strokeWidth={10}
              strokeLinecap="butt"
              opacity={0.88}
            />
            {/* Zone 3 */}
            <path
              d={describeArc(cx, cy, r, angSplitB, 0)}
              fill="none"
              stroke={segColors.right}
              strokeWidth={10}
              strokeLinecap="butt"
              opacity={0.88}
            />

            {/* Optional Target Tick */}
            {targetPtInner && targetPtOuter ? (
              <g>
                <title>{targetLabel ?? 'Target'}</title>
                <line
                  x1={targetPtInner.x}
                  y1={targetPtInner.y}
                  x2={targetPtOuter.x}
                  y2={targetPtOuter.y}
                  stroke="#1C1917"
                  strokeWidth={2.2}
                />
              </g>
            ) : null}

            {/* Needle */}
            {value !== null ? (
              <g>
                <polygon
                  points={`${needleLeft.x.toFixed(1)},${needleLeft.y.toFixed(1)} ${needleTip.x.toFixed(1)},${needleTip.y.toFixed(1)} ${needleRight.x.toFixed(1)},${needleRight.y.toFixed(1)}`}
                  fill="#1C1917"
                />
                <circle cx={cx} cy={cy} r={6} fill="#1C1917" />
                <circle cx={cx} cy={cy} r={2.5} fill="#FFFFFF" />
              </g>
            ) : null}
          </svg>

          <div className="-mt-1 flex items-baseline gap-1.5">
            <span
              data-testid={`gauge-value-${title}`}
              className="text-2xl font-light tracking-tight tabular-nums text-text-primary"
            >
              {renderedVal}
            </span>
            {unit && value !== null ? (
              <span className="text-xs font-medium text-text-secondary">
                {unit}
              </span>
            ) : null}
          </div>

          {secondaryText ? (
            <div className="mt-1.5 text-center text-[11px] text-text-secondary tabular-nums">
              {secondaryText}
            </div>
          ) : null}
        </div>
      )}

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
