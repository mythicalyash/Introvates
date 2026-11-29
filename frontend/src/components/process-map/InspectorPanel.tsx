import { AlertTriangle, Play, ShieldAlert, X } from 'lucide-react'
import type { ProcessEdge, ProcessNode } from '../../api/types'
import { formatMinutes, formatMinutesCompact, formatPercent } from '../../utils/format'
import { Badge } from '../ui/Badge'

export type SelectedGraphElement =
  | { kind: 'node'; node: ProcessNode }
  | { kind: 'edge'; edge: ProcessEdge }
  | null

export function InspectorPanel({
  selected,
  onClear,
  onOpenCase,
  onStartReplayCase,
}: {
  selected: SelectedGraphElement
  onClear: () => void
  onOpenCase: (caseId: string) => void
  onStartReplayCase: (caseId: string) => void
}) {
  if (!selected) {
    return (
      <div className="rounded-2xl border border-border bg-bg-card p-5 text-xs shadow-xs">
        <h3 className="font-semibold text-text-primary">
          Graph Element Inspector
        </h3>
        <p className="mt-2 leading-relaxed text-text-secondary">
          Click any activity node or directed transition edge on the map (or press Tab + Enter) to inspect frequency, wait percentiles, total delay, related findings, and open supporting cases in the forensics drawer.
        </p>
      </div>
    )
  }

  const findings =
    selected.kind === 'node'
      ? selected.node.related_findings ?? []
      : selected.edge.related_findings ?? []

  return (
    <div className="space-y-4 rounded-2xl border border-border bg-bg-card p-5 text-xs shadow-xs">
      <div className="flex items-start justify-between gap-2 border-b border-border pb-3">
        <div className="min-w-0">
          <div className="text-[10px] font-semibold uppercase tracking-wide text-text-muted">
            {selected.kind === 'node' ? 'Activity Step' : 'Transition Edge'}
          </div>
          <h3 className="mt-0.5 text-sm font-semibold text-text-primary">
            {selected.kind === 'node'
              ? selected.node.activity
              : `${selected.edge.from_activity} → ${selected.edge.to_activity}`}
          </h3>
        </div>
        <button
          type="button"
          onClick={onClear}
          aria-label="Clear selection"
          className="rounded-lg border border-border p-1 text-text-muted hover:text-text-primary"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      {selected.kind === 'node' ? (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-1.5">
            <Badge tone="neutral">{selected.node.diff_status}</Badge>
            {selected.node.control_label ? (
              <Badge tone="teal">{selected.node.control_label}</Badge>
            ) : null}
            {(selected.node.skipped_case_count ?? 0) > 0 ? (
              <Badge tone="danger">
                <ShieldAlert className="h-3 w-3" />
                skipped in {selected.node.skipped_case_count} cases
              </Badge>
            ) : null}
          </div>

          <dl className="grid grid-cols-2 gap-2.5 rounded-xl border border-border bg-bg-app/70 p-3 tabular-nums">
            <div>
              <dt className="text-[10px] text-text-muted">Frequency</dt>
              <dd className="font-semibold text-text-primary">
                {selected.node.frequency.toLocaleString()} steps
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">Distinct Cases</dt>
              <dd className="font-semibold text-text-primary">
                {selected.node.case_count}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">Mean / Med Proc</dt>
              <dd className="font-medium">
                {formatMinutesCompact(selected.node.mean_processing_minutes)} /{' '}
                {formatMinutesCompact(selected.node.median_processing_minutes)}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">p90 Proc</dt>
              <dd className="font-medium">
                {formatMinutesCompact(selected.node.p90_processing_minutes)}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">Total Processing</dt>
              <dd className="font-medium text-primary-dark">
                {formatMinutes(selected.node.total_processing_minutes)}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">Initial Wait</dt>
              <dd className="font-medium">
                {formatMinutesCompact(selected.node.mean_initial_wait_minutes)}
              </dd>
            </div>
          </dl>

          {selected.node.skipped_case_ids &&
          selected.node.skipped_case_ids.length > 0 ? (
            <div>
              <div className="mb-1.5 text-[11px] font-medium text-red-800">
                Cases omitting this mandatory control:
              </div>
              <div className="flex flex-wrap gap-1.5">
                {selected.node.skipped_case_ids.map((cid) => (
                  <button
                    key={cid}
                    type="button"
                    onClick={() => onOpenCase(cid)}
                    className="rounded border border-danger/40 bg-danger-light/40 px-2 py-0.5 font-mono text-[11px] text-red-900 hover:bg-danger-light"
                  >
                    {cid}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-1.5">
            <Badge
              tone={
                selected.edge.wait_severity === 'critical'
                  ? 'danger'
                  : selected.edge.wait_severity === 'elevated'
                    ? 'amber'
                    : selected.edge.wait_severity === 'low'
                      ? 'teal'
                      : 'neutral'
              }
            >
              wait severity: {selected.edge.wait_severity ?? 'unknown'}
            </Badge>
            {selected.edge.wait_percentile !== null &&
            selected.edge.wait_percentile !== undefined ? (
              <Badge tone="neutral">
                wait rank: {formatPercent(selected.edge.wait_percentile, 0)}
              </Badge>
            ) : null}
            {selected.edge.is_rework_edge ? (
              <Badge tone="amber">Rework back-edge</Badge>
            ) : null}
            {selected.edge.bottleneck_rank ? (
              <Badge tone="danger">
                Bottleneck #{selected.edge.bottleneck_rank}
              </Badge>
            ) : null}
          </div>

          <dl className="grid grid-cols-2 gap-2.5 rounded-xl border border-border bg-bg-app/70 p-3 tabular-nums">
            <div>
              <dt className="text-[10px] text-text-muted">Frequency</dt>
              <dd className="font-semibold text-text-primary">
                {selected.edge.frequency} ({selected.edge.case_count} cases)
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">Total Delay</dt>
              <dd className="font-semibold text-primary-dark">
                {formatMinutes(selected.edge.total_delay_minutes)}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">Mean / Med Wait</dt>
              <dd className="font-medium">
                {formatMinutesCompact(selected.edge.mean_wait_minutes)} /{' '}
                {formatMinutesCompact(selected.edge.median_wait_minutes)}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] text-text-muted">p90 / Base p90</dt>
              <dd className="font-medium">
                {formatMinutesCompact(selected.edge.p90_wait_minutes)} /{' '}
                {formatMinutesCompact(selected.edge.baseline_p90_wait_minutes)}
              </dd>
            </div>
          </dl>

          {selected.edge.example_case_ids.length > 0 ? (
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-[11px] font-medium text-text-secondary">
                  Example Cases (click opens drawer)
                </span>
                <button
                  type="button"
                  onClick={() =>
                    onStartReplayCase(selected.edge.example_case_ids[0])
                  }
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-primary-dark hover:underline"
                >
                  <Play className="h-3 w-3" /> Replay top case
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {selected.edge.example_case_ids.map((cid) => (
                  <button
                    key={cid}
                    type="button"
                    onClick={() => onOpenCase(cid)}
                    className="rounded-lg border border-border bg-bg-app px-2 py-1 font-mono text-[11px] text-text-primary transition hover:border-primary hover:bg-primary-light/25"
                  >
                    {cid}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* Related Findings */}
      <div className="space-y-2 border-t border-border pt-3">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-text-secondary">
          <AlertTriangle className="h-3.5 w-3.5 text-primary-dark" />
          <span>Related Findings ({findings.length})</span>
        </div>
        {findings.length === 0 ? (
          <p className="text-[11px] text-text-muted">
            No findings attributed directly to this element.
          </p>
        ) : (
          <div className="space-y-2">
            {findings.map((f) => (
              <div
                key={f.finding_type}
                className="rounded-xl border border-border bg-bg-app/60 p-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <Badge tone="amber">{f.finding_type}</Badge>
                  <span className="tabular-nums text-[11px] text-text-secondary">
                    {f.count} hits · {f.case_count} cases
                  </span>
                </div>
                {f.example_case_ids.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {f.example_case_ids.map((cid) => (
                      <button
                        key={cid}
                        type="button"
                        onClick={() => onOpenCase(cid)}
                        className="rounded border border-border bg-bg-card px-1.5 py-0.5 font-mono text-[10px] hover:border-primary"
                      >
                        {cid}
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
