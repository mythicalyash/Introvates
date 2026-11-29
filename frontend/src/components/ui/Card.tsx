import type { ReactNode } from 'react'
import { EpistemicBadge } from './Badge'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { Skeleton } from './Skeleton'

export interface CardProps {
  title?: string
  subtitle?: string
  epistemicType?: string
  sampleSize?: number | null
  headerRight?: ReactNode
  isLoading?: boolean
  error?: unknown
  onRetry?: () => void
  isEmpty?: boolean
  emptyTitle?: string
  emptyDescription?: string
  skeletonRows?: number
  className?: string
  children?: ReactNode
}

export function Card({
  title,
  subtitle,
  epistemicType,
  sampleSize,
  headerRight,
  isLoading = false,
  error,
  onRetry,
  isEmpty = false,
  emptyTitle,
  emptyDescription,
  skeletonRows = 3,
  className = '',
  children,
}: CardProps) {
  return (
    <section
      className={`rounded-2xl border border-border bg-bg-card p-6 shadow-[0_1px_2px_rgba(28,25,23,0.04)] ${className}`}
    >
      {(title || subtitle || epistemicType || headerRight) && (
        <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              {title ? (
                <h2 className="text-sm font-semibold tracking-tight text-text-primary">
                  {title}
                </h2>
              ) : null}
              {epistemicType ? (
                <EpistemicBadge epistemicType={epistemicType} n={sampleSize} />
              ) : null}
            </div>
            {subtitle ? (
              <p className="mt-1 text-xs text-text-secondary">{subtitle}</p>
            ) : null}
          </div>
          {headerRight ? <div className="shrink-0">{headerRight}</div> : null}
        </header>
      )}

      {isLoading ? (
        <Skeleton rows={skeletonRows} />
      ) : error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : isEmpty ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        children
      )}
    </section>
  )
}
