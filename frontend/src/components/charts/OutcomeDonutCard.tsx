import { Link } from 'react-router-dom'
import type { KpisData } from '../../api/types'
import { Card } from '../ui/Card'
import { formatPercent } from '../../utils/format'

interface DonutSegment {
  key: string
  label: string
  count: number
  color: string
  to: string
}

export function OutcomeDonutCard({
  conformanceSummary,
  isLoading,
  error,
  onRetry,
}: {
  conformanceSummary: KpisData['conformance_summary'] | undefined
  isLoading: boolean
  error: unknown
  onRetry: () => void
}) {
  const segments: DonutSegment[] = conformanceSummary
    ? [
        {
          key: 'STANDARD',
          label: 'Standard SOP',
          count: conformanceSummary.standard_count,
          color: '#0D9488',
          to: '/cases?conformance=STANDARD',
        },
        {
          key: 'AUTHORIZED_ALTERNATIVE',
          label: 'Authorized Alt',
          count: conformanceSummary.authorized_alternative_count,
          color: '#F59E0B',
          to: '/cases?conformance=AUTHORIZED_ALTERNATIVE',
        },
        {
          key: 'DEVIATING',
          label: 'Deviating',
          count: conformanceSummary.deviating_count,
          color: '#F87171',
          to: '/cases?conformance=DEVIATING',
        },
        {
          key: 'INCOMPLETE',
          label: 'Incomplete',
          count: conformanceSummary.incomplete_count,
          color: '#A8A29E',
          to: '/cases?conformance=INCOMPLETE',
        },
      ]
    : []

  const total = segments.reduce((acc, s) => acc + s.count, 0)
  const r = 54
  const circumference = 2 * Math.PI * r

  let cumulativeOffset = 0
  const arcs = segments.map((seg) => {
    const share = total > 0 ? seg.count / total : 0
    const len = share * circumference
    const offset = -cumulativeOffset
    cumulativeOffset += len
    return { ...seg, share, len, offset }
  })

  return (
    <Card
      title="Case Outcome Composition"
      subtitle="Distribution across standard, authorized alternative, deviating, and incomplete cases."
      epistemicType={conformanceSummary?.epistemic_type}
      sampleSize={conformanceSummary?.n}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isEmpty={!conformanceSummary || total === 0}
    >
      <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex h-40 w-40 shrink-0 items-center justify-center">
          <svg
            viewBox="0 0 140 140"
            className="h-40 w-40 -rotate-90"
            role="img"
            aria-label="Case outcome composition donut ring"
          >
            <circle
              cx={70}
              cy={70}
              r={r}
              fill="none"
              stroke="#E5E3DF"
              strokeWidth={16}
            />
            {arcs.map((arc) =>
              arc.count > 0 ? (
                <circle
                  key={arc.key}
                  cx={70}
                  cy={70}
                  r={r}
                  fill="none"
                  stroke={arc.color}
                  strokeWidth={16}
                  strokeDasharray={`${arc.len.toFixed(2)} ${(circumference - arc.len).toFixed(2)}`}
                  strokeDashoffset={arc.offset.toFixed(2)}
                >
                  <title>
                    {arc.label}: {arc.count} ({formatPercent(arc.share)})
                  </title>
                </circle>
              ) : null,
            )}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-2xl font-light tabular-nums text-text-primary">
              {total.toLocaleString()}
            </span>
            <span className="text-[10px] uppercase tracking-wide text-text-muted">
              cases
            </span>
          </div>
        </div>

        <div className="w-full space-y-2 text-xs">
          {arcs.map((seg) => (
            <Link
              key={seg.key}
              to={seg.to}
              className="flex items-center justify-between rounded-xl border border-border/80 bg-bg-app/50 px-3 py-2 transition hover:border-primary/60 hover:bg-bg-app"
            >
              <span className="flex items-center gap-2 text-text-primary">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: seg.color }}
                />
                <span className="font-medium">{seg.label}</span>
              </span>
              <span className="tabular-nums text-text-secondary">
                <strong className="font-semibold text-text-primary">
                  {seg.count.toLocaleString()}
                </strong>{' '}
                ({formatPercent(seg.share)})
              </span>
            </Link>
          ))}
        </div>
      </div>
    </Card>
  )
}
