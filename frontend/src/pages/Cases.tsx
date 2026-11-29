import { useEffect, useMemo, useRef, useState } from 'react'
import { useVirtualizer } from '@tanstack/react-virtual'
import { ArrowDownUp, ChevronLeft, ChevronRight, FlaskConical, RotateCcw } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import type { MlCaseScoreItem } from '../api/types'
import { computeCaseBadges } from '../components/domain/caseBadges'
import { CaseDetailDrawer } from '../components/domain/CaseDetailDrawer'
import { getFindingLabel } from '../components/domain/findingDisplay'
import { Badge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { useCases, type CasesQueryParams } from '../hooks/useCaseHooks'
import { useDeviations } from '../hooks/useFlowHooks'
import { useKpis } from '../hooks/useMetricsHooks'
import { useMlScores, useMlStatus } from '../hooks/useMlHooks'
import { formatMinutesCompact } from '../utils/format'

function toggleCsvToken(current: string[], token: string): string[] {
  return current.includes(token)
    ? current.filter((t) => t !== token)
    : [...current, token]
}

export function Cases() {
  const [searchParams, setSearchParams] = useSearchParams()
  const scrollContainerRef = useRef<HTMLDivElement | null>(null)

  const initialConf = (searchParams.get('conformance') ?? '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
  const initialFind = (searchParams.get('finding') ?? '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)

  const [selectedConformances, setSelectedConformances] =
    useState<string[]>(initialConf)
  const [selectedFindings, setSelectedFindings] =
    useState<string[]>(initialFind)
  const [statusFilter, setStatusFilter] = useState(
    searchParams.get('status') ?? '',
  )
  const [searchText, setSearchText] = useState(searchParams.get('search') ?? '')
  const [sortBy, setSortBy] = useState<NonNullable<CasesQueryParams['sort_by']>>(
    (searchParams.get('sort_by') as CasesQueryParams['sort_by']) ?? 'case_id',
  )
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(
    searchParams.get('sort_dir') === 'desc' ? 'desc' : 'asc',
  )
  const [page, setPage] = useState(1)
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(
    searchParams.get('caseId'),
  )
  const [showMlSecondOpinion, setShowMlSecondOpinion] = useState(false)
  const [mlFilter, setMlFilter] = useState<'all' | 'flagged' | 'ml_only'>('all')

  useEffect(() => {
    const spSearch = searchParams.get('search')
    const spConf = searchParams.get('conformance')
    const spFind = searchParams.get('finding')
    const spCase = searchParams.get('caseId')
    const spSort = searchParams.get('sort_by') as CasesQueryParams['sort_by']
    const spDir = searchParams.get('sort_dir')
    if (spSearch !== null) setSearchText(spSearch)
    if (spConf !== null) {
      setSelectedConformances(
        spConf
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      )
    }
    if (spFind !== null) {
      setSelectedFindings(
        spFind
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      )
    }
    if (spSort) setSortBy(spSort)
    if (spDir === 'asc' || spDir === 'desc') setSortDir(spDir)
    if (spCase !== null) setSelectedCaseId(spCase)
  }, [searchParams])

  const kpisQuery = useKpis()
  const deviationsQuery = useDeviations()
  const mlStatusQuery = useMlStatus()
  const mlFeatureAvailable = Boolean(mlStatusQuery.data?.enabled)
  const mlScoresQuery = useMlScores(
    mlFeatureAvailable && showMlSecondOpinion,
    'loaded',
  )
  const casesQuery = useCases({
    conformance:
      selectedConformances.length > 0
        ? selectedConformances.join(',')
        : undefined,
    finding:
      selectedFindings.length > 0 ? selectedFindings.join(',') : undefined,
    status: statusFilter || undefined,
    search: searchText || undefined,
    sort_by: sortBy,
    sort_dir: sortDir,
    page,
    page_size: 200,
  })

  const mlScoreMap = useMemo(() => {
    const map = new Map<string, MlCaseScoreItem>()
    for (const s of mlScoresQuery.data?.scores ?? []) {
      map.set(s.case_id, s)
    }
    return map
  }, [mlScoresQuery.data])

  const mlFlaggedCount = useMemo(
    () => (mlScoresQuery.data?.scores ?? []).filter((s) => s.ml_flagged).length,
    [mlScoresQuery.data],
  )
  const mlOnlyCount = useMemo(
    () =>
      (mlScoresQuery.data?.scores ?? []).filter(
        (s) => s.agreement_label === 'ml_only',
      ).length,
    [mlScoresQuery.data],
  )

  const casesData = casesQuery.data
  const rawItems = casesData?.items ?? []
  const items =
    mlFeatureAvailable && showMlSecondOpinion && mlFilter !== 'all'
      ? rawItems.filter((row) => {
          const sc = mlScoreMap.get(row.case_id)
          if (!sc) return false
          return mlFilter === 'ml_only'
            ? sc.agreement_label === 'ml_only'
            : sc.ml_flagged
        })
      : rawItems

  const rowVirtualizer = useVirtualizer({
    count: items.length,
    getScrollElement: () => scrollContainerRef.current,
    estimateSize: () => 56,
    overscan: 10,
  })

  const confSummary = kpisQuery.data?.conformance_summary
  const conformanceChips = confSummary
    ? [
        { key: 'STANDARD', label: 'Standard', count: confSummary.standard_count },
        {
          key: 'AUTHORIZED_ALTERNATIVE',
          label: 'Authorized Alt',
          count: confSummary.authorized_alternative_count,
        },
        { key: 'DEVIATING', label: 'Deviating', count: confSummary.deviating_count },
        {
          key: 'INCOMPLETE',
          label: 'Incomplete',
          count: confSummary.incomplete_count,
        },
      ]
    : []

  const findingChips = deviationsQuery.data?.by_finding_type ?? []
  const caseCounts = kpisQuery.data?.case_counts

  const resetFilters = () => {
    setSelectedConformances([])
    setSelectedFindings([])
    setStatusFilter('')
    setSearchText('')
    setPage(1)
  }

  const closeDrawer = () => {
    setSelectedCaseId(null)
    if (searchParams.has('caseId')) {
      const next = new URLSearchParams(searchParams)
      next.delete('caseId')
      setSearchParams(next, { replace: true })
    }
  }

  const hasActiveFilters =
    selectedConformances.length > 0 ||
    selectedFindings.length > 0 ||
    Boolean(statusFilter) ||
    Boolean(searchText.trim())

  return (
    <div className="space-y-5">
      <Card
        title="Cases Explorer"
        subtitle="Virtualized server-filtered table across all domain traces; click any case row for timestamped swimlane forensics."
        epistemicType="observed fact"
        sampleSize={casesData?.total_items}
        headerRight={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <input
              type="search"
              value={searchText}
              onChange={(e) => {
                setSearchText(e.target.value)
                setPage(1)
              }}
              placeholder="Search case, step, finding, attributes..."
              aria-label="Search cases"
              className="w-60 rounded-xl border border-border bg-bg-card px-3 py-1.5 text-xs"
            />
            {hasActiveFilters ? (
              <button
                type="button"
                onClick={resetFilters}
                className="inline-flex items-center gap-1 rounded-xl border border-border bg-bg-app px-2.5 py-1.5 text-xs font-medium text-text-primary hover:border-primary"
              >
                <RotateCcw className="h-3 w-3" /> Reset
              </button>
            ) : null}
          </div>
        }
      >
        <div className="space-y-3 text-xs">
          {/* Server-Side Conformance Class Filter Chips */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] font-medium text-text-secondary">
              Conformance:
            </span>
            {conformanceChips.map((chip) => {
              const active = selectedConformances.includes(chip.key)
              return (
                <button
                  key={chip.key}
                  type="button"
                  onClick={() => {
                    setSelectedConformances((prev) =>
                      toggleCsvToken(prev, chip.key),
                    )
                    setPage(1)
                  }}
                  aria-pressed={active}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${
                    active
                      ? 'border-primary-dark bg-primary font-semibold text-stone-950 shadow-xs'
                      : 'border-border bg-bg-app text-text-secondary hover:border-primary/60 hover:text-text-primary'
                  }`}
                >
                  <span>{chip.label}</span>
                  <span className="rounded-full bg-bg-card/80 px-1.5 text-[10px] tabular-nums">
                    {chip.count}
                  </span>
                </button>
              )
            })}
          </div>

          {/* Server-Side Finding Type Filter Chips */}
          {findingChips.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-[11px] font-medium text-text-secondary">
                Findings:
              </span>
              {findingChips.map((f) => {
                const active = selectedFindings.includes(f.finding_type)
                return (
                  <button
                    key={f.finding_type}
                    type="button"
                    onClick={() => {
                      setSelectedFindings((prev) =>
                        toggleCsvToken(prev, f.finding_type),
                      )
                      setPage(1)
                    }}
                    aria-pressed={active}
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${
                      active
                        ? 'border-stone-900 bg-rail font-medium text-white shadow-xs'
                        : 'border-border bg-bg-app text-text-secondary hover:border-primary/60 hover:text-text-primary'
                    }`}
                  >
                    <span>{getFindingLabel(f.finding_type)}</span>
                    <span className="rounded-full bg-bg-card/90 px-1.5 text-[10px] text-text-primary tabular-nums">
                      {f.distinct_cases}
                    </span>
                  </button>
                )
              })}
            </div>
          ) : null}

          {/* Experimental ML Second Opinion Toggle & Filter (never alters benchmark outputs) */}
          {mlFeatureAvailable ? (
            <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-border/70 pt-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  role="switch"
                  aria-checked={showMlSecondOpinion}
                  onClick={() => {
                    setShowMlSecondOpinion((prev) => {
                      const next = !prev
                      if (!next) setMlFilter('all')
                      return next
                    })
                  }}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-xs transition ${
                    showMlSecondOpinion
                      ? 'border-dashed border-purple-500 bg-purple-100/80 font-semibold text-purple-950'
                      : 'border-border bg-bg-app text-text-secondary hover:text-text-primary'
                  }`}
                >
                  <FlaskConical className="h-3.5 w-3.5" />
                  <span>Experimental: ML second opinion</span>
                  <span className="rounded bg-black/10 px-1.5 py-0 text-[10px] uppercase tracking-wide">
                    {showMlSecondOpinion ? 'ON' : 'OFF'}
                  </span>
                </button>

                {showMlSecondOpinion ? (
                  <>
                    {(
                      [
                        { key: 'all', label: 'All rows' },
                        {
                          key: 'flagged',
                          label: `ML flagged (${mlFlaggedCount})`,
                        },
                        {
                          key: 'ml_only',
                          label: `ML-only (${mlOnlyCount})`,
                        },
                      ] as const
                    ).map((opt) => (
                      <button
                        key={opt.key}
                        type="button"
                        onClick={() => setMlFilter(opt.key)}
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] transition ${
                          mlFilter === opt.key
                            ? 'border-purple-500 bg-purple-50 font-semibold text-purple-900'
                            : 'border-border bg-bg-app text-text-secondary hover:text-text-primary'
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </>
                ) : null}
              </div>
              {showMlSecondOpinion && mlScoresQuery.data ? (
                <span className="text-[11px] text-text-secondary">
                  Frozen p90 NLL cutoff{' '}
                  <span className="font-mono font-semibold text-text-primary tabular-nums">
                    {mlScoresQuery.data.frozen_threshold.toFixed(4)}
                  </span>{' '}
                  · secondary signal only (rules unchanged)
                </span>
              ) : null}
            </div>
          ) : null}

          {/* Status Filter Chips & Sort Controls */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border/70 pt-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-[11px] font-medium text-text-secondary">
                Status:
              </span>
              {[
                { key: '', label: 'All', count: caseCounts?.n_total_cases },
                {
                  key: 'complete',
                  label: 'Complete',
                  count: caseCounts?.n_complete_cases,
                },
                {
                  key: 'incomplete',
                  label: 'Incomplete',
                  count: caseCounts?.n_incomplete_cases,
                },
              ].map((st) => {
                const active = statusFilter === st.key
                return (
                  <button
                    key={st.label}
                    type="button"
                    onClick={() => {
                      setStatusFilter(st.key)
                      setPage(1)
                    }}
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] transition ${
                      active
                        ? 'border-teal bg-teal-light/70 font-semibold text-teal'
                        : 'border-border bg-bg-app text-text-secondary hover:text-text-primary'
                    }`}
                  >
                    <span>{st.label}</span>
                    {st.count !== undefined ? (
                      <span className="tabular-nums opacity-80">
                        ({st.count})
                      </span>
                    ) : null}
                  </button>
                )
              })}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] text-text-secondary">Sort:</span>
              <button
                type="button"
                onClick={() => {
                  setSortBy('elapsed_minutes')
                  setSortDir((d) =>
                    sortBy === 'elapsed_minutes'
                      ? d === 'desc'
                        ? 'asc'
                        : 'desc'
                      : 'desc',
                  )
                }}
                className={`rounded-lg border px-2.5 py-1 text-[11px] transition ${
                  sortBy === 'elapsed_minutes'
                    ? 'border-primary bg-primary-light/40 font-semibold text-stone-950'
                    : 'border-border bg-bg-app text-text-secondary hover:text-text-primary'
                }`}
              >
                Elapsed Minutes
              </button>
              <button
                type="button"
                onClick={() => {
                  setSortBy('longest_wait_minutes')
                  setSortDir((d) =>
                    sortBy === 'longest_wait_minutes'
                      ? d === 'desc'
                        ? 'asc'
                        : 'desc'
                      : 'desc',
                  )
                }}
                className={`rounded-lg border px-2.5 py-1 text-[11px] transition ${
                  sortBy === 'longest_wait_minutes'
                    ? 'border-primary bg-primary-light/40 font-semibold text-stone-950'
                    : 'border-border bg-bg-app text-text-secondary hover:text-text-primary'
                }`}
              >
                Longest Wait
              </button>
              <select
                value={sortBy}
                onChange={(e) =>
                  setSortBy(
                    e.target.value as NonNullable<CasesQueryParams['sort_by']>,
                  )
                }
                aria-label="Additional sort fields"
                className="rounded-lg border border-border bg-bg-app px-2 py-1 text-[11px]"
              >
                <option value="case_id">Case ID</option>
                <option value="elapsed_minutes">Elapsed Minutes</option>
                <option value="longest_wait_minutes">Longest Wait</option>
                <option value="finding_count">Finding Count</option>
                <option value="step_count">Step Count</option>
                <option value="start_ts">Start Time</option>
                <option value="conformance">Conformance</option>
              </select>
              <button
                type="button"
                onClick={() =>
                  setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
                }
                className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-app px-2 py-1 text-[11px] font-medium hover:bg-stone-100"
              >
                <ArrowDownUp className="h-3 w-3" />
                {sortDir.toUpperCase()}
              </button>
            </div>
          </div>
        </div>
      </Card>

      {/* Virtualized Server-Filtered Cases Table */}
      <Card
        isLoading={casesQuery.isLoading}
        error={casesQuery.error}
        onRetry={() => void casesQuery.refetch()}
        isEmpty={!casesData || items.length === 0}
        emptyTitle="No matching cases"
        emptyDescription="Adjust or reset the conformance, finding, or status filter chips above."
      >
        {casesData ? (
          <div className="space-y-3">
            <div className="flex items-center justify-between text-xs text-text-secondary tabular-nums">
              <span>
                Showing {items.length} of {casesData.total_items} matching cases
              </span>
              {casesData.total_pages > 1 ? (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-app px-2 py-1 text-xs disabled:opacity-40"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" /> Prev
                  </button>
                  <span>
                    Page {casesData.page} / {casesData.total_pages}
                  </span>
                  <button
                    type="button"
                    disabled={page >= casesData.total_pages}
                    onClick={() =>
                      setPage((p) => Math.min(casesData.total_pages, p + 1))
                    }
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-app px-2 py-1 text-xs disabled:opacity-40"
                  >
                    Next <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : null}
            </div>

            <div className="overflow-x-auto rounded-2xl border border-border">
              <div className="min-w-[860px]">
                {/* Sticky Virtualized Grid Header */}
                <div className="grid grid-cols-[92px_minmax(220px,1.5fr)_86px_58px_92px_138px_minmax(180px,1fr)] border-b border-border bg-stone-50/90 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-text-secondary">
                  <div>Case ID</div>
                  <div>Signals & Outcomes</div>
                  <div>Status</div>
                  <div className="text-right">Steps</div>
                  <div className="text-right">Elapsed</div>
                  <div className="text-right">Longest Wait</div>
                  <div className="pl-3">Ordered Path</div>
                </div>

                {/* Virtualized Body */}
                <div
                  ref={scrollContainerRef}
                  className="h-[520px] overflow-y-auto"
                >
                  <div
                    style={{
                      height: `${rowVirtualizer.getTotalSize()}px`,
                      position: 'relative',
                      width: '100%',
                    }}
                  >
                    {rowVirtualizer.getVirtualItems().map((vRow) => {
                      const row = items[vRow.index]
                      const badges = computeCaseBadges(row)
                      const isSelected = selectedCaseId === row.case_id

                      return (
                        <div
                          key={row.case_id}
                          role="button"
                          tabIndex={0}
                          onClick={() => setSelectedCaseId(row.case_id)}
                          onKeyDown={(ev) => {
                            if (ev.key === 'Enter' || ev.key === ' ') {
                              ev.preventDefault()
                              setSelectedCaseId(row.case_id)
                            }
                          }}
                          style={{
                            position: 'absolute',
                            top: 0,
                            left: 0,
                            width: '100%',
                            height: `${vRow.size}px`,
                            transform: `translateY(${vRow.start}px)`,
                          }}
                          className={`grid cursor-pointer grid-cols-[92px_minmax(220px,1.5fr)_86px_58px_92px_138px_minmax(180px,1fr)] items-center border-b border-border/60 px-4 text-xs transition hover:bg-primary-light/15 focus:bg-primary-light/20 focus:outline-none ${
                            isSelected ? 'bg-primary-light/25' : 'bg-bg-card'
                          }`}
                        >
                          <div className="font-mono font-semibold text-text-primary">
                            {row.case_id}
                          </div>

                          <div className="flex flex-wrap items-center gap-1 pr-2 overflow-hidden">
                            {badges.map((b) => (
                              <Badge key={b.key} tone={b.tone}>
                                {b.label}
                              </Badge>
                            ))}
                            {showMlSecondOpinion && mlScoreMap.get(row.case_id)?.ml_flagged ? (
                              <Badge tone="purple" className="border-dashed">
                                <FlaskConical className="h-2.5 w-2.5" />
                                <span>ML second opinion</span>
                                <span className="rounded bg-black/10 px-1 py-0 text-[9px] uppercase">
                                  Exp
                                </span>
                              </Badge>
                            ) : null}
                          </div>

                          <div className="text-text-secondary">
                            {row.status}
                          </div>

                          <div className="text-right tabular-nums text-text-primary">
                            {row.step_count}
                          </div>

                          <div className="text-right font-medium tabular-nums text-text-primary">
                            {formatMinutesCompact(row.elapsed_minutes)}
                          </div>

                          <div className="text-right tabular-nums text-text-secondary">
                            {formatMinutesCompact(row.longest_wait_minutes)}
                          </div>

                          <div
                            className="truncate pl-3 text-[11px] text-text-secondary"
                            title={row.ordered_path.join(' → ')}
                          >
                            {row.ordered_path.join(' → ')}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              </div>
            </div>
          </div>
        ) : null}
      </Card>

      <CaseDetailDrawer caseId={selectedCaseId} onClose={closeDrawer} />
    </div>
  )
}
