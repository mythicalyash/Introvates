import { useState } from 'react'
import type { HeatmapCell, VolumeHeatmapData } from '../../api/types'
import { Card } from '../ui/Card'
import { formatMinutesCompact } from '../../utils/format'

export function VolumeWaitHeatmapCard({
  heatmap,
  metric,
  onMetricChange,
  isLoading,
  error,
  onRetry,
}: {
  heatmap: VolumeHeatmapData | undefined
  metric: 'case_starts' | 'avg_wait'
  onMetricChange: (next: 'case_starts' | 'avg_wait') => void
  isLoading: boolean
  error: unknown
  onRetry: () => void
}) {
  const [hoveredCell, setHoveredCell] = useState<
    (HeatmapCell & {
      case_start_count?: number
      avg_wait_minutes?: number | null
      wait_interval_count?: number
    }) | null
  >(null)

  const maxWait = heatmap?.max_avg_wait_minutes ?? null
  const maxStarts = heatmap?.max_cell_count ?? 0

  return (
    <Card
      title="Weekday × Hour Activity Pattern"
      subtitle="Canonical UTC bucket density: toggle case-start arrivals vs inter-step average wait minutes."
      epistemicType={heatmap?.epistemic_type}
      sampleSize={heatmap?.total_count}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isEmpty={!heatmap || heatmap.rows.length === 0 || heatmap.cols.length === 0}
      headerRight={
        <div
          role="group"
          aria-label="Heatmap metric toggle"
          className="flex rounded-lg border border-border bg-bg-app p-0.5 text-[11px]"
        >
          <button
            type="button"
            onClick={() => onMetricChange('case_starts')}
            className={`rounded-md px-2.5 py-1 transition ${
              metric === 'case_starts'
                ? 'bg-bg-card font-medium text-text-primary shadow-xs'
                : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            Case Starts
          </button>
          <button
            type="button"
            onClick={() => onMetricChange('avg_wait')}
            className={`rounded-md px-2.5 py-1 transition ${
              metric === 'avg_wait'
                ? 'bg-bg-card font-medium text-text-primary shadow-xs'
                : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            Avg Wait (m)
          </button>
        </div>
      }
    >
      {heatmap ? (
        <div className="space-y-3">
          <div className="overflow-x-auto">
            <div className="inline-block min-w-full space-y-1 text-[10px]">
              <div
                className="grid items-center gap-0.5"
                style={{
                  gridTemplateColumns: `36px repeat(${heatmap.cols.length}, minmax(13px, 1fr))`,
                }}
              >
                <div className="text-[9px] font-mono text-text-muted">UTC</div>
                {heatmap.cols.map((col, idx) => (
                  <div
                    key={col}
                    className="text-center font-mono text-[9px] text-text-muted tabular-nums"
                  >
                    {idx % 3 === 0 ? col : ''}
                  </div>
                ))}
              </div>

              {heatmap.rows.map((rowLabel, rIdx) => {
                const rowCells = heatmap.cells.filter(
                  (cell) => cell.row_index === rIdx,
                )
                return (
                  <div
                    key={rowLabel}
                    className="grid items-center gap-0.5"
                    style={{
                      gridTemplateColumns: `36px repeat(${heatmap.cols.length}, minmax(13px, 1fr))`,
                    }}
                  >
                    <div className="pr-1 text-[11px] font-medium text-text-primary">
                      {rowLabel}
                    </div>
                    {rowCells.map((cell) => {
                      const ext = cell as HeatmapCell & {
                        case_start_count?: number
                        avg_wait_minutes?: number | null
                        wait_interval_count?: number
                      }
                      const rawVal =
                        metric === 'avg_wait'
                          ? (ext.avg_wait_minutes ?? 0)
                          : (ext.case_start_count ?? cell.count)
                      const denom =
                        metric === 'avg_wait' ? (maxWait ?? 0) : maxStarts
                      const intensity =
                        denom > 0 ? Math.min(1, rawVal / denom) : 0
                      const hasValue =
                        metric === 'avg_wait'
                          ? ext.avg_wait_minutes !== null &&
                            ext.avg_wait_minutes !== undefined &&
                            (ext.wait_interval_count ?? 0) > 0
                          : rawVal > 0

                      const bg = !hasValue
                        ? '#FAF9F7'
                        : metric === 'avg_wait'
                          ? `rgba(13, 148, 136, ${(0.18 + intensity * 0.82).toFixed(2)})`
                          : `rgba(245, 158, 11, ${(0.2 + intensity * 0.8).toFixed(2)})`

                      const isActive =
                        hoveredCell?.row === cell.row &&
                        hoveredCell?.col === cell.col

                      return (
                        <div
                          key={`${cell.row}-${cell.col}`}
                          onMouseEnter={() => setHoveredCell(ext)}
                          onClick={() => setHoveredCell(ext)}
                          style={{ backgroundColor: bg }}
                          className={`h-5 cursor-pointer rounded-[3px] border transition ${
                            isActive
                              ? 'border-text-primary ring-1 ring-text-primary'
                              : 'border-border/50'
                          }`}
                        />
                      )
                    })}
                  </div>
                )
              })}
            </div>
          </div>

          <div className="min-h-11 rounded-xl border border-border bg-bg-app/75 px-3 py-2 text-xs">
            {hoveredCell ? (
              <div className="flex flex-wrap items-center justify-between gap-2 tabular-nums">
                <span className="font-semibold text-text-primary">
                  {hoveredCell.row} {hoveredCell.col}:00 UTC
                </span>
                <div className="flex flex-wrap items-center gap-3 text-[11px] text-text-secondary">
                  <span>
                    Case starts:{' '}
                    <strong className="text-primary-dark">
                      {hoveredCell.case_start_count ?? hoveredCell.count}
                    </strong>
                  </span>
                  <span>
                    Avg wait:{' '}
                    <strong className="text-teal">
                      {formatMinutesCompact(hoveredCell.avg_wait_minutes)}
                    </strong>{' '}
                    (n={hoveredCell.wait_interval_count ?? 0} waits)
                  </span>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-between text-[11px] text-text-secondary">
                <span>Hover any weekday × hour cell to inspect exact case starts and wait count.</span>
                <span className="tabular-nums">
                  Total n={heatmap.total_count.toLocaleString()}
                </span>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </Card>
  )
}
