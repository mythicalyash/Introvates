import type { ReactNode } from 'react'

export type BadgeTone =
  | 'neutral'
  | 'grey'
  | 'amber'
  | 'teal'
  | 'green'
  | 'purple'
  | 'danger'
  | 'dark'

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: 'bg-stone-100 text-text-secondary border-border',
  grey: 'bg-stone-200/80 text-stone-800 border-stone-300',
  amber: 'bg-primary-light/45 text-amber-900 border-primary/40',
  teal: 'bg-teal-light/70 text-teal border-teal/30',
  green: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  purple: 'bg-purple-100 text-purple-900 border-purple-300',
  danger: 'bg-danger-light/85 text-red-900 border-danger/50',
  dark: 'bg-rail text-white border-rail',
}

export function Badge({
  children,
  tone = 'neutral',
  className = '',
}: {
  children: ReactNode
  tone?: BadgeTone
  className?: string
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium leading-4 ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  )
}

export function EpistemicBadge({
  epistemicType,
  n,
}: {
  epistemicType: string | undefined
  n?: number | null
}) {
  const normalized = (epistemicType ?? 'computed statistic').toLowerCase()
  const tone: BadgeTone =
    normalized === 'observed fact'
      ? 'teal'
      : normalized === 'assumption'
        ? 'amber'
        : 'neutral'

  return (
    <Badge tone={tone}>
      <span>{epistemicType ?? 'computed statistic'}</span>
      {n !== undefined && n !== null ? (
        <span className="opacity-80 tabular-nums">· n={n.toLocaleString()}</span>
      ) : null}
    </Badge>
  )
}

export function ConformanceBadge({ status }: { status: string }) {
  const norm = status.toUpperCase()
  const tone: BadgeTone =
    norm === 'STANDARD' || norm === 'AUTHORIZED_ALTERNATIVE'
      ? 'teal'
      : norm === 'DEVIATING'
        ? 'danger'
        : norm === 'INCOMPLETE'
          ? 'amber'
          : 'neutral'
  return <Badge tone={tone}>{status}</Badge>
}

export function ImpactBadge({ impact }: { impact: string }) {
  const norm = impact.toLowerCase()
  const tone: BadgeTone =
    norm === 'beneficial'
      ? 'teal'
      : norm === 'harmful'
        ? 'danger'
        : norm === 'candidate_beneficial' || norm === 'investigate'
          ? 'amber'
          : 'neutral'
  return <Badge tone={tone}>{impact}</Badge>
}

export function SourceTagBadge({ source }: { source: string }) {
  const norm = source.toLowerCase()
  const tone: BadgeTone = norm.startsWith('workbook:')
    ? 'teal'
    : norm === 'inferred'
      ? 'amber'
      : norm === 'missing'
        ? 'danger'
        : 'neutral'
  return <Badge tone={tone}>{source}</Badge>
}
