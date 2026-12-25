import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { buildInvestigationPath, readInvestigationContext } from '../utils/investigationContext';
import {
  Activity,
  Bot,
  Database,
  FileSearch,
  GitBranch,
  Layers,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
} from 'lucide-react';

import NetworkIntelligencePanel from '../components/platform/NetworkIntelligencePanel';
import {
  createTrafficAnalysisApi,
  fetchTrafficClassificationsApi,
  fetchTrafficCorrelationsApi,
  fetchTrafficEventsApi,
  fetchTrafficOverviewApi,
  resetTrafficDemoApi,
  seedTrafficScenarioApi,
} from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const TABS = [
  { id: 'overview', label: 'Overview', icon: Layers },
  { id: 'events', label: 'Event Explorer', icon: Database },
  { id: 'correlations', label: 'Correlations', icon: GitBranch },
  { id: 'classifications', label: 'Classifications', icon: FileSearch },
];

const LABEL_BADGES = {
  normal: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
  repeated_connection_pattern: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
  unusual_frequency: 'bg-orange-500/10 text-orange-400 border-orange-500/20',
  unexpected_protocol_distribution: 'bg-sky-500/10 text-sky-400 border-sky-500/20',
  synthetic_anomaly_scenario: 'bg-rose-500/10 text-rose-400 border-rose-500/20',
};

const TrafficIntelligencePage = () => {
  const [searchParams] = useSearchParams();
  const urlCtx = readInvestigationContext(searchParams);
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [events, setEvents] = useState([]);
  const [eventsTotal, setEventsTotal] = useState(0);
  const [correlations, setCorrelations] = useState([]);
  const [classifications, setClassifications] = useState([]);
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [analysisResult, setAnalysisResult] = useState(null);

  const [query, setQuery] = useState('');
  const [protocolFilter, setProtocolFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [scenario, setScenario] = useState('all');

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ovRes, evRes, corRes, clsRes] = await Promise.all([
        fetchTrafficOverviewApi(300),
        fetchTrafficEventsApi({
          q: query || undefined,
          protocol: protocolFilter || undefined,
          category: categoryFilter || undefined,
          limit: 50,
          offset: 0,
        }),
        fetchTrafficCorrelationsApi({ window_seconds: 300, limit: 50 }),
        fetchTrafficClassificationsApi({ window_seconds: 300, limit: 50 }),
      ]);
      setOverview(unwrap(ovRes));
      const evData = unwrap(evRes);
      setEvents(Array.isArray(evData.items) ? evData.items : []);
      setEventsTotal(Number(evData.total || 0));
      setCorrelations(Array.isArray(unwrap(corRes).items) ? unwrap(corRes).items : []);
      setClassifications(Array.isArray(unwrap(clsRes).items) ? unwrap(clsRes).items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to load synthetic traffic intelligence data.');
    } finally {
      setLoading(false);
    }
  }, [query, protocolFilter, categoryFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSeed = async () => {
    setBusy(true);
    setError('');
    try {
      await seedTrafficScenarioApi(scenario);
      await loadAll();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to seed synthetic fixture data.');
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setBusy(true);
    setError('');
    try {
      await resetTrafficDemoApi();
      setSelectedEvent(null);
      setAnalysisResult(null);
      await loadAll();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to reset synthetic fixture data.');
    } finally {
      setBusy(false);
    }
  };

  const handleAnalyze = async (item) => {
    setBusy(true);
    setError('');
    try {
      const res = await createTrafficAnalysisApi({
        classification_id: item.classification_id || null,
        correlation_id: item.correlation_id || null,
      });
      setAnalysisResult(unwrap(res));
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to create agent analysis task.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-[var(--soc-text)]">
              Traffic Intelligence
            </h1>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-400">
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              Synthetic Data Only
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Deterministic normalization, correlation, and rule-based classification over offline synthetic fixtures. Not real network traffic.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
            aria-label="Synthetic scenario"
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
          >
            <option value="all">All synthetic scenarios</option>
            <option value="normal_app_activity">Normal app activity</option>
            <option value="repeated_connection_pattern">Repeated connections</option>
            <option value="unusual_frequency">Unusual frequency</option>
            <option value="unexpected_protocol_distribution">Unexpected protocol</option>
            <option value="mixed_activity">Mixed anomaly scenario</option>
          </select>
          <button
            type="button"
            disabled={busy}
            onClick={handleSeed}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3 py-1.5 text-xs font-medium text-[var(--pn-active-text)] transition hover:opacity-90 disabled:opacity-50"
          >
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            Seed Fixture
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-1.5 text-xs font-medium text-[var(--soc-muted)] transition hover:text-[var(--soc-text)] disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-muted)] transition hover:text-[var(--soc-text)]"
            aria-label="Refresh traffic intelligence"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {(urlCtx.investigationId || urlCtx.reportId || urlCtx.hasInvalid) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3 py-2 text-xs">
          <span className="soc-mono text-[var(--soc-text)]">
            {urlCtx.hasInvalid
              ? 'Ignored malformed investigation/report identifier in URL.'
              : `Context: ${urlCtx.investigationId || 'n/a'} · ${urlCtx.reportId || 'n/a'}`}
          </span>
          <div className="flex flex-wrap items-center gap-3">
            <Link to={buildInvestigationPath('/investigations', { ...urlCtx, source: 'traffic-intelligence' })} className="text-[var(--soc-teal)] hover:underline">
              Investigation Hub
            </Link>
            <Link to={buildInvestigationPath('/evidence', { ...urlCtx, source: 'traffic-intelligence' })} className="text-[var(--soc-muted)] hover:text-[var(--soc-text)] hover:underline">
              Evidence Explorer
            </Link>
            <Link to={buildInvestigationPath('/defence-readiness', { ...urlCtx, source: 'traffic-intelligence' })} className="text-[var(--soc-muted)] hover:text-[var(--soc-text)] hover:underline">
              Defence Readiness
            </Link>
          </div>
        </div>
      )}

      {analysisResult && (
        <div className="rounded-xl border border-teal-500/30 bg-teal-500/5 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-medium text-[var(--soc-text)]">
              <Bot className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
              Agent Analysis Task Created ({analysisResult.status})
            </div>
            <div className="flex items-center gap-3 text-xs">
              <Link to={`/tasks/${analysisResult.task_id}`} className="font-medium text-[var(--soc-teal)] hover:underline">
                Open Task Detail
              </Link>
              <Link to="/memory" className="text-[var(--soc-muted)] hover:underline">
                View Saved Memory
              </Link>
              <Link to="/exploration-graph" className="text-[var(--soc-muted)] hover:underline">
                Explore Graph
              </Link>
              <Link to="/evidence" className="text-[var(--soc-muted)] hover:underline">
                Evidence Explorer
              </Link>
            </div>
          </div>
          <p className="mt-2 text-xs text-[var(--soc-muted)]">
            <strong className="text-[var(--soc-text)]">Deterministic rule summary:</strong>{' '}
            {analysisResult.deterministic_summary}
          </p>
        </div>
      )}

      <div className="flex flex-wrap gap-1 border-b border-[var(--soc-line)] pb-2" role="tablist" aria-label="Traffic Intelligence views">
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
          Loading synthetic traffic intelligence…
        </div>
      ) : tab === 'overview' ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: 'Synthetic Events', value: overview?.total_events ?? 0 },
              { label: 'Normalized Events', value: overview?.normalized_events ?? 0 },
              { label: 'Correlated Groups', value: overview?.correlated_groups ?? 0 },
              { label: 'Evidence Records', value: overview?.evidence_records ?? 0 },
            ].map((kpi) => (
              <div key={kpi.label} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
                <p className="text-xs text-[var(--soc-faint)]">{kpi.label}</p>
                <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{kpi.value}</p>
              </div>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
              <h2 className="text-sm font-medium text-[var(--soc-text)]">Classification Distribution</h2>
              {overview && Object.keys(overview.classification_distribution || {}).length > 0 ? (
                <div className="mt-3 space-y-2">
                  {Object.entries(overview.classification_distribution).map(([label, count]) => (
                    <div key={label} className="flex items-center justify-between text-xs">
                      <span className={`rounded border px-2 py-0.5 ${LABEL_BADGES[label] || 'border-[var(--soc-line)] text-[var(--soc-muted)]'}`}>
                        {label}
                      </span>
                      <span className="font-medium text-[var(--soc-text)]">{count}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-3 text-xs text-[var(--soc-faint)]">
                  No synthetic events loaded yet. Click &ldquo;Seed Fixture&rdquo; to populate deterministic offline scenarios.
                </p>
              )}
            </div>

            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
              <h2 className="text-sm font-medium text-[var(--soc-text)]">Protocol Distribution</h2>
              {overview && Object.keys(overview.protocol_distribution || {}).length > 0 ? (
                <div className="mt-3 space-y-2">
                  {Object.entries(overview.protocol_distribution).map(([proto, count]) => (
                    <div key={proto} className="flex items-center justify-between text-xs">
                      <span className="font-mono text-[var(--soc-muted)]">{proto}</span>
                      <span className="font-medium text-[var(--soc-text)]">{count}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-3 text-xs text-[var(--soc-faint)]">
                  Rule version: {overview?.rule_version || 'traffic-rules-v1.0'} · Status: {overview?.processing_status || 'empty'}
                </p>
              )}
            </div>
          </div>

          <NetworkIntelligencePanel />
        </div>
      ) : tab === 'events' ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--soc-faint)]" aria-hidden="true" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search synthetic events…"
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] py-1.5 pl-8 pr-3 text-xs text-[var(--soc-text)]"
              />
            </div>
            <input
              type="text"
              value={protocolFilter}
              onChange={(e) => setProtocolFilter(e.target.value)}
              placeholder="Protocol (e.g. HTTPS)"
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
            />
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
            >
              <option value="">All categories</option>
              <option value="app_request">app_request</option>
              <option value="connection">connection</option>
              <option value="batch_transfer">batch_transfer</option>
              <option value="protocol_observation">protocol_observation</option>
              <option value="service_health">service_health</option>
            </select>
            <span className="text-xs text-[var(--soc-faint)]">{eventsTotal} event(s)</span>
          </div>

          <div className="overflow-x-auto rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                <tr>
                  <th className="px-3 py-2 font-medium">Timestamp (UTC)</th>
                  <th className="px-3 py-2 font-medium">Source</th>
                  <th className="px-3 py-2 font-medium">Destination</th>
                  <th className="px-3 py-2 font-medium">Protocol</th>
                  <th className="px-3 py-2 font-medium">Category</th>
                  <th className="px-3 py-2 font-medium">Provenance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--soc-line)]">
                {events.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-3 py-6 text-center text-[var(--soc-faint)]">
                      No synthetic events match the current filter.
                    </td>
                  </tr>
                ) : (
                  events.map((ev) => (
                    <tr
                      key={ev.event_id}
                      onClick={() => setSelectedEvent(ev)}
                      className="cursor-pointer hover:bg-[var(--pn-subtle-fill-hover)]"
                    >
                      <td className="px-3 py-2 font-mono text-[var(--soc-muted)]">{ev.timestamp}</td>
                      <td className="px-3 py-2 text-[var(--soc-text)]">{ev.source_id}</td>
                      <td className="px-3 py-2 text-[var(--soc-text)]">{ev.destination_id}</td>
                      <td className="px-3 py-2 font-mono text-[var(--soc-muted)]">{ev.protocol_label}</td>
                      <td className="px-3 py-2 text-[var(--soc-muted)]">{ev.event_category}</td>
                      <td className="px-3 py-2 text-[var(--soc-faint)]">{ev.provenance}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {selectedEvent && (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs">
              <div className="flex items-center justify-between">
                <p className="font-medium text-[var(--soc-text)]">Event Detail: {selectedEvent.event_id}</p>
                <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-400">
                  is_synthetic: true
                </span>
              </div>
              <p className="mt-2 text-[var(--soc-muted)]">
                {selectedEvent.source_id} → {selectedEvent.destination_id} · {selectedEvent.protocol_label} · {selectedEvent.direction} · Scenario: {selectedEvent.scenario}
              </p>
            </div>
          )}
        </div>
      ) : tab === 'correlations' ? (
        <div className="space-y-3">
          {correlations.length === 0 ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
              No correlated synthetic groups yet. Seed a fixture scenario first.
            </div>
          ) : (
            correlations.map((grp) => (
              <div key={grp.correlation_id} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-medium text-[var(--soc-text)]">{grp.group_key}</p>
                    <p className="text-xs text-[var(--soc-faint)]">
                      Grouped by {grp.group_by} · {grp.window_start} → {grp.window_end}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full border border-[var(--soc-line)] px-2 py-0.5 text-xs text-[var(--soc-muted)]">
                      {grp.event_count} events
                    </span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleAnalyze(grp)}
                      className="rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-2.5 py-1 text-xs font-medium text-[var(--pn-active-text)] disabled:opacity-50"
                    >
                      Explain with Agent
                    </button>
                  </div>
                </div>
                <p className="mt-2 text-xs text-[var(--soc-muted)]">{grp.summary}</p>
              </div>
            ))
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {classifications.length === 0 ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
              No deterministic classifications yet. Seed a fixture scenario first.
            </div>
          ) : (
            classifications.map((cls) => (
              <div key={cls.classification_id} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className={`rounded border px-2 py-0.5 text-xs font-medium ${LABEL_BADGES[cls.label] || 'border-[var(--soc-line)] text-[var(--soc-muted)]'}`}>
                      {cls.label}
                    </span>
                    <span className="text-xs text-[var(--soc-faint)]">
                      Score: {cls.rule_score} · Rule: {cls.rule_version}
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleAnalyze(cls)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-2.5 py-1 text-xs font-medium text-[var(--pn-active-text)] disabled:opacity-50"
                  >
                    <Bot className="h-3.5 w-3.5" aria-hidden="true" />
                    Analyze with Agent
                  </button>
                </div>
                <p className="mt-2 text-xs text-[var(--soc-muted)]">{cls.explanation}</p>
                <p className="mt-1.5 text-[11px] text-[var(--soc-faint)]">
                  Supporting events ({cls.supporting_event_ids.length}): {cls.supporting_event_ids.slice(0, 8).join(', ')}
                </p>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};

export default TrafficIntelligencePage;
