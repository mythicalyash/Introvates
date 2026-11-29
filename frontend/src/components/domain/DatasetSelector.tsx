import { AlertCircle, RefreshCw, X } from 'lucide-react'
import { useDomainContext } from '../../contexts/DomainContext'
import { useDeleteUnseenRun } from '../../hooks/useAssumptionsHooks'
import { useDomains } from '../../hooks/useDomains'
import { formatDomainLabel } from '../../utils/format'

export function DatasetSelector() {
  const { activeDomain, setActiveDomain } = useDomainContext()
  const { domains, isLoading, isError, refetch } = useDomains()
  const deleteUnseen = useDeleteUnseenRun()

  if (isLoading) {
    return (
      <div
        className="h-8 w-72 animate-pulse rounded-full border border-border bg-stone-200/60"
        aria-label="Loading datasets"
      />
    )
  }

  if (isError) {
    return (
      <button
        type="button"
        onClick={() => void refetch()}
        className="inline-flex items-center gap-1.5 rounded-full border border-danger/40 bg-danger-light/50 px-3 py-1 text-xs font-medium text-red-900 hover:bg-danger-light"
      >
        <AlertCircle className="h-3.5 w-3.5" />
        <span>Datasets unavailable</span>
        <RefreshCw className="h-3 w-3" />
      </button>
    )
  }

  if (domains.length === 0) {
    return (
      <span className="rounded-full border border-border bg-bg-app px-3 py-1 text-xs text-text-muted">
        No datasets loaded
      </span>
    )
  }

  return (
    <div
      role="tablist"
      aria-label="Dataset selector"
      className="flex flex-wrap items-center gap-1 rounded-full border border-border bg-bg-app p-1"
    >
      {domains.map((d) => {
        const isActive = d.domain_id === activeDomain
        const isUnseen = Boolean(d.is_unseen || d.domain_id.startsWith('unseen-'))
        const displayLabel = formatDomainLabel(d.domain_id, d.label)
        const nCases =
          typeof d.n_cases === 'number'
            ? d.n_cases
            : typeof d.baseline_summary?.n_total_cases === 'number'
              ? d.baseline_summary.n_total_cases
              : null

        if (isUnseen) {
          const rid = d.run_id ?? d.domain_id
          return (
            <div
              key={d.domain_id}
              className={`inline-flex items-center rounded-full text-xs transition ${
                isActive
                  ? 'bg-primary font-medium text-stone-950 shadow-xs'
                  : 'border border-amber-300/70 bg-amber-50/70 text-amber-950 hover:bg-amber-100/80'
              }`}
            >
              <button
                type="button"
                role="tab"
                aria-selected={isActive}
                data-testid={`domain-pill-${d.domain_id}`}
                onClick={() => setActiveDomain(d.domain_id)}
                title={`${d.domain_id} (${d.source_file})`}
                className="inline-flex items-center gap-1.5 rounded-l-full py-1 pl-3 pr-1.5"
              >
                <span
                  className={`rounded px-1 py-0.2 text-[9px] font-semibold uppercase tracking-wide ${
                    isActive
                      ? 'bg-stone-950/15 text-stone-950'
                      : 'bg-amber-200/80 text-amber-950'
                  }`}
                >
                  Apply
                </span>
                <span className="whitespace-nowrap">{displayLabel}</span>
              </button>
              <button
                type="button"
                aria-label={`Delete unseen run ${displayLabel}`}
                data-testid={`delete-unseen-${d.domain_id}`}
                disabled={deleteUnseen.isPending}
                onClick={() =>
                  deleteUnseen.mutate({
                    runId: rid,
                    domainId: d.domain_id,
                    parentDomain: d.parent_domain,
                  })
                }
                title="Remove unseen run"
                className={`mr-1 rounded-full p-1 transition ${
                  isActive
                    ? 'text-stone-900/75 hover:bg-stone-950/15 hover:text-stone-950'
                    : 'text-amber-800/75 hover:bg-amber-200 hover:text-amber-950'
                }`}
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          )
        }

        return (
          <button
            key={d.domain_id}
            type="button"
            role="tab"
            aria-selected={isActive}
            data-testid={`domain-pill-${d.domain_id}`}
            onClick={() => setActiveDomain(d.domain_id)}
            title={`${d.domain_id} (${d.source_file})`}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs transition ${
              isActive
                ? 'bg-primary font-medium text-stone-950 shadow-xs'
                : 'text-text-secondary hover:bg-stone-200/60 hover:text-text-primary'
            }`}
          >
            <span className="whitespace-nowrap">{displayLabel}</span>
            {nCases !== null ? (
              <span
                className={`rounded-full px-1.5 py-0.2 text-[10px] tabular-nums ${
                  isActive
                    ? 'bg-stone-950/15 text-stone-950'
                    : 'bg-stone-200/80 text-text-secondary'
                }`}
              >
                {nCases}
              </span>
            ) : null}
          </button>
        )
      })}
    </div>
  )
}
