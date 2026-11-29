import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Bell, Flame, Route } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import {
  useBottlenecks,
  useDeviations,
} from '../../hooks/useFlowHooks'
import { useKpis } from '../../hooks/useMetricsHooks'
import { useSopCandidates } from '../../hooks/useSopHooks'
import { formatMinutesCompact } from '../../utils/format'
import { Badge } from '../ui/Badge'

export function NotificationBell() {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement | null>(null)
  const navigate = useNavigate()

  const kpisQuery = useKpis()
  const bottlenecksQuery = useBottlenecks(3)
  const deviationsQuery = useDeviations()
  const sopCandidatesQuery = useSopCandidates('combined')

  useEffect(() => {
    const handleClickOutside = (ev: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(ev.target as Node)
      ) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const topBottleneck = bottlenecksQuery.data?.bottlenecks?.[0] ?? null
  const deviatingCount =
    kpisQuery.data?.conformance_summary?.deviating_count ?? 0
  const unauthorizedFastPathFindingCount =
    kpisQuery.data?.findings_summary?.by_finding_type?.UNAUTHORIZED_FAST_PATH ??
    0
  const skippedControlCount =
    kpisQuery.data?.findings_summary?.by_finding_type?.SKIPPED_MANDATORY_CONTROL ??
    0
  const desireCandidatesCount =
    sopCandidatesQuery.data?.candidates?.length ?? 0
  const reviewCasesCount =
    deviationsQuery.data?.cases_needing_review?.length ?? 0

  const unauthorizedFastPathTotal = Math.max(
    unauthorizedFastPathFindingCount,
    desireCandidatesCount,
  )

  const badgeCount =
    (topBottleneck ? 1 : 0) +
    (unauthorizedFastPathTotal > 0 ? unauthorizedFastPathTotal : 0) +
    (skippedControlCount > 0 ? 1 : 0) +
    (deviatingCount > 0 && unauthorizedFastPathTotal === 0 && skippedControlCount === 0
      ? 1
      : 0)

  const goTo = (to: string) => {
    setOpen(false)
    navigate(to)
  }

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label="Process alerts derived from API findings"
        aria-expanded={open}
        className="relative flex h-9 w-9 items-center justify-center rounded-full border border-border bg-bg-card text-text-secondary transition hover:border-primary/60 hover:text-text-primary"
      >
        <Bell className="h-4 w-4" />
        {badgeCount > 0 ? (
          <span
            data-testid="notification-badge"
            className="absolute -right-1 -top-1 flex min-h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-semibold tabular-nums text-white shadow-xs"
          >
            {badgeCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <div className="absolute right-0 z-50 mt-2 w-88 rounded-2xl border border-border bg-bg-card p-4 shadow-lg">
          <div className="mb-3 flex items-center justify-between border-b border-border pb-2.5">
            <div>
              <h3 className="text-xs font-semibold text-text-primary">
                API Finding Signals
              </h3>
              <p className="text-[11px] text-text-secondary">
                Derived live from current dataset analysis
              </p>
            </div>
            <Badge tone="neutral">Live API</Badge>
          </div>

          <div className="space-y-2.5 text-xs">
            {topBottleneck ? (
              <button
                type="button"
                onClick={() => goTo('/process-map')}
                className="flex w-full items-start gap-2.5 rounded-xl border border-border bg-bg-app/60 p-2.5 text-left transition hover:border-primary/60 hover:bg-primary-light/15"
              >
                <Flame className="mt-0.5 h-4 w-4 shrink-0 text-primary-dark" />
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-text-primary">
                    Top bottleneck: {topBottleneck.from_activity} →{' '}
                    {topBottleneck.to_activity}
                  </div>
                  <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                    Total delay{' '}
                    {formatMinutesCompact(topBottleneck.total_delay_minutes)} ·
                    p90 wait {formatMinutesCompact(topBottleneck.p90_wait_minutes)}{' '}
                    (n={topBottleneck.frequency})
                  </div>
                </div>
              </button>
            ) : (
              <div className="rounded-xl border border-border bg-bg-app/40 p-2.5 text-[11px] text-text-muted">
                No transition bottleneck alerts in active dataset.
              </div>
            )}

            <button
              type="button"
              onClick={() => goTo('/variants')}
              className="flex w-full items-start gap-2.5 rounded-xl border border-border bg-bg-app/60 p-2.5 text-left transition hover:border-primary/60 hover:bg-primary-light/15"
            >
              <Route className="mt-0.5 h-4 w-4 shrink-0 text-teal" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2 font-medium text-text-primary">
                  <span>Unauthorized fast paths</span>
                  <Badge tone={unauthorizedFastPathTotal > 0 ? 'amber' : 'neutral'}>
                    {unauthorizedFastPathTotal}
                  </Badge>
                </div>
                <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                  {unauthorizedFastPathFindingCount} flagged cases ·{' '}
                  {desireCandidatesCount} eligible SOP candidate(s) ·{' '}
                  {reviewCasesCount} awaiting review
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => goTo('/cases?conformance=DEVIATING')}
              className="flex w-full items-start gap-2.5 rounded-xl border border-border bg-bg-app/60 p-2.5 text-left transition hover:border-danger/60 hover:bg-danger-light/20"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2 font-medium text-text-primary">
                  <span>Deviating & control findings</span>
                  <Badge tone={deviatingCount > 0 ? 'danger' : 'neutral'}>
                    {deviatingCount} cases
                  </Badge>
                </div>
                <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                  {skippedControlCount} skipped mandatory control occurrence(s)
                </div>
              </div>
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
