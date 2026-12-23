import { memo, useCallback, useEffect, useMemo, useState } from 'react';
import {
  addEdge,
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  useEdgesState,
  useNodesState,
  useReactFlow,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Bot,
  ChevronDown,
  ChevronUp,
  Layers,
  Plus,
  RotateCcw,
  Save,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const KIND_ICONS = {
  task: Layers,
  subtask: Layers,
  agent: Bot,
  gate: ShieldCheck,
};

const STATUS_BORDER = {
  completed: 'var(--soc-blue)',
  running: 'var(--soc-teal)',
  paused: 'var(--soc-amber)',
  awaiting_approval: '#fb923c',
  pending: 'var(--soc-line-strong)',
};

const WorkflowNode = memo(({ data, selected }) => {
  const Icon = KIND_ICONS[data.kind] || Bot;
  const dimmed = Boolean(data.dimmed);
  const accent = STATUS_BORDER[data.status] || 'var(--soc-line-strong)';

  return (
    <div
      className="min-w-[215px] max-w-[240px] rounded-xl border bg-[var(--soc-panel)] p-3 text-left shadow-sm transition-opacity duration-150"
      style={{
        borderColor: selected ? 'var(--soc-teal)' : accent,
        borderWidth: selected ? 2 : 1,
        opacity: dimmed ? 0.25 : 1,
        boxShadow: selected ? '0 0 0 3px var(--soc-teal-soft)' : 'var(--pn-shadow-sm)',
      }}
    >
      <Handle
        type="target"
        position={Position.Left}
        style={{ background: 'var(--soc-teal)', width: 8, height: 8, border: '2px solid var(--soc-panel)' }}
      />
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span
            className="grid h-6 w-6 shrink-0 place-items-center rounded-md border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)]"
            style={{ color: accent }}
          >
            <Icon size={13} />
          </span>
          <div className="min-w-0">
            <p className="truncate text-[12px] font-semibold text-[var(--soc-text)]">{data.title}</p>
            <p className="truncate text-[10px] text-[var(--soc-faint)]">{data.subtitle}</p>
          </div>
        </div>
        {data.onToggleCollapse && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              data.onToggleCollapse();
            }}
            className="rounded p-0.5 text-[var(--soc-faint)] hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]"
            aria-label={data.collapsed ? 'Expand node' : 'Collapse node'}
          >
            {data.collapsed ? <ChevronDown size={13} /> : <ChevronUp size={13} />}
          </button>
        )}
      </div>

      {!data.collapsed && (
        <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-[var(--soc-line)] pt-2">
          <StatusBadge status={data.status} />
          <span className="soc-mono text-[10px] text-[var(--soc-faint)]">{data.duration}</span>
        </div>
      )}
      <Handle
        type="source"
        position={Position.Right}
        style={{ background: 'var(--soc-teal)', width: 8, height: 8, border: '2px solid var(--soc-panel)' }}
      />
    </div>
  );
});

WorkflowNode.displayName = 'WorkflowNode';

const nodeTypes = { workflow: WorkflowNode };

const FlowFitSync = ({ drawerOpen }) => {
  const { fitView } = useReactFlow();

  useEffect(() => {
    const timer = window.setTimeout(() => {
      fitView({ padding: 0.2, duration: 240 });
    }, 60);
    return () => window.clearTimeout(timer);
  }, [drawerOpen, fitView]);

  return null;
};

const WorkflowBuilderPage = () => {
  const { workflowNodes: initialNodes, workflowEdges: initialEdges, persistWorkflowGraph } = usePlatformStore();
  const [saveLabel, setSaveLabel] = useState('Save Graph');

  const styledInitialEdges = useMemo(
    () =>
      initialEdges.map((edge) => ({
        ...edge,
        type: 'smoothstep',
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: edge.animated ? '#14b8a6' : '#64748b' },
        style: {
          stroke: edge.animated ? '#14b8a6' : '#64748b',
          strokeWidth: edge.animated ? 2 : 1.5,
        },
        labelStyle: { fontSize: 10, fill: '#94a3b8' },
        labelBgStyle: { fill: 'transparent' },
      })),
    [initialEdges]
  );

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(styledInitialEdges);
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const onConnect = useCallback(
    (connection) =>
      setEdges((eds) =>
        addEdge(
          {
            ...connection,
            type: 'smoothstep',
            animated: true,
            markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: '#14b8a6' },
            style: { stroke: '#14b8a6', strokeWidth: 2 },
          },
          eds
        )
      ),
    [setEdges]
  );

  const toggleCollapse = useCallback(
    (id) => {
      setNodes((nds) =>
        nds.map((n) => (n.id === id ? { ...n, data: { ...n.data, collapsed: !n.data.collapsed } } : n))
      );
    },
    [setNodes]
  );

  const renderedNodes = useMemo(() => {
    const q = search.trim().toLowerCase();
    return nodes.map((node) => {
      const matchesQuery =
        !q ||
        node.data.title.toLowerCase().includes(q) ||
        node.data.subtitle.toLowerCase().includes(q) ||
        node.data.agent.toLowerCase().includes(q);
      const matchesStatus = statusFilter === 'all' || node.data.status === statusFilter;
      return {
        ...node,
        data: {
          ...node.data,
          dimmed: !(matchesQuery && matchesStatus),
          onToggleCollapse: () => toggleCollapse(node.id),
        },
      };
    });
  }, [nodes, search, statusFilter, toggleCollapse]);

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || null,
    [nodes, selectedNodeId]
  );

  const handleAddNode = () => {
    const id = `wf-node-${Date.now().toString().slice(-4)}`;
    setNodes((nds) => [
      ...nds,
      {
        id,
        type: 'workflow',
        position: { x: 260 + (nds.length % 4) * 60, y: 340 },
        data: {
          title: 'New Agent Step',
          subtitle: 'Drag to arrange & connect',
          kind: 'subtask',
          status: 'pending',
          agent: 'agt-planner',
          duration: '—',
          details: 'Custom step added in the local interactive workflow builder.',
          collapsed: false,
        },
      },
    ]);
    setSelectedNodeId(id);
  };

  const handleReset = () => {
    setNodes(initialNodes);
    setEdges(styledInitialEdges);
    setSearch('');
    setStatusFilter('all');
    setSelectedNodeId(null);
  };

  return (
    <div className="soc-page soc-panel-enter mx-auto flex max-w-[1480px] flex-col gap-4">
      <PageTitle
        eyebrow="Task & Agent Graph"
        title="Workflow Builder"
        description="Interactive React Flow DAG visualizing tasks, subtasks, agent assignments, dependencies, and approval gates."
        actions={
          <>
            <button type="button" onClick={handleReset} className="pn-btn-secondary">
              <RotateCcw size={13} /> Reset
            </button>
            <button
              type="button"
              onClick={async () => {
                setSaveLabel('Saving...');
                const res = await persistWorkflowGraph(nodes, edges);
                setSaveLabel(res.ok ? 'Saved' : 'Error');
                window.setTimeout(() => setSaveLabel('Save Graph'), 1600);
              }}
              className="pn-btn-secondary"
            >
              <Save size={13} /> {saveLabel}
            </button>
            <button type="button" onClick={handleAddNode} className="pn-btn-primary">
              <Plus size={14} /> Add Step
            </button>
          </>
        }
      />

      <DemoNotice message="This workflow graph uses React Flow with local sample nodes. Drag nodes, connect handles, zoom/pan, search, collapse cards, or click any node to inspect details." />

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative max-w-xs flex-1">
          <Search
            size={14}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--soc-faint)]"
          />
          <input
            id="workflow-search"
            name="workflow-search"
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search nodes or agents..."
            className="pn-input pn-input-search"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {['all', 'completed', 'running', 'paused', 'awaiting_approval', 'pending'].map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-lg border px-2.5 py-1 text-xs font-medium capitalize transition ${
                statusFilter === st
                  ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {st.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      <div className="relative grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div
          className={`soc-card h-[580px] overflow-hidden ${
            selectedNode ? 'lg:col-span-9' : 'lg:col-span-12'
          }`}
        >
          <ReactFlow
            nodes={renderedNodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            nodeTypes={nodeTypes}
            onNodeClick={(_, node) => setSelectedNodeId(node.id)}
            onPaneClick={() => setSelectedNodeId(null)}
            fitView
            fitViewOptions={{ padding: 0.2 }}
          >
            <FlowFitSync drawerOpen={Boolean(selectedNode)} />
            <Background gap={22} size={1} color="var(--soc-line)" />
            <Controls />
            <MiniMap
              pannable
              zoomable
              nodeColor={(n) => STATUS_BORDER[n.data?.status] || '#64748b'}
              maskColor="rgba(0, 0, 0, 0.12)"
            />
          </ReactFlow>
        </div>

        {selectedNode && (
          <aside className="soc-card flex flex-col p-4 lg:col-span-3">
            <div className="flex items-start justify-between gap-2 border-b border-[var(--soc-line)] pb-3">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-teal)]">
                  {selectedNode.data.kind}
                </p>
                <h2 className="mt-0.5 text-sm font-semibold text-[var(--soc-text)]">
                  {selectedNode.data.title}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedNodeId(null)}
                className="rounded-md p-1 text-[var(--soc-faint)] hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]"
                aria-label="Close detail panel"
              >
                <X size={14} />
              </button>
            </div>

            <div className="mt-3 space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-[var(--soc-faint)]">Status</span>
                <StatusBadge status={selectedNode.data.status} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[var(--soc-faint)]">Assigned Agent</span>
                <span className="soc-mono text-[var(--soc-text)]">{selectedNode.data.agent}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[var(--soc-faint)]">Duration</span>
                <span className="soc-mono text-[var(--soc-text)]">{selectedNode.data.duration}</span>
              </div>
              <div className="border-t border-[var(--soc-line)] pt-3">
                <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)]">
                  Details
                </p>
                <p className="leading-relaxed text-[var(--soc-muted)]">{selectedNode.data.details}</p>
              </div>
              <div className="border-t border-[var(--soc-line)] pt-3">
                <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)]">
                  Connected Edges
                </p>
                <div className="space-y-1">
                  {edges
                    .filter((e) => e.source === selectedNode.id || e.target === selectedNode.id)
                    .map((e) => (
                      <div
                        key={e.id}
                        className="soc-mono rounded-md border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2 py-1 text-[10px] text-[var(--soc-muted)]"
                      >
                        {e.source} → {e.target}
                      </div>
                    ))}
                </div>
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
};

export default WorkflowBuilderPage;
