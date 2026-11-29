import { AlertCircle, RotateCcw } from 'lucide-react'
import { ApiError } from '../../api/client'
import { QualityReportPanel } from './QualityReportPanel'

export function ErrorState({
  error,
  onRetry,
  title = 'Unable to load analysis view',
}: {
  error: unknown
  onRetry?: () => void
  title?: string
}) {
  const apiErr = error instanceof ApiError ? error : null
  const message =
    error instanceof Error
      ? error.message
      : 'An unexpected API error occurred.'

  return (
    <div
      role="alert"
      className="space-y-4 rounded-xl border border-danger/40 bg-danger-light/40 p-4 text-sm text-red-950"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" />
          <div>
            <div className="font-medium text-red-900">{title}</div>
            <p className="mt-0.5 text-xs text-red-800">{message}</p>
            {apiErr?.code ? (
              <p className="mt-1 font-mono text-[11px] text-red-700">
                code: {apiErr.code} (HTTP {apiErr.status})
              </p>
            ) : null}
          </div>
        </div>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-bg-card px-3 py-1.5 text-xs font-medium text-red-900 transition hover:bg-red-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Retry
          </button>
        ) : null}
      </div>

      {apiErr?.qualitySummary ? (
        <QualityReportPanel quality={apiErr.qualitySummary} />
      ) : null}
    </div>
  )
}
