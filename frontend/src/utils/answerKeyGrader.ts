import type { UnseenRunData } from '../api/types'

export interface AnswerKeyMismatch {
  case_id: string
  pathMatch: boolean
  expectedPath: string[]
  observedPath: string[]
  expectedElapsed: number | null
  observedElapsed: number
  elapsedAbsError: number | null
  expectedLongestWait: number | null
  observedLongestWait: number | null
  longestWaitAbsError: number | null
  expectedFlagged: boolean | null
  observedFlagged: boolean
}

export interface AnswerKeyGradeReport {
  totalKeyCases: number
  matchedCases: number
  missingCaseIds: string[]
  exactPathMatches: number
  exactPathMatchPct: number
  elapsedMaeMinutes: number | null
  elapsedMaxErrorMinutes: number | null
  longestWaitMaeMinutes: number | null
  longestWaitMaxErrorMinutes: number | null
  flaggedMetrics: {
    f1: number
    precision: number
    recall: number
    tp: number
    fp: number
    fn: number
    tn: number
  } | null
  rows: AnswerKeyMismatch[]
}

function normHeader(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(/[\s_-]+/g, '_')
}

function parseCsvMatrix(csvText: string): string[][] {
  const clean = csvText.replace(/^\uFEFF/, '')
  const rows: string[][] = []
  let row: string[] = []
  let cell = ''
  let inQuotes = false

  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i]
    if (inQuotes) {
      if (ch === '"') {
        if (clean[i + 1] === '"') {
          cell += '"'
          i += 1
        } else {
          inQuotes = false
        }
      } else {
        cell += ch
      }
      continue
    }

    if (ch === '"') {
      inQuotes = true
    } else if (ch === ',') {
      row.push(cell)
      cell = ''
    } else if (ch === '\r') {
      if (clean[i + 1] === '\n') i += 1
      row.push(cell)
      rows.push(row)
      row = []
      cell = ''
    } else if (ch === '\n') {
      row.push(cell)
      rows.push(row)
      row = []
      cell = ''
    } else {
      cell += ch
    }
  }

  if (cell.length > 0 || row.length > 0) {
    row.push(cell)
    rows.push(row)
  }

  return rows.filter((r) => r.some((c) => c.trim() !== ''))
}

function parsePathTokens(raw: string): string[] {
  const trimmed = raw.trim()
  if (!trimmed) return []
  if (trimmed.startsWith('[')) {
    try {
      const arr = JSON.parse(trimmed)
      if (Array.isArray(arr)) {
        return arr.map((s) => String(s).trim()).filter(Boolean)
      }
    } catch {
      // Fallback to delimiter split
    }
  }
  const delimiter = trimmed.includes('|')
    ? '|'
    : trimmed.includes('->')
      ? '->'
      : trimmed.includes('→')
        ? '→'
        : ','
  return trimmed
    .split(delimiter)
    .map((s) => s.trim())
    .filter(Boolean)
}

function parseNumericValue(raw: string | undefined): number | null {
  if (!raw || !raw.trim()) return null
  const num = Number(raw.trim())
  return Number.isFinite(num) ? num : null
}

function parseFlagBoolean(
  raw: string | undefined,
  mode: 'flag' | 'conformance' | 'findings',
): boolean | null {
  if (raw === undefined) return null
  const trimmed = raw.trim()
  if (mode === 'flag') {
    if (!trimmed) return null
    const low = trimmed.toLowerCase()
    if (['1', 'true', 'yes', 'y', 'flagged'].includes(low)) return true
    if (['0', 'false', 'no', 'n', 'clean'].includes(low)) return false
    return null
  }
  if (mode === 'conformance') {
    if (!trimmed) return null
    return trimmed.toUpperCase() === 'DEVIATING'
  }
  // findings list / count column
  if (!trimmed || trimmed === '0' || trimmed.toLowerCase() === 'none') {
    return false
  }
  return true
}

function normalizeStep(s: string): string {
  return s.trim().replace(/\s+/g, ' ').toLowerCase()
}

export function gradeUnseenAgainstKey(
  resultRows: UnseenRunData['rows'],
  csvText: string,
): AnswerKeyGradeReport {
  const matrix = parseCsvMatrix(csvText)
  if (matrix.length < 2) {
    throw new Error(
      'Answer-key CSV must contain a header row and at least one case row.',
    )
  }

  const headers = matrix[0].map(normHeader)
  const findCol = (aliases: string[]) =>
    headers.findIndex((h) => aliases.includes(h))

  const caseIdx = findCol(['case_id', 'case', 'id'])
  const pathIdx = findCol(['path', 'ordered_path', 'sequence'])
  const elapsedIdx = findCol(['elapsed', 'elapsed_minutes', 'duration'])
  const waitIdx = findCol([
    'longest_wait',
    'longest_wait_minutes',
    'longestwait',
    'max_wait',
  ])
  const flaggedIdx = findCol(['flagged', 'is_flagged', 'flag'])
  const confIdx = findCol(['conformance', 'conformance_class'])
  const findingsIdx = findCol(['findings', 'finding_types', 'finding_count'])

  if (caseIdx < 0 || pathIdx < 0) {
    throw new Error(
      'Answer-key CSV requires at least `case_id` and `path` (or `ordered_path`) columns.',
    )
  }

  const resultMap = new Map(
    resultRows.map((r) => [r.case_id.trim(), r]),
  )

  const missingCaseIds: string[] = []
  const compared: AnswerKeyMismatch[] = []
  const elapsedErrors: number[] = []
  const waitErrors: number[] = []
  let exactPathMatches = 0
  let tp = 0
  let fp = 0
  let fn = 0
  let tn = 0
  let flagComparableCount = 0

  for (let i = 1; i < matrix.length; i++) {
    const rec = matrix[i]
    const cid = (rec[caseIdx] ?? '').trim()
    if (!cid) continue

    const modelRow = resultMap.get(cid)
    if (!modelRow) {
      missingCaseIds.push(cid)
      continue
    }

    const expectedPath = parsePathTokens(rec[pathIdx] ?? '')
    const observedPath = modelRow.ordered_path
    const pathMatch =
      expectedPath.length === observedPath.length &&
      expectedPath.every(
        (step, idx) => normalizeStep(step) === normalizeStep(observedPath[idx]),
      )
    if (pathMatch) exactPathMatches += 1

    const expectedElapsed =
      elapsedIdx >= 0 ? parseNumericValue(rec[elapsedIdx]) : null
    const observedElapsed = modelRow.elapsed_minutes
    const elapsedAbsError =
      expectedElapsed !== null
        ? Math.abs(observedElapsed - expectedElapsed)
        : null
    if (elapsedAbsError !== null) elapsedErrors.push(elapsedAbsError)

    const expectedLongestWait =
      waitIdx >= 0 ? parseNumericValue(rec[waitIdx]) : null
    const observedLongestWait = modelRow.longest_wait?.minutes ?? 0
    const longestWaitAbsError =
      expectedLongestWait !== null
        ? Math.abs(observedLongestWait - expectedLongestWait)
        : null
    if (longestWaitAbsError !== null) waitErrors.push(longestWaitAbsError)

    let expectedFlagged: boolean | null = null
    if (flaggedIdx >= 0) {
      expectedFlagged = parseFlagBoolean(rec[flaggedIdx], 'flag')
    } else if (confIdx >= 0) {
      expectedFlagged = parseFlagBoolean(rec[confIdx], 'conformance')
    } else if (findingsIdx >= 0) {
      expectedFlagged = parseFlagBoolean(rec[findingsIdx], 'findings')
    }

    const observedFlagged =
      modelRow.findings.length > 0 || modelRow.conformance === 'DEVIATING'

    if (expectedFlagged !== null) {
      flagComparableCount += 1
      if (expectedFlagged && observedFlagged) tp += 1
      else if (!expectedFlagged && observedFlagged) fp += 1
      else if (expectedFlagged && !observedFlagged) fn += 1
      else tn += 1
    }

    compared.push({
      case_id: cid,
      pathMatch,
      expectedPath,
      observedPath,
      expectedElapsed,
      observedElapsed,
      elapsedAbsError,
      expectedLongestWait,
      observedLongestWait,
      longestWaitAbsError,
      expectedFlagged,
      observedFlagged,
    })
  }

  const matchedCases = compared.length
  const precision = tp + fp > 0 ? tp / (tp + fp) : tp + fn === 0 ? 1 : 0
  const recall = tp + fn > 0 ? tp / (tp + fn) : tp + fp === 0 ? 1 : 0
  const f1 =
    precision + recall > 0 ? (2 * precision * recall) / (precision + recall) : 0

  return {
    totalKeyCases: matrix.length - 1,
    matchedCases,
    missingCaseIds,
    exactPathMatches,
    exactPathMatchPct:
      matchedCases > 0 ? (exactPathMatches / matchedCases) * 100 : 0,
    elapsedMaeMinutes:
      elapsedErrors.length > 0
        ? elapsedErrors.reduce((a, b) => a + b, 0) / elapsedErrors.length
        : null,
    elapsedMaxErrorMinutes:
      elapsedErrors.length > 0 ? Math.max(...elapsedErrors) : null,
    longestWaitMaeMinutes:
      waitErrors.length > 0
        ? waitErrors.reduce((a, b) => a + b, 0) / waitErrors.length
        : null,
    longestWaitMaxErrorMinutes:
      waitErrors.length > 0 ? Math.max(...waitErrors) : null,
    flaggedMetrics:
      flagComparableCount > 0
        ? { f1, precision, recall, tp, fp, fn, tn }
        : null,
    rows: compared,
  }
}
