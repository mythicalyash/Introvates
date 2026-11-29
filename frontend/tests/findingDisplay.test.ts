import { describe, expect, it } from 'vitest'
import type { CaseEventRow, CaseFinding } from '../src/api/types'
import {
  formatCaseAttributeEntries,
  formatEventChipMeta,
  formatFindingForDisplay,
  getFindingLabel,
} from '../src/components/domain/findingDisplay'

describe('findingDisplay plain-English formatter', () => {
  it('formats queue delay findings with plain-English percentile explanation', () => {
    const f: CaseFinding = {
      finding_type: 'QUEUE_DELAY',
      severity: 'warning',
      expected: '<= 81.00 min (baseline transition p90 (n=11))',
      observed: '94.00 min',
      reason:
        "Transition 'Step A -> Step B' waited 94.00 min, exceeding baseline transition p90 (n=11) threshold of 81.00 min.",
      event_ids: ['CASE1-03-E', 'CASE1-04-S'],
    }
    const out = formatFindingForDisplay(f)
    expect(out.label).toBe('Slow handoff')
    expect(out.reason).toBe(
      'Waiting from "Step A" to "Step B" took 94 min — normally 90% of past cases wait 81 min or less (from 11 cases).',
    )
    expect(out.expectedLabel).toBe('Normal limit')
    expect(out.expectedValue).toBe('81 min or less (90% of 11 past cases)')
    expect(out.observedLabel).toBe('This case')
    expect(out.observedValue).toBe('Waited 94 min (+13 min slower)')
  })

  it('formats all structural finding types into plain English', () => {
    const skipped = formatFindingForDisplay({
      finding_type: 'SKIPPED_MANDATORY_CONTROL',
      severity: 'critical',
      expected: 'Control X (control=Mandatory)',
      observed: 'omitted',
      reason: "Mandatory control 'Control X' was skipped in completed case.",
      event_ids: ['e1'],
    })
    expect(skipped.label).toBe('Skipped required step')
    expect(skipped.reason).toContain('Required step "Control X" was skipped')

    const rework = formatFindingForDisplay({
      finding_type: 'REWORK_LOOP',
      severity: 'warning',
      expected: "no revisit of 'Step B'",
      observed: "revisited 'Step B' at step 5 (first at step 3)",
      reason: "Activity 'Step B' revisited at step 5 forming a loop from step 3.",
      event_ids: ['e3', 'e4', 'e5'],
    })
    expect(rework.label).toBe('Repeated step (rework)')
    expect(rework.reason).toBe(
      '"Step B" had to be redone at step 5 (already ran at step 3).',
    )

    const approval = formatFindingForDisplay({
      finding_type: 'REPEATED_APPROVAL',
      severity: 'warning',
      expected: "single execution of 'Approve'",
      observed: 'repeated at step 6 (prior step 5)',
      reason: "Approval activity 'Approve' repeated at step 6 after step 5.",
      event_ids: ['e5', 'e6'],
    })
    expect(approval.label).toBe('Repeated approval')
    expect(approval.reason).toBe(
      'Approval "Approve" ran again at step 6 (already done at step 5).',
    )

    const ooo = formatFindingForDisplay({
      finding_type: 'OUT_OF_ORDER',
      severity: 'warning',
      expected: "'Step A' (step 2) before 'Step B' (step 3)",
      observed: "'Step B' preceded 'Step A'",
      reason:
        "Activity 'Step A' (SOP position 2) executed after later step 'Step B' (position 3).",
      event_ids: ['e1', 'e2'],
    })
    expect(ooo.label).toBe('Wrong step order')
    expect(ooo.reason).toContain('"Step A" ran out of order')

    const shortcut = formatFindingForDisplay({
      finding_type: 'UNAUTHORIZED_FAST_PATH',
      severity: 'warning',
      expected: 'route_authorization=Approved',
      observed: "missing on 'Fast route'",
      reason:
        "Alternative path 'Fast route' executed without valid authorization (missing).",
      event_ids: ['e1'],
    })
    expect(shortcut.label).toBe('Unapproved shortcut')
    expect(shortcut.reason).toBe(
      'Took shortcut route "Fast route" without approval (missing).',
    )

    const extra = formatFindingForDisplay({
      finding_type: 'EXTRA_ACTIVITY',
      severity: 'info',
      expected: 'activity in defined SOP routes',
      observed: 'Bonus Step',
      reason: "Observed step 4 activity 'Bonus Step' is not in the workbook SOP.",
      event_ids: ['e4'],
    })
    expect(extra.label).toBe('Extra step')
    expect(extra.reason).toContain('Step 4 ("Bonus Step") is an extra step')

    const unknown = formatFindingForDisplay({
      finding_type: 'UNKNOWN_ACTIVITY',
      severity: 'warning',
      expected: 'activity present in domain SOP or fitted baseline',
      observed: 'Mystery Step',
      reason:
        "Observed step 2 activity 'Mystery Step' has not been observed in the domain SOP or frozen baseline vocabulary.",
      event_ids: ['e2'],
    })
    expect(unknown.label).toBe('Unseen step')
    expect(unknown.reason).toContain('has never been seen before')
  })

  it('formats event chip labels and falls back cleanly for unknown finding types', () => {
    expect(getFindingLabel('CUSTOM_FLAG')).toBe('custom flag')
    const ev: CaseEventRow = {
      event_id: 'CASE1-03-E',
      case_id: 'CASE1',
      activity: 'Step A',
      timestamp: '2026-09-06T21:43:00Z',
      resource: 'R01',
      lifecycle: 'Complete',
      attributes: {},
    }
    const chip = formatEventChipMeta('CASE1-03-E', ev)
    expect(chip.chipText).toBe('CASE1-03-E · Step A (Complete)')
    expect(chip.tooltip).toContain('Step A complete at')
    expect(chip.tooltip).toContain('R01')
  })

  it('formats dynamic case attributes cleanly without hardcoded columns', () => {
    const entries = formatCaseAttributeEntries({
      priority: 'Critical',
      opened_at: '2026-09-01T05:29:00+00:00',
      route_authorization: 'Approved',
      empty_field: null,
    })
    expect(entries.map((e) => e.label)).toEqual([
      'Priority',
      'Opened At',
      'Route Authorization',
      'Empty Field',
    ])
    expect(entries[0].value).toBe('Critical')
    expect(entries[1].value).toContain('2026-09-01')
    expect(entries[2].value).toBe('Approved')
    expect(entries[3].value).toBe('—')
  })
})
