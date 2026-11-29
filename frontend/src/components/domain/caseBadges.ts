import type { BadgeTone } from '../ui/Badge'

export interface CaseBadgeSpec {
  key: string
  label: string
  tone: BadgeTone
}

export function computeCaseBadges(input: {
  conformance: string
  impact: string
  status: string
  finding_types: string[]
  needs_human_approval?: boolean
}): CaseBadgeSpec[] {
  const badges: CaseBadgeSpec[] = []
  const findings = new Set(input.finding_types)

  if (input.status === 'incomplete' || input.conformance === 'INCOMPLETE') {
    badges.push({ key: 'open', label: 'Open', tone: 'grey' })
  }

  if (
    input.conformance === 'AUTHORIZED_ALTERNATIVE' ||
    input.impact === 'beneficial'
  ) {
    badges.push({
      key: 'auth_ben',
      label: 'Authorized/Beneficial',
      tone: 'green',
    })
  }

  if (
    input.impact === 'candidate_beneficial' ||
    findings.has('UNAUTHORIZED_FAST_PATH') ||
    Boolean(input.needs_human_approval)
  ) {
    badges.push({
      key: 'cand_shortcut',
      label: 'Candidate shortcut',
      tone: 'purple',
    })
  }

  if (findings.has('SKIPPED_MANDATORY_CONTROL')) {
    badges.push({
      key: 'ctrl_skip',
      label: 'Control skipped',
      tone: 'danger',
    })
  }

  if (findings.has('REWORK_LOOP') || findings.has('REPEATED_APPROVAL')) {
    badges.push({
      key: 'rework',
      label: 'Rework',
      tone: 'amber',
    })
  }

  if (findings.has('QUEUE_DELAY')) {
    badges.push({
      key: 'queue_delay',
      label: 'Queue delay',
      tone: 'amber',
    })
  }

  if (findings.has('OUT_OF_ORDER')) {
    badges.push({
      key: 'ooo',
      label: 'Out of order',
      tone: 'amber',
    })
  }

  if (findings.has('EXTRA_ACTIVITY') || findings.has('UNKNOWN_ACTIVITY')) {
    badges.push({
      key: 'extra_unknown',
      label: findings.has('UNKNOWN_ACTIVITY') ? 'Unknown step' : 'Extra step',
      tone: 'amber',
    })
  }

  if (badges.length === 0 && input.conformance === 'STANDARD') {
    badges.push({ key: 'standard', label: 'Standard SOP', tone: 'teal' })
  }

  return badges
}
