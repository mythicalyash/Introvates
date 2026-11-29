import {
  BaseEdge,
  EdgeLabelRenderer,
  getSmoothStepPath,
  type EdgeProps,
} from '@xyflow/react'
import { RotateCcw } from 'lucide-react'
import { formatMinutesCompact } from '../../utils/format'
import type { TransitionEdgeData } from './layoutGraph'

function computeBackEdgePath(
  sourceX: number,
  sourceY: number,
  targetX: number,
  targetY: number,
  isSelfLoop: boolean,
): { path: string; labelX: number; labelY: number } {
  if (isSelfLoop) {
    const topY = sourceY - 84
    const path = `M ${sourceX.toFixed(1)} ${sourceY.toFixed(1)} C ${(sourceX + 46).toFixed(1)} ${topY.toFixed(1)}, ${(targetX - 46).toFixed(1)} ${topY.toFixed(1)}, ${targetX.toFixed(1)} ${targetY.toFixed(1)}`
    return { path, labelX: (sourceX + targetX) / 2, labelY: topY + 14 }
  }

  const dist = Math.abs(sourceX - targetX)
  const archHeight = Math.max(66, Math.min(180, dist * 0.28))
  const peakY = Math.min(sourceY, targetY) - archHeight
  const path = `M ${sourceX.toFixed(1)} ${sourceY.toFixed(1)} C ${sourceX.toFixed(1)} ${peakY.toFixed(1)}, ${targetX.toFixed(1)} ${peakY.toFixed(1)}, ${targetX.toFixed(1)} ${targetY.toFixed(1)}`
  return {
    path,
    labelX: (sourceX + targetX) / 2,
    labelY: peakY + 18,
  }
}

export function TransitionEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  source,
  target,
  data,
}: EdgeProps) {
  const edgeData = data as TransitionEdgeData
  const {
    processEdge: e,
    metricMode,
    strokeWidth,
    isTopBottleneck,
    bottleneckRank,
    isReplayActive,
    replayWaitLabel,
    isSelected,
    onSelectEdge,
  } = edgeData

  const isRework = Boolean(e.is_rework_edge || source === target)
  const isSelfLoop = source === target

  let edgePath = ''
  let labelX = 0
  let labelY = 0

  if (isRework) {
    const geom = computeBackEdgePath(
      sourceX,
      sourceY,
      targetX,
      targetY,
      isSelfLoop,
    )
    edgePath = geom.path
    labelX = geom.labelX
    labelY = geom.labelY
  } else {
    const [p, lx, ly] = getSmoothStepPath({
      sourceX,
      sourceY,
      sourcePosition,
      targetX,
      targetY,
      targetPosition,
      borderRadius: 16,
    })
    edgePath = p
    labelX = lx
    labelY = ly
  }

  let strokeColor = '#78716C'
  let dashArray: string | undefined
  if (e.diff_status === 'missing_from_observed') {
    strokeColor = '#F87171'
    dashArray = '6 4'
  } else if (isRework) {
    strokeColor = '#EA580C'
  } else if (e.diff_status === 'unexpected_in_observed') {
    strokeColor = '#F59E0B'
  } else if (e.is_authorized_alternative_edge) {
    strokeColor = '#0D9488'
  } else if (e.wait_severity === 'critical') {
    strokeColor = '#EF4444'
  } else if (e.wait_severity === 'elevated') {
    strokeColor = '#D97706'
  } else if (e.wait_severity === 'low') {
    strokeColor = '#0D9488'
  }

  if (isReplayActive) {
    strokeColor = '#D97706'
  }

  const labelText =
    metricMode === 'frequency'
      ? `${e.frequency}`
      : e.mean_wait_minutes !== null
        ? formatMinutesCompact(e.mean_wait_minutes)
        : '—'

  const pathDomId = `xray-edge-path-${id.replace(/[^a-zA-Z0-9_-]/g, '_')}`

  return (
    <>
      {isTopBottleneck ? (
        <path
          d={edgePath}
          fill="none"
          stroke={strokeColor}
          strokeWidth={strokeWidth + 7}
          strokeOpacity={0.26}
          className="animate-pulse pointer-events-none"
        />
      ) : null}

      <path
        id={pathDomId}
        d={edgePath}
        fill="none"
        stroke="transparent"
        strokeWidth={18}
        className="cursor-pointer"
        onClick={() => onSelectEdge(e)}
      />

      <BaseEdge
        id={id}
        path={edgePath}
        style={{
          stroke: strokeColor,
          strokeWidth: isSelected || isReplayActive ? strokeWidth + 2 : strokeWidth,
          strokeDasharray: dashArray,
          opacity: isSelected || isReplayActive || isTopBottleneck ? 1 : 0.85,
        }}
      />

      {isTopBottleneck ? (
        <circle r={4} fill="#EF4444" className="pointer-events-none">
          <animateMotion dur="2.1s" repeatCount="indefinite">
            <mpath href={`#${pathDomId}`} />
          </animateMotion>
        </circle>
      ) : null}

      {isReplayActive ? (
        <circle
          r={6}
          fill="#F59E0B"
          stroke="#1C1917"
          strokeWidth={2}
          className="pointer-events-none"
        >
          <animateMotion dur="0.9s" repeatCount="indefinite">
            <mpath href={`#${pathDomId}`} />
          </animateMotion>
        </circle>
      ) : null}

      <EdgeLabelRenderer>
        <div
          style={{
            transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
          }}
          className="nodrag nopan pointer-events-auto absolute"
        >
          <button
            type="button"
            onClick={() => onSelectEdge(e)}
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium tabular-nums shadow-xs transition focus:outline-none focus:ring-2 focus:ring-primary ${
              isReplayActive
                ? 'border-stone-900 bg-primary text-stone-950 font-semibold'
                : isSelected
                  ? 'border-primary-dark bg-primary-light text-stone-950'
                  : isRework
                    ? 'border-orange-400 bg-orange-50 text-orange-900'
                    : isTopBottleneck
                      ? 'border-danger/60 bg-bg-card text-red-800'
                      : 'border-border bg-bg-card text-text-primary'
            }`}
          >
            {isRework ? <RotateCcw className="h-2.5 w-2.5 text-orange-600" /> : null}
            {bottleneckRank !== null && isTopBottleneck ? (
              <span className="font-bold text-red-700">#{bottleneckRank}</span>
            ) : null}
            <span>{labelText}</span>
            {isReplayActive && replayWaitLabel ? (
              <span className="ml-0.5 rounded bg-stone-950 px-1 text-[9px] text-white">
                {replayWaitLabel}
              </span>
            ) : null}
          </button>
        </div>
      </EdgeLabelRenderer>
    </>
  )
}
