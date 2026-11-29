import { describe, expect, it } from 'vitest'
import type { UnseenRunData } from '../src/api/types'
import { gradeUnseenAgainstKey } from '../src/utils/answerKeyGrader'

const SAMPLE_ROWS: UnseenRunData['rows'] = [
  {
    case_id: 'CASE-001',
    ordered_path: ['Intake', 'Review', 'Approve'],
    elapsed_minutes: 120.5,
    longest_wait: {
      from: 'Intake',
      to: 'Review',
      minutes: 80.2,
      event_ids: ['e1', 'e2'],
    },
    status: 'complete',
    conformance: 'STANDARD',
    impact: 'standard',
    needs_human_approval: false,
    findings: [],
    evidence: {
      event_ids: ['e1', 'e2', 'e3'],
      reconciliation_gap_minutes: 0,
      clock_anomalies: [],
    },
  },
  {
    case_id: 'CASE-002',
    ordered_path: ['Intake', 'Review', 'Review', 'Approve'],
    elapsed_minutes: 310.0,
    longest_wait: {
      from_activity: 'Review',
      to_activity: 'Approve',
      minutes: 210.0,
      event_ids: ['e6', 'e7'],
    },
    status: 'complete',
    conformance: 'DEVIATING',
    impact: 'harmful',
    needs_human_approval: false,
    findings: [
      {
        finding_type: 'REWORK_LOOP',
        severity: 'warning',
        expected: 'single execution',
        observed: '2 executions',
        reason: 'Review repeated',
        event_ids: ['e5', 'e6'],
      },
    ],
    evidence: {
      event_ids: ['e4', 'e5', 'e6', 'e7'],
      reconciliation_gap_minutes: 0,
      clock_anomalies: [],
    },
  },
]

describe('gradeUnseenAgainstKey', () => {
  it('scores 100% parity across pipe, arrow, and JSON paths plus F1 when flagged column is present', () => {
    const csv = [
      'case_id,path,elapsed,longest wait,flagged',
      'CASE-001,"Intake|Review|Approve",120.5,80.2,false',
      'CASE-002,"Intake -> Review -> Review -> Approve",310.0,210.0,true',
    ].join('\n')

    const report = gradeUnseenAgainstKey(SAMPLE_ROWS, csv)
    expect(report.totalKeyCases).toBe(2)
    expect(report.matchedCases).toBe(2)
    expect(report.missingCaseIds).toEqual([])
    expect(report.exactPathMatchPct).toBe(100)
    expect(report.elapsedMaeMinutes).toBeCloseTo(0, 6)
    expect(report.longestWaitMaeMinutes).toBeCloseTo(0, 6)
    expect(report.flaggedMetrics).toEqual({
      f1: 1,
      precision: 1,
      recall: 1,
      tp: 1,
      fp: 0,
      fn: 0,
      tn: 1,
    })
  })

  it('detects path mismatches, elapsed/wait error MAE, missing case IDs, and partial F1', () => {
    const csv = [
      'case_id,ordered_path,elapsed_minutes,longest_wait_minutes,conformance',
      'CASE-001,"Intake -> Review -> Approve",125.5,82.2,DEVIATING',
      'CASE-002,"Intake -> Approve",300.0,200.0,DEVIATING',
      'CASE-999,"Intake -> Approve",50.0,10.0,STANDARD',
    ].join('\n')

    const report = gradeUnseenAgainstKey(SAMPLE_ROWS, csv)
    expect(report.totalKeyCases).toBe(3)
    expect(report.matchedCases).toBe(2)
    expect(report.missingCaseIds).toEqual(['CASE-999'])
    expect(report.exactPathMatches).toBe(1)
    expect(report.exactPathMatchPct).toBeCloseTo(50, 6)
    // Errors: CASE-001 elapsed diff 5.0, wait diff 2.0; CASE-002 elapsed diff 10.0, wait diff 10.0
    expect(report.elapsedMaeMinutes).toBeCloseTo(7.5, 6)
    expect(report.elapsedMaxErrorMinutes).toBeCloseTo(10.0, 6)
    expect(report.longestWaitMaeMinutes).toBeCloseTo(6.0, 6)
    expect(report.longestWaitMaxErrorMinutes).toBeCloseTo(10.0, 6)
    // Flagged: CASE-001 key=DEVIATING(true), obs=STANDARD(false) -> FN=1; CASE-002 key=true, obs=true -> TP=1
    expect(report.flaggedMetrics?.tp).toBe(1)
    expect(report.flaggedMetrics?.fn).toBe(1)
    expect(report.flaggedMetrics?.precision).toBeCloseTo(1, 6)
    expect(report.flaggedMetrics?.recall).toBeCloseTo(0.5, 6)
    expect(report.flaggedMetrics?.f1).toBeCloseTo(2 / 3, 6)
  })

  it('returns null flaggedMetrics when answer-key CSV contains no flag/conformance/findings column', () => {
    const csv = [
      'case_id,path,elapsed,longest wait',
      'CASE-001,"[""Intake"",""Review"",""Approve""]",120.5,80.2',
    ].join('\n')

    const report = gradeUnseenAgainstKey(SAMPLE_ROWS, csv)
    expect(report.exactPathMatchPct).toBe(100)
    expect(report.flaggedMetrics).toBeNull()
  })

  it('throws clear errors for empty or header-invalid answer-key CSVs', () => {
    expect(() => gradeUnseenAgainstKey(SAMPLE_ROWS, '')).toThrow(
      /header row and at least one case row/i,
    )
    expect(() =>
      gradeUnseenAgainstKey(SAMPLE_ROWS, 'id,foo\n1,bar'),
    ).toThrow(/requires at least `case_id` and `path`/i)
  })
})
