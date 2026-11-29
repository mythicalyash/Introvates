import { ArrowRight, Flame } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { BottleneckEntry } from '../../api/types'
import { Card } from '../ui/Card'
import { formatMinutes, formatMinutesCompact } from '../../utils/format'

export function BottleneckStripCard({
  bottlenecks,
  epistemicType,
  isLoading,
  error,
  onRetry,
}: {
  bottlenecks: BottleneckEntry[] | undefined
  epistemicType: string | undefined
  isLoading: boolean
  error: unknown
  onRetry: () => void
}) {
  const top3 = bottlenecks?.slice(0, 3) ?? []

  return (
    <Card
      title="Top-3 Transition Bottlenecks"
      subtitle="Ranked by total delay (frequency × mean wait); click any card to inspect that transition inside Process Map."
      epistemicType={epistemicType}
      sampleSize={top3.length}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isEmpty={top3.length === 0}
      headerRight={
        <Link
          to="/process-map"
          className="inline-flex items-center gap-1 text-xs font-medium text-primary-dark hover:underline"
        >
          Full Process Map <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      }
    >
      <div className="grid gap-4 md:grid-cols-3">
        {top3.map((b) => (
          <div
            key={`${b.rank}-${b.from_activity}-${b.to_activity}`}
            className="flex flex-col justify-between rounded-2xl border border-border bg-bg-app/60 p-4 text-xs transition hover:border-primary/60"
          >
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-semibold text-text-primary">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-primary/20 text-[10px] font-bold text-stone-950">
                    #{b.rank}
                  </span>
                  <Flame className="h-3.5 w-3.5 text-primary-dark" />
                </span>
                <span className="font-semibold tabular-nums text-primary-dark">
                  {formatMinutes(b.total_delay_minutes)}
                </span>
              </div>

              <Link
                to={`/process-map?from=${encodeURIComponent(b.from_activity)}&to=${encodeURIComponent(b.to_activity)}`}
                className="mt-2.5 block font-semibold text-text-primary hover:text-primary-dark hover:underline"
              >
                {b.from_activity} → {b.to_activity}
              </Link>

              <div className="mt-1.5 text-[11px] text-text-secondary tabular-nums">
                n={b.frequency} transitions · mean{' '}
                {formatMinutesCompact(b.mean_wait_minutes)} · p90{' '}
                {formatMinutesCompact(b.p90_wait_minutes)}
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-2.5">
              <div className="flex flex-wrap gap-1">
                {b.example_case_ids.slice(0, 3).map((cid) => (
                  <Link
                    key={cid}
                    to={`/cases?caseId=${encodeURIComponent(cid)}`}
                    className="rounded bg-bg-card px-1.5 py-0.5 font-mono text-[10px] ring-1 ring-border hover:ring-primary"
                  >
                    {cid}
                  </Link>
                ))}
              </div>
              <Link
                to={`/process-map?from=${encodeURIComponent(b.from_activity)}&to=${encodeURIComponent(b.to_activity)}`}
                className="inline-flex items-center gap-1 font-medium text-primary-dark hover:underline"
              >
                Map <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          </div>
        ))}
      </div>
    </Card>
  )
}
