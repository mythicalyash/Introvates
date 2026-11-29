import type { CaseEventRow, CaseFinding } from '../../api/types'
import { formatUtcTimestamp } from '../../utils/format'

export interface SimpleFindingDisplay {
  label: string
  reason: string
  expectedLabel: string
  expectedValue: string
  observedLabel: string
  observedValue: string
}

const FINDING_LABELS: Record<string, string> = {
  QUEUE_DELAY: 'Slow handoff',
  SKIPPED_MANDATORY_CONTROL: 'Skipped required step',
  UNAUTHORIZED_FAST_PATH: 'Unapproved shortcut',
  REWORK_LOOP: 'Repeated step (rework)',
  REPEATED_APPROVAL: 'Repeated approval',
  OUT_OF_ORDER: 'Wrong step order',
  EXTRA_ACTIVITY: 'Extra step',
  UNKNOWN_ACTIVITY: 'Unseen step',
}

export function getFindingLabel(findingType: string): string {
  return FINDING_LABELS[findingType] ?? findingType.replace(/_/g, ' ').toLowerCase()
}

function formatMinutesValue(raw: string): string {
  const num = Number(raw)
  if (!Number.isFinite(num)) return raw
  const rounded = Number(num.toFixed(2))
  return `${rounded} min`
}

function formatQueueDelay(f: CaseFinding): SimpleFindingDisplay {
  const reasonMatch = f.reason.match(
    /^Transition '(.+?)' waited ([0-9.]+) min, exceeding (.+?) threshold of ([0-9.]+) min\.$/,
  )
  if (!reasonMatch) {
    return {
      label: getFindingLabel(f.finding_type),
      reason: f.reason,
      expectedLabel: 'Normal limit',
      expectedValue: f.expected,
      observedLabel: 'This case',
      observedValue: f.observed,
    }
  }

  const [, transition, obsRaw, sourceDesc, expRaw] = reasonMatch
  const obsNum = Number(obsRaw)
  const expNum = Number(expRaw)
  const obsFmt = formatMinutesValue(obsRaw)
  const expFmt = formatMinutesValue(expRaw)

  const pctMatch = sourceDesc.match(/p(\d+)\s*\(n=(\d+)\)/i)
  const pct = pctMatch ? pctMatch[1] : null
  const sampleN = pctMatch ? pctMatch[2] : null
  const isGlobalFallback = sourceDesc.toLowerCase().includes('fallback_global')

  const [fromAct, toAct] = transition.split(' -> ', 2)
  const isFromOpen = fromAct === '__OPENED__'
  const handoffPhrase = isFromOpen
    ? `Starting "${toAct ?? transition}" after opening the case`
    : `Waiting from "${fromAct}" to "${toAct}"`

  const baselinePhrase =
    pct && sampleN
      ? isGlobalFallback
        ? `normally ${pct}% of handoffs wait ${expFmt} or less (across ${sampleN} past handoffs)`
        : `normally ${pct}% of past cases wait ${expFmt} or less (from ${sampleN} cases)`
      : `above the usual limit of ${expFmt}`

  const diff = Number((obsNum - expNum).toFixed(2))
  const diffSuffix = diff > 0 ? ` (+${diff} min slower)` : ''

  return {
    label: getFindingLabel(f.finding_type),
    reason: `${handoffPhrase} took ${obsFmt} — ${baselinePhrase}.`,
    expectedLabel: 'Normal limit',
    expectedValue:
      pct && sampleN
        ? `${expFmt} or less (${pct}% of ${sampleN} ${isGlobalFallback ? 'handoffs' : 'past cases'})`
        : `${expFmt} or less`,
    observedLabel: 'This case',
    observedValue: `Waited ${obsFmt}${diffSuffix}`,
  }
}

function formatSkippedMandatory(f: CaseFinding): SimpleFindingDisplay {
  const ctrlMatch = f.expected.match(/^(.+?)\s*\(control=(.+?)\)$/)
  const actName = ctrlMatch ? ctrlMatch[1] : f.expected
  const ctrlLabel = ctrlMatch ? ctrlMatch[2] : 'Required'
  return {
    label: getFindingLabel(f.finding_type),
    reason: `Required step "${actName}" was skipped before this case finished.`,
    expectedLabel: 'Required',
    expectedValue: `Must include "${actName}" (${ctrlLabel})`,
    observedLabel: 'This case',
    observedValue: 'Skipped',
  }
}

function formatExtraOrUnknown(f: CaseFinding): SimpleFindingDisplay {
  const isUnknown = f.finding_type === 'UNKNOWN_ACTIVITY'
  const stepMatch = f.reason.match(/^Observed step (\d+) activity '(.+?)'/)
  const stepNum = stepMatch ? stepMatch[1] : null
  const act = stepMatch ? stepMatch[2] : f.observed
  const stepPrefix = stepNum ? `Step ${stepNum} ("${act}")` : `"${act}"`

  return {
    label: getFindingLabel(f.finding_type),
    reason: isUnknown
      ? `${stepPrefix} has never been seen before in this process.`
      : `${stepPrefix} is an extra step not in the standard playbook.`,
    expectedLabel: 'Normal',
    expectedValue: isUnknown ? 'A known process step' : 'Standard playbook steps only',
    observedLabel: 'This case',
    observedValue: stepNum ? `Ran "${act}" at step ${stepNum}` : `Ran "${act}"`,
  }
}

function formatRepeated(f: CaseFinding): SimpleFindingDisplay {
  const isApproval = f.finding_type === 'REPEATED_APPROVAL'
  const match = f.reason.match(
    /(?:Approval activity|Activity) '(.+?)' (?:repeated|revisited) at step (\d+) (?:after|forming a loop from) step (\d+)\./,
  )
  const act = match ? match[1] : f.observed
  const curStep = match ? match[2] : null
  const prevStep = match ? match[3] : null

  const reason =
    curStep && prevStep
      ? isApproval
        ? `Approval "${act}" ran again at step ${curStep} (already done at step ${prevStep}).`
        : `"${act}" had to be redone at step ${curStep} (already ran at step ${prevStep}).`
      : f.reason

  const observedValue =
    curStep && prevStep
      ? `${isApproval ? 'Repeated' : 'Redone'} at step ${curStep} (first at step ${prevStep})`
      : f.observed

  return {
    label: getFindingLabel(f.finding_type),
    reason,
    expectedLabel: 'Normal',
    expectedValue: isApproval ? `Approve "${act}" once` : `Run "${act}" once`,
    observedLabel: 'This case',
    observedValue,
  }
}

function formatOutOfOrder(f: CaseFinding): SimpleFindingDisplay {
  const match = f.reason.match(
    /^Activity '(.+?)' \(SOP position (\d+)\) executed after later step '(.+?)' \(position (\d+)\)\.$/,
  )
  if (!match) {
    return {
      label: getFindingLabel(f.finding_type),
      reason: f.reason,
      expectedLabel: 'Normal order',
      expectedValue: f.expected,
      observedLabel: 'This case',
      observedValue: f.observed,
    }
  }
  const [, act, pos1, maxAct, pos2] = match
  return {
    label: getFindingLabel(f.finding_type),
    reason: `"${act}" ran out of order — it happened after "${maxAct}", which normally comes later.`,
    expectedLabel: 'Normal order',
    expectedValue: `"${act}" (step ${pos1}) before "${maxAct}" (step ${pos2})`,
    observedLabel: 'This case',
    observedValue: `"${maxAct}" happened before "${act}"`,
  }
}

function formatUnauthorizedShortcut(f: CaseFinding): SimpleFindingDisplay {
  const altRouteMatch = f.reason.match(
    /^Alternative path '(.+?)' executed without valid authorization \((.+?)\)\.$/,
  )
  if (altRouteMatch) {
    const [, routeName, authState] = altRouteMatch
    return {
      label: getFindingLabel(f.finding_type),
      reason: `Took shortcut route "${routeName}" without approval (${authState}).`,
      expectedLabel: 'Approval rule',
      expectedValue: f.expected.replace('=', ' = '),
      observedLabel: 'This case',
      observedValue: `Approval was ${authState} on "${routeName}"`,
    }
  }

  const altActMatch = f.reason.match(
    /^Alternative path activity \((.+?)\) executed without valid authorization \((.+?)\)\.$/,
  )
  if (altActMatch) {
    const [, acts, authState] = altActMatch
    return {
      label: getFindingLabel(f.finding_type),
      reason: `Used shortcut step(s) (${acts}) without approval (${authState}).`,
      expectedLabel: 'Approval rule',
      expectedValue: f.expected.replace('=', ' = '),
      observedLabel: 'This case',
      observedValue: `Approval was ${authState} (${acts})`,
    }
  }

  const skippedMatch = f.reason.match(
    /^Case omitted required non-mandatory SOP step\(s\) \((.+?)\) without an authorized alternative\.$/,
  )
  if (skippedMatch) {
    const [, skipped] = skippedMatch
    return {
      label: getFindingLabel(f.finding_type),
      reason: `Skipped standard step(s) (${skipped}) without using an approved shortcut.`,
      expectedLabel: 'Normal',
      expectedValue: 'Complete standard path or approved shortcut',
      observedLabel: 'This case',
      observedValue: `Skipped ${skipped}`,
    }
  }

  return {
    label: getFindingLabel(f.finding_type),
    reason: f.reason,
    expectedLabel: 'Normal',
    expectedValue: f.expected,
    observedLabel: 'This case',
    observedValue: f.observed,
  }
}

/** Convert technical engine findings into plain-English labels and explanations for UI display. */
export function formatFindingForDisplay(f: CaseFinding): SimpleFindingDisplay {
  switch (f.finding_type) {
    case 'QUEUE_DELAY':
      return formatQueueDelay(f)
    case 'SKIPPED_MANDATORY_CONTROL':
      return formatSkippedMandatory(f)
    case 'EXTRA_ACTIVITY':
    case 'UNKNOWN_ACTIVITY':
      return formatExtraOrUnknown(f)
    case 'REWORK_LOOP':
    case 'REPEATED_APPROVAL':
      return formatRepeated(f)
    case 'OUT_OF_ORDER':
      return formatOutOfOrder(f)
    case 'UNAUTHORIZED_FAST_PATH':
      return formatUnauthorizedShortcut(f)
    default:
      return {
        label: getFindingLabel(f.finding_type),
        reason: f.reason,
        expectedLabel: 'Normal',
        expectedValue: f.expected,
        observedLabel: 'This case',
        observedValue: f.observed,
      }
  }
}

/** Build a human-readable chip label and tooltip for an evidence event ID. */
export function formatEventChipMeta(
  eventId: string,
  event?: CaseEventRow,
): { chipText: string; tooltip: string } {
  if (!event) {
    return { chipText: eventId, tooltip: `Log row ${eventId}` }
  }
  const lc = event.lifecycle ? ` ${event.lifecycle.toLowerCase()}` : ''
  const ts = formatUtcTimestamp(event.timestamp)
  const actor = event.resource ? ` · ${event.resource}` : ''
  return {
    chipText: `${eventId} · ${event.activity}${lc ? ` (${event.lifecycle})` : ''}`,
    tooltip: `${event.activity}${lc} at ${ts}${actor}`,
  }
}

function formatAttributeKey(key: string): string {
  return key
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase())
}

function formatAttributeValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'string') {
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value)) {
      return formatUtcTimestamp(value)
    }
    return value
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'number') return String(value)
  return JSON.stringify(value)
}

/** Convert dynamic case-sheet attributes into labeled key/value pairs for UI display. */
export function formatCaseAttributeEntries(
  attributes: Record<string, unknown> | undefined | null,
): Array<{ key: string; label: string; value: string }> {
  if (!attributes) return []
  return Object.entries(attributes).map(([key, val]) => ({
    key,
    label: formatAttributeKey(key),
    value: formatAttributeValue(val),
  }))
}
