import { useEffect, useState } from 'react'
import { RotateCcw } from 'lucide-react'
import type { WeeklyTrendPoint } from '../../api/types'
import { Card } from '../ui/Card'
import { formatMinutesCompact } from '../../utils/format'

type SeriesKey = 'throughput' | 'meanWait' | 'reworkRate'

const SERIES_META: Record<
  SeriesKey,
  { label: string; color: string; unit: string }
> = {
  throughput: {
    label: 'Throughput (completed cases)',
    color: '#F59E0B',
    unit: 'cases',
  },
  meanWait: {
    label: 'Mean Wait (min)',
    color: '#0D9488',
    unit: 'min',
  },
  reworkRate: {
    label: 'Rework Rate (%)',
    color: '#F87171',
    unit: '%',
  },
}

export function PerformanceTrendsCard({
  weeklyTrends,
  epistemicType,
  isLoading,
  error,
  onRetry,
}: {
  weeklyTrends: WeeklyTrendPoint[] | undefined
  epistemicType: string | undefined
  isLoading: boolean
  error: unknown
  onRetry: () => void
}) {
  const points = weeklyTrends ?? []
  const maxIdx = Math.max(0, points.length - 1)

  const [brushStart, setBrushStart] = useState(0)
  const [brushEnd, setBrushEnd] = useState(maxIdx)
  const [hoverIdx, setHoverIdx] = useState<number | null>(null)
  const [visibleSeries, setVisibleSeries] = useState<Record<SeriesKey, boolean>>({
    throughput: true,
    meanWait: true,
    reworkRate: true,
  })

  useEffect(() => {
    setBrushStart(0)
    setBrushEnd(Math.max(0, points.length - 1))
    setHoverIdx(null)
  }, [points.length])

  const startIdx = Math.max(0, Math.min(brushStart, maxIdx))
  const endIdx = Math.max(startIdx, Math.min(brushEnd, maxIdx))
  const visible = points.slice(startIdx, endIdx + 1)

  const toggleSeries = (k: SeriesKey) => {
    setVisibleSeries((prev) => ({ ...prev, [k]: !prev[k] }))
  }

  const w = 820
  const h = 230
  const padL = 42
  const padR = 24
  const padT = 18
  const padB = 34
  const plotW = w - padL - padR
  const plotH = h - padT - padB

  const maxThroughput = Math.max(
    1,
    ...points.map((p) => p.completed_throughput),
  )
  const maxWait = Math.max(
    1,
    ...points.map((p) => p.mean_wait_minutes ?? 0),
  )
  const maxReworkPct = Math.max(
    1,
    ...points.map((p) =>
      p.rework_rate !== null && p.rework_rate !== undefined
        ? p.rework_rate * 100
        : 0,
    ),
  )

  const xForIdx = (i: number) =>
    visible.length <= 1
      ? padL + plotW / 2
      : padL + (i / (visible.length - 1)) * plotW

  const buildPolyline = (
    getter: (p: WeeklyTrendPoint) => number | null,
    seriesMax: number,
  ) =>
    visible
      .map((p, i) => {
        const val = getter(p)
        if (val === null) return null
        const y = padT + plotH - (val / Math.max(seriesMax, 1e-6)) * plotH
        return `${xForIdx(i).toFixed(1)},${y.toFixed(1)}`
      })
      .filter((s): s is string => s !== null)
      .join(' ')

  const tpLine = buildPolyline((p) => p.completed_throughput, maxThroughput)
  const waitLine = buildPolyline((p) => p.mean_wait_minutes, maxWait)
  const rwLine = buildPolyline(
    (p) =>
      p.rework_rate !== null && p.rework_rate !== undefined
        ? p.rework_rate * 100
        : null,
    maxReworkPct,
  )

  const hoveredPoint =
    hoverIdx !== null && visible[hoverIdx]
      ? visible[hoverIdx]
      : visible[visible.length - 1] ?? null
  const activeRelativeIdx =
    hoverIdx !== null && visible[hoverIdx] ? hoverIdx : visible.length - 1

  const isZoomed = startIdx > 0 || endIdx < maxIdx

  return (
    <Card
      title="Performance Trends (Weekly Throughput, Mean Wait & Rework Rate)"
      subtitle="Normalized multi-series ISO-UTC trend lines; hover for exact crosshair values, click legend to toggle, drag brush below to zoom."
      epistemicType={epistemicType}
      sampleSize={points.length}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isEmpty={points.length === 0}
      headerRight={
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {(Object.keys(SERIES_META) as SeriesKey[]).map((key) => {
            const meta = SERIES_META[key]
            const active = visibleSeries[key]
            return (
              <button
                key={key}
                type="button"
                onClick={() => toggleSeries(key)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${
                  active
                    ? 'border-border bg-bg-app font-medium text-text-primary'
                    : 'border-border/60 bg-bg-card text-text-muted opacity-55'
                }`}
              >
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: meta.color }}
                />
                {meta.label}
              </button>
            )
          })}
          {isZoomed ? (
            <button
              type="button"
              onClick={() => {
                setBrushStart(0)
                setBrushEnd(maxIdx)
              }}
              className="inline-flex items-center gap-1 rounded-full border border-border bg-bg-card px-2.5 py-1 text-[11px] text-text-primary hover:border-primary"
            >
              <RotateCcw className="h-3 w-3" /> Reset Zoom
            </button>
          ) : null}
        </div>
      }
    >
      {points.length > 0 ? (
        <div className="space-y-4">
          <div className="relative">
            <svg
              viewBox={`0 0 ${w} ${h}`}
              className="h-60 w-full"
              role="img"
              aria-label="Weekly performance trends chart"
            >
              {/* Grid lines */}
              {Array.from({ length: 4 }, (_, i) => (i + 1) / 4).map((frac) => {
                const gy = padT + plotH - frac * plotH
                return (
                  <line
                    key={frac}
                    x1={padL}
                    y1={gy}
                    x2={w - padR}
                    y2={gy}
                    stroke="#E5E3DF"
                    strokeDasharray="3 3"
                    strokeWidth={1}
                  />
                )
              })}

              <line
                x1={padL}
                y1={padT + plotH}
                x2={w - padR}
                y2={padT + plotH}
                stroke="#E5E3DF"
                strokeWidth={1}
              />

              {/* Crosshair vertical guideline */}
              {hoveredPoint && visible.length > 0 ? (
                <line
                  x1={xForIdx(activeRelativeIdx)}
                  y1={padT}
                  x2={xForIdx(activeRelativeIdx)}
                  y2={padT + plotH}
                  stroke="#78716C"
                  strokeDasharray="3 3"
                  strokeWidth={1.2}
                />
              ) : null}

              {/* Series polylines */}
              {visibleSeries.throughput && tpLine ? (
                <polyline
                  fill="none"
                  stroke={SERIES_META.throughput.color}
                  strokeWidth={2.2}
                  strokeLinejoin="round"
                  points={tpLine}
                />
              ) : null}

              {visibleSeries.meanWait && waitLine ? (
                <polyline
                  fill="none"
                  stroke={SERIES_META.meanWait.color}
                  strokeWidth={2.2}
                  strokeLinejoin="round"
                  points={waitLine}
                />
              ) : null}

              {visibleSeries.reworkRate && rwLine ? (
                <polyline
                  fill="none"
                  stroke={SERIES_META.reworkRate.color}
                  strokeWidth={2.2}
                  strokeLinejoin="round"
                  points={rwLine}
                />
              ) : null}

              {/* Hover hit targets & active dots */}
              {visible.map((p, idx) => {
                const cx = xForIdx(idx)
                const sliceW =
                  visible.length <= 1 ? plotW : plotW / visible.length
                const isActive = idx === activeRelativeIdx
                const showTick =
                  visible.length <= 10 ||
                  idx === 0 ||
                  idx === visible.length - 1 ||
                  idx % Math.ceil(visible.length / 7) === 0

                const tpY =
                  padT + plotH - (p.completed_throughput / maxThroughput) * plotH
                const wY =
                  p.mean_wait_minutes !== null
                    ? padT + plotH - (p.mean_wait_minutes / maxWait) * plotH
                    : null
                const rwY =
                  p.rework_rate !== null && p.rework_rate !== undefined
                    ? padT +
                      plotH -
                      ((p.rework_rate * 100) / maxReworkPct) * plotH
                    : null

                return (
                  <g
                    key={p.iso_week}
                    onMouseEnter={() => setHoverIdx(idx)}
                    onClick={() => setHoverIdx(idx)}
                    className="cursor-crosshair"
                  >
                    <rect
                      x={cx - sliceW / 2}
                      y={padT}
                      width={sliceW}
                      height={plotH}
                      fill="transparent"
                    />
                    {visibleSeries.throughput ? (
                      <circle
                        cx={cx}
                        cy={tpY}
                        r={isActive ? 4.5 : 2.5}
                        fill={SERIES_META.throughput.color}
                        stroke="#FFFFFF"
                        strokeWidth={1.2}
                      />
                    ) : null}
                    {visibleSeries.meanWait && wY !== null ? (
                      <circle
                        cx={cx}
                        cy={wY}
                        r={isActive ? 4.5 : 2.5}
                        fill={SERIES_META.meanWait.color}
                        stroke="#FFFFFF"
                        strokeWidth={1.2}
                      />
                    ) : null}
                    {visibleSeries.reworkRate && rwY !== null ? (
                      <circle
                        cx={cx}
                        cy={rwY}
                        r={isActive ? 4.5 : 2.5}
                        fill={SERIES_META.reworkRate.color}
                        stroke="#FFFFFF"
                        strokeWidth={1.2}
                      />
                    ) : null}

                    {showTick ? (
                      <text
                        x={cx}
                        y={h - 10}
                        textAnchor="middle"
                        className="fill-text-muted text-[9px] tabular-nums"
                      >
                        {p.iso_week.replace(/^\d{4}-/, '')}
                      </text>
                    ) : null}
                  </g>
                )
              })}
            </svg>
          </div>

          {/* Crosshair Readout Bar */}
          {hoveredPoint ? (
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-border bg-bg-app/75 p-3 text-xs sm:grid-cols-5">
              <div>
                <div className="text-[10px] text-text-muted">ISO Week</div>
                <div className="font-semibold tabular-nums text-text-primary">
                  {hoveredPoint.iso_week}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-text-muted">
                  Completed Throughput
                </div>
                <div className="font-semibold tabular-nums text-primary-dark">
                  {hoveredPoint.completed_throughput} cases
                </div>
              </div>
              <div>
                <div className="text-[10px] text-text-muted">Mean Wait</div>
                <div className="font-semibold tabular-nums text-teal">
                  {formatMinutesCompact(hoveredPoint.mean_wait_minutes)} (n=
                  {hoveredPoint.transition_count})
                </div>
              </div>
              <div>
                <div className="text-[10px] text-text-muted">Rework Rate</div>
                <div className="font-semibold tabular-nums text-danger">
                  {hoveredPoint.rework_rate !== null &&
                  hoveredPoint.rework_rate !== undefined
                    ? `${(hoveredPoint.rework_rate * 100).toFixed(1)}%`
                    : '—'}{' '}
                  ({hoveredPoint.rework_cases ?? 0})
                </div>
              </div>
              <div>
                <div className="text-[10px] text-text-muted">
                  Median Elapsed
                </div>
                <div className="font-medium tabular-nums text-text-primary">
                  {formatMinutesCompact(hoveredPoint.median_elapsed_minutes)}
                </div>
              </div>
            </div>
          ) : null}

          {/* Interactive Brush Zoom Controls */}
          {points.length > 2 ? (
            <div className="rounded-xl border border-border bg-bg-app/50 px-3.5 py-2.5 text-[11px]">
              <div className="mb-1.5 flex items-center justify-between text-text-secondary">
                <span>
                  Brush Zoom Window:{' '}
                  <strong className="font-mono text-text-primary">
                    {points[startIdx]?.iso_week}
                  </strong>{' '}
                  →{' '}
                  <strong className="font-mono text-text-primary">
                    {points[endIdx]?.iso_week}
                  </strong>
                </span>
                <span className="tabular-nums">
                  {visible.length} / {points.length} weeks
                </span>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="flex items-center gap-2">
                  <span className="w-10 text-text-muted">Start</span>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, endIdx - 1)}
                    value={startIdx}
                    onChange={(e) => setBrushStart(Number(e.target.value))}
                    className="w-full accent-primary"
                  />
                </label>
                <label className="flex items-center gap-2">
                  <span className="w-10 text-text-muted">End</span>
                  <input
                    type="range"
                    min={Math.min(maxIdx, startIdx + 1)}
                    max={maxIdx}
                    value={endIdx}
                    onChange={(e) => setBrushEnd(Number(e.target.value))}
                    className="w-full accent-primary"
                  />
                </label>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </Card>
  )
}
