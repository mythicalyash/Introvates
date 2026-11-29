import dagre from '@dagrejs/dagre'
import type { Edge, Node } from '@xyflow/react'
import type { ProcessEdge, ProcessNode } from '../../api/types'

export type MetricMode = 'frequency' | 'time'

export interface ActivityNodeData extends Record<string, unknown> {
  processNode: ProcessNode
  metricMode: MetricMode
  isReplayActive: boolean
  replayStepBadge: string | null
  isSelected: boolean
  onSelectNode: (node: ProcessNode) => void
}

export interface TransitionEdgeData extends Record<string, unknown> {
  processEdge: ProcessEdge
  metricMode: MetricMode
  strokeWidth: number
  isTopBottleneck: boolean
  bottleneckRank: number | null
  isReplayActive: boolean
  replayWaitLabel: string | null
  isSelected: boolean
  onSelectEdge: (edge: ProcessEdge) => void
}

export function buildProcessFlowLayout({
  rawNodes,
  rawEdges,
  metricMode,
  topBottleneckMap,
  variantPath,
  selectedElement,
  replayActiveNode,
  replayActiveEdgeKey,
  replayWaitLabel,
  replayStepBadge,
  onSelectNode,
  onSelectEdge,
}: {
  rawNodes: ProcessNode[]
  rawEdges: ProcessEdge[]
  metricMode: MetricMode
  topBottleneckMap: Map<string, number>
  variantPath: string[] | null
  selectedElement:
    | { kind: 'node'; activity: string }
    | { kind: 'edge'; key: string }
    | null
  replayActiveNode: string | null
  replayActiveEdgeKey: string | null
  replayWaitLabel: string | null
  replayStepBadge: string | null
  onSelectNode: (node: ProcessNode) => void
  onSelectEdge: (edge: ProcessEdge) => void
}): {
  nodes: Array<Node<ActivityNodeData>>
  edges: Array<Edge<TransitionEdgeData>>
} {
  let nodesToShow = rawNodes
  let edgesToShow = rawEdges

  if (variantPath && variantPath.length > 0) {
    const allowedActs = new Set(variantPath)
    const nodeMap = new Map(rawNodes.map((n) => [n.activity, n]))
    nodesToShow = Array.from(allowedActs).map(
      (act) =>
        nodeMap.get(act) ?? {
          activity: act,
          frequency: 0,
          case_count: 0,
          start_frequency: 0,
          end_frequency: 0,
          mean_processing_minutes: null,
          median_processing_minutes: null,
          p90_processing_minutes: null,
          total_processing_minutes: 0,
          mean_initial_wait_minutes: null,
          p90_initial_wait_minutes: null,
          is_standard_step: false,
          is_authorized_alternative_step: false,
          control_label: null,
          diff_status: 'in_standard_and_observed',
          event_ids: [],
        },
    )

    const edgeLookup = new Map(
      rawEdges.map((e) => [`${e.from_activity}|||${e.to_activity}`, e]),
    )
    const variantPairs = new Map<string, ProcessEdge>()
    for (let i = 0; i < variantPath.length - 1; i++) {
      const from = variantPath[i]
      const to = variantPath[i + 1]
      const pairKey = `${from}|||${to}`
      if (!variantPairs.has(pairKey)) {
        const existing = edgeLookup.get(pairKey)
        if (existing) {
          variantPairs.set(pairKey, existing)
        } else {
          variantPairs.set(pairKey, {
            from_activity: from,
            to_activity: to,
            frequency: 0,
            case_count: 0,
            mean_wait_minutes: null,
            median_wait_minutes: null,
            p90_wait_minutes: null,
            total_delay_minutes: 0,
            baseline_p90_wait_minutes: null,
            exceeds_baseline_p90: false,
            is_standard_edge: false,
            is_authorized_alternative_edge: false,
            diff_status: 'unexpected_in_observed',
            delta_vs_baseline_p50_wait: null,
            is_rework_edge: from === to,
            wait_percentile: null,
            wait_severity: 'unknown',
            bottleneck_rank: null,
            related_findings: [],
            example_case_ids: [],
            event_ids: [],
          })
        }
      }
    }
    edgesToShow = Array.from(variantPairs.values())
  }

  const g = new dagre.graphlib.Graph()
  g.setGraph({
    rankdir: 'LR',
    nodesep: 72,
    ranksep: 132,
    marginx: 56,
    marginy: 72,
  })
  g.setDefaultEdgeLabel(() => ({}))

  const nodeW = 196
  const nodeH = 82

  const orderedNodes = [...nodesToShow].sort((a, b) => {
    const ia = a.sop_order_index ?? Number.MAX_SAFE_INTEGER
    const ib = b.sop_order_index ?? Number.MAX_SAFE_INTEGER
    if (ia !== ib) return ia - ib
    return b.frequency - a.frequency
  })

  for (const n of orderedNodes) {
    g.setNode(n.activity, { width: nodeW, height: nodeH })
  }

  // Feed only non-rework forward edges into dagre so cycles never flip canonical LR order.
  const nodeActSet = new Set(orderedNodes.map((n) => n.activity))
  for (const e of edgesToShow) {
    if (
      !e.is_rework_edge &&
      e.from_activity !== e.to_activity &&
      nodeActSet.has(e.from_activity) &&
      nodeActSet.has(e.to_activity)
    ) {
      g.setEdge(e.from_activity, e.to_activity)
    }
  }

  dagre.layout(g)

  const freqs = edgesToShow.map((e) => e.frequency)
  const minFreq = freqs.length > 0 ? Math.min(...freqs) : 0
  const maxFreq = freqs.length > 0 ? Math.max(...freqs) : 0

  const rfNodes: Array<Node<ActivityNodeData>> = orderedNodes.map((n) => {
    const pos = g.node(n.activity)
    const cx = pos?.x ?? 0
    const cy = pos?.y ?? 0
    return {
      id: n.activity,
      type: 'activity',
      position: { x: cx - nodeW / 2, y: cy - nodeH / 2 },
      data: {
        processNode: n,
        metricMode,
        isReplayActive: replayActiveNode === n.activity,
        replayStepBadge: replayActiveNode === n.activity ? replayStepBadge : null,
        isSelected:
          selectedElement?.kind === 'node' &&
          selectedElement.activity === n.activity,
        onSelectNode,
      },
    }
  })

  const rfEdges: Array<Edge<TransitionEdgeData>> = edgesToShow.map((e) => {
    const edgeKey = `${e.from_activity}|||${e.to_activity}`
    const bnRank = topBottleneckMap.get(edgeKey) ?? null
    const isRework = Boolean(e.is_rework_edge || e.from_activity === e.to_activity)
    const freqNorm =
      maxFreq > minFreq
        ? (e.frequency - minFreq) / (maxFreq - minFreq)
        : e.frequency > 0
          ? 0.5
          : 0
    const strokeWidth = 1.75 + freqNorm * 4.75

    return {
      id: edgeKey,
      source: e.from_activity,
      target: e.to_activity,
      sourceHandle: isRework ? 'top-out' : 'right-out',
      targetHandle: isRework ? 'top-in' : 'left-in',
      type: 'transition',
      data: {
        processEdge: e,
        metricMode,
        strokeWidth,
        isTopBottleneck: bnRank !== null,
        bottleneckRank: bnRank,
        isReplayActive: replayActiveEdgeKey === edgeKey,
        replayWaitLabel: replayActiveEdgeKey === edgeKey ? replayWaitLabel : null,
        isSelected:
          selectedElement?.kind === 'edge' && selectedElement.key === edgeKey,
        onSelectEdge,
      },
    }
  })

  return { nodes: rfNodes, edges: rfEdges }
}
