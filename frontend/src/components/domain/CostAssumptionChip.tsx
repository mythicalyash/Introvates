import { useEffect, useState, type FormEvent } from 'react'
import { Check, Pencil, X } from 'lucide-react'
import {
  useAssumptions,
  useUpdateAssumptions,
} from '../../hooks/useAssumptionsHooks'
import { formatNumber } from '../../utils/format'

export interface EffectiveMoneyGate {
  hasExplicitRate: boolean
  explicitRatePerHour: number | null
  effectiveRatePerHour: number
  casesPerYear: number | null
  rateSourceLabel: string
}

export function useMoneyAssumptionGate(fallbackCasesPerYear?: number): EffectiveMoneyGate {
  const assumptionsQuery = useAssumptions()
  const a = assumptionsQuery.data?.assumptions
  const sources = assumptionsQuery.data?.profile_sources
  const workbookHasCostRates =
    sources?.cost_rates !== undefined &&
    sources.cost_rates !== 'missing' &&
    sources.cost_rates !== 'assumption'

  const rawRate = a?.hourly_cost_rate ?? a?.cost_rate_per_hour ?? null
  const hasExplicitRate = rawRate !== null || workbookHasCostRates
  const effectiveRate = rawRate ?? 0

  return {
    hasExplicitRate,
    explicitRatePerHour: rawRate,
    effectiveRatePerHour: effectiveRate,
    casesPerYear: a?.cases_per_year ?? fallbackCasesPerYear ?? null,
    rateSourceLabel:
      rawRate !== null
        ? 'assumption'
        : workbookHasCostRates
          ? String(sources?.cost_rates ?? 'workbook')
          : 'unset',
  }
}

export function CostAssumptionChip({
  fallbackCasesPerYear,
  onUpdated,
  compact = false,
}: {
  fallbackCasesPerYear?: number
  onUpdated?: () => void
  compact?: boolean
}) {
  const assumptionsQuery = useAssumptions()
  const updateAssumptions = useUpdateAssumptions()
  const gate = useMoneyAssumptionGate(fallbackCasesPerYear)

  const [editing, setEditing] = useState(false)
  const [rateInput, setRateInput] = useState('')
  const [volumeInput, setVolumeInput] = useState('')

  useEffect(() => {
    setEditing(false)
  }, [assumptionsQuery.data?.meta.domain])

  const openEditor = () => {
    setRateInput(
      gate.explicitRatePerHour !== null ? String(gate.explicitRatePerHour) : '',
    )
    const cpy = assumptionsQuery.data?.assumptions.cases_per_year ?? fallbackCasesPerYear
    setVolumeInput(cpy !== null && cpy !== undefined ? String(cpy) : '')
    setEditing((v) => !v)
  }

  const handleSave = (e: FormEvent) => {
    e.preventDefault()
    const trimmedRate = rateInput.trim()
    const nextRate = trimmedRate === '' ? null : Number(trimmedRate)
    if (nextRate !== null && (!Number.isFinite(nextRate) || nextRate < 0)) return

    const trimmedVol = volumeInput.trim()
    const nextVol = trimmedVol === '' ? null : Math.round(Number(trimmedVol))
    if (nextVol !== null && (!Number.isFinite(nextVol) || nextVol < 1)) return

    updateAssumptions.mutate(
      {
        hourly_cost_rate: nextRate,
        cost_rate_per_hour: nextRate,
        cases_per_year: nextVol,
      },
      {
        onSuccess: () => {
          setEditing(false)
          onUpdated?.()
        },
      },
    )
  }

  const handleClearRate = () => {
    updateAssumptions.mutate(
      {
        hourly_cost_rate: null,
        cost_rate_per_hour: null,
      },
      {
        onSuccess: () => {
          setRateInput('')
          setEditing(false)
          onUpdated?.()
        },
      },
    )
  }

  return (
    <div className="relative inline-flex flex-col items-start gap-2">
      <button
        type="button"
        onClick={openEditor}
        data-testid="optimize-cost-assumption-chip"
        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition ${
          gate.hasExplicitRate
            ? 'border-primary/45 bg-primary-light/45 text-amber-950 hover:bg-primary-light/70'
            : 'border-amber-400/70 bg-amber-50 text-amber-950 hover:bg-amber-100'
        }`}
      >
        <span>
          {gate.hasExplicitRate
            ? `Rate: ${formatNumber(gate.effectiveRatePerHour, 2)}/hr · ${gate.rateSourceLabel}`
            : 'Set hourly rate assumption to value savings'}
        </span>
        {!compact && gate.casesPerYear !== null ? (
          <span className="text-[11px] opacity-80 tabular-nums">
            · {gate.casesPerYear.toLocaleString()} cases/yr
          </span>
        ) : null}
        <Pencil className="h-3 w-3 shrink-0" />
      </button>

      {editing ? (
        <form
          onSubmit={handleSave}
          className="z-20 flex flex-wrap items-end gap-2 rounded-xl border border-primary/50 bg-bg-card p-3 text-xs shadow-lg"
        >
          <label className="flex flex-col gap-1">
            <span className="text-[11px] font-medium text-text-secondary">
              Hourly Cost Rate (assumption)
            </span>
            <input
              type="number"
              min={0}
              step="any"
              value={rateInput}
              onChange={(e) => setRateInput(e.target.value)}
              placeholder="e.g. 85"
              className="w-28 rounded-lg border border-border bg-bg-app px-2.5 py-1.5 text-xs text-text-primary focus:border-primary focus:outline-none"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="text-[11px] font-medium text-text-secondary">
              Cases / Year (optional)
            </span>
            <input
              type="number"
              min={1}
              step={1}
              value={volumeInput}
              onChange={(e) => setVolumeInput(e.target.value)}
              placeholder="Auto span"
              className="w-28 rounded-lg border border-border bg-bg-app px-2.5 py-1.5 text-xs text-text-primary focus:border-primary focus:outline-none"
            />
          </label>

          <div className="flex items-center gap-1.5">
            <button
              type="submit"
              disabled={updateAssumptions.isPending}
              className="inline-flex items-center gap-1 rounded-lg bg-primary px-2.5 py-1.5 font-semibold text-stone-950 hover:bg-primary-dark hover:text-white disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5" />
              Save
            </button>
            {gate.explicitRatePerHour !== null ? (
              <button
                type="button"
                disabled={updateAssumptions.isPending}
                onClick={handleClearRate}
                className="rounded-lg border border-border px-2 py-1.5 text-text-secondary hover:border-danger hover:text-danger"
              >
                Unset
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => setEditing(false)}
              aria-label="Cancel editing rate assumption"
              className="rounded-lg border border-border p-1.5 text-text-secondary hover:text-text-primary"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </form>
      ) : null}
    </div>
  )
}
