import {
  Component,
  Fragment,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  type ReactNode,
} from 'react'
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock3,
  Download,
  FileCheck2,
  FileSpreadsheet,
  FileUp,
  Play,
  RotateCcw,
  SlidersHorizontal,
  UploadCloud,
  XCircle,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { ApiError } from '../../api/client'
import type { UnseenRunData } from '../../api/types'
import { useDomainContext } from '../../contexts/DomainContext'
import { useRunUnseenBatch } from '../../hooks/useAssumptionsHooks'
import { useDomains } from '../../hooks/useDomains'
import {
  gradeUnseenAgainstKey,
  type AnswerKeyGradeReport,
} from '../../utils/answerKeyGrader'
import {
  formatDomainLabel,
  formatMinutes,
  formatMinutesCompact,
  formatNumber,
} from '../../utils/format'
import { Badge, ConformanceBadge, ImpactBadge } from '../ui/Badge'
import { Card } from '../ui/Card'
import { ErrorState } from '../ui/ErrorState'
import { QualityReportPanel } from '../ui/QualityReportPanel'
import { formatFindingForDisplay, getFindingLabel } from './findingDisplay'

const ACCEPTED_EXTENSIONS = ['.xlsx', '.csv']
const RAW_MAX_UPLOAD_MB = Number(import.meta.env.VITE_MAX_UPLOAD_MB ?? 25)
const MAX_UPLOAD_MB =
  Number.isFinite(RAW_MAX_UPLOAD_MB) && RAW_MAX_UPLOAD_MB > 0
    ? RAW_MAX_UPLOAD_MB
    : 25
const MAX_UPLOAD_BYTES = Math.round(MAX_UPLOAD_MB * 1024 * 1024)

function hasAcceptedExtension(fileName: string): boolean {
  const lower = fileName.trim().toLowerCase()
  return ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext))
}

function triggerDownload(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

interface BoundaryState {
  hasError: boolean
  errorMessage: string
}

class BatchErrorBoundary extends Component<
  { children: ReactNode; onReset: () => void },
  BoundaryState
> {
  state: BoundaryState = { hasError: false, errorMessage: '' }

  static getDerivedStateFromError(error: Error): BoundaryState {
    return {
      hasError: true,
      errorMessage: error.message || 'Unexpected rendering error.',
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="space-y-3 rounded-2xl border border-danger/40 bg-danger-light/40 p-5 text-xs text-red-950">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 font-semibold">
              <XCircle className="h-4 w-4 text-red-700" />
              <span>Workbench recovered from an invalid file or state error</span>
            </div>
            <button
              type="button"
              onClick={() => {
                this.setState({ hasError: false, errorMessage: '' })
                this.props.onReset()
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-bg-card px-3 py-1.5 font-medium text-red-900 hover:bg-red-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Workbench
            </button>
          </div>
          <p className="text-red-800">{this.state.errorMessage}</p>
        </div>
      )
    }
    return this.props.children
  }
}

export function BatchUploadPanel({
  compactTitle = 'Upload & Analyze Unseen Event Log',
}: {
  compactTitle?: string
}) {
  const { activeDomain, setActiveDomain } = useDomainContext()
  const { domains, currentDomain } = useDomains()
  const unseenMutation = useRunUnseenBatch()

  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const keyInputRef = useRef<HTMLInputElement | null>(null)

  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [clientError, setClientError] = useState<Error | null>(null)

  const [targetDomainOverride, setTargetDomainOverride] = useState<string>('')
  const [sheetName, setSheetName] = useState('')
  const [sourceTimezone, setSourceTimezone] = useState('')
  const [columnOverrides, setColumnOverrides] = useState<Record<string, string>>(
    {},
  )

  const [resultFilter, setResultFilter] = useState('')
  const [expandedCase, setExpandedCase] = useState<string | null>(null)

  // Answer-key self-grader state
  const [keyFileName, setKeyFileName] = useState<string | null>(null)
  const [keyError, setKeyError] = useState<string | null>(null)
  const [gradeReport, setGradeReport] = useState<AnswerKeyGradeReport | null>(
    null,
  )
  const [showMismatchesOnly, setShowMismatchesOnly] = useState(false)

  const publicDomains = useMemo(
    () => domains.filter((d) => !d.is_unseen && !d.domain_id.startsWith('unseen-')),
    [domains],
  )
  const fallbackParentDomain =
    currentDomain?.is_unseen && currentDomain.parent_domain
      ? currentDomain.parent_domain
      : currentDomain && !currentDomain.is_unseen
        ? currentDomain.domain_id
        : publicDomains[0]?.domain_id ?? activeDomain ?? ''
  const effectiveDomain = targetDomainOverride || fallbackParentDomain

  const apiErr =
    unseenMutation.error instanceof ApiError ? unseenMutation.error : null
  const isSchemaError =
    apiErr !== null && apiErr.code === 'schema_detection_low_confidence'

  const acceptBatchFile = (file: File | null) => {
    setColumnOverrides({})
    setSheetName('')
    setExpandedCase(null)
    setGradeReport(null)
    setKeyFileName(null)
    setKeyError(null)
    unseenMutation.reset()

    if (!file) {
      setSelectedFile(null)
      setClientError(null)
      return
    }
    if (!hasAcceptedExtension(file.name)) {
      setSelectedFile(null)
      setClientError(
        new Error(
          `Unsupported file "${file.name}". Upload a valid .xlsx workbook or .csv event log.`,
        ),
      )
      return
    }
    if (file.size === 0) {
      setSelectedFile(null)
      setClientError(
        new Error(
          `File "${file.name}" is empty (0 bytes). Provide a populated event log.`,
        ),
      )
      return
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setSelectedFile(null)
      setClientError(
        new Error(
          `File "${file.name}" exceeds the ${MAX_UPLOAD_MB} MB upload limit.`,
        ),
      )
      return
    }
    setClientError(null)
    setSelectedFile(file)
  }

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    acceptBatchFile(e.target.files?.[0] ?? null)
  }

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
    const dropped = e.dataTransfer.files?.[0] ?? null
    acceptBatchFile(dropped)
  }

  const resetAll = () => {
    setSelectedFile(null)
    setClientError(null)
    setSheetName('')
    setSourceTimezone('')
    setColumnOverrides({})
    setExpandedCase(null)
    setGradeReport(null)
    setKeyFileName(null)
    setKeyError(null)
    unseenMutation.reset()
    if (fileInputRef.current) fileInputRef.current.value = ''
    if (keyInputRef.current) keyInputRef.current.value = ''
  }

  const runBatch = (e?: FormEvent) => {
    if (e) e.preventDefault()
    if (!selectedFile || !effectiveDomain) return

    const filteredMapping: Record<string, string> = {}
    if (isSchemaError && apiErr) {
      for (const role of schemaFieldsToConfirm) {
        const chosen =
          columnOverrides[role] ?? apiErr.candidatesByField[role]?.[0]?.column ?? ''
        if (chosen.trim()) {
          filteredMapping[role] = chosen.trim()
        }
      }
    } else {
      for (const [role, col] of Object.entries(columnOverrides)) {
        if (col.trim()) {
          filteredMapping[role] = col.trim()
        }
      }
    }

    setExpandedCase(null)
    setGradeReport(null)
    setKeyError(null)
    setKeyFileName(null)

    unseenMutation.mutate({
      file: selectedFile,
      domain: effectiveDomain,
      columnMapping:
        Object.keys(filteredMapping).length > 0 ? filteredMapping : undefined,
      sheetName: sheetName.trim() || undefined,
      sourceTimezone: sourceTimezone.trim() || undefined,
    })
  }

  const result: UnseenRunData | undefined = unseenMutation.data

  const schemaFieldsToConfirm = apiErr
    ? Array.from(
        new Set([
          ...apiErr.ambiguousFields,
          ...Object.keys(apiErr.candidatesByField),
        ]),
      )
    : []

  const filteredRows = useMemo(() => {
    if (!result) return []
    const q = resultFilter.trim().toLowerCase()
    if (!q) return result.rows
    return result.rows.filter(
      (r) =>
        r.case_id.toLowerCase().includes(q) ||
        r.conformance.toLowerCase().includes(q) ||
        r.ordered_path.some((s) => s.toLowerCase().includes(q)) ||
        r.findings.some((f) => f.finding_type.toLowerCase().includes(q)),
    )
  }, [result, resultFilter])

  const handleAnswerKeyFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null
    if (!file || !result) return

    setKeyFileName(file.name)
    setKeyError(null)

    if (!file.name.toLowerCase().endsWith('.csv')) {
      setGradeReport(null)
      setKeyError('Answer key must be a CSV file (.csv) with case_id and path columns.')
      return
    }
    if (file.size === 0) {
      setGradeReport(null)
      setKeyError(`Answer-key CSV "${file.name}" is empty (0 bytes).`)
      return
    }

    try {
      const text = await file.text()
      const report = gradeUnseenAgainstKey(result.rows, text)
      setGradeReport(report)
    } catch (err) {
      setGradeReport(null)
      setKeyError(
        err instanceof Error
          ? err.message
          : 'Unable to parse answer-key CSV.',
      )
    }
  }

  const displayedGradeRows = useMemo(() => {
    if (!gradeReport) return []
    if (!showMismatchesOnly) return gradeReport.rows
    return gradeReport.rows.filter(
      (r) =>
        !r.pathMatch ||
        (r.elapsedAbsError !== null && r.elapsedAbsError > 0.05) ||
        (r.longestWaitAbsError !== null && r.longestWaitAbsError > 0.05) ||
        (r.expectedFlagged !== null && r.expectedFlagged !== r.observedFlagged),
    )
  }, [gradeReport, showMismatchesOnly])

  return (
    <BatchErrorBoundary onReset={resetAll}>
      <div className="space-y-6">
        {/* Step 1: Big Drag-and-Drop Zone + Domain Selector */}
        <Card
          title={compactTitle}
          subtitle="Runs in strict frozen apply mode against the baseline fitted on the selected public domain. Handles renamed columns, single/multi-sheet workbooks, mixed timestamps, and unseen activities."
          epistemicType="computed statistic"
          headerRight={
            selectedFile || result || clientError || unseenMutation.error ? (
              <button
                type="button"
                onClick={resetAll}
                className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-bg-app px-2.5 py-1 text-xs font-medium text-text-secondary hover:text-text-primary"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset
              </button>
            ) : undefined
          }
        >
          <form onSubmit={runBatch} className="space-y-5">
            {/* Domain Selector Pill Strip */}
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium text-text-primary">
                  Target Baseline Domain
                </span>
                <span className="text-[11px] text-text-secondary">
                  Determines which frozen reference SOP and percentiles are applied
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {publicDomains.map((d) => {
                  const selected = effectiveDomain === d.domain_id
                  return (
                    <button
                      key={d.domain_id}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => setTargetDomainOverride(d.domain_id)}
                      className={`rounded-xl border px-3 py-2 text-xs transition ${
                        selected
                          ? 'border-primary bg-primary-light/45 font-semibold text-amber-950 shadow-xs'
                          : 'border-border bg-bg-app/60 text-text-secondary hover:border-border-strong hover:text-text-primary'
                      }`}
                    >
                      <span>{formatDomainLabel(d.domain_id, d.label)}</span>
                      <span className="ml-1.5 font-mono text-[10px] opacity-75">
                        ({d.baseline_version})
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Big Drag-and-Drop Dropzone */}
            <div
              onDragOver={(e) => {
                e.preventDefault()
                e.stopPropagation()
                setIsDragging(true)
              }}
              onDragLeave={(e) => {
                e.preventDefault()
                e.stopPropagation()
                setIsDragging(false)
              }}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  fileInputRef.current?.click()
                }
              }}
              className={`group flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-9 text-center transition ${
                isDragging
                  ? 'border-primary bg-primary-light/30'
                  : selectedFile
                    ? 'border-teal/60 bg-teal-light/20'
                    : 'border-border-strong bg-bg-app/60 hover:border-primary/70 hover:bg-bg-app'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".xlsx,.csv"
                onChange={handleFileChange}
                className="sr-only"
                aria-label="Upload unseen .xlsx or .csv event log"
              />
              {selectedFile ? (
                <div className="space-y-1.5">
                  <FileCheck2 className="mx-auto h-9 w-9 text-teal" />
                  <div className="text-sm font-medium text-text-primary">
                    {selectedFile.name}
                  </div>
                  <div className="text-xs text-text-secondary tabular-nums">
                    {(selectedFile.size / 1024).toFixed(1)} KB · Ready to evaluate against{' '}
                    <span className="font-medium text-text-primary">
                      {formatDomainLabel(effectiveDomain)}
                    </span>
                  </div>
                  <div className="text-[11px] text-teal">
                    Drop a different file or click to replace
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  <UploadCloud
                    className={`mx-auto h-9 w-9 transition ${
                      isDragging
                        ? 'text-primary-dark'
                        : 'text-text-muted group-hover:text-primary-dark'
                    }`}
                  />
                  <div className="text-sm font-medium text-text-primary">
                    Drag & drop your unseen `.xlsx` or `.csv` event log here
                  </div>
                  <p className="max-w-lg text-xs text-text-secondary">
                    Or click to browse local files. Multi-sheet workbooks, renamed columns,
                    different timestamp formats, and unseen activity names are handled cleanly.
                  </p>
                </div>
              )}
            </div>

            {/* Optional Overrides + Primary Run Button */}
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="flex flex-col gap-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Worksheet (optional)
                  </span>
                  <input
                    type="text"
                    value={sheetName}
                    onChange={(e) => setSheetName(e.target.value)}
                    placeholder="Auto-detect"
                    className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs text-text-primary focus:border-primary focus:outline-none"
                  />
                </label>

                <label className="flex flex-col gap-1 text-xs">
                  <span className="font-medium text-text-secondary">
                    Source Timezone (optional)
                  </span>
                  <input
                    type="text"
                    value={sourceTimezone}
                    onChange={(e) => setSourceTimezone(e.target.value)}
                    placeholder="Auto / IANA (e.g. UTC)"
                    className="rounded-xl border border-border bg-bg-card px-3 py-2 text-xs text-text-primary focus:border-primary focus:outline-none"
                  />
                </label>
              </div>

              <button
                type="submit"
                disabled={
                  !selectedFile || !effectiveDomain || unseenMutation.isPending
                }
                className="inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2.5 text-xs font-semibold text-stone-950 shadow-xs transition hover:bg-primary-dark hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {unseenMutation.isPending ? 'Running analysis...' : 'Run analysis'}
              </button>
            </div>
          </form>

          {/* Column / Sheet Mapping Confirmation on Low-Confidence Detection */}
          {isSchemaError && apiErr ? (
            <div className="mt-5 space-y-4 rounded-2xl border border-primary/50 bg-primary-light/20 p-4">
              <div className="flex items-start gap-2.5">
                <SlidersHorizontal className="mt-0.5 h-4 w-4 shrink-0 text-primary-dark" />
                <div>
                  <h3 className="text-xs font-semibold text-amber-950">
                    Column & Sheet Mapping Confirmation Needed
                  </h3>
                  <p className="mt-0.5 text-xs text-amber-900">
                    {apiErr.message}
                  </p>
                </div>
              </div>

              {apiErr.sheetCandidates.length > 0 ? (
                <div className="space-y-1 text-xs">
                  <label className="font-medium text-text-primary">
                    Select Worksheet
                  </label>
                  <select
                    value={sheetName}
                    onChange={(e) => setSheetName(e.target.value)}
                    className="w-full max-w-md rounded-xl border border-border bg-bg-card px-3 py-2 text-xs"
                  >
                    <option value="">-- Select worksheet --</option>
                    {apiErr.sheetCandidates.map((sc, idx) => {
                      const name = String(
                        sc.sheet_name ?? sc.sheet ?? sc.name ?? idx,
                      )
                      return (
                        <option key={name} value={name}>
                          {name}
                        </option>
                      )
                    })}
                  </select>
                </div>
              ) : null}

              <div className="space-y-3">
                {schemaFieldsToConfirm.map((role) => {
                  const cands = apiErr.candidatesByField[role] ?? []
                  const conf = apiErr.fieldConfidences[role]
                  const isAmb = apiErr.ambiguousFields.includes(role)
                  const val = columnOverrides[role] ?? cands[0]?.column ?? ''
                  return (
                    <div
                      key={role}
                      className={`grid gap-2 rounded-xl border bg-bg-card p-3 md:grid-cols-3 md:items-center ${
                        isAmb ? 'border-primary/60' : 'border-border'
                      }`}
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-xs font-semibold text-text-primary">
                            {role}
                          </span>
                          {conf !== undefined ? (
                            <Badge tone={isAmb ? 'amber' : 'teal'}>
                              {(conf * 100).toFixed(0)}% conf
                            </Badge>
                          ) : null}
                          {isAmb ? (
                            <Badge tone="amber">Confirm</Badge>
                          ) : null}
                        </div>
                        {cands[0]?.sample_values?.length ? (
                          <div className="mt-1 text-[11px] text-text-secondary">
                            Top sample: {cands[0].sample_values.join(', ')}
                          </div>
                        ) : null}
                      </div>

                      <select
                        value={val}
                        onChange={(e) =>
                          setColumnOverrides((prev) => ({
                            ...prev,
                            [role]: e.target.value,
                          }))
                        }
                        className="rounded-lg border border-border bg-bg-app px-2.5 py-1.5 text-xs"
                      >
                        <option value="">-- Choose detected column --</option>
                        {cands.map((c) => (
                          <option key={c.column} value={c.column}>
                            {c.column} ({(c.confidence * 100).toFixed(0)}%:{' '}
                            {c.reasons.join(', ')})
                          </option>
                        ))}
                      </select>

                      <input
                        type="text"
                        value={val}
                        onChange={(e) =>
                          setColumnOverrides((prev) => ({
                            ...prev,
                            [role]: e.target.value,
                          }))
                        }
                        placeholder={`Or type column header for ${role}`}
                        className="rounded-lg border border-border bg-bg-card px-2.5 py-1.5 text-xs"
                      />
                    </div>
                  )
                })}
              </div>

              {apiErr.qualitySummary ? (
                <QualityReportPanel
                  quality={apiErr.qualitySummary}
                  title="Pre-confirmation Ingestion Report"
                />
              ) : null}

              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={() => runBatch()}
                  disabled={unseenMutation.isPending}
                  className="inline-flex items-center gap-2 rounded-xl bg-rail px-4 py-2 text-xs font-medium text-white transition hover:bg-rail-hover"
                >
                  Confirm Mapping & Re-run
                </button>
              </div>
            </div>
          ) : clientError || unseenMutation.error ? (
            <div className="mt-4">
              <ErrorState
                error={clientError ?? unseenMutation.error}
                title="Unable to process uploaded file"
                onRetry={
                  selectedFile && !clientError ? () => runBatch() : undefined
                }
              />
            </div>
          ) : null}
        </Card>

        {/* Results Flow: Data-Quality Report FIRST -> Run Time & Exports -> Results Table -> Optional Answer-Key Self-Grader */}
        {result ? (
          <div className="space-y-6">
            {/* 1. Data-Quality Report FIRST */}
            <Card
              title="1. Data-Quality & Ingestion Report"
              subtitle="Verified schema mapping, confidence scores, timezone provenance, and row validation counts before case evaluation."
              epistemicType="observed fact"
              headerRight={
                <div className="flex items-center gap-2 text-xs">
                  <Badge tone="teal">
                    <Clock3 className="h-3 w-3" />
                    Run time: {result.batch_summary.processing_ms.toFixed(1)} ms
                  </Badge>
                  <Badge tone="neutral">Mode: {result.batch_summary.mode}</Badge>
                </div>
              }
            >
              <QualityReportPanel quality={result.quality_summary} />
            </Card>

            {/* 2. Summary Telemetry & CSV / JSON Export Bar */}
            <Card
              title="2. Run Summary & Exports"
              subtitle={`Evaluated ${result.batch_summary.n_cases} cases in ${result.batch_summary.processing_ms.toFixed(1)} ms under frozen baseline ${result.meta.baseline_version}.`}
              epistemicType={result.batch_summary.epistemic_type}
              sampleSize={result.batch_summary.n_cases}
              headerRight={
                <div className="flex flex-wrap items-center gap-2">
                  {result.domain_id ? (
                    <Link
                      to="/overview"
                      data-testid="open-unseen-in-overview"
                      onClick={() => setActiveDomain(result.domain_id!)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-stone-950 shadow-xs transition hover:bg-primary-dark hover:text-white"
                    >
                      <span>Inspect in Dashboard</span>
                      <ArrowUpRight className="h-3.5 w-3.5" />
                    </Link>
                  ) : null}
                  <button
                    type="button"
                    onClick={() =>
                      triggerDownload(
                        `${result.meta.domain ?? 'batch'}_unseen_results.csv`,
                        result.exports.csv,
                        'text/csv;charset=utf-8',
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-bg-app px-3 py-1.5 text-xs font-medium text-text-primary hover:border-primary hover:bg-stone-100"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Export CSV
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      triggerDownload(
                        `${result.meta.domain ?? 'batch'}_unseen_results.json`,
                        result.exports.json,
                        'application/json;charset=utf-8',
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-bg-app px-3 py-1.5 text-xs font-medium text-text-primary hover:border-primary hover:bg-stone-100"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Export JSON
                  </button>
                </div>
              }
            >
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                  <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                    Evaluated Cases
                  </div>
                  <div className="mt-1 text-xl font-light tabular-nums text-text-primary">
                    {result.batch_summary.n_cases}
                  </div>
                  <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                    {result.batch_summary.n_complete_cases} complete ·{' '}
                    {result.batch_summary.n_incomplete_cases} incomplete
                  </div>
                </div>

                <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                  <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                    Batch Median Elapsed
                  </div>
                  <div className="mt-1 text-xl font-light tabular-nums text-text-primary">
                    {formatMinutes(
                      result.batch_summary.batch_complete_median_minutes,
                    )}
                  </div>
                  <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                    Frozen ref:{' '}
                    {formatMinutesCompact(
                      result.batch_summary.baseline_reference_median_minutes,
                    )}
                  </div>
                </div>

                <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                  <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                    Conformance Breakdown
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {Object.entries(result.batch_summary.conformance_counts).map(
                      ([k, v]) => (
                        <Badge key={k} tone="neutral">
                          {k}: {formatNumber(v, 0)}
                        </Badge>
                      ),
                    )}
                  </div>
                </div>

                <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                  <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                    Unknown Activities
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {result.batch_summary.unknown_activities.length > 0 ? (
                      result.batch_summary.unknown_activities.map((ua) => (
                        <Badge key={ua} tone="danger">
                          <AlertTriangle className="h-3 w-3" />
                          {ua}
                        </Badge>
                      ))
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs text-teal">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        All activities in domain vocabulary
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </Card>

            {/* 3. Results Table */}
            <Card
              title="3. Per-Case Evaluation Results"
              subtitle="Click any case row to expand bottleneck details, reconciliation gap, and log row IDs."
              epistemicType="observed fact"
              sampleSize={filteredRows.length}
              headerRight={
                <input
                  type="search"
                  value={resultFilter}
                  onChange={(e) => setResultFilter(e.target.value)}
                  placeholder="Filter by case_id, activity, bottleneck..."
                  className="w-56 rounded-xl border border-border bg-bg-app px-3 py-1.5 text-xs text-text-primary focus:border-primary focus:outline-none"
                />
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border text-[11px] uppercase tracking-wide text-text-secondary">
                    <tr>
                      <th className="py-2 pr-3 font-medium">Case ID</th>
                      <th className="px-3 py-2 font-medium">Ordered Path</th>
                      <th className="px-3 py-2 font-medium text-right">
                        Elapsed
                      </th>
                      <th className="px-3 py-2 font-medium">Longest Wait</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Conformance</th>
                      <th className="py-2 pl-3 font-medium">
                        Bottlenecks & Proof
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {filteredRows.map((row) => {
                      const isOpen = expandedCase === row.case_id
                      const waitFrom =
                        row.longest_wait?.from ??
                        row.longest_wait?.from_activity ??
                        'opened'
                      const waitTo =
                        row.longest_wait?.to ??
                        row.longest_wait?.to_activity ??
                        ''
                      return (
                        <Fragment key={row.case_id}>
                          <tr
                            onClick={() =>
                              setExpandedCase(isOpen ? null : row.case_id)
                            }
                            className="cursor-pointer align-top transition hover:bg-bg-app/80"
                          >
                            <td className="py-2.5 pr-3 font-mono font-medium text-text-primary whitespace-nowrap">
                              <span className="inline-flex items-center gap-1">
                                {isOpen ? (
                                  <ChevronDown className="h-3.5 w-3.5 text-text-muted" />
                                ) : (
                                  <ChevronRight className="h-3.5 w-3.5 text-text-muted" />
                                )}
                                {row.case_id}
                              </span>
                            </td>

                            <td className="max-w-xs px-3 py-2.5 text-[11px] leading-snug text-text-secondary">
                              {row.ordered_path.join(' → ')}
                            </td>

                            <td className="px-3 py-2.5 text-right tabular-nums font-medium text-text-primary whitespace-nowrap">
                              {formatMinutesCompact(row.elapsed_minutes)}
                            </td>

                            <td className="px-3 py-2.5 text-text-secondary whitespace-nowrap">
                              {row.longest_wait ? (
                                <span className="tabular-nums">
                                  {waitFrom} → {waitTo} (
                                  {formatMinutesCompact(row.longest_wait.minutes)})
                                </span>
                              ) : (
                                '—'
                              )}
                            </td>

                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <Badge
                                tone={
                                  row.status === 'complete' ? 'teal' : 'grey'
                                }
                              >
                                {row.status}
                              </Badge>
                            </td>

                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <div className="flex flex-wrap gap-1">
                                <ConformanceBadge status={row.conformance} />
                                {row.impact && row.impact !== 'standard' ? (
                                  <ImpactBadge impact={row.impact} />
                                ) : null}
                              </div>
                            </td>

                            <td className="py-2.5 pl-3">
                              {row.findings.length > 0 ? (
                                <div className="space-y-1">
                                  <div className="flex flex-wrap gap-1">
                                    {row.findings.map((f, idx) => (
                                      <Badge key={idx} tone="amber">
                                        {getFindingLabel(f.finding_type)} ({f.event_ids.length} log rows)
                                      </Badge>
                                    ))}
                                  </div>
                                  <div className="font-mono text-[10px] text-text-muted">
                                    {row.evidence.event_ids
                                      .slice(0, 3)
                                      .join(', ')}
                                    {row.evidence.event_ids.length > 3
                                      ? ` +${row.evidence.event_ids.length - 3}`
                                      : ''}
                                  </div>
                                </div>
                              ) : (
                                <span className="font-mono text-[10px] text-text-muted">
                                  None · {row.evidence.event_ids.length} ev
                                </span>
                              )}
                            </td>
                          </tr>

                          {isOpen ? (
                            <tr
                              key={`${row.case_id}-detail`}
                              className="bg-bg-app/60"
                            >
                              <td colSpan={7} className="p-3.5">
                                <div className="space-y-2.5 text-xs">
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <div>
                                      <span className="font-medium text-text-primary">
                                        Full Ordered Path ({row.ordered_path.length} steps):{' '}
                                      </span>
                                      <span className="text-text-secondary">
                                        {row.ordered_path.join(' → ')}
                                      </span>
                                    </div>
                                    <span className="font-mono text-[10px] text-text-muted">
                                      reconciliation gap:{' '}
                                      {row.evidence.reconciliation_gap_minutes.toFixed(
                                        2,
                                      )}
                                      m
                                    </span>
                                  </div>

                                  {row.findings.length > 0 ? (
                                    <div className="space-y-1.5">
                                      {row.findings.map((f, idx) => {
                                        const simple = formatFindingForDisplay(f)
                                        return (
                                          <div
                                            key={idx}
                                            className="rounded-lg border border-border bg-bg-card px-3 py-2"
                                          >
                                            <div className="flex items-center justify-between gap-2">
                                              <span className="font-semibold text-text-primary">
                                                {simple.label}
                                              </span>
                                              <Badge tone="neutral">
                                                {f.severity}
                                              </Badge>
                                            </div>
                                            <p className="mt-0.5 text-text-secondary">
                                              {simple.reason}
                                            </p>
                                            <div className="mt-1 grid gap-1 text-[11px] text-text-muted sm:grid-cols-2">
                                              <span>
                                                {simple.expectedLabel}:{' '}
                                                {simple.expectedValue}
                                              </span>
                                              <span>
                                                {simple.observedLabel}:{' '}
                                                {simple.observedValue}
                                              </span>
                                            </div>
                                            <div className="mt-1 font-mono text-[10px] text-text-muted">
                                              Proof log row IDs:{' '}
                                              {f.event_ids.join(', ')}
                                            </div>
                                          </div>
                                        )
                                      })}
                                    </div>
                                  ) : null}

                                  <div className="font-mono text-[10px] text-text-muted">
                                    All supporting event_ids (
                                    {row.evidence.event_ids.length}):{' '}
                                    {row.evidence.event_ids.join(', ')}
                                  </div>
                                </div>
                              </td>
                            </tr>
                          ) : null}
                        </Fragment>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </Card>

            {/* 4. Optional Compare with Answer Key */}
            <Card
              title="4. Compare with Answer Key (Optional Self-Grader)"
              subtitle="Upload a ground-truth CSV (`case_id, path, elapsed, longest wait` + optional `flagged`/`conformance`) to compute exact path match %, duration errors, and flagged-set F1."
              epistemicType="computed statistic"
              sampleSize={gradeReport?.matchedCases}
              headerRight={
                gradeReport || keyError ? (
                  <button
                    type="button"
                    onClick={() => {
                      setGradeReport(null)
                      setKeyFileName(null)
                      setKeyError(null)
                      if (keyInputRef.current) keyInputRef.current.value = ''
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-bg-app px-2.5 py-1 text-xs font-medium text-text-secondary hover:text-text-primary"
                  >
                    Clear key
                  </button>
                ) : undefined
              }
            >
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dashed border-border-strong bg-bg-app/50 p-3.5 text-xs">
                  <div className="flex items-center gap-2.5">
                    <FileSpreadsheet className="h-5 w-5 text-primary-dark" />
                    <div>
                      <div className="font-medium text-text-primary">
                        {keyFileName
                          ? `Loaded key: ${keyFileName}`
                          : 'Upload Answer-Key CSV'}
                      </div>
                      <div className="text-[11px] text-text-secondary">
                        Supports `|` / `→` / `{'->'}` / `,` path delimiters and
                        optional `flagged`, `conformance`, or `findings` columns.
                      </div>
                    </div>
                  </div>

                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-border bg-bg-card px-3.5 py-2 text-xs font-medium text-text-primary shadow-xs transition hover:border-primary">
                    <FileUp className="h-3.5 w-3.5 text-primary-dark" />
                    Select CSV
                    <input
                      ref={keyInputRef}
                      type="file"
                      accept=".csv"
                      onChange={handleAnswerKeyFile}
                      className="sr-only"
                    />
                  </label>
                </div>

                {keyError ? (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-xl border border-danger/40 bg-danger-light/40 p-3 text-xs text-red-900"
                  >
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" />
                    <span>{keyError}</span>
                  </div>
                ) : null}

                {gradeReport ? (
                  <div className="space-y-4">
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                        <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                          Exact Path Match
                        </div>
                        <div className="mt-1 text-2xl font-light tabular-nums text-teal">
                          {gradeReport.exactPathMatchPct.toFixed(1)}%
                        </div>
                        <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                          {gradeReport.exactPathMatches} /{' '}
                          {gradeReport.matchedCases} matched cases
                        </div>
                      </div>

                      <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                        <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                          Elapsed Error (MAE)
                        </div>
                        <div className="mt-1 text-2xl font-light tabular-nums text-text-primary">
                          {gradeReport.elapsedMaeMinutes !== null
                            ? formatMinutesCompact(gradeReport.elapsedMaeMinutes)
                            : 'N/A'}
                        </div>
                        <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                          Max abs err:{' '}
                          {gradeReport.elapsedMaxErrorMinutes !== null
                            ? formatMinutesCompact(
                                gradeReport.elapsedMaxErrorMinutes,
                              )
                            : '—'}
                        </div>
                      </div>

                      <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                        <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                          Longest Wait Error (MAE)
                        </div>
                        <div className="mt-1 text-2xl font-light tabular-nums text-text-primary">
                          {gradeReport.longestWaitMaeMinutes !== null
                            ? formatMinutesCompact(
                                gradeReport.longestWaitMaeMinutes,
                              )
                            : 'N/A'}
                        </div>
                        <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                          Max abs err:{' '}
                          {gradeReport.longestWaitMaxErrorMinutes !== null
                            ? formatMinutesCompact(
                                gradeReport.longestWaitMaxErrorMinutes,
                              )
                            : '—'}
                        </div>
                      </div>

                      <div className="rounded-xl border border-border bg-bg-app/60 p-3">
                        <div className="text-[11px] uppercase tracking-wide text-text-secondary">
                          Flagged Set F1
                        </div>
                        <div className="mt-1 text-2xl font-light tabular-nums text-text-primary">
                          {gradeReport.flaggedMetrics
                            ? `${(gradeReport.flaggedMetrics.f1 * 100).toFixed(1)}%`
                            : 'N/A'}
                        </div>
                        <div className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                          {gradeReport.flaggedMetrics
                            ? `P ${(gradeReport.flaggedMetrics.precision * 100).toFixed(0)}% · R ${(gradeReport.flaggedMetrics.recall * 100).toFixed(0)}% (TP=${gradeReport.flaggedMetrics.tp}, FP=${gradeReport.flaggedMetrics.fp}, FN=${gradeReport.flaggedMetrics.fn})`
                            : 'Upload CSV lacks flagged/conformance column'}
                        </div>
                      </div>
                    </div>

                    {gradeReport.missingCaseIds.length > 0 ? (
                      <div className="rounded-xl border border-primary/40 bg-primary-light/25 px-3 py-2 text-xs text-amber-950">
                        Missing {gradeReport.missingCaseIds.length} answer-key
                        cases in evaluated output:{' '}
                        <span className="font-mono">
                          {gradeReport.missingCaseIds.join(', ')}
                        </span>
                      </div>
                    ) : null}

                    <div className="flex items-center justify-between text-xs">
                      <span className="text-text-secondary">
                        Showing {displayedGradeRows.length} of{' '}
                        {gradeReport.rows.length} compared cases
                      </span>
                      <label className="inline-flex cursor-pointer items-center gap-2 text-text-secondary">
                        <input
                          type="checkbox"
                          checked={showMismatchesOnly}
                          onChange={(e) =>
                            setShowMismatchesOnly(e.target.checked)
                          }
                          className="rounded border-border text-primary focus:ring-primary"
                        />
                        Mismatches only
                      </label>
                    </div>

                    {displayedGradeRows.length > 0 ? (
                      <div className="overflow-x-auto rounded-xl border border-border">
                        <table className="w-full text-left text-xs">
                          <thead className="border-b border-border bg-bg-app/70 text-[11px] uppercase tracking-wide text-text-secondary">
                            <tr>
                              <th className="px-3 py-2 font-medium">Case ID</th>
                              <th className="px-3 py-2 font-medium">Path</th>
                              <th className="px-3 py-2 font-medium text-right">
                                Elapsed Err
                              </th>
                              <th className="px-3 py-2 font-medium text-right">
                                Wait Err
                              </th>
                              <th className="px-3 py-2 font-medium">
                                Flagged Match
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border/70">
                            {displayedGradeRows.map((row) => (
                              <tr key={row.case_id}>
                                <td className="px-3 py-2 font-mono font-medium text-text-primary">
                                  {row.case_id}
                                </td>
                                <td className="px-3 py-2">
                                  {row.pathMatch ? (
                                    <Badge tone="teal">Exact Match</Badge>
                                  ) : (
                                    <div className="space-y-0.5 text-[11px]">
                                      <Badge tone="danger">Mismatch</Badge>
                                      <div className="text-text-secondary">
                                        Key: {row.expectedPath.join(' → ')}
                                      </div>
                                      <div className="text-text-muted">
                                        Obs: {row.observedPath.join(' → ')}
                                      </div>
                                    </div>
                                  )}
                                </td>
                                <td className="px-3 py-2 text-right tabular-nums text-text-secondary">
                                  {row.elapsedAbsError !== null
                                    ? `${row.elapsedAbsError.toFixed(2)}m`
                                    : '—'}
                                </td>
                                <td className="px-3 py-2 text-right tabular-nums text-text-secondary">
                                  {row.longestWaitAbsError !== null
                                    ? `${row.longestWaitAbsError.toFixed(2)}m`
                                    : '—'}
                                </td>
                                <td className="px-3 py-2">
                                  {row.expectedFlagged === null ? (
                                    <span className="text-text-muted">N/A</span>
                                  ) : row.expectedFlagged ===
                                    row.observedFlagged ? (
                                    <Badge tone="teal">
                                      Match ({row.observedFlagged ? 'Flagged' : 'Clean'})
                                    </Badge>
                                  ) : (
                                    <Badge tone="danger">
                                      Key={String(row.expectedFlagged)} · Obs=
                                      {String(row.observedFlagged)}
                                    </Badge>
                                  )}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <div className="rounded-xl border border-teal/30 bg-teal-light/30 px-3 py-2.5 text-xs text-teal">
                        Zero mismatches across all {gradeReport.matchedCases}{' '}
                        evaluated cases.
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            </Card>
          </div>
        ) : null}
      </div>
    </BatchErrorBoundary>
  )
}
