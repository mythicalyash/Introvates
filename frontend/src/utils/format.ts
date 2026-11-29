import type { EpistemicType } from '../api/types'

/**
 * Derive a clean human label from any backend domain_id without hardcoding domain names.
 */
export function formatDomainLabel(
  domainId: string | null | undefined,
  explicitLabel?: string | null,
): string {
  if (explicitLabel && explicitLabel.trim()) return explicitLabel.trim()
  if (!domainId) return 'No Dataset Selected'
  if (domainId.startsWith('unseen-')) {
    return `Unseen run (${domainId.slice('unseen-'.length)})`
  }
  const stripped = domainId.replace(/^PS\d+_\d+_/i, '')
  return stripped.replace(/[_-]+/g, ' ').trim() || domainId
}

export function formatMinutes(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  if (Math.abs(value) < 1 && value !== 0) {
    return `${value.toFixed(2)}m`
  }
  if (Math.abs(value) >= 1440) {
    const days = value / 1440
    return `${days.toFixed(1)}d (${Math.round(value).toLocaleString()}m)`
  }
  if (Math.abs(value) >= 60) {
    const hrs = value / 60
    return `${hrs.toFixed(1)}h (${Math.round(value).toLocaleString()}m)`
  }
  return `${value.toFixed(1)}m`
}

export function formatMinutesCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  if (Math.abs(value) >= 1000) {
    return `${Math.round(value).toLocaleString()}m`
  }
  return `${value.toFixed(1)}m`
}

export function formatDurationSplit(value: number | null | undefined): {
  primary: string
  unit: string
  exactMinutes: string | null
} {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return { primary: '—', unit: 'min', exactMinutes: null }
  }
  if (Math.abs(value) >= 1440) {
    return {
      primary: (value / 1440).toFixed(1),
      unit: 'days',
      exactMinutes: `(${Math.round(value).toLocaleString()}m)`,
    }
  }
  if (Math.abs(value) >= 60) {
    return {
      primary: (value / 60).toFixed(1),
      unit: 'hrs',
      exactMinutes: `(${Math.round(value).toLocaleString()}m)`,
    }
  }
  return {
    primary: Math.abs(value) < 1 && value !== 0 ? value.toFixed(2) : value.toFixed(1),
    unit: 'min',
    exactMinutes: null,
  }
}

export function formatPercent(ratio: number | null | undefined, digits = 1): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) return '—'
  return `${(ratio * 100).toFixed(digits)}%`
}

export function formatNumber(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  if (Number.isInteger(value)) return value.toLocaleString()
  return value.toLocaleString(undefined, { maximumFractionDigits: digits })
}

export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return value.toLocaleString(undefined, {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  })
}

export function formatUtcTimestamp(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toISOString().replace('T', ' ').replace(/\.\d+Z$/, ' UTC').replace('+00:00', ' UTC')
}

export function epistemicLabel(kind: string | undefined): EpistemicType | string {
  return kind ?? 'computed statistic'
}
