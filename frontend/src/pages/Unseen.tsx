import { BatchUploadPanel } from '../components/domain/BatchUploadPanel'
import { Badge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { useDomains } from '../hooks/useDomains'
import { formatDomainLabel, formatUtcTimestamp } from '../utils/format'

export function Unseen() {
  const { currentDomain, isLoading, error, refetch } = useDomains()

  return (
    <div className="space-y-6">
      <Card
        title="Active Frozen Baseline Reference"
        subtitle="New batches uploaded here execute strictly in frozen apply mode without recomputing percentiles, z-scores, or reference distributions."
        isLoading={isLoading}
        error={error}
        onRetry={() => void refetch()}
        skeletonRows={2}
      >
        {currentDomain ? (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone="amber">
              {formatDomainLabel(currentDomain.domain_id, currentDomain.label)}
            </Badge>
            {currentDomain.is_unseen && currentDomain.parent_domain ? (
              <Badge tone="neutral">
                Parent: {formatDomainLabel(currentDomain.parent_domain)}
              </Badge>
            ) : null}
            <Badge tone="neutral">
              Baseline {currentDomain.baseline_version}
            </Badge>
            <Badge tone="neutral">
              Fitted:{' '}
              {formatUtcTimestamp(
                String(currentDomain.baseline_summary?.fitted_at_utc ?? ''),
              )}
            </Badge>
            <Badge tone="teal">
              Known activities: {currentDomain.known_activities.length}
            </Badge>
          </div>
        ) : null}
      </Card>

      <BatchUploadPanel compactTitle="Unseen Batch Evaluation & Answer-Key Grader" />
    </div>
  )
}
