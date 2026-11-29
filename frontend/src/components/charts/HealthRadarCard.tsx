import { useState } from 'react'
import type { HealthRadarData } from '../../api/types'
import { Badge, EpistemicBadge } from '../ui/Badge'
import { Card } from '../ui/Card'

export function HealthRadarCard({
  radar,
  isLoading,
  error,
  onRetry,
}: {
  radar: HealthRadarData | undefined
  isLoading: boolean
  error: unknown
  onRetry: () => void
}) {
  const [hoveredKey, setHoveredKey] = useState<string | null>(null)

  const dimensions = radar?.dimensions ?? []
  const count = dimensions.length
  const activeDim =
    dimensions.find((d) => d.key === hoveredKey) ?? dimensions[0] ?? null

  const size = 290
  const center = size / 2
  const radius = 92
  const ringSteps = Array.from({ length: 4 }, (_, idx) => (idx + 1) / 4)

  const vertexPoint = (idx: number, scale: number) => {
    const angle = -Math.PI / 2 + (idx * 2 * Math.PI) / Math.max(count, 1)
    return {
      x: center + Math.cos(angle) * radius * scale,
      y: center + Math.sin(angle) * radius * scale,
      labelX: center + Math.cos(angle) * (radius + 28),
      labelY: center + Math.sin(angle) * (radius + 28),
    }
  }

  const buildPoly = (field: 'value' | 'baseline_value') =>
    dimensions
      .map((d, idx) => {
        const raw = field === 'baseline_value' ? d.baseline_value : d.value
        const ratio =
          raw !== null && raw !== undefined
            ? Math.max(0, Math.min(1, raw / 100))
            : 0
        const pt = vertexPoint(idx, ratio)
        return `${pt.x.toFixed(1)},${pt.y.toFixed(1)}`
      })
      .join(' ')

  const currentPoly = buildPoly('value')
  const baselinePoly = buildPoly('baseline_value')
  const baselineOverall = radar?.baseline_overall_score

  return (
    <Card
      title="Process Health Radar"
      subtitle="6 dimensions comparing observed performance (amber) against the domain baseline cohort (dashed teal); hover axes for formula."
      epistemicType={radar?.epistemic_type}
      sampleSize={dimensions[0]?.n}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isEmpty={dimensions.length === 0}
      headerRight={
        radar?.overall_score !== null && radar?.overall_score !== undefined ? (
          <div className="flex items-center gap-1.5">
            {baselineOverall !== null && baselineOverall !== undefined ? (
              <Badge tone="teal">
                Base {baselineOverall.toFixed(1)}
              </Badge>
            ) : null}
            <Badge tone="amber">
              Current {radar.overall_score.toFixed(1)}
            </Badge>
          </div>
        ) : null
      }
    >
      {radar ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-center gap-4 text-[11px] text-text-secondary">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-xs border border-primary bg-primary/35" />
              Current Cohort
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-4 border-t-2 border-dashed border-teal" />
              Baseline Cohort
            </span>
          </div>

          <svg
            viewBox={`0 0 ${size} ${size}`}
            className="mx-auto h-64 w-full max-w-[310px]"
            role="img"
            aria-label="Process health radar comparing baseline vs current polygons across 6 dimensions"
          >
            {ringSteps.map((step) => {
              const pts = dimensions
                .map((_, idx) => {
                  const pt = vertexPoint(idx, step)
                  return `${pt.x.toFixed(1)},${pt.y.toFixed(1)}`
                })
                .join(' ')
              return (
                <polygon
                  key={step}
                  points={pts}
                  fill="none"
                  stroke="#E5E3DF"
                  strokeWidth={1}
                />
              )
            })}

            {dimensions.map((d, idx) => {
              const outer = vertexPoint(idx, 1)
              return (
                <line
                  key={`${d.key}-axis`}
                  x1={center}
                  y1={center}
                  x2={outer.x}
                  y2={outer.y}
                  stroke="#E5E3DF"
                  strokeWidth={1}
                />
              )
            })}

            {baselinePoly ? (
              <polygon
                points={baselinePoly}
                fill="rgba(13, 148, 136, 0.08)"
                stroke="#0D9488"
                strokeWidth={1.75}
                strokeDasharray="5 3"
              />
            ) : null}

            {currentPoly ? (
              <polygon
                points={currentPoly}
                fill="rgba(245, 158, 11, 0.24)"
                stroke="#F59E0B"
                strokeWidth={2}
              />
            ) : null}

            {dimensions.map((d, idx) => {
              const outer = vertexPoint(idx, 1)
              const ratio =
                d.value !== null && d.value !== undefined
                  ? Math.max(0, Math.min(1, d.value / 100))
                  : 0
              const dot = vertexPoint(idx, ratio)
              const isSelected = activeDim?.key === d.key
              const shortLabel =
                d.label.length > 16 ? `${d.label.slice(0, 15)}…` : d.label

              return (
                <g
                  key={d.key}
                  className="cursor-pointer"
                  onMouseEnter={() => setHoveredKey(d.key)}
                  onFocus={() => setHoveredKey(d.key)}
                  onClick={() => setHoveredKey(d.key)}
                  tabIndex={0}
                >
                  <circle
                    cx={dot.x}
                    cy={dot.y}
                    r={isSelected ? 5.5 : 4}
                    fill={isSelected ? '#D97706' : '#F59E0B'}
                    stroke="#FFFFFF"
                    strokeWidth={1.5}
                  />
                  <text
                    x={outer.labelX}
                    y={outer.labelY}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    className={`text-[9px] ${
                      isSelected
                        ? 'fill-text-primary font-semibold'
                        : 'fill-text-secondary'
                    }`}
                  >
                    {shortLabel}
                  </text>
                </g>
              )
            })}
          </svg>

          {activeDim ? (
            <div className="rounded-xl border border-border bg-bg-app/75 p-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-text-primary">
                  {activeDim.label}
                </span>
                <div className="flex items-center gap-2 tabular-nums">
                  {activeDim.baseline_value !== null &&
                  activeDim.baseline_value !== undefined ? (
                    <span className="text-[11px] text-teal">
                      Base: {activeDim.baseline_value.toFixed(1)}
                    </span>
                  ) : null}
                  <span className="font-semibold text-primary-dark">
                    Cur:{' '}
                    {activeDim.value !== null && activeDim.value !== undefined
                      ? `${activeDim.value.toFixed(1)} / 100`
                      : '—'}
                  </span>
                  <EpistemicBadge
                    epistemicType={activeDim.epistemic_type}
                    n={activeDim.n}
                  />
                </div>
              </div>
              <div className="mt-1.5 rounded bg-bg-card px-2 py-1 font-mono text-[10px] text-text-primary">
                {activeDim.formula}
              </div>
              <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-text-secondary tabular-nums">
                {Object.entries(activeDim.inputs).map(([k, v]) => (
                  <span key={k}>
                    {k}:{' '}
                    <strong className="font-mono text-text-primary">
                      {v === null || v === undefined ? '—' : String(v)}
                    </strong>
                  </span>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </Card>
  )
}
