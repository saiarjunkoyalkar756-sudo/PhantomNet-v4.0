import { useEffect, useMemo, useRef, useState } from 'react';
import * as d3 from 'd3';
import { RotateCcw, Search, X } from 'lucide-react';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle } from '@/components/platform/PlatformBadges';

const NODE_COLORS = {
  session: '#14b8a6',
  entity: '#60a5fa',
  finding: '#fb923c',
  evidence: '#a78bfa',
  fact: '#34d399',
};

const NODE_TYPES = ['all', 'session', 'entity', 'finding', 'evidence', 'fact'];

const ExplorationGraphPage = () => {
  const { knowledgeGraph } = usePlatformStore();
  const svgRef = useRef(null);
  const containerRef = useRef(null);
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [selectedNode, setSelectedNode] = useState(null);
  const [simSeed, setSimSeed] = useState(0);

  const filteredData = useMemo(() => {
    const q = search.trim().toLowerCase();
    const visibleNodes = knowledgeGraph.nodes.filter((n) => {
      if (typeFilter !== 'all' && n.type !== typeFilter) return false;
      if (!q) return true;
      return (
        n.label.toLowerCase().includes(q) ||
        n.description.toLowerCase().includes(q) ||
        n.type.toLowerCase().includes(q)
      );
    });
    const visibleIds = new Set(visibleNodes.map((n) => n.id));
    const visibleLinks = knowledgeGraph.links.filter(
      (l) => visibleIds.has(l.source) && visibleIds.has(l.target)
    );
    return {
      nodes: visibleNodes.map((n) => ({ ...n })),
      links: visibleLinks.map((l) => ({ ...l })),
    };
  }, [knowledgeGraph, search, typeFilter]);

  const relatedLinks = useMemo(() => {
    if (!selectedNode) return [];
    return knowledgeGraph.links.filter(
      (l) => l.source === selectedNode.id || l.target === selectedNode.id
    );
  }, [knowledgeGraph, selectedNode]);

  useEffect(() => {
    const svgEl = svgRef.current;
    const containerEl = containerRef.current;
    if (!svgEl || !containerEl) return undefined;

    const width = containerEl.clientWidth || 860;
    const height = containerEl.clientHeight || 560;

    const svg = d3.select(svgEl);
    svg.selectAll('*').remove();
    svg.attr('viewBox', [0, 0, width, height]);

    const zoomLayer = svg.append('g');
    const zoom = d3
      .zoom()
      .scaleExtent([0.4, 3.2])
      .on('zoom', (event) => {
        zoomLayer.attr('transform', event.transform);
      });
    svg.call(zoom);

    const simulation = d3
      .forceSimulation(filteredData.nodes)
      .force(
        'link',
        d3
          .forceLink(filteredData.links)
          .id((d) => d.id)
          .distance(128)
      )
      .force('charge', d3.forceManyBody().strength(-520))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force(
        'collide',
        d3.forceCollide().radius((d) => 28 + (d.weight || 5) * 1.6)
      );

    const link = zoomLayer
      .append('g')
      .selectAll('line')
      .data(filteredData.links)
      .join('line')
      .attr('stroke', '#64748b')
      .attr('stroke-opacity', 0.45)
      .attr('stroke-width', 1.4);

    const linkLabel = zoomLayer
      .append('g')
      .selectAll('text')
      .data(filteredData.links)
      .join('text')
      .text((d) => d.relation)
      .attr('font-size', 9)
      .attr('fill', '#64748b')
      .attr('text-anchor', 'middle')
      .attr('pointer-events', 'none')
      .attr('opacity', 0.65);

    const node = zoomLayer
      .append('g')
      .selectAll('g')
      .data(filteredData.nodes)
      .join('g')
      .style('cursor', 'pointer')
      .call(
        d3
          .drag()
          .on('start', (event, d) => {
            if (!event.active) simulation.alphaTarget(0.3).restart();
            d.fx = d.x;
            d.fy = d.y;
          })
          .on('drag', (event, d) => {
            d.fx = event.x;
            d.fy = event.y;
          })
          .on('end', (event, d) => {
            if (!event.active) simulation.alphaTarget(0);
            d.fx = null;
            d.fy = null;
          })
      );

    node
      .append('circle')
      .attr('r', (d) => 9 + (d.weight || 5) * 1.1)
      .attr('fill', (d) => NODE_COLORS[d.type] || '#94a3b8')
      .attr('fill-opacity', 0.88)
      .attr('stroke', 'var(--soc-panel)')
      .attr('stroke-width', 2);

    node
      .append('text')
      .text((d) => d.label)
      .attr('x', (d) => 13 + (d.weight || 5) * 1.1)
      .attr('y', 4)
      .attr('font-size', 11)
      .attr('font-weight', 500)
      .attr('fill', 'var(--soc-text)')
      .attr('stroke', 'var(--soc-panel)')
      .attr('stroke-width', 3)
      .attr('stroke-linejoin', 'round')
      .attr('paint-order', 'stroke')
      .attr('pointer-events', 'none');

    const highlightNeighborhood = (activeId) => {
      if (!activeId) {
        node.attr('opacity', 1);
        link.attr('stroke-opacity', 0.45).attr('stroke', '#64748b').attr('stroke-width', 1.4);
        linkLabel.attr('opacity', 0.65);
        return;
      }
      const neighbors = new Set([activeId]);
      filteredData.links.forEach((l) => {
        const s = typeof l.source === 'object' ? l.source.id : l.source;
        const t = typeof l.target === 'object' ? l.target.id : l.target;
        if (s === activeId) neighbors.add(t);
        if (t === activeId) neighbors.add(s);
      });
      node.attr('opacity', (d) => (neighbors.has(d.id) ? 1 : 0.18));
      link
        .attr('stroke-opacity', (l) => {
          const s = typeof l.source === 'object' ? l.source.id : l.source;
          const t = typeof l.target === 'object' ? l.target.id : l.target;
          return s === activeId || t === activeId ? 0.95 : 0.08;
        })
        .attr('stroke', (l) => {
          const s = typeof l.source === 'object' ? l.source.id : l.source;
          const t = typeof l.target === 'object' ? l.target.id : l.target;
          return s === activeId || t === activeId ? '#14b8a6' : '#64748b';
        })
        .attr('stroke-width', (l) => {
          const s = typeof l.source === 'object' ? l.source.id : l.source;
          const t = typeof l.target === 'object' ? l.target.id : l.target;
          return s === activeId || t === activeId ? 2.2 : 1.2;
        });
      linkLabel.attr('opacity', (l) => {
        const s = typeof l.source === 'object' ? l.source.id : l.source;
        const t = typeof l.target === 'object' ? l.target.id : l.target;
        return s === activeId || t === activeId ? 1 : 0.05;
      });
    };

    node
      .on('mouseenter', (_, d) => highlightNeighborhood(d.id))
      .on('mouseleave', () => highlightNeighborhood(selectedNode?.id || null))
      .on('click', (event, d) => {
        event.stopPropagation();
        setSelectedNode(d);
        highlightNeighborhood(d.id);
      });

    svg.on('click', () => {
      setSelectedNode(null);
      highlightNeighborhood(null);
    });

    simulation.on('tick', () => {
      filteredData.nodes.forEach((d) => {
        d.x = Math.max(48, Math.min(width - 140, d.x));
        d.y = Math.max(42, Math.min(height - 52, d.y));
      });
      link
        .attr('x1', (d) => d.source.x)
        .attr('y1', (d) => d.source.y)
        .attr('x2', (d) => d.target.x)
        .attr('y2', (d) => d.target.y);
      linkLabel
        .attr('x', (d) => (d.source.x + d.target.x) / 2)
        .attr('y', (d) => (d.source.y + d.target.y) / 2 - 4);
      node.attr('transform', (d) => `translate(${d.x},${d.y})`);
    });

    if (selectedNode) {
      highlightNeighborhood(selectedNode.id);
    }

    return () => {
      simulation.stop();
    };
  }, [filteredData, selectedNode, simSeed]);

  return (
    <div className="soc-page soc-panel-enter mx-auto flex max-w-[1480px] flex-col gap-4">
      <PageTitle
        eyebrow="Exploration & Knowledge Graph"
        title="Knowledge Relationships"
        description="Interactive D3 force-directed graph connecting sessions, entities, findings, facts, and evidence."
        actions={
          <button
            type="button"
            onClick={() => {
              setSearch('');
              setTypeFilter('all');
              setSelectedNode(null);
              setSimSeed((s) => s + 1);
            }}
            className="pn-btn-secondary"
          >
            <RotateCcw size={13} /> Reset Layout
          </button>
        }
      />

      <DemoNotice message="Rendered with D3 force simulation using local demo graph records. Drag nodes, scroll to zoom, hover to highlight relationships, or click a node to inspect provenance." />

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative max-w-xs flex-1">
          <Search
            size={14}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--soc-faint)]"
          />
          <input
            id="exploration-search"
            name="exploration-search"
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search entities, facts, findings..."
            className="pn-input pn-input-search"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {NODE_TYPES.map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTypeFilter(t)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium capitalize transition ${
                typeFilter === t
                  ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {t !== 'all' && (
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: NODE_COLORS[t] }}
                />
              )}
              {t}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div
          ref={containerRef}
          className={`soc-card relative h-[580px] overflow-hidden ${
            selectedNode ? 'lg:col-span-9' : 'lg:col-span-12'
          }`}
        >
          <svg ref={svgRef} className="h-full w-full" aria-label="Exploration knowledge graph" />
          <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)]/90 px-3 py-1.5 text-[10px] text-[var(--soc-muted)] backdrop-blur">
            <span>{filteredData.nodes.length} nodes</span>
            <span>·</span>
            <span>{filteredData.links.length} relationships</span>
            <span>·</span>
            <span>Scroll to zoom, drag to explore</span>
          </div>
        </div>

        {selectedNode && (
          <aside className="soc-card flex flex-col p-4 lg:col-span-3">
            <div className="flex items-start justify-between gap-2 border-b border-[var(--soc-line)] pb-3">
              <div>
                <span
                  className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.1em]"
                  style={{ color: NODE_COLORS[selectedNode.type] || 'var(--soc-teal)' }}
                >
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: NODE_COLORS[selectedNode.type] }}
                  />
                  {selectedNode.type}
                </span>
                <h2 className="mt-1 text-sm font-semibold text-[var(--soc-text)]">
                  {selectedNode.label}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedNode(null)}
                className="rounded-md p-1 text-[var(--soc-faint)] hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]"
                aria-label="Close detail panel"
              >
                <X size={14} />
              </button>
            </div>
            <p className="mt-3 text-xs leading-relaxed text-[var(--soc-muted)]">
              {selectedNode.description}
            </p>
            <div className="mt-4 border-t border-[var(--soc-line)] pt-3">
              <p className="mb-2 text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)]">
                Relationships ({relatedLinks.length})
              </p>
              <div className="custom-scrollbar max-h-[340px] space-y-1.5 overflow-y-auto">
                {relatedLinks.map((l, idx) => {
                  const isOut = l.source === selectedNode.id;
                  const otherId = isOut ? l.target : l.source;
                  return (
                    <div
                      key={`${l.source}-${l.target}-${idx}`}
                      className="rounded-md border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2.5 py-1.5 text-[11px]"
                    >
                      <span className="soc-mono text-[var(--soc-teal)]">{l.relation}</span>
                      <span className="mx-1.5 text-[var(--soc-faint)]">{isOut ? '→' : '←'}</span>
                      <span className="soc-mono text-[var(--soc-text)]">{otherId}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
};

export default ExplorationGraphPage;
