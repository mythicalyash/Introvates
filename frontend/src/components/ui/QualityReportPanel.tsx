import { AlertTriangle, CheckCircle2, FileSpreadsheet } from 'lucide-react'
import type { QualitySummary } from '../../api/types'
import { Badge } from './Badge'

export function QualityReportPanel({
  quality,
  title = 'Data-Quality & Ingestion Provenance Report',
}: {
  quality: QualitySummary
  title?: string
}) {
  const mappingEntries = Object.entries(quality.column_mapping ?? {})
  const countEntries = Object.entries(quality.counts ?? {})

  return (
    <div className="space-y-4 rounded-xl border border-border bg-bg-app/70 p-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-medium text-text-primary">
          <FileSpreadsheet className="h-4 w-4 text-primary-dark" />
          <span>{title}</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="neutral">{quality.file_format}</Badge>
          <Badge tone="teal">Sheet: {quality.sheet_selected}</Badge>
          <Badge tone="neutral">
            TZ: {quality.timezone_used} ({quality.timezone_source})
          </Badge>
        </div>
      </div>

      {countEntries.length > 0 && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {countEntries.map(([k, v]) => (
            <div
              key={k}
              className="rounded-lg border border-border bg-bg-card px-3 py-2"
            >
              <div className="text-[11px] uppercase tracking-wide text-text-muted">
                {k.replace(/_/g, ' ')}
              </div>
              <div className="mt-0.5 text-sm font-semibold tabular-nums text-text-primary">
                {v.toLocaleString()}
              </div>
            </div>
          ))}
        </div>
      )}

      {mappingEntries.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-border bg-bg-card">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-stone-50/70 text-[11px] uppercase tracking-wide text-text-secondary">
              <tr>
                <th className="px-3 py-2 font-medium">Canonical Field</th>
                <th className="px-3 py-2 font-medium">Detected Column</th>
                <th className="px-3 py-2 font-medium">Confidence</th>
                <th className="px-3 py-2 font-medium">Signals</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/70">
              {mappingEntries.map(([role, col]) => {
                const conf = quality.detection_confidence?.[role]
                const reasons = quality.detection_reasons?.[role] ?? []
                return (
                  <tr key={role}>
                    <td className="px-3 py-2 font-mono text-[11px] text-text-primary">
                      {role}
                    </td>
                    <td className="px-3 py-2 font-medium text-text-primary">
                      {col ?? <span className="text-text-muted">—</span>}
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      {conf !== undefined ? (
                        <Badge tone={conf >= 0.85 ? 'teal' : 'amber'}>
                          {(conf * 100).toFixed(0)}%
                        </Badge>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-3 py-2 text-text-secondary">
                      {reasons.length > 0 ? reasons.join(', ') : '—'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="text-[11px] text-text-secondary">
        <span className="font-medium text-text-primary">Tie-break rule: </span>
        <span>{quality.tie_break_rule}</span>
      </div>

      {quality.warnings && quality.warnings.length > 0 && (
        <div className="space-y-1 rounded-lg border border-primary/30 bg-primary-light/25 p-3">
          <div className="flex items-center gap-1.5 font-medium text-amber-950">
            <AlertTriangle className="h-3.5 w-3.5 text-primary-dark" />
            <span>Warnings ({quality.warnings.length})</span>
          </div>
          <ul className="list-inside list-disc space-y-0.5 text-amber-900">
            {quality.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {quality.quarantined_rows && quality.quarantined_rows.length > 0 ? (
        <details className="rounded-lg border border-danger/30 bg-danger-light/30 p-3">
          <summary className="cursor-pointer font-medium text-red-900">
            Quarantined invalid rows ({quality.quarantined_rows.length})
          </summary>
          <div className="mt-2 max-h-44 overflow-y-auto space-y-1.5">
            {quality.quarantined_rows.slice(0, 20).map((qr, idx) => (
              <div
                key={`${qr.row_ref}-${idx}`}
                className="rounded border border-danger/20 bg-bg-card p-2 text-[11px]"
              >
                <span className="font-mono font-semibold text-red-800">
                  {qr.row_ref}
                </span>
                <span className="ml-2 text-text-secondary">
                  {qr.reasons.join('; ')}
                </span>
              </div>
            ))}
          </div>
        </details>
      ) : (
        <div className="flex items-center gap-1.5 text-[11px] text-teal">
          <CheckCircle2 className="h-3.5 w-3.5" />
          <span>
            Zero quarantined rows; {quality.dropped_duplicate_row_refs?.length ?? 0}{' '}
            duplicate row references dropped deterministically.
          </span>
        </div>
      )}
    </div>
  )
}
