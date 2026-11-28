import React, { useMemo } from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  Handle,
  Position,
  MarkerType,
  NodeProps,
} from '@xyflow/react';
import { AlertTriangle, Clock, Repeat, PlusCircle, MinusCircle, CheckCircle2 } from 'lucide-react';
import { WorkflowEdgeData, WorkflowNodeData } from '../types';

type CustomNodePayload = WorkflowNodeData & { [key: string]: unknown };

const ProcessStepNode: React.FC<NodeProps<Node<CustomNodePayload>>> = ({ data }) => {
  const isBottleneck = Boolean(data.isBottleneck);
  const tag = data.deviationTag;

  const borderStyle = isBottleneck
    ? 'border-[#D96D47] bg-[#FEF5F1] shadow-peach'
    : tag === 'additional'
    ? 'border-[#D96D47]/70 bg-[#FCE8DF]'
    : tag === 'repeated'
    ? 'border-[#3974C6] bg-[#E9E8F8]'
    : tag === 'missing'
    ? 'border-dashed border-slate-400 bg-[#E9E8F8]/70 opacity-85'
    : 'border-[#3974C6]/45 bg-[#E9E8F8] shadow-soft';

  return (
    <div
      className={`min-w-[205px] rounded-xl border px-3.5 py-3 text-left transition-all ${borderStyle}`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2.5 !w-2.5 !border-2 !border-[#E9E8F8] !bg-[#275599]"
      />

      <div className="flex items-start justify-between gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-[#4A5973]">
          {data.department}
        </span>

        {isBottleneck && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[#F5B69E] px-2 py-0.5 text-[9px] font-bold text-[#121C2D]">
            <AlertTriangle className="h-2.5 w-2.5" />
            BOTTLENECK
          </span>
        )}
        {!isBottleneck && tag === 'repeated' && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[#8DB9F0]/50 px-2 py-0.5 text-[9px] font-bold text-[#1E3F73]">
            <Repeat className="h-2.5 w-2.5" />
            REPEATED
          </span>
        )}
        {!isBottleneck && tag === 'additional' && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[#F5B69E]/65 px-2 py-0.5 text-[9px] font-bold text-[#943F22]">
            <PlusCircle className="h-2.5 w-2.5" />
            UNPLANNED
          </span>
        )}
        {!isBottleneck && tag === 'missing' && (
          <span className="inline-flex items-center gap-1 rounded-full bg-slate-200 px-2 py-0.5 text-[9px] font-semibold text-slate-700">
            <MinusCircle className="h-2.5 w-2.5" />
            SKIPPED IN ACTUAL
          </span>
        )}
        {!isBottleneck && tag === 'expected' && (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 border border-emerald-300 px-2 py-0.5 text-[9px] font-semibold text-emerald-800">
            <CheckCircle2 className="h-2.5 w-2.5" />
            SLA
          </span>
        )}
      </div>

      <p className="mt-1.5 text-xs font-bold text-[#121C2D] leading-snug">{data.label}</p>

      <div className="mt-2.5 flex items-center justify-between gap-2 pt-2 border-t border-[#275599]/15 text-[11px]">
        <span className="inline-flex items-center gap-1 text-[#275599] font-mono font-semibold">
          <Clock className="h-3 w-3" />
          {data.avgTimeHours}h avg
        </span>
        <span className="text-[#4A5973] font-mono font-medium">
          {data.occurrences.toLocaleString()}x
        </span>
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!h-2.5 !w-2.5 !border-2 !border-[#E9E8F8] !bg-[#D96D47]"
      />
    </div>
  );
};

const nodeTypes = {
  processStep: ProcessStepNode,
};

interface WorkflowDiagramProps {
  nodes: WorkflowNodeData[];
  edges: WorkflowEdgeData[];
  heightClass?: string;
  compact?: boolean;
}

export const WorkflowDiagram: React.FC<WorkflowDiagramProps> = ({
  nodes,
  edges,
  heightClass = 'h-[380px]',
  compact = false,
}) => {
  const flowNodes: Node<CustomNodePayload>[] = useMemo(() => {
    const xStep = compact ? 245 : 265;
    return nodes.map((n, index) => {
      const isBranch = n.deviationTag === 'additional';
      const yPos = isBranch ? 175 : index % 2 === 1 && nodes.length > 5 ? 65 : 55;
      return {
        id: n.id,
        type: 'processStep',
        position: { x: index * xStep + 20, y: yPos },
        data: { ...n },
      };
    });
  }, [nodes, compact]);

  const flowEdges: Edge[] = useMemo(() => {
    return edges.map((e) => {
      const stroke = e.isBottleneckPath
        ? '#D96D47'
        : e.isDeviationPath
        ? '#C25B37'
        : '#275599';
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label,
        animated: Boolean(e.isBottleneckPath || e.isDeviationPath),
        style: {
          stroke,
          strokeWidth: e.isBottleneckPath ? 2.4 : 1.8,
        },
        labelStyle: {
          fill: '#121C2D',
          fontSize: 10,
          fontWeight: 600,
        },
        labelBgStyle: {
          fill: '#E9E8F8',
          fillOpacity: 0.95,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: stroke,
        },
      };
    });
  }, [edges]);

  return (
    <div
      className={`${heightClass} w-full rounded-2xl border border-[#275599]/20 bg-[#D7E7FA] overflow-hidden relative`}
    >
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        proOptions={{ hideAttribution: true }}
        minZoom={0.4}
        maxZoom={1.5}
      >
        <Background color="rgba(39, 85, 153, 0.16)" gap={24} size={1} />
        <Controls showInteractive={false} />
        {!compact && (
          <MiniMap
            nodeColor={(n) => {
              const d = n.data as CustomNodePayload;
              if (d?.isBottleneck) return '#F5B69E';
              if (d?.deviationTag === 'additional') return '#EC9372';
              return '#3974C6';
            }}
            maskColor="rgba(141, 185, 240, 0.4)"
          />
        )}
      </ReactFlow>
    </div>
  );
};
