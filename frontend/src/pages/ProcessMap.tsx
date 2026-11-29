import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Layers } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import type { ProcessEdge, ProcessNode } from '../api/types'
import { CaseDetailDrawer } from '../components/domain/CaseDetailDrawer'
import { ActivityNode } from '../components/process-map/ActivityNode'
import {
  InspectorPanel,
  type SelectedGraphElement,
} from '../components/process-map/InspectorPanel'
import {
  buildProcessFlowLayout,
  type MetricMode,
} from '../components/process-map/layoutGraph'
import { ReplayControlBar } from '../components/process-map/ReplayControlBar'
import { TransitionEdge } from '../components/process-map/TransitionEdge'
import { Badge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { useDomainContext } from '../contexts/DomainContext'
import { useCaseDetail, useCases } from '../hooks/useCaseHooks'
import {
  useBottlenecks,
  useProcessGraph,
  useVariants,
} from '../hooks/useFlowHooks'
import { formatMinutesCompact } from '../utils/format'

const NODE_TYPES = { activity: ActivityNode }
const EDGE_TYPES = { transition: TransitionEdge }

function ProcessMapCanvas() {
  const [searchParams] = useSearchParams()
  const { activeDomain } = useDomainContext()
  const { fitView } = useReactFlow()

  const [layer, setLayer] = useState<'observed' | 'standard' | 'diff'>(
    'observed',
  )
  const [metricMode, setMetricMode] = useState<MetricMode>('frequency')
  const [topK, setTopK] = useState(3)
  const [selectedVariantId, setSelectedVariantId] = useState(
    searchParams.get('variant') ?? '',
  )
  const [selected, setSelected] = useState<SelectedGraphElement>(null)
  const [drawerCaseId, setDrawerCaseId] = useState<string | null>(null)
  const [showLegend, setShowLegend] = useState(true)

  const [replayCaseId, setReplayCaseId] = useState('')
  const [replayStepIdx, setReplayStepIdx] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)

  const graphQuery = useProcessGraph(layer)
  const bottlenecksQuery = useBottlenecks(topK)
  const allStatsBottlenecksQuery = useBottlenecks()
  const variantsQuery = useVariants(true)
  const casesQuery = useCases({ page: 1, page_size: 100, sort_by: 'case_id', sort_dir: 'asc' })
  const replayDetailQuery = useCaseDetail(replayCaseId || null)

  const graph = graphQuery.data
  const topBottlenecks = bottlenecksQuery.data?.bottlenecks ?? []
  const variants = variantsQuery.data?.variants ?? []
  const casesList = casesQuery.data?.items ?? []
  const replayDetail = replayDetailQuery.data

  // Reset UI selections when switching dataset
  useEffect(() => {
    setSelectedVariantId('')
    setSelected(null)
    setReplayCaseId('')
    setReplayStepIdx(0)
    setIsPlaying(false)
    setDrawerCaseId(null)
  }, [activeDomain])

  // Deep-link ?from=...&to=..., ?variant=..., or ?node=...
  const focusFrom = searchParams.get('from')
  const focusTo = searchParams.get('to')
  const focusVariant = searchParams.get('variant')
  const focusNode = searchParams.get('node')
  useEffect(() => {
    if (focusVariant) {
      setSelectedVariantId(focusVariant)
    }
  }, [focusVariant])
  useEffect(() => {
    if (!graph || !focusNode) return
    const matchedNode = graph.nodes.find(
      (n) =>
        n.activity === focusNode ||
        n.activity.toLowerCase() === focusNode.toLowerCase(),
    )
    if (matchedNode) {
      setSelected({ kind: 'node', node: matchedNode })
    }
  }, [graph, focusNode])
  useEffect(() => {
    if (!graph || !focusFrom || !focusTo) return
    const matched = graph.edges.find(
      (e) => e.from_activity === focusFrom && e.to_activity === focusTo,
    )
    if (matched) {
      setSelected({ kind: 'edge', edge: matched })
    }
  }, [graph, focusFrom, focusTo])

  // Case replay playback timer
  const replayPath = replayDetail?.trace.ordered_path ?? []
  useEffect(() => {
    if (!isPlaying || replayPath.length === 0) return
    const id = window.setInterval(() => {
      setReplayStepIdx((prev) => {
        if (prev >= replayPath.length - 1) {
          setIsPlaying(false)
          return prev
        }
        return prev + 1
      })
    }, 1100)
    return () => window.clearInterval(id)
  }, [isPlaying, replayPath.length])

  // Keyboard shortcuts for Case Replay (Space play/pause, Left/Right step)
  useEffect(() => {
    if (!replayCaseId) return
    const onKey = (ev: KeyboardEvent) => {
      const tag = (ev.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return
      if (ev.key === ' ') {
        ev.preventDefault()
        setIsPlaying((p) => !p)
      } else if (ev.key === 'ArrowRight') {
        setReplayStepIdx((i) =>
          Math.min(Math.max(0, replayPath.length - 1), i + 1),
        )
      } else if (ev.key === 'ArrowLeft') {
        setReplayStepIdx((i) => Math.max(0, i - 1))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [replayCaseId, replayPath.length])

  const selectedVariant = variants.find((v) => v.variant_id === selectedVariantId)
  const variantPath = replayCaseId && replayDetail
    ? replayDetail.trace.ordered_path
    : selectedVariant
      ? selectedVariant.path
      : null

  const topBottleneckMap = useMemo(() => {
    const map = new Map<string, number>()
    for (const b of topBottlenecks) {
      map.set(`${b.from_activity}|||${b.to_activity}`, b.rank)
    }
    return map
  }, [topBottlenecks])

  const replayActiveNode =
    replayCaseId && replayPath[replayStepIdx] ? replayPath[replayStepIdx] : null
  const replayActiveEdgeKey =
    replayCaseId && replayStepIdx > 0 && replayPath[replayStepIdx - 1]
      ? `${replayPath[replayStepIdx - 1]}|||${replayPath[replayStepIdx]}`
      : null

  const interStepWaits =
    replayDetail?.trace.waits.filter((w) => w.from_activity !== null) ?? []
  const activeWaitObj =
    replayCaseId && replayDetail && replayStepIdx > 0
      ? interStepWaits[replayStepIdx - 1] ??
        replayDetail.trace.waits[replayStepIdx] ??
        null
      : null

  const handleSelectNode = useCallback((node: ProcessNode) => {
    setSelected({ kind: 'node', node })
  }, [])

  const handleSelectEdge = useCallback((edge: ProcessEdge) => {
    setSelected({ kind: 'edge', edge })
  }, [])

  const { nodes, edges } = useMemo(() => {
    if (!graph) return { nodes: [], edges: [] }
    return buildProcessFlowLayout({
      rawNodes: graph.nodes,
      rawEdges: graph.edges,
      metricMode,
      topBottleneckMap,
      variantPath,
      selectedElement: selected
        ? selected.kind === 'node'
          ? { kind: 'node', activity: selected.node.activity }
          : {
              kind: 'edge',
              key: `${selected.edge.from_activity}|||${selected.edge.to_activity}`,
            }
        : null,
      replayActiveNode,
      replayActiveEdgeKey,
      replayWaitLabel: activeWaitObj
        ? `wait ${formatMinutesCompact(activeWaitObj.minutes)}`
        : null,
      replayStepBadge: replayActiveNode
        ? `Step ${replayStepIdx + 1}/${replayPath.length}`
        : null,
      onSelectNode: handleSelectNode,
      onSelectEdge: handleSelectEdge,
    })
  }, [
    graph,
    metricMode,
    topBottleneckMap,
    variantPath,
    selected,
    replayActiveNode,
    replayActiveEdgeKey,
    activeWaitObj,
    replayStepIdx,
    replayPath.length,
    handleSelectNode,
    handleSelectEdge,
  ])

  useEffect(() => {
    const t = window.setTimeout(() => {
      void fitView({ padding: 0.16, duration: 250 })
    }, 60)
    return () => window.clearTimeout(t)
  }, [layer, selectedVariantId, replayCaseId, activeDomain, fitView])

  const startReplayForCase = (cid: string) => {
    setReplayCaseId(cid)
    setReplayStepIdx(0)
    setIsPlaying(Boolean(cid))
  }

  return (
    <div className="space-y-5">
      <ReplayControlBar
        layer={layer}
        onLayerChange={(next) => {
          setLayer(next)
          setSelected(null)
        }}
        metricMode={metricMode}
        onMetricChange={setMetricMode}
        topK={topK}
        onTopKChange={setTopK}
        variants={variants}
        selectedVariantId={selectedVariantId}
        onVariantChange={(vid) => {
          setSelectedVariantId(vid)
          setReplayCaseId('')
          setIsPlaying(false)
        }}
        cases={casesList}
        replayCaseId={replayCaseId}
        onReplayCaseChange={startReplayForCase}
        replayDetail={replayDetail}
        replayStepIdx={replayStepIdx}
        isPlaying={isPlaying}
        onTogglePlay={() => setIsPlaying((p) => !p)}
        onStepDelta={(d) => {
          setIsPlaying(false)
          setReplayStepIdx((i) =>
            Math.max(0, Math.min(Math.max(0, replayPath.length - 1), i + d)),
          )
        }}
        onResetReplay={() => {
          setReplayStepIdx(0)
          setIsPlaying(true)
        }}
        onClearReplay={() => {
          setReplayCaseId('')
          setReplayStepIdx(0)
          setIsPlaying(false)
        }}
      />

      <Card
        title="X-Ray Process Map"
        subtitle="React Flow + dagre auto-layout driven strictly from /api/process-graph and /api/bottlenecks."
        epistemicType={graph?.epistemic_type}
        sampleSize={graph?.summary.total_edges}
        isLoading={graphQuery.isLoading}
        error={graphQuery.error}
        onRetry={() => void graphQuery.refetch()}
        isEmpty={!graph || graph.nodes.length === 0}
        headerRight={
          graph ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone="neutral">Nodes {graph.summary.total_nodes}</Badge>
              <Badge tone="neutral">Edges {graph.summary.total_edges}</Badge>
              {(graph.summary.rework_edges ?? 0) > 0 ? (
                <Badge tone="amber">
                  Rework loops {graph.summary.rework_edges}
                </Badge>
              ) : null}
              {(graph.summary.total_control_skips ?? 0) > 0 ? (
                <Badge tone="danger">
                  Control skips {graph.summary.total_control_skips}
                </Badge>
              ) : null}
              <button
                type="button"
                onClick={() => setShowLegend((v) => !v)}
                className="inline-flex items-center gap-1 rounded-full border border-border bg-bg-app px-2.5 py-0.5 text-[11px] font-medium text-text-primary hover:border-primary"
              >
                <Layers className="h-3 w-3" />
                {showLegend ? 'Hide Legend' : 'Legend'}
              </button>
            </div>
          ) : null
        }
      >
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="relative h-[580px] overflow-hidden rounded-2xl border border-border bg-bg-app/70 lg:col-span-8">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={NODE_TYPES}
              edgeTypes={EDGE_TYPES}
              fitView
              fitViewOptions={{ padding: 0.16 }}
              nodesDraggable
              nodesConnectable={false}
              elementsSelectable
              minZoom={0.25}
              maxZoom={2}
              aria-label="Interactive process map"
            >
              <Background
                variant={BackgroundVariant.Dots}
                gap={18}
                color="#D6D3CD"
              />
              <MiniMap
                pannable
                zoomable
                nodeStrokeWidth={2}
                className="!rounded-xl !border !border-border !bg-bg-card"
              />
              <Controls
                showZoom
                showFitView
                showInteractive
                className="!rounded-xl !border !border-border !bg-bg-card !shadow-xs"
              />
            </ReactFlow>

            {showLegend ? (
              <div className="pointer-events-auto absolute bottom-4 left-4 z-10 max-w-sm rounded-xl border border-border bg-bg-card/95 p-3 text-[11px] shadow-md backdrop-blur-xs">
                <div className="mb-1.5 font-semibold text-text-primary">
                  X-Ray Legend (API-Derived)
                </div>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-text-secondary">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-1 w-4 rounded bg-teal" /> Low wait %ile
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-1 w-4 rounded bg-primary-dark" /> Elevated wait
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-1 w-4 rounded bg-red-500 animate-pulse" /> Critical / Top-{topK} pulse
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-1 w-4 rounded bg-orange-600" /> Rework back-edge
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-0.5 w-4 border-t-2 border-dashed border-danger" /> Missing vs SOP
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-primary ring-2 ring-stone-900" /> Replay token
                  </span>
                </div>
              </div>
            ) : null}
          </div>

          <div className="lg:col-span-4">
            <InspectorPanel
              selected={selected}
              onClear={() => setSelected(null)}
              onOpenCase={(cid) => setDrawerCaseId(cid)}
              onStartReplayCase={startReplayForCase}
            />
          </div>
        </div>
      </Card>

      {/* Actor Workloads & Resource Handoffs summary */}
      {allStatsBottlenecksQuery.data ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <Card
            title="Resource Workload & Wait Attribution"
            subtitle="Steps and incoming queue waits associated with each resource actor."
            epistemicType={allStatsBottlenecksQuery.data.epistemic_type}
            sampleSize={allStatsBottlenecksQuery.data.actor_workloads.length}
          >
            <div className="max-h-64 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Actor</th>
                    <th className="px-2 py-2 font-medium text-right">Steps</th>
                    <th className="px-2 py-2 font-medium text-right">
                      Mean Proc
                    </th>
                    <th className="px-2 py-2 font-medium text-right">
                      Incoming Wait
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70 tabular-nums">
                  {allStatsBottlenecksQuery.data.actor_workloads
                    .slice(0, 12)
                    .map((aw) => (
                      <tr key={aw.actor_id} title={aw.note}>
                        <td className="py-2 pr-3 font-mono font-medium text-text-primary">
                          {aw.actor_id}
                        </td>
                        <td className="px-2 py-2 text-right">{aw.step_count}</td>
                        <td className="px-2 py-2 text-right">
                          {formatMinutesCompact(aw.mean_processing_minutes)}
                        </td>
                        <td className="px-2 py-2 text-right text-primary-dark">
                          {formatMinutesCompact(aw.total_incoming_wait_minutes)}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title="Top Resource Handoffs"
            subtitle="Inter-actor transitions associated with highest cumulative wait."
            epistemicType={allStatsBottlenecksQuery.data.epistemic_type}
            sampleSize={allStatsBottlenecksQuery.data.handoffs.length}
          >
            <div className="max-h-64 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase tracking-wide text-text-secondary">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Handoff</th>
                    <th className="px-2 py-2 font-medium text-right">Freq</th>
                    <th className="px-2 py-2 font-medium text-right">
                      Mean Wait
                    </th>
                    <th className="px-2 py-2 font-medium text-right">
                      p90 Wait
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70 tabular-nums">
                  {allStatsBottlenecksQuery.data.handoffs
                    .slice(0, 12)
                    .map((h) => (
                      <tr
                        key={`${h.from_actor}-${h.to_actor}`}
                        title={h.note}
                      >
                        <td className="py-2 pr-3 font-mono text-text-primary">
                          {h.from_actor} → {h.to_actor}
                        </td>
                        <td className="px-2 py-2 text-right">{h.frequency}</td>
                        <td className="px-2 py-2 text-right">
                          {formatMinutesCompact(h.mean_wait_minutes)}
                        </td>
                        <td className="px-2 py-2 text-right text-primary-dark">
                          {formatMinutesCompact(h.p90_wait_minutes)}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      ) : null}

      <CaseDetailDrawer
        caseId={drawerCaseId}
        onClose={() => setDrawerCaseId(null)}
      />
    </div>
  )
}

export function ProcessMap() {
  return (
    <ReactFlowProvider>
      <ProcessMapCanvas />
    </ReactFlowProvider>
  )
}
