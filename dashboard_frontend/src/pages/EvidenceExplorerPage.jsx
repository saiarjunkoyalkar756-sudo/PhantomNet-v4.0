import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { buildInvestigationPath, readInvestigationContext } from '../utils/investigationContext';
import {
  Clock,
  ExternalLink,
  FileCheck2,
  GitBranch,
  Layers,
  RefreshCw,
  Search,
  Sparkles,
} from 'lucide-react';

import InteractiveGraphCanvas from '@/components/platform/InteractiveGraphCanvas';
import {
  fetchEvidenceDetailApi,
  fetchEvidenceGraphApi,
  fetchEvidenceOverviewApi,
  fetchEvidenceTimelineApi,
  searchEvidenceApi,
} from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const TABS = [
  { id: 'overview', label: 'Overview', icon: Layers },
  { id: 'explorer', label: 'Explorer', icon: Search },
  { id: 'graph', label: 'Relationship Graph', icon: GitBranch },
  { id: 'timeline', label: 'Timeline', icon: Clock },
];

const TYPE_STYLES = {
  synthetic_event: 'border-amber-500/30 bg-amber-500/10 text-amber-400',
  telemetry_event: 'border-cyan-500/30 bg-cyan-500/10 text-cyan-400',
  detection_finding: 'border-rose-500/30 bg-rose-500/10 text-rose-400',
  correlation: 'border-sky-500/30 bg-sky-500/10 text-sky-400',
  classification: 'border-orange-500/30 bg-orange-500/10 text-orange-400',
  agent_task: 'border-teal-500/30 bg-teal-500/10 text-teal-400',
  execution_event: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
  memory_record: 'border-violet-500/30 bg-violet-500/10 text-violet-400',
  human_interaction: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
};

const EvidenceExplorerPage = () => {
  const [searchParams] = useSearchParams();
  const urlCtx = readInvestigationContext(searchParams);
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [timeline, setTimeline] = useState([]);
  const [graph, setGraph] = useState({ nodes: [], edges: [], graph_scope: 'unified_evidence' });
  const [selectedDetail, setSelectedDetail] = useState(null);

  const [query, setQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [syntheticFilter, setSyntheticFilter] = useState('');
  const [focusId, setFocusId] = useState(urlCtx.evidenceId || '');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ovRes, searchRes, tlRes, grRes] = await Promise.all([
        fetchEvidenceOverviewApi(),
        searchEvidenceApi({
          q: query || undefined,
          evidence_type: typeFilter || undefined,
          is_synthetic:
            syntheticFilter === '' ? undefined : syntheticFilter === 'true',
          limit: 50,
          offset: 0,
        }),
        fetchEvidenceTimelineApi({ evidence_type: typeFilter || undefined, limit: 50 }),
        fetchEvidenceGraphApi({ focus_id: focusId || undefined, limit: 60 }),
      ]);
      setOverview(unwrap(ovRes));
      const sData = unwrap(searchRes);
      setItems(Array.isArray(sData.items) ? sData.items : []);
      setTotal(Number(sData.total || 0));
      setTimeline(Array.isArray(unwrap(tlRes).items) ? unwrap(tlRes).items : []);
      setGraph(unwrap(grRes));
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to load unified evidence data.');
    } finally {
      setLoading(false);
    }
  }, [query, typeFilter, syntheticFilter, focusId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSelectEvidence = async (evidenceId) => {
    setError('');
    try {
      const res = await fetchEvidenceDetailApi(evidenceId);
      setSelectedDetail(unwrap(res));
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load evidence details.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-[var(--soc-text)]">
              Evidence Explorer
            </h1>
            <span className="inline-flex items-center gap-1 rounded-full border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2.5 py-0.5 text-[11px] text-[var(--soc-muted)]">
              <FileCheck2 className="h-3 w-3" aria-hidden="true" />
              Unified Reference Graph
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Search and navigate linked synthetic traffic events, classifications, agent tasks, execution events, memory records, and human interactions.
          </p>
        </div>

        <button
          type="button"
          disabled={loading}
          onClick={loadAll}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-1.5 text-xs text-[var(--soc-muted)] transition hover:text-[var(--soc-text)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          Refresh
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="flex flex-wrap gap-1 border-b border-[var(--soc-line)] pb-2" role="tablist" aria-label="Evidence Explorer views">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? 'border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border border-transparent text-[var(--soc-muted)] hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              {t.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-8 text-center text-sm text-[var(--soc-muted)]">
          Loading unified evidence index…
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className={selectedDetail ? 'lg:col-span-2 space-y-4' : 'lg:col-span-3 space-y-4'}>
            {tab === 'overview' && (
              <>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {[
                    { label: 'Total Evidence', value: overview?.total_evidence ?? 0 },
                    { label: 'Related Tasks', value: overview?.related_tasks ?? 0 },
                    { label: 'Synthetic Items', value: overview?.synthetic_count ?? 0 },
                    { label: 'Categories', value: Object.keys(overview?.by_category || {}).length },
                  ].map((k) => (
                    <div key={k.label} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
                      <p className="text-xs text-[var(--soc-faint)]">{k.label}</p>
                      <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{k.value}</p>
                    </div>
                  ))}
                </div>

                <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
                  <h2 className="text-sm font-medium text-[var(--soc-text)]">Evidence by Category</h2>
                  {overview && Object.keys(overview.by_category || {}).length > 0 ? (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {Object.entries(overview.by_category).map(([cat, count]) => (
                        <span
                          key={cat}
                          className={`rounded border px-2.5 py-1 text-xs ${TYPE_STYLES[cat] || 'border-[var(--soc-line)] text-[var(--soc-muted)]'}`}
                        >
                          {cat}: {count}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="mt-3 text-xs text-[var(--soc-faint)]">
                      No evidence records exist yet. Create a task or seed synthetic data in Traffic Intelligence.
                    </p>
                  )}
                </div>
              </>
            )}

            {tab === 'explorer' && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative flex-1 min-w-[200px]">
                    <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--soc-faint)]" aria-hidden="true" />
                    <input
                      type="text"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      placeholder="Search evidence…"
                      className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] py-1.5 pl-8 pr-3 text-xs text-[var(--soc-text)]"
                    />
                  </div>
                  <select
                    value={typeFilter}
                    onChange={(e) => setTypeFilter(e.target.value)}
                    aria-label="Filter by evidence type"
                    className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                  >
                    <option value="">All types</option>
                    {Object.keys(TYPE_STYLES).map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                  <select
                    value={syntheticFilter}
                    onChange={(e) => setSyntheticFilter(e.target.value)}
                    aria-label="Filter by synthetic marker"
                    className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                  >
                    <option value="">All sources</option>
                    <option value="true">Synthetic only</option>
                    <option value="false">Live platform only</option>
                  </select>
                  <span className="text-xs text-[var(--soc-faint)]">{total} item(s)</span>
                </div>

                <div className="overflow-x-auto rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                      <tr>
                        <th className="px-3 py-2 font-medium">Type</th>
                        <th className="px-3 py-2 font-medium">Title</th>
                        <th className="px-3 py-2 font-medium">Provenance</th>
                        <th className="px-3 py-2 font-medium">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--soc-line)]">
                      {items.length === 0 ? (
                        <tr>
                          <td colSpan={4} className="px-3 py-6 text-center text-[var(--soc-faint)]">
                            No evidence records match the current filter.
                          </td>
                        </tr>
                      ) : (
                        items.map((item) => (
                          <tr
                            key={item.evidence_id}
                            onClick={() => handleSelectEvidence(item.evidence_id)}
                            className="cursor-pointer hover:bg-[var(--pn-subtle-fill-hover)]"
                          >
                            <td className="px-3 py-2">
                              <span className={`rounded border px-1.5 py-0.5 text-[11px] ${TYPE_STYLES[item.evidence_type] || 'border-[var(--soc-line)]'}`}>
                                {item.evidence_type}
                              </span>
                            </td>
                            <td className="px-3 py-2 text-[var(--soc-text)]">
                              <div className="flex items-center gap-1.5">
                                <span className="truncate">{item.title}</span>
                                {item.is_synthetic && (
                                  <Sparkles className="h-3 w-3 shrink-0 text-amber-400" aria-label="Synthetic" />
                                )}
                              </div>
                            </td>
                            <td className="px-3 py-2 text-[var(--soc-faint)]">{item.provenance}</td>
                            <td className="px-3 py-2 font-mono text-[var(--soc-muted)]">{item.timestamp}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {tab === 'graph' && (
              <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="text-[var(--soc-muted)]">
                    Scope: <strong className="text-[var(--soc-text)]">{graph.graph_scope}</strong> · {graph.nodes?.length || 0} nodes · {graph.edges?.length || 0} edges
                  </span>
                  {focusId && (
                    <button
                      type="button"
                      onClick={() => setFocusId('')}
                      className="rounded border border-[var(--soc-line)] px-2 py-0.5 text-[var(--soc-muted)] hover:text-[var(--soc-text)]"
                    >
                      Clear focus
                    </button>
                  )}
                </div>
                <InteractiveGraphCanvas
                  nodes={graph.nodes || []}
                  edges={graph.edges || []}
                  height={440}
                  emptyMessage="No relationship nodes available yet."
                  onSelectNode={(n) => {
                    setFocusId(n.id);
                    handleSelectEvidence(n.id);
                  }}
                />
              </div>
            )}

            {tab === 'timeline' && (
              <div className="space-y-2">
                {timeline.length === 0 ? (
                  <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
                    No timeline records yet.
                  </div>
                ) : (
                  timeline.map((ev) => (
                    <button
                      key={ev.evidence_id}
                      type="button"
                      onClick={() => handleSelectEvidence(ev.evidence_id)}
                      className="flex w-full items-start justify-between gap-3 rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-3 text-left hover:bg-[var(--pn-subtle-fill-hover)]"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`rounded border px-1.5 py-0.5 text-[10px] ${TYPE_STYLES[ev.evidence_type] || 'border-[var(--soc-line)]'}`}>
                            {ev.evidence_type}
                          </span>
                          <span className="truncate text-xs font-medium text-[var(--soc-text)]">{ev.title}</span>
                        </div>
                        <p className="mt-1 line-clamp-2 text-xs text-[var(--soc-muted)]">{ev.description}</p>
                      </div>
                      <span className="shrink-0 font-mono text-[11px] text-[var(--soc-faint)]">{ev.timestamp}</span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          {selectedDetail && (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs space-y-3 h-fit">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className={`rounded border px-1.5 py-0.5 text-[10px] ${TYPE_STYLES[selectedDetail.item.evidence_type] || 'border-[var(--soc-line)]'}`}>
                    {selectedDetail.item.evidence_type}
                  </span>
                  <h2 className="mt-1.5 text-sm font-medium text-[var(--soc-text)]">
                    {selectedDetail.item.title}
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedDetail(null)}
                  className="text-[var(--soc-faint)] hover:text-[var(--soc-text)]"
                >
                  Close
                </button>
              </div>
              <p className="text-[var(--soc-muted)]">{selectedDetail.item.description}</p>
              <div className="space-y-1 border-t border-[var(--soc-line)] pt-2 text-[11px] text-[var(--soc-faint)]">
                <p>Evidence ID: <span className="font-mono text-[var(--soc-muted)]">{selectedDetail.item.evidence_id}</span></p>
                <p>Provenance: <span className="text-[var(--soc-muted)]">{selectedDetail.item.provenance}</span></p>
                <p>Classification: <span className="text-[var(--soc-muted)]">{selectedDetail.item.evidence_type === 'correlation' || selectedDetail.item.evidence_type === 'classification' ? 'inferred' : 'observed'}</span></p>
                <p>
                  Timestamp:{' '}
                  <span className="font-mono text-[var(--soc-muted)]">
                    {selectedDetail.item.timestamp || 'missing'}
                  </span>{' '}
                  <span
                    className={`rounded border px-1 py-0.5 text-[10px] ${
                      selectedDetail.item.timestamp && !Number.isNaN(Date.parse(selectedDetail.item.timestamp))
                        ? 'border-emerald-500/30 text-emerald-300'
                        : 'border-amber-500/30 text-amber-300'
                    }`}
                  >
                    {selectedDetail.item.timestamp && !Number.isNaN(Date.parse(selectedDetail.item.timestamp)) ? 'valid' : 'invalid/missing'}
                  </span>
                </p>
                <p>Source ref: <span className="font-mono text-[var(--soc-muted)]">{selectedDetail.item.source_ref}</span></p>
                <p>Integrity: <span className="font-mono text-[var(--soc-muted)]">{selectedDetail.item.integrity_hash}</span></p>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <Link
                  to={selectedDetail.item.route}
                  className="inline-flex items-center gap-1 font-medium text-[var(--soc-teal)] hover:underline"
                >
                  Open source view
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </Link>
                <Link
                  to={buildInvestigationPath('/investigations', { ...urlCtx, evidenceId: selectedDetail.item.evidence_id, source: 'evidence' })}
                  className="inline-flex items-center gap-1 font-medium text-[var(--soc-muted)] hover:text-[var(--soc-text)] hover:underline"
                >
                  Investigation Workspace
                </Link>
              </div>

              {selectedDetail.related_items?.length > 0 && (
                <div className="border-t border-[var(--soc-line)] pt-2 space-y-1.5">
                  <p className="font-medium text-[var(--soc-text)]">
                    Connected Evidence ({selectedDetail.related_items.length})
                  </p>
                  {selectedDetail.related_items.slice(0, 8).map((rel) => (
                    <button
                      key={rel.evidence_id}
                      type="button"
                      onClick={() => handleSelectEvidence(rel.evidence_id)}
                      className="block w-full truncate rounded border border-[var(--soc-line)] px-2 py-1 text-left text-[11px] text-[var(--soc-muted)] hover:text-[var(--soc-text)]"
                    >
                      {rel.evidence_type}: {rel.title}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default EvidenceExplorerPage;
