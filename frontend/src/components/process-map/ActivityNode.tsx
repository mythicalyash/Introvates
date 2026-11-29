import { Handle, Position, type NodeProps } from '@xyflow/react'
import { ShieldAlert, ShieldCheck } from 'lucide-react'
import { formatMinutesCompact } from '../../utils/format'
import type { ActivityNodeData } from './layoutGraph'

export function ActivityNode({ data }: NodeProps) {
  const {
    processNode: n,
    metricMode,
    isReplayActive,
    replayStepBadge,
    isSelected,
    onSelectNode,
  } = data as ActivityNodeData

  const skips = n.skipped_case_count ?? 0

  let borderClass = 'border-border'
  if (isReplayActive) {
    borderClass = 'border-primary ring-4 ring-primary/30'
  } else if (isSelected) {
    borderClass = 'border-primary-dark ring-2 ring-primary/30'
  } else if (n.diff_status === 'missing_from_observed') {
    borderClass = 'border-danger border-dashed bg-danger-light/20'
  } else if (n.diff_status === 'unexpected_in_observed') {
    borderClass = 'border-primary bg-primary-light/15'
  } else if (n.is_authorized_alternative_step) {
    borderClass = 'border-teal/70'
  } else if (n.control_label) {
    borderClass = 'border-teal'
  }

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onSelectNode(n)}
      onKeyDown={(ev) => {
        if (ev.key === 'Enter' || ev.key === ' ') {
          ev.preventDefault()
          onSelectNode(n)
        }
      }}
      aria-label={`Activity node ${n.activity}, ${n.frequency} occurrences`}
      className={`relative w-[196px] rounded-2xl border bg-bg-card px-3.5 py-2.5 text-left shadow-sm transition focus:outline-none focus:ring-2 focus:ring-primary ${borderClass}`}
    >
      <Handle
        id="left-in"
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-0 !bg-stone-300"
      />
      <Handle
        id="right-out"
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-0 !bg-stone-300"
      />
      <Handle
        id="top-in"
        type="target"
        position={Position.Top}
        className="!left-1/3 !h-2 !w-2 !border-0 !bg-amber-400"
      />
      <Handle
        id="top-out"
        type="source"
        position={Position.Top}
        className="!left-2/3 !h-2 !w-2 !border-0 !bg-amber-400"
      />

      {replayStepBadge ? (
        <div className="absolute -top-3 left-3 rounded-full bg-rail px-2 py-0.5 text-[10px] font-semibold text-primary shadow-sm">
          {replayStepBadge}
        </div>
      ) : null}

      <div className="flex items-start justify-between gap-2">
        <div className="truncate text-xs font-semibold text-text-primary" title={n.activity}>
          {n.activity}
        </div>
        {n.start_frequency > 0 ? (
          <span className="shrink-0 rounded bg-teal-light/70 px-1.5 py-0.5 text-[9px] font-semibold text-teal">
            START
          </span>
        ) : n.end_frequency > 0 ? (
          <span className="shrink-0 rounded bg-stone-100 px-1.5 py-0.5 text-[9px] font-semibold text-text-secondary">
            END
          </span>
        ) : null}
      </div>

      <div className="mt-1 text-[11px] tabular-nums text-text-secondary">
        {metricMode === 'frequency' ? (
          <span>
            <strong className="font-medium text-text-primary">
              {n.frequency.toLocaleString()}
            </strong>{' '}
            steps · {n.case_count} cases
          </span>
        ) : (
          <span>
            proc{' '}
            <strong className="font-medium text-text-primary">
              {formatMinutesCompact(n.mean_processing_minutes)}
            </strong>{' '}
            · p90 {formatMinutesCompact(n.p90_processing_minutes)}
          </span>
        )}
      </div>

      {n.control_label ? (
        <div className="mt-1.5 flex flex-wrap items-center gap-1">
          <span className="inline-flex items-center gap-1 rounded-full bg-teal-light/70 px-2 py-0.5 text-[10px] font-medium text-teal">
            <ShieldCheck className="h-3 w-3" />
            {n.control_label}
          </span>
          {skips > 0 ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-danger-light px-2 py-0.5 text-[10px] font-semibold text-red-800">
              <ShieldAlert className="h-3 w-3" />
              skipped in {skips} cases
            </span>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
