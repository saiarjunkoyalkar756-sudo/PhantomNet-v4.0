import { useEffect, useMemo, useRef, useState } from 'react';
import * as d3 from 'd3';
import { RotateCcw, Search, X } from 'lucide-react';

const PALETTE = {
  synthetic_event: '#f59e0b',
  telemetry_event: '#06b6d4',
  classification: '#fb923c',
  correlation: '#a78bfa',
  agent_task: '#14b8a6',
  memory_record: '#60a5fa',
  execution_event: '#64748b',
  service: '#14b8a6',
  asset: '#3b82f6',
  goal: '#10b981',
  intent: '#f97316',
  result: '#34d399',
  entity: '#60a5fa',
};

const colorFor = (type) => PALETTE[String(type || '').toLowerCase()] || '#14b8a6';

export default function InteractiveGraphCanvas({
  nodes = [],
  edges = [],
  height = 460,
  emptyMessage = 'No graph nodes available yet.',
  onSelectNode,
}) {
  const svgRef = useRef(null);
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [selected, setSelected] = useState(null);
  const [seed, setSeed] = useState(0);

  const types = useMemo(() => {
    const s = new Set(nodes.map((n) => n.type || n.node_type || 'entity'));
    return ['all', ...Array.from(s).sort()];
  }, [nodes]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const visibleNodes = nodes
      .map((n) => ({
        ...n,
        id: String(n.id),
        label: String(n.label || n.id),
        type: String(n.type || n.node_type || 'entity'),
      }))
      .filter((n) => {
        if (typeFilter !== 'all' && n.type !== typeFilter) return false;
        if (!q) return true;
        return n.label.toLowerCase().includes(q) || n.id.toLowerCase().includes(q) || n.type.toLowerCase().includes(q);
      });
    const ids = new Set(visibleNodes.map((n) => n.id));
    const visibleEdges = edges
      .map((e) => ({
        ...e,
        source: String(e.source?.id ?? e.source),
        target: String(e.target?.id ?? e.target),
        relation: String(e.relation || e.protocol_label || 'links'),
      }))
      .filter((e) => ids.has(e.source) && ids.has(e.target));
    return { nodes: visibleNodes, edges: visibleEdges };
  }, [nodes, edges, search, typeFilter]);

  const relatedEdges = useMemo(() => {
    if (!selected) return [];
    return filtered.edges.filter((e) => e.source === selected.id || e.target === selected.id);
  }, [filtered.edges, selected]);

  useEffect(() => {
    const svgEl = svgRef.current;
    if (!svgEl || filtered.nodes.length === 0) return undefined;

    const width = svgEl.clientWidth || 860;
    const svg = d3.select(svgEl);
    svg.selectAll('*').remove();

    const defs = svg.append('defs');
    defs
      .append('marker')
      .attr('id', 'pn-arrow')
      .attr('viewBox', '0 -5 10 10')
      .attr('refX', 20)
      .attr('refY', 0)
      .attr('markerWidth', 6)
      .attr('markerHeight', 6)
      .attr('orient', 'auto')
      .append('path')
      .attr('d', 'M0,-5L10,0L0,5')
      .attr('fill', '#64748b')
      .attr('opacity', 0.65);

    const g = svg.append('g');
    const zoom = d3.zoom().scaleExtent([0.25, 3]).on('zoom', (ev) => g.attr('transform', ev.transform));
    svg.call(zoom);

    const simNodes = filtered.nodes.map((n) => ({ ...n }));
    const simEdges = filtered.edges.map((e) => ({ ...e }));

    const sim = d3
      .forceSimulation(simNodes)
      .force(
        'link',
        d3.forceLink(simEdges).id((d) => d.id).distance(110).strength(0.45)
      )
      .force('charge', d3.forceManyBody().strength(-240))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collide', d3.forceCollide().radius(28));

    const link = g
      .append('g')
      .selectAll('line')
      .data(simEdges)
      .join('line')
      .attr('stroke', '#64748b')
      .attr('stroke-opacity', 0.5)
      .attr('stroke-width', 1.4)
      .attr('marker-end', 'url(#pn-arrow)');

    const edgeLabel = g
      .append('g')
      .selectAll('text')
      .data(simEdges)
      .join('text')
      .text((d) => d.relation)
      .attr('font-size', 9)
      .attr('fill', '#94a3b8')
      .attr('text-anchor', 'middle');

    const node = g
      .append('g')
      .selectAll('g')
      .data(simNodes)
      .join('g')
      .style('cursor', 'pointer')
      .on('click', (_, d) => {
        setSelected(d);
        if (onSelectNode) onSelectNode(d);
      })
      .call(
        d3
          .drag()
          .on('start', (ev, d) => {
            if (!ev.active) sim.alphaTarget(0.25).restart();
            d.fx = d.x;
            d.fy = d.y;
          })
          .on('drag', (ev, d) => {
            d.fx = ev.x;
            d.fy = ev.y;
          })
          .on('end', (ev, d) => {
            if (!ev.active) sim.alphaTarget(0);
            d.fx = null;
            d.fy = null;
          })
      );

    node
      .append('circle')
      .attr('r', 12)
      .attr('fill', (d) => colorFor(d.type))
      .attr('fill-opacity', 0.88)
      .attr('stroke', '#0f172a')
      .attr('stroke-width', 1.5);

    node
      .append('text')
      .text((d) => (d.label.length > 22 ? `${d.label.slice(0, 20)}…` : d.label))
      .attr('x', 16)
      .attr('y', 4)
      .attr('font-size', 10.5)
      .attr('fill', 'currentColor')
      .attr('class', 'text-[var(--soc-text)]');

    sim.on('tick', () => {
      link
        .attr('x1', (d) => d.source.x)
        .attr('y1', (d) => d.source.y)
        .attr('x2', (d) => d.target.x)
        .attr('y2', (d) => d.target.y);
      edgeLabel
        .attr('x', (d) => (d.source.x + d.target.x) / 2)
        .attr('y', (d) => (d.source.y + d.target.y) / 2 - 4);
      node.attr('transform', (d) => `translate(${d.x},${d.y})`);
    });

    return () => {
      sim.stop();
    };
  }, [filtered, height, onSelectNode, seed]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <div className="relative">
            <Search size={12} className="pointer-events-none absolute left-2.5 top-2 text-[var(--soc-faint)]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search nodes…"
              aria-label="Search graph nodes"
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] py-1 pl-7 pr-2.5 text-xs text-[var(--soc-text)]"
            />
          </div>
          {types.slice(0, 8).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTypeFilter(t)}
              className={`rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize transition ${
                typeFilter === t
                  ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border-[var(--soc-line)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {t.replaceAll('_', ' ')}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-[11px] text-[var(--soc-faint)]">
          <span>
            {filtered.nodes.length} nodes · {filtered.edges.length} edges
          </span>
          <button
            type="button"
            onClick={() => {
              setSelected(null);
              setSeed((s) => s + 1);
            }}
            className="inline-flex items-center gap-1 rounded border border-[var(--soc-line)] px-2 py-0.5 text-[11px] text-[var(--soc-muted)] hover:text-[var(--soc-text)]"
          >
            <RotateCcw size={11} /> Reset
          </button>
        </div>
      </div>

      {filtered.nodes.length === 0 ? (
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-canvas)] py-12 text-center text-xs text-[var(--soc-faint)]">
          {emptyMessage}
        </div>
      ) : (
        <div className="grid gap-3 lg:grid-cols-12">
          <div className={selected ? 'lg:col-span-8' : 'lg:col-span-12'}>
            <div className="overflow-hidden rounded-xl border border-[var(--soc-line)] bg-[var(--soc-canvas)]">
              <svg ref={svgRef} className="w-full" style={{ height }} />
            </div>
          </div>
          {selected && (
            <aside className="space-y-3 rounded-xl border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3.5 text-xs lg:col-span-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span
                    className="inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase text-white"
                    style={{ backgroundColor: colorFor(selected.type) }}
                  >
                    {selected.type}
                  </span>
                  <h3 className="mt-1 break-all font-semibold text-[var(--soc-text)]">{selected.label}</h3>
                  <p className="soc-mono break-all text-[10px] text-[var(--soc-faint)]">{selected.id}</p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelected(null)}
                  aria-label="Close node inspector"
                  className="text-[var(--soc-faint)] hover:text-[var(--soc-text)]"
                >
                  <X size={14} />
                </button>
              </div>
              <div className="border-t border-[var(--soc-line)] pt-2">
                <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--soc-faint)]">
                  Connections ({relatedEdges.length})
                </p>
                {relatedEdges.length === 0 ? (
                  <p className="text-[11px] text-[var(--soc-faint)]">No direct edges in current filter.</p>
                ) : (
                  <ul className="space-y-1">
                    {relatedEdges.slice(0, 12).map((e, i) => (
                      <li key={i} className="soc-mono truncate text-[10.5px] text-[var(--soc-muted)]">
                        {e.source === selected.id ? `→ ${e.relation} → ${e.target}` : `← ${e.relation} ← ${e.source}`}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </aside>
          )}
        </div>
      )}
    </div>
  );
}
