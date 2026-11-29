import { useMemo, useState } from 'react'
import { X } from 'lucide-react'
import type { CaseDetailData } from '../../api/types'
import { formatMinutesCompact, formatUtcTimestamp } from '../../utils/format'
import { Badge } from '../ui/Badge'

interface TimelineSegment {
  id: string
  kind: 'processing' | 'wait' | 'marker'
  lane: string
  label: string
  subLabel: string
  startMs: number
  endMs: number
  durationMin: number
  eventIds: string[]
}

function formatUtcShort(ms: number): string {
  const d = new Date(ms)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toISOString().slice(11, 16) + 'Z'
}

export function ResourceSwimlaneTimeline({
  detail,
  highlightedEventIds,
  highlightLabel,
  onClearHighlight,
  onSelectSegment,
}: {
  detail: CaseDetailData
  highlightedEventIds: Set<string>
  highlightLabel: string | null
  onClearHighlight: () => void
  onSelectSegment?: (eventIds: string[], label: string) => void
}) {
  const [hoveredId, setHoveredId] = useState<string | null>(null)

  const { lanes, segments, t0, t1, spanMs } = useMemo(() => {
    const startMs = Date.parse(detail.trace.start_ts)
    const endMs = Date.parse(detail.trace.end_ts)
    const evTimestamps = detail.events.map((e) => Date.parse(e.timestamp))
    const safeT0 = Number.isFinite(startMs)
      ? startMs
      : evTimestamps.length > 0
        ? Math.min(...evTimestamps)
        : 0
    const safeT1 = Number.isFinite(endMs)
      ? endMs
      : evTimestamps.length > 0
        ? Math.max(...evTimestamps)
        : safeT0 + 60_000
    const totalSpan = Math.max(60_000, safeT1 - safeT0)

    const evById = new Map(detail.events.map((e) => [e.event_id, e]))
    const laneOrder: string[] = []
    const ensureLane = (actor: string | null | undefined) => {
      const label = actor && actor.trim() ? actor.trim() : 'Unassigned'
      if (!laneOrder.includes(label)) laneOrder.push(label)
      return label
    }

    for (const ev of detail.events) {
      ensureLane(ev.resource)
    }
    if (laneOrder.length === 0) {
      laneOrder.push('Case Timeline')
    }

    const built: TimelineSegment[] = []
    const pairedEventIds = new Set<string>()

    // 1. Processing intervals positioned by exact paired Start/Complete timestamps
    detail.trace.processing.forEach((p, idx) => {
      const eStart = evById.get(p.event_ids[0])
      const eEnd = evById.get(p.event_ids[p.event_ids.length - 1])
      if (!eStart || !eEnd) return
      const sMs = Date.parse(eStart.timestamp)
      const cMs = Date.parse(eEnd.timestamp)
      if (!Number.isFinite(sMs) || !Number.isFinite(cMs)) return
      p.event_ids.forEach((eid) => pairedEventIds.add(eid))
      const lane = ensureLane(eStart.resource ?? eEnd.resource)
      built.push({
        id: `proc-${idx}-${p.activity}`,
        kind: 'processing',
        lane,
        label: p.activity,
        subLabel: `${p.minutes.toFixed(1)}m active`,
        startMs: Math.min(sMs, cMs),
        endMs: Math.max(sMs, cMs),
        durationMin: p.minutes,
        eventIds: p.event_ids,
      })
    })

    // 2. Hatched wait gaps positioned strictly by real timestamps
    detail.trace.waits.forEach((w, idx) => {
      if (w.from_activity === null) {
        const destEv = evById.get(w.event_ids[0])
        if (!destEv) return
        const dMs = Date.parse(destEv.timestamp)
        if (!Number.isFinite(dMs) || dMs <= safeT0) return
        const lane = ensureLane(destEv.resource)
        built.push({
          id: `wait-init-${idx}`,
          kind: 'wait',
          lane,
          label: `Initial wait → ${w.to_activity}`,
          subLabel: `${w.minutes.toFixed(1)}m queue`,
          startMs: safeT0,
          endMs: dMs,
          durationMin: w.minutes,
          eventIds: w.event_ids,
        })
        return
      }

      const prevEv = evById.get(w.event_ids[0])
      const nextEv = evById.get(w.event_ids[w.event_ids.length - 1])
      if (!prevEv || !nextEv) return
      const pMs = Date.parse(prevEv.timestamp)
      const nMs = Date.parse(nextEv.timestamp)
      if (!Number.isFinite(pMs) || !Number.isFinite(nMs)) return
      const lane = ensureLane(nextEv.resource ?? prevEv.resource)
      built.push({
        id: `wait-${idx}-${w.to_activity}`,
        kind: 'wait',
        lane,
        label: `Wait: ${w.from_activity} → ${w.to_activity}`,
        subLabel: `${w.minutes.toFixed(1)}m wait`,
        startMs: Math.min(pMs, nMs),
        endMs: Math.max(pMs, nMs),
        durationMin: w.minutes,
        eventIds: w.event_ids,
      })
    })

    // 3. Unpaired single events (e.g. open trailing Start events)
    detail.events.forEach((ev, idx) => {
      if (pairedEventIds.has(ev.event_id)) return
      const tsMs = Date.parse(ev.timestamp)
      if (!Number.isFinite(tsMs)) return
      built.push({
        id: `ev-marker-${idx}-${ev.event_id}`,
        kind: 'marker',
        lane: ensureLane(ev.resource),
        label: `${ev.activity} (${ev.lifecycle ?? 'event'})`,
        subLabel: formatUtcShort(tsMs),
        startMs: tsMs,
        endMs: tsMs,
        durationMin: 0,
        eventIds: [ev.event_id],
      })
    })

    return {
      lanes: laneOrder,
      segments: built,
      t0: safeT0,
      t1: safeT1,
      spanMs: totalSpan,
    }
  }, [detail])

  const hasHighlight = highlightedEventIds.size > 0
  const tickFractions = Array.from({ length: 5 }, (_, i) => i / 4)
  const inspected = segments.find((s) => s.id === hoveredId) ?? null

  return (
    <div className="space-y-3 rounded-2xl border border-border bg-bg-app/60 p-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="font-semibold text-text-primary">
            Resource Swimlane Timeline
          </h4>
          <p className="text-[11px] text-text-secondary">
            Real UTC timestamps ({formatUtcTimestamp(detail.trace.start_ts)} →{' '}
            {formatUtcTimestamp(detail.trace.end_ts)})
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3 w-4 rounded bg-teal" /> Processing
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-3 w-4 rounded border border-amber-400"
              style={{
                backgroundImage:
                  'repeating-linear-gradient(-45deg, rgba(245,158,11,0.28), rgba(245,158,11,0.28) 3px, rgba(255,255,255,0.8) 3px, rgba(255,255,255,0.8) 6px)',
              }}
            />{' '}
            Wait gap
          </span>
          {hasHighlight ? (
            <button
              type="button"
              onClick={onClearHighlight}
              className="inline-flex items-center gap-1 rounded-full border border-primary bg-primary-light/50 px-2.5 py-0.5 font-medium text-stone-950 hover:bg-primary-light"
            >
              <span>Highlight: {highlightLabel ?? `${highlightedEventIds.size} events`}</span>
              <X className="h-3 w-3" />
            </button>
          ) : null}
        </div>
      </div>

      {/* Time axis header */}
      <div className="grid grid-cols-[88px_1fr] items-end gap-2">
        <div className="text-[10px] font-medium uppercase tracking-wide text-text-muted">
          Resource
        </div>
        <div className="relative h-5 border-b border-border text-[10px] font-mono tabular-nums text-text-muted">
          {tickFractions.map((frac) => {
            const tickMs = t0 + frac * (t1 - t0)
            return (
              <span
                key={frac}
                style={{ left: `${frac * 100}%` }}
                className={`absolute bottom-1 ${
                  frac === 0
                    ? 'translate-x-0'
                    : frac === 1
                      ? '-translate-x-full'
                      : '-translate-x-1/2'
                }`}
              >
                {formatUtcShort(tickMs)}
              </span>
            )
          })}
        </div>
      </div>

      {/* Swimlanes */}
      <div className="space-y-1.5">
        {lanes.map((lane) => {
          const laneSegs = segments.filter((s) => s.lane === lane)
          return (
            <div
              key={lane}
              className="grid grid-cols-[88px_1fr] items-center gap-2"
            >
              <div
                className="truncate font-mono text-[11px] font-medium text-text-primary"
                title={lane}
              >
                {lane}
              </div>

              <div className="relative h-9 overflow-hidden rounded-lg border border-border/80 bg-bg-card">
                {/* Guide grid lines */}
                {tickFractions.map((frac) => (
                  <div
                    key={frac}
                    style={{ left: `${frac * 100}%` }}
                    className="pointer-events-none absolute top-0 bottom-0 w-px bg-border/50"
                  />
                ))}

                {laneSegs.map((seg) => {
                  const leftPct = Math.max(
                    0,
                    Math.min(100, ((seg.startMs - t0) / spanMs) * 100),
                  )
                  const widthPct = Math.max(
                    0,
                    Math.min(100 - leftPct, ((seg.endMs - seg.startMs) / spanMs) * 100),
                  )
                  const isMatch = seg.eventIds.some((eid) =>
                    highlightedEventIds.has(eid),
                  )
                  const dimmed = hasHighlight && !isMatch

                  if (seg.kind === 'marker') {
                    return (
                      <button
                        key={seg.id}
                        type="button"
                        onMouseEnter={() => setHoveredId(seg.id)}
                        onClick={() =>
                          onSelectSegment?.(seg.eventIds, seg.label)
                        }
                        title={`${seg.label} (${seg.subLabel})`}
                        style={{ left: `${leftPct}%` }}
                        className={`absolute top-2 h-5 w-2.5 -translate-x-1/2 rotate-45 rounded-[2px] border border-stone-900 bg-primary transition ${
                          dimmed
                            ? 'opacity-30'
                            : isMatch
                              ? 'z-20 ring-2 ring-primary-dark scale-110'
                              : 'z-10'
                        }`}
                      />
                    )
                  }

                  if (seg.kind === 'wait') {
                    return (
                      <button
                        key={seg.id}
                        type="button"
                        onMouseEnter={() => setHoveredId(seg.id)}
                        onClick={() =>
                          onSelectSegment?.(seg.eventIds, seg.label)
                        }
                        title={`${seg.label} (${formatMinutesCompact(seg.durationMin)})`}
                        style={{
                          left: `${leftPct}%`,
                          width: `${Math.max(0.6, widthPct)}%`,
                          minWidth: '4px',
                          backgroundImage: isMatch
                            ? 'repeating-linear-gradient(-45deg, rgba(239,68,68,0.38), rgba(239,68,68,0.38) 4px, rgba(254,226,226,0.92) 4px, rgba(254,226,226,0.92) 8px)'
                            : 'repeating-linear-gradient(-45deg, rgba(245,158,11,0.22), rgba(245,158,11,0.22) 4px, rgba(255,255,255,0.85) 4px, rgba(255,255,255,0.85) 8px)',
                        }}
                        className={`absolute top-2.5 h-4 rounded-[3px] border transition ${
                          isMatch
                            ? 'z-20 border-red-600 ring-2 ring-red-400/60'
                            : dimmed
                              ? 'border-amber-300/60 opacity-25'
                              : 'border-amber-400/80 opacity-90 hover:opacity-100'
                        }`}
                      />
                    )
                  }

                  return (
                    <button
                      key={seg.id}
                      type="button"
                      onMouseEnter={() => setHoveredId(seg.id)}
                      onClick={() =>
                        onSelectSegment?.(seg.eventIds, seg.label)
                      }
                      title={`${seg.label} (${formatMinutesCompact(seg.durationMin)})`}
                      style={{
                        left: `${leftPct}%`,
                        width: `${Math.max(0.8, widthPct)}%`,
                        minWidth: '5px',
                      }}
                      className={`absolute top-1.5 flex h-6 items-center overflow-hidden rounded-md px-1.5 text-[10px] font-medium transition ${
                        isMatch
                          ? 'z-20 bg-primary text-stone-950 ring-2 ring-stone-900 shadow-xs'
                          : dimmed
                            ? 'bg-teal/70 text-white opacity-25'
                            : 'z-10 bg-teal text-white hover:bg-teal/90'
                      }`}
                    >
                      <span className="truncate">
                        {widthPct > 8 ? seg.label : ''}
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>

      {/* Interactive Timeline Inspector */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-bg-card px-3 py-2 text-[11px]">
        {inspected ? (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={inspected.kind === 'wait' ? 'amber' : 'teal'}>
                {inspected.kind}
              </Badge>
              <span className="font-semibold text-text-primary">
                {inspected.label}
              </span>
              <span className="text-text-secondary tabular-nums">
                ({inspected.subLabel}) · {inspected.lane}
              </span>
            </div>
            <span className="font-mono text-[10px] text-text-muted">
              {formatUtcShort(inspected.startMs)} → {formatUtcShort(inspected.endMs)}{' '}
              · [{inspected.eventIds.join(', ')}]
            </span>
          </>
        ) : (
          <span className="text-text-secondary">
            Hover or click any processing block or hatched wait gap to inspect timestamps and event_ids.
          </span>
        )}
      </div>
    </div>
  )
}
