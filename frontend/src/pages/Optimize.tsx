import { useState } from 'react'
import {
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  Network,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import type { RecommendationItem, SimulationPayload } from '../api/types'
import {
  CostAssumptionChip,
  useMoneyAssumptionGate,
} from '../components/domain/CostAssumptionChip'
import { SopEvolutionPanel } from '../components/domain/SopEvolutionPanel'
import { WhatIfSimulatorDrawer } from '../components/domain/WhatIfSimulatorDrawer'
import { Badge, EpistemicBadge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { useKpis } from '../hooks/useMetricsHooks'
import { useRecommendations } from '../hooks/useOptimizeHooks'
import {
  formatCurrency,
  formatMinutesCompact,
} from '../utils/format'

export function Optimize() {
  const recQuery = useRecommendations()
  const kpisQuery = useKpis()
  const moneyGate = useMoneyAssumptionGate(recQuery.data?.cost_assumptions.cases_per_year)

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [drawerSpec, setDrawerSpec] = useState<SimulationPayload | null>(null)
  const [expandedEvidenceId, setExpandedEvidenceId] = useState<string | null>(
    null,
  )

  const recData = recQuery.data
  const kpis = kpisQuery.data

  const openWhatIfBlank = () => {
    setDrawerSpec(null)
    setDrawerOpen(true)
  }

  const openRecommendationInDrawer = (rec: RecommendationItem) => {
    if (rec.simulation_spec) {
      setDrawerSpec(rec.simulation_spec)
    } else if (rec.target.activity) {
      setDrawerSpec({
        action: 'scale',
        target_type: 'activity',
        activity: rec.target.activity,
        wait_speedup_pct: 0,
        processing_speedup_pct: 0,
      })
    } else {
      setDrawerSpec(null)
    }
    setDrawerOpen(true)
  }

  return (
    <div className="space-y-6">
      {/* Header Control Bar: Editable Cost Assumption Chip + Conformance Strip + Open What-If Drawer */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-bg-card px-5 py-4 shadow-xs">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2.5">
            <Badge tone="amber">Assumption-Gated Valuation</Badge>
            <CostAssumptionChip
              fallbackCasesPerYear={recData?.cost_assumptions.cases_per_year}
            />
          </div>
          {kpis ? (
            <div className="flex flex-wrap items-center gap-3 text-xs text-text-secondary tabular-nums">
              <span>
                Complete cases: <strong className="text-text-primary">{kpis.case_counts.n_complete_cases}</strong>
              </span>
              <span>·</span>
              <span>
                Standard: <strong className="text-teal">{kpis.conformance_summary.standard_count}</strong>
              </span>
              <span>·</span>
              <span>
                Authorized Alt:{' '}
                <strong className="text-emerald-700">
                  {kpis.conformance_summary.authorized_alternative_count}
                </strong>
              </span>
              <span>·</span>
              <span>
                Deviating: <strong className="text-danger">{kpis.conformance_summary.deviating_count}</strong>
              </span>
            </div>
          ) : null}
        </div>

        <button
          type="button"
          onClick={openWhatIfBlank}
          data-testid="open-whatif-drawer-btn"
          className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2.5 text-xs font-semibold text-stone-950 shadow-xs transition hover:bg-primary-dark hover:text-white"
        >
          <SlidersHorizontal className="h-4 w-4" />
          Open What-If Drawer
        </button>
      </div>

      {/* 1. Ranked Recommendations from /api/recommendations */}
      <Card
        title="Ranked Operational Recommendations"
        subtitle={
          recData?.ranking_rule ??
          'Improvements ordered strictly by quantified replay time/cost reduction and compliance recovery.'
        }
        epistemicType={recData?.epistemic_type}
        sampleSize={recData?.recommendations.length}
        isLoading={recQuery.isLoading}
        error={recQuery.error}
        onRetry={() => void recQuery.refetch()}
        isEmpty={!recData || recData.recommendations.length === 0}
      >
        {recData ? (
          <div className="grid gap-4 lg:grid-cols-2">
            {recData.recommendations.map((rec) => {
              const isEvidenceOpen = expandedEvidenceId === rec.action_id
              const hoursSaved = rec.projected_benefit.annual_hours_saved
              const annualCost =
                moneyGate.hasExplicitRate && hoursSaved > 0
                  ? hoursSaved *
                    (moneyGate.explicitRatePerHour ??
                      recData.cost_assumptions.cost_rate_per_hour)
                  : moneyGate.hasExplicitRate
                    ? rec.projected_benefit.annual_cost_savings
                    : null

              const ciLo = rec.projected_benefit.mean_saved_ci_95?.[0]
              const ciHi = rec.projected_benefit.mean_saved_ci_95?.[1]

              return (
                <div
                  key={rec.action_id}
                  className="flex flex-col justify-between space-y-3 rounded-2xl border border-border bg-bg-app/50 p-4 text-xs"
                >
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone="amber">#{rec.rank}</Badge>
                          <Badge tone="neutral">{rec.category}</Badge>
                          <Badge
                            tone={
                              rec.confidence === 'high'
                                ? 'teal'
                                : rec.confidence === 'medium'
                                  ? 'amber'
                                  : 'neutral'
                            }
                          >
                            {rec.confidence} conf
                          </Badge>
                          <EpistemicBadge
                            epistemicType={rec.epistemic_type}
                            n={rec.evidence.sample_size_n}
                          />
                          {rec.insufficient_evidence ? (
                            <Badge tone="amber">Insufficient evidence</Badge>
                          ) : null}
                        </div>
                        <h3 className="text-sm font-semibold text-text-primary">
                          {rec.title}
                        </h3>
                      </div>

                      {rec.simulation_spec || rec.target.activity ? (
                        <button
                          type="button"
                          onClick={() => openRecommendationInDrawer(rec)}
                          className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-rail px-3 py-1.5 text-[11px] font-medium text-white transition hover:bg-rail-hover"
                        >
                          <Sparkles className="h-3 w-3 text-primary" />
                          Simulate in Drawer
                        </button>
                      ) : null}
                    </div>

                    <p className="text-text-secondary">{rec.summary}</p>

                    <div className="grid grid-cols-3 gap-2 rounded-xl border border-border bg-bg-card p-3 text-[11px] tabular-nums">
                      <div>
                        <div className="text-text-muted">Mean Saved / Case</div>
                        <div className="font-semibold text-teal">
                          {formatMinutesCompact(
                            rec.projected_benefit.mean_saved_minutes_per_case,
                          )}
                        </div>
                        {ciLo !== undefined && ciHi !== undefined ? (
                          <div className="text-[10px] text-text-muted">
                            95% CI [{ciLo.toFixed(1)}, {ciHi.toFixed(1)}]m
                          </div>
                        ) : null}
                      </div>

                      <div>
                        <div className="text-text-muted">
                          {annualCost !== null ? 'Est. Annual Value' : 'Annual Time Saved'}
                        </div>
                        {annualCost !== null ? (
                          <>
                            <div className="font-semibold text-primary-dark">
                              {formatCurrency(annualCost)}/yr
                            </div>
                            <div className="text-[10px] text-text-muted">
                              {hoursSaved.toFixed(1)} hrs/yr · assumption
                            </div>
                          </>
                        ) : (
                          <>
                            <div className="font-semibold text-text-primary">
                              {hoursSaved.toFixed(1)} hrs/yr
                            </div>
                            <div className="text-[10px] text-amber-800">
                              Set rate chip for currency
                            </div>
                          </>
                        )}
                      </div>

                      <div>
                        <div className="text-text-muted">Compliance / n</div>
                        <div className="font-semibold text-text-primary">
                          {rec.projected_benefit.compliance_recovery_cases > 0
                            ? `${rec.projected_benefit.compliance_recovery_cases} cases`
                            : `${rec.evidence.sample_size_n} / ${rec.evidence.evaluated_complete_n}`}
                        </div>
                        <div className="text-[10px] text-text-muted">
                          {rec.projected_benefit.compliance_recovery_cases > 0
                            ? 'policy recovery'
                            : 'complete affected'}
                        </div>
                      </div>
                    </div>

                    <p className="text-[11px] italic text-text-muted">
                      Caveat: {rec.caveat}
                    </p>
                  </div>

                  {/* Evidence Links Footer */}
                  <div className="space-y-2 border-t border-border/70 pt-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1">
                        <span className="text-[10px] text-text-muted">
                          Evidence cases:
                        </span>
                        {rec.evidence.example_case_ids.map((cid) => (
                          <Link
                            key={cid}
                            to={`/cases?caseId=${encodeURIComponent(cid)}`}
                            className="rounded bg-bg-card px-1.5 py-0.5 font-mono text-[10px] ring-1 ring-border hover:ring-primary"
                          >
                            {cid}
                          </Link>
                        ))}
                      </div>

                      <div className="flex items-center gap-2">
                        {rec.target.type === 'transition' ? (
                          <Link
                            to="/process-map"
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-teal hover:underline"
                          >
                            <Network className="h-3 w-3" />
                            Process Map
                            <ArrowUpRight className="h-3 w-3" />
                          </Link>
                        ) : (
                          <Link
                            to="/cases?conformance=DEVIATING"
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-teal hover:underline"
                          >
                            Cases Evidence
                            <ArrowUpRight className="h-3 w-3" />
                          </Link>
                        )}
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedEvidenceId(
                              isEvidenceOpen ? null : rec.action_id,
                            )
                          }
                          className="inline-flex items-center gap-0.5 text-[11px] text-text-secondary hover:text-text-primary"
                        >
                          {isEvidenceOpen ? (
                            <ChevronDown className="h-3 w-3" />
                          ) : (
                            <ChevronRight className="h-3 w-3" />
                          )}
                          event_ids ({rec.evidence.event_ids.length})
                        </button>
                      </div>
                    </div>

                    {isEvidenceOpen ? (
                      <div className="rounded-lg border border-border bg-bg-card p-2 font-mono text-[10px] text-text-muted">
                        {rec.evidence.event_ids.join(', ')}
                      </div>
                    ) : null}
                  </div>
                </div>
              )
            })}
          </div>
        ) : null}
      </Card>

      {/* 2. SOP Evolution & Desire-Path Governance */}
      <SopEvolutionPanel />

      {/* Slide-Over What-If Replay Drawer */}
      <WhatIfSimulatorDrawer
        open={drawerOpen}
        initialSpec={drawerSpec}
        onClose={() => setDrawerOpen(false)}
      />
    </div>
  )
}
