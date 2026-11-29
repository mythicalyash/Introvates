import {
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
  Sparkles,
} from 'lucide-react'
import type { CaseDetailData, CaseSummaryItem, VariantItem } from '../../api/types'
import { formatMinutesCompact } from '../../utils/format'
import { Badge } from '../ui/Badge'
import type { MetricMode } from './layoutGraph'

export function ReplayControlBar({
  layer,
  onLayerChange,
  metricMode,
  onMetricChange,
  topK,
  onTopKChange,
  variants,
  selectedVariantId,
  onVariantChange,
  cases,
  replayCaseId,
  onReplayCaseChange,
  replayDetail,
  replayStepIdx,
  isPlaying,
  onTogglePlay,
  onStepDelta,
  onResetReplay,
  onClearReplay,
}: {
  layer: 'observed' | 'standard' | 'diff'
  onLayerChange: (next: 'observed' | 'standard' | 'diff') => void
  metricMode: MetricMode
  onMetricChange: (next: MetricMode) => void
  topK: number
  onTopKChange: (next: number) => void
  variants: VariantItem[]
  selectedVariantId: string
  onVariantChange: (id: string) => void
  cases: CaseSummaryItem[]
  replayCaseId: string
  onReplayCaseChange: (cid: string) => void
  replayDetail: CaseDetailData | undefined
  replayStepIdx: number
  isPlaying: boolean
  onTogglePlay: () => void
  onStepDelta: (delta: number) => void
  onResetReplay: () => void
  onClearReplay: () => void
}) {
  const reworkCandidate = cases.find(
    (c) =>
      c.rework_repeat_total > 0 || c.finding_types.includes('REWORK_LOOP'),
  )

  const path = replayDetail?.trace.ordered_path ?? []
  const currentAct = path[replayStepIdx] ?? null
  const currentProc = replayDetail?.trace.processing?.[replayStepIdx] ?? null
  const interStepWaits =
    replayDetail?.trace.waits.filter((w) => w.from_activity !== null) ?? []
  const initialWait =
    replayDetail?.trace.waits.find((w) => w.from_activity === null) ?? null
  const currentWait =
    replayStepIdx === 0
      ? initialWait
      : interStepWaits[replayStepIdx - 1] ??
        replayDetail?.trace.waits[replayStepIdx] ??
        null

  return (
    <div className="space-y-3 rounded-2xl border border-border bg-bg-card p-4 text-xs shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Layer Switch */}
          <div
            role="tablist"
            aria-label="Process graph layer"
            className="flex rounded-xl border border-border bg-bg-app p-1"
          >
            {(['observed', 'standard', 'diff'] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                role="tab"
                aria-selected={layer === tab}
                onClick={() => onLayerChange(tab)}
                className={`rounded-lg px-3 py-1 capitalize transition ${
                  layer === tab
                    ? 'bg-primary font-semibold text-stone-950 shadow-xs'
                    : 'text-text-secondary hover:text-text-primary'
                }`}
              >
                {tab === 'standard' ? 'Standard SOP' : tab}
              </button>
            ))}
          </div>

          {/* Metric Switch */}
          <div
            role="tablist"
            aria-label="Process map metric display"
            className="flex rounded-xl border border-border bg-bg-app p-1"
          >
            {(['frequency', 'time'] as const).map((m) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={metricMode === m}
                onClick={() => onMetricChange(m)}
                className={`rounded-lg px-3 py-1 capitalize transition ${
                  metricMode === m
                    ? 'bg-rail font-medium text-white shadow-xs'
                    : 'text-text-secondary hover:text-text-primary'
                }`}
              >
                {m}
              </button>
            ))}
          </div>

          {/* Top-k Pulse */}
          <label className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-bg-app px-2.5 py-1.5">
            <span className="text-text-secondary">Top-k pulse:</span>
            <select
              value={topK}
              onChange={(e) => onTopKChange(Number(e.target.value))}
              aria-label="Top k bottleneck pulse count"
              className="bg-transparent font-mono font-semibold text-text-primary focus:outline-none"
            >
              {Array.from({ length: 5 }, (_, idx) => idx + 1).map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        </div>

        {/* Variant Filter & Case Replay Picker */}
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedVariantId}
            onChange={(e) => onVariantChange(e.target.value)}
            aria-label="Filter process map by variant path"
            className="max-w-56 rounded-xl border border-border bg-bg-app px-3 py-1.5 text-xs text-text-primary"
          >
            <option value="">All Variants ({variants.length})</option>
            {variants.map((v) => (
              <option key={v.variant_id} value={v.variant_id}>
                {v.variant_id} · n={v.frequency} · {v.conformance}
              </option>
            ))}
          </select>

          <select
            value={replayCaseId}
            onChange={(e) => onReplayCaseChange(e.target.value)}
            aria-label="Select case for animated token replay"
            className="max-w-60 rounded-xl border border-border bg-bg-app px-3 py-1.5 text-xs text-text-primary"
          >
            <option value="">Case Replay: None</option>
            {cases.map((c) => (
              <option key={c.case_id} value={c.case_id}>
                {c.rework_repeat_total > 0 ? '↻ ' : ''}
                {c.case_id} ({c.conformance} ·{' '}
                {formatMinutesCompact(c.elapsed_minutes)})
              </option>
            ))}
          </select>

          {reworkCandidate && replayCaseId !== reworkCandidate.case_id ? (
            <button
              type="button"
              onClick={() => onReplayCaseChange(reworkCandidate.case_id)}
              className="inline-flex items-center gap-1 rounded-xl border border-orange-300 bg-orange-50 px-3 py-1.5 text-xs font-medium text-orange-900 hover:bg-orange-100"
            >
              <Sparkles className="h-3.5 w-3.5 text-orange-600" />
              Replay Rework ({reworkCandidate.case_id})
            </button>
          ) : null}
        </div>
      </div>

      {/* Live Replay Step Timeline */}
      {replayCaseId ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/40 bg-primary-light/20 px-3.5 py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="dark">Replay {replayCaseId}</Badge>
            {replayDetail ? (
              <>
                <span className="font-semibold text-text-primary tabular-nums">
                  Step {replayStepIdx + 1} / {path.length}: {currentAct}
                </span>
                <span className="text-text-secondary tabular-nums">
                  wait{' '}
                  <strong className="text-teal">
                    {formatMinutesCompact(currentWait?.minutes ?? 0)}
                  </strong>{' '}
                  · proc{' '}
                  <strong className="text-text-primary">
                    {formatMinutesCompact(currentProc?.minutes ?? 0)}
                  </strong>{' '}
                  · total elapsed{' '}
                  <strong className="text-primary-dark">
                    {formatMinutesCompact(replayDetail.trace.elapsed_minutes)}
                  </strong>
                </span>
              </>
            ) : (
              <span className="text-text-secondary">Loading case trace...</span>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => onStepDelta(-1)}
              disabled={replayStepIdx <= 0}
              aria-label="Previous replay step"
              className="rounded-lg border border-border bg-bg-card p-1.5 text-text-primary hover:border-primary disabled:opacity-40"
            >
              <SkipBack className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={onTogglePlay}
              disabled={!replayDetail}
              aria-label={isPlaying ? 'Pause replay' : 'Play replay'}
              className="inline-flex items-center gap-1 rounded-lg bg-primary px-3 py-1.5 font-semibold text-stone-950 hover:bg-primary-dark hover:text-white disabled:opacity-40"
            >
              {isPlaying ? (
                <>
                  <Pause className="h-3.5 w-3.5" /> Pause
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" /> Play
                </>
              )}
            </button>
            <button
              type="button"
              onClick={() => onStepDelta(1)}
              disabled={!replayDetail || replayStepIdx >= path.length - 1}
              aria-label="Next replay step"
              className="rounded-lg border border-border bg-bg-card p-1.5 text-text-primary hover:border-primary disabled:opacity-40"
            >
              <SkipForward className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={onResetReplay}
              aria-label="Restart replay"
              className="rounded-lg border border-border bg-bg-card p-1.5 text-text-secondary hover:text-text-primary"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={onClearReplay}
              className="rounded-lg border border-border bg-bg-card px-2.5 py-1 text-[11px] text-text-secondary hover:text-text-primary"
            >
              Exit
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
