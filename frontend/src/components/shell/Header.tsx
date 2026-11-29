import { type FormEvent } from 'react'
import { Clock, Search } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useDomainContext } from '../../contexts/DomainContext'
import { useDomains } from '../../hooks/useDomains'
import { formatDomainLabel, formatUtcTimestamp } from '../../utils/format'
import { DatasetSelector } from '../domain/DatasetSelector'
import { NotificationBell } from '../domain/NotificationBell'
import { NAV_ITEMS } from './navItems'

export function Header() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { activeDomain, headerMeta, searchQuery, setSearchQuery } =
    useDomainContext()
  const { domains, currentDomain, globalMeta } = useDomains()

  const activeNav =
    NAV_ITEMS.find((item) => pathname.startsWith(item.to)) ?? NAV_ITEMS[0]

  const updatedTimestamp =
    headerMeta?.generated_at ?? globalMeta?.generated_at ?? null
  const baselineVer =
    headerMeta?.baseline_version ?? currentDomain?.baseline_version ?? null
  const domainCases =
    headerMeta?.n_cases ??
    (typeof currentDomain?.baseline_summary?.n_total_cases === 'number'
      ? currentDomain.baseline_summary.n_total_cases
      : null)

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault()
    const trimmed = searchQuery.trim()
    navigate(trimmed ? `/cases?search=${encodeURIComponent(trimmed)}` : '/cases')
  }

  return (
    <header className="sticky top-0 z-20 border-b border-border bg-bg-app/95 backdrop-blur-xs">
      <div className="mx-auto flex max-w-[1440px] flex-col gap-3 px-6 py-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-lg font-semibold tracking-tight text-text-primary">
                {activeNav.label}
              </h1>
              {activeDomain ? (
                <span className="rounded-full border border-border bg-bg-card px-2.5 py-0.5 text-[11px] font-medium text-text-secondary">
                  {formatDomainLabel(activeDomain, currentDomain?.label)}
                </span>
              ) : null}
              {currentDomain?.is_unseen ? (
                <span className="rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-900">
                  Apply Mode · Frozen Baseline
                </span>
              ) : null}
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-text-secondary">
              <span>{activeNav.subtitle}</span>
              <span className="text-border">•</span>
              <span
                data-testid="header-updated-at"
                className="inline-flex items-center gap-1 font-medium text-text-primary tabular-nums"
              >
                <Clock className="h-3 w-3 text-primary-dark" />
                Updated: {formatUtcTimestamp(updatedTimestamp)}
              </span>
              {baselineVer ? (
                <>
                  <span className="text-border">•</span>
                  <span className="font-mono text-[11px] text-text-muted">
                    baseline {baselineVer}
                  </span>
                </>
              ) : null}
              {domainCases !== null ? (
                <>
                  <span className="text-border">•</span>
                  <span className="tabular-nums text-text-muted">
                    n={domainCases.toLocaleString()} cases
                  </span>
                </>
              ) : null}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <form onSubmit={handleSearchSubmit} className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search cases, steps, findings..."
                aria-label="Search cases, steps, or findings"
                className="h-9 w-56 rounded-full border border-border bg-bg-card pl-8 pr-3 text-xs text-text-primary placeholder:text-text-muted focus:border-primary focus:outline-none sm:w-64"
              />
            </form>

            <NotificationBell />

            <div
              title={`Loaded domains: ${domains.length}`}
              className="flex h-9 items-center gap-2 rounded-full border border-border bg-bg-card px-2.5 text-xs font-medium text-text-primary"
            >
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-primary/20 text-[11px] font-semibold text-stone-950">
                {domains.length}
              </span>
              <span className="hidden text-[11px] text-text-secondary sm:inline">
                Datasets
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <DatasetSelector />
          {currentDomain ? (
            <div className="text-[11px] text-text-muted">
              Source:{' '}
              <span className="font-mono text-text-secondary">
                {currentDomain.source_file}
              </span>{' '}
              · SOP{' '}
              <span className="font-mono text-text-secondary">
                {String(currentDomain.profile_summary?.profile_version ?? 'v1')}
              </span>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  )
}
