import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  buildInvestigationPath,
  mergeInvestigationSearchParams,
  readInvestigationContext,
} from '@/utils/investigationContext';
import {
  AlertTriangle,
  Bot,
  Clock,
  ExternalLink,
  FileText,
  Loader2,
  Play,
  RefreshCw,
  Scale,
  Search,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import AnalystCopilotPanel from '@/components/platform/AnalystCopilotPanel';
import AnalystReviewNotes from '@/components/platform/AnalystReviewNotes';
import OrchestrationMemoryPanel from '@/components/platform/OrchestrationMemoryPanel';
import ReportLifecyclePanel from '@/components/platform/ReportLifecyclePanel';
import {
  fetchV05ReportsApi,
  fetchV06ReportsApi,
  runV06AnalysisApi,
} from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const TABS = [
  { id: 'overview', label: 'Overview & Report', icon: FileText },
  { id: 'evidence', label: 'Evidence & Timeline', icon: Clock },
  { id: 'agents', label: 'Agent Activity (9)', icon: Bot },
  { id: 'qa', label: 'QA & Challenges', icon: Scale },
];

const OUTCOME_STYLE = {
  consensus: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  disputed: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  insufficient_evidence: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
};

const TIMELINE_PAGE_SIZE = 25;

export default function UnifiedInvestigationHub() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlCtx = readInvestigationContext(searchParams);
  const [tab, setTab] = useState('overview');
  const [reports, setReports] = useState([]);
  const [v05Reports, setV05Reports] = useState([]);
  const [selectedId, setSelectedId] = useState(urlCtx.reportId || '');
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [evidenceQuery, setEvidenceQuery] = useState('');
  const [evidencePage, setEvidencePage] = useState(0);

  const mountedRef = useRef(true);
  const reqSeqRef = useRef(0);
  const tabRefs = useRef({});
  const urlCtxRef = useRef(urlCtx);
  urlCtxRef.current = urlCtx;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const load = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    setLoading(true);
    setError('');
    try {
      const [v06Res, v05Res] = await Promise.all([
        fetchV06ReportsApi({ limit: 20, offset: 0 }),
        fetchV05ReportsApi({ limit: 20 }),
      ]);
      if (!mountedRef.current || seq !== reqSeqRef.current) return;
      const v06Items = Array.isArray(unwrap(v06Res).items) ? unwrap(v06Res).items : [];
      const v05Items = Array.isArray(unwrap(v05Res).items) ? unwrap(v05Res).items : [];
      setReports(v06Items);
      setV05Reports(v05Items);
      const curCtx = urlCtxRef.current;
      setSelectedId((prev) => {
        if (curCtx.reportId) {
          return v06Items.some((r) => r.report_id === curCtx.reportId) ? curCtx.reportId : '';
        }
        if (curCtx.investigationId) {
          const match = v06Items.find((r) => r.investigation_id === curCtx.investigationId);
          return match ? match.report_id : '';
        }
        return prev && v06Items.some((r) => r.report_id === prev) ? prev : v06Items[0]?.report_id || '';
      });
    } catch (err) {
      if (!mountedRef.current || seq !== reqSeqRef.current) return;
      setError(err?.response?.data?.detail || err?.message || 'Unable to load unified investigation reports.');
    } finally {
      if (mountedRef.current && seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Keep selectedId in sync on browser Back/Forward
  useEffect(() => {
    if (reports.length === 0) return;
    if (urlCtx.reportId) {
      const match = reports.find((r) => r.report_id === urlCtx.reportId);
      setSelectedId(match ? match.report_id : '');
    } else if (urlCtx.investigationId) {
      const match = reports.find((r) => r.investigation_id === urlCtx.investigationId);
      setSelectedId(match ? match.report_id : '');
    }
  }, [urlCtx.reportId, urlCtx.investigationId, reports]);

  const handleRun = async () => {
    if (running) return;
    setRunning(true);
    setError('');
    setNotice('');
    try {
      const res = await runV06AnalysisApi({ useLlm: false });
      const created = unwrap(res);
      if (mountedRef.current && created?.report_id) {
        setSelectedId(created.report_id);
        setNotice(`Offline analysis complete: ${created.report_id} (${created.consensus?.outcome || 'completed'}).`);
      }
      await load();
    } catch (err) {
      if (mountedRef.current) {
        setError(err?.response?.data?.detail || err?.message || 'Unable to execute offline investigation analysis.');
      }
    } finally {
      if (mountedRef.current) {
        setRunning(false);
      }
    }
  };

  const handleTabKeyDown = (e, idx) => {
    let nextIdx = -1;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % TABS.length;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + TABS.length) % TABS.length;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = TABS.length - 1;
    if (nextIdx >= 0) {
      e.preventDefault();
      const target = TABS[nextIdx];
      setTab(target.id);
      tabRefs.current[target.id]?.focus();
    }
  };

  const contextMissing =
    !loading &&
    !error &&
    Boolean(urlCtx.reportId || urlCtx.investigationId) &&
    !reports.some(
      (r) =>
        (urlCtx.reportId && r.report_id === urlCtx.reportId) ||
        (!urlCtx.reportId && urlCtx.investigationId && r.investigation_id === urlCtx.investigationId),
    );
  const selected = useMemo(
    () =>
      contextMissing
        ? null
        : reports.find((r) => r.report_id === selectedId) || reports[0] || null,
    [reports, selectedId, contextMissing],
  );
  const navCtx = {
    investigationId: selected?.investigation_id || urlCtx.investigationId,
    reportId: selected?.report_id || urlCtx.reportId,
    source: 'investigations',
  };
  const linkedV05 = useMemo(
    () =>
      selected
        ? v05Reports.find((v) => v.report_id === selected.v05_report_id) || v05Reports[0] || null
        : null,
    [selected, v05Reports],
  );
  const outcome = selected?.consensus?.outcome || 'insufficient_evidence';
  const agentEntries = useMemo(
    () => Object.entries(selected?.agent_contributions || {}),
    [selected],
  );
  const rawTimeline = useMemo(
    () =>
      Array.isArray(selected?.timeline)
        ? selected.timeline
        : Array.isArray(linkedV05?.attack_chain_reconstruction?.timeline)
          ? linkedV05.attack_chain_reconstruction.timeline
          : [],
    [selected, linkedV05],
  );
  const filteredTimeline = useMemo(() => {
    const q = evidenceQuery.trim().toLowerCase();
    if (!q) return rawTimeline;
    return rawTimeline.filter((ev) =>
      [ev.event_id, ev.source_id, ev.destination_id, ev.provenance, ev.timestamp]
        .some((v) => String(v || '').toLowerCase().includes(q)),
    );
  }, [rawTimeline, evidenceQuery]);
  const totalPages = Math.max(1, Math.ceil(filteredTimeline.length / TIMELINE_PAGE_SIZE));
  const safePage = Math.min(evidencePage, totalPages - 1);
  const pagedTimeline = useMemo(
    () => filteredTimeline.slice(safePage * TIMELINE_PAGE_SIZE, (safePage + 1) * TIMELINE_PAGE_SIZE),
    [filteredTimeline, safePage],
  );

  const isDegraded =
    outcome === 'disputed' ||
    (selected?.agent_disagreements || []).some((d) => d.type === 'partial_agent_failure');

  return (
    <section
      aria-label="Unified AI Investigation Hub"
      className="rounded-xl border border-[var(--pn-active-border)] bg-[var(--soc-panel)] p-5 space-y-4"
    >
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Scale className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Unified Investigation Intelligence
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              Simulation-Only · enforcement=false
            </span>
            {isDegraded && (
              <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-[10px] font-medium text-rose-300">
                Degraded / Disputed
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Single view across persisted offline investigations, evidence provenance, 9-agent activity, QA challenges, and decision-quality reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {reports.length > 0 && (
            <select
              aria-label="Select historical investigation report"
              value={selected?.report_id || ''}
              onChange={(e) => {
                const nextId = e.target.value;
                const match = reports.find((r) => r.report_id === nextId);
                setSelectedId(nextId);
                setEvidencePage(0);
                setSearchParams(
                  mergeInvestigationSearchParams(searchParams, {
                    reportId: nextId,
                    investigationId: match?.investigation_id || '',
                    source: 'investigations',
                  }),
                  { replace: false },
                );
              }}
              className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2 text-xs text-[var(--soc-text)]"
            >
              {reports.map((r) => (
                <option key={r.report_id} value={r.report_id}>
                  {r.report_id} · {r.consensus?.outcome || 'unknown'}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            disabled={running}
            onClick={handleRun}
            className="pn-btn-primary h-8 px-3 text-xs"
          >
            {running ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            Run Offline Analysis
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={load}
            aria-label="Refresh unified investigations"
            className="pn-btn-secondary h-8 px-2.5 text-xs"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      <div
        role="tablist"
        aria-label="Unified investigation views"
        className="flex flex-wrap gap-1 border-b border-[var(--soc-line)] pb-2"
      >
        {TABS.map((t, idx) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              ref={(el) => {
                tabRefs.current[t.id] = el;
              }}
              id={`uih-tab-${t.id}`}
              type="button"
              role="tab"
              tabIndex={active ? 0 : -1}
              aria-selected={active}
              aria-controls={`uih-panel-${t.id}`}
              onClick={() => setTab(t.id)}
              onKeyDown={(e) => handleTabKeyDown(e, idx)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--soc-teal)] ${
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

      {notice && (
        <div role="status" aria-live="polite" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
          {notice}
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      {urlCtx.hasInvalid && (
        <div role="alert" className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Ignored malformed investigation/report identifier in URL.
        </div>
      )}

      {contextMissing && (
        <div role="alert" className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Requested investigation/report was not found or is not accessible for this tenant.{' '}
          <button
            type="button"
            className="underline"
            onClick={() => setSearchParams(new URLSearchParams(), { replace: false })}
          >
            Clear URL filter
          </button>
        </div>
      )}

      {loading ? (
        <div role="status" aria-live="polite" className="py-6 text-center text-xs text-[var(--soc-muted)]">
          Loading unified investigation reports…
        </div>
      ) : !selected ? (
        <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-5 text-center text-xs text-[var(--soc-muted)]">
          No persisted offline investigation reports yet. Replay logs on Traffic Intelligence, then click{' '}
          <strong>Run Offline Analysis</strong>.
        </div>
      ) : (
        <div
          id={`uih-panel-${tab}`}
          role="tabpanel"
          aria-labelledby={`uih-tab-${tab}`}
          className="space-y-4 text-xs"
        >
          {tab === 'overview' && (
            <div className="space-y-3">
              <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3.5 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="soc-mono text-[var(--soc-text)]">
                    {selected.report_id} · {selected.investigation_id}
                    {selected.content_fingerprint ? ` · fp:${selected.content_fingerprint.slice(0, 12)}` : ''}
                  </span>
                  <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${OUTCOME_STYLE[outcome] || OUTCOME_STYLE.insufficient_evidence}`}>
                    {outcome}
                  </span>
                </div>
                <p className="text-[var(--soc-muted)]">{selected.executive_summary}</p>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 pt-1">
                  <div className="rounded border border-[var(--soc-line)] p-2">
                    <div className="text-[10px] text-[var(--soc-faint)]">Severity (Impact)</div>
                    <div className="font-semibold text-[var(--soc-text)] uppercase">
                      {selected.risk_intelligence?.severity || 'low'}
                    </div>
                  </div>
                  <div className="rounded border border-[var(--soc-line)] p-2">
                    <div className="text-[10px] text-[var(--soc-faint)]">Weighted Confidence</div>
                    <div className="font-semibold text-[var(--soc-text)]">
                      {selected.risk_intelligence?.confidence ?? 0}
                    </div>
                  </div>
                  <div className="rounded border border-[var(--soc-line)] p-2">
                    <div className="text-[10px] text-[var(--soc-faint)]">Evidence Strength</div>
                    <div className="font-semibold text-[var(--soc-text)] uppercase">
                      {selected.evidence_intelligence?.quality || 'none'}
                    </div>
                  </div>
                  <div className="rounded border border-[var(--soc-line)] p-2">
                    <div className="text-[10px] text-[var(--soc-faint)]">Priority</div>
                    <div className="font-semibold text-[var(--soc-text)]">
                      {selected.risk_intelligence?.investigation_priority || 'p4_monitor'}
                    </div>
                  </div>
                </div>
                {selected.risk_intelligence?.risk_confidence_explanation && (
                  <p className="text-[11px] text-[var(--soc-muted)]">
                    {selected.risk_intelligence.risk_confidence_explanation}
                  </p>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
                  <div className="font-semibold text-[var(--soc-text)]">Observed vs. Inferred vs. Hypotheses</div>
                  {(selected.observed_facts || []).map((f, i) => (
                    <div key={`ob-${i}`} className="text-[var(--soc-muted)]">Observed: {f}</div>
                  ))}
                  {(selected.inferences || []).map((inf, i) => (
                    <div key={`in-${i}`} className="text-[var(--soc-muted)]">Inferred: {inf}</div>
                  ))}
                  {(selected.hypotheses || []).map((h, i) => (
                    <div key={`hy-${i}`} className="text-[var(--soc-faint)]">Hypothesis: {h}</div>
                  ))}
                </div>

                <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
                  <div className="font-semibold text-[var(--soc-text)]">Missing Information &amp; Cannot Conclude</div>
                  {(selected.evidence_intelligence?.missing_evidence || []).length > 0 ? (
                    <div className="text-amber-300">
                      Missing: {selected.evidence_intelligence.missing_evidence.join(', ')}
                    </div>
                  ) : (
                    <div className="text-[var(--soc-muted)]">No missing-evidence flags reported.</div>
                  )}
                  {(selected.cannot_conclude || []).map((item, i) => (
                    <div key={`cc-${i}`} className="text-[11px] text-[var(--soc-faint)]">• {item}</div>
                  ))}
                  <div className="mt-2 flex flex-wrap items-center gap-3">
                    <Link
                      to={buildInvestigationPath('/evidence', navCtx)}
                      className="inline-flex items-center gap-1 font-medium text-[var(--soc-teal)] hover:underline"
                    >
                      Open Evidence Explorer
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </Link>
                    <Link
                      to={buildInvestigationPath('/overview', navCtx)}
                      className="font-medium text-[var(--soc-muted)] hover:text-[var(--soc-text)] hover:underline"
                    >
                      Overview
                    </Link>
                    <Link
                      to={buildInvestigationPath('/traffic-intelligence', navCtx)}
                      className="font-medium text-[var(--soc-muted)] hover:text-[var(--soc-text)] hover:underline"
                    >
                      Traffic Intelligence
                    </Link>
                    <Link
                      to={buildInvestigationPath('/defence-readiness', navCtx)}
                      className="font-medium text-[var(--soc-muted)] hover:text-[var(--soc-text)] hover:underline"
                    >
                      Defence Readiness
                    </Link>
                  </div>
                </div>
              </div>

              {(selected.evidence_completeness || selected.confidence_calibration || (selected.correlation_explanations || []).length > 0) && (
                <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-[var(--soc-text)]">
                    <span>Intelligence Quality &amp; Correlation</span>
                    {selected.evidence_completeness && (
                      <span className="soc-mono text-[11px] text-[var(--soc-teal)]">
                        completeness={selected.evidence_completeness.score}
                      </span>
                    )}
                  </div>
                  {(selected.correlation_explanations || []).map((ex, i) => (
                    <div key={`ce-${i}`} className="text-[11px] text-[var(--soc-muted)]">• {ex}</div>
                  ))}
                  {selected.confidence_calibration?.note && (
                    <div className="text-[11px] text-[var(--soc-faint)]">
                      Calibration: {selected.confidence_calibration.note}
                    </div>
                  )}
                </div>
              )}

              <OrchestrationMemoryPanel
                reportId={selected.report_id}
                onSelectReport={(rid) => {
                  const match = reports.find((r) => r.report_id === rid);
                  setSelectedId(rid);
                  setEvidencePage(0);
                  setSearchParams(
                    mergeInvestigationSearchParams(searchParams, {
                      reportId: rid,
                      investigationId: match?.investigation_id || '',
                      source: 'investigations',
                    }),
                    { replace: false },
                  );
                }}
              />
              <AnalystCopilotPanel reportId={selected.report_id} />
              <ReportLifecyclePanel reportId={selected.report_id} />
              <AnalystReviewNotes reportId={selected.report_id} />
            </div>
          )}

          {tab === 'evidence' && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--soc-faint)] soc-mono">
                <span>
                  observed={selected.evidence_intelligence?.observed_relation_count ?? 0} ·
                  inferred={selected.evidence_intelligence?.inferred_relation_count ?? 0} ·
                  sources={selected.evidence_intelligence?.independent_source_count ?? 0} ·
                  duplicates={selected.evidence_intelligence?.duplicate_event_ids ?? 0} ·
                  malformed_ts={(selected.evidence_intelligence?.malformed_timestamp_event_ids || []).length}
                </span>
                <Link
                  to={buildInvestigationPath('/evidence', navCtx)}
                  className="font-sans font-medium text-[var(--soc-teal)] hover:underline"
                >
                  Inspect full Evidence Explorer
                </Link>
              </div>
              {rawTimeline.length > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="relative flex-1 min-w-[180px] max-w-sm">
                    <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--soc-faint)]" aria-hidden="true" />
                    <input
                      type="text"
                      aria-label="Filter timeline events"
                      value={evidenceQuery}
                      onChange={(e) => {
                        setEvidenceQuery(e.target.value);
                        setEvidencePage(0);
                      }}
                      placeholder="Filter event ID, host, or provenance…"
                      className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] py-1.5 pl-8 pr-3 text-xs text-[var(--soc-text)]"
                    />
                  </div>
                  <span className="text-[11px] text-[var(--soc-faint)]">
                    Showing {pagedTimeline.length} of {filteredTimeline.length} event(s)
                  </span>
                </div>
              )}
              {pagedTimeline.length === 0 ? (
                <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-4 text-center text-[var(--soc-muted)]">
                  {rawTimeline.length === 0
                    ? 'No timeline events attached to this report.'
                    : 'No timeline events match the current filter.'}
                </div>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                      <tr>
                        <th className="px-3 py-2 font-medium">Event ID</th>
                        <th className="px-3 py-2 font-medium">Timestamp</th>
                        <th className="px-3 py-2 font-medium">Quality</th>
                        <th className="px-3 py-2 font-medium">Source → Target</th>
                        <th className="px-3 py-2 font-medium">Provenance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--soc-line)]">
                      {pagedTimeline.map((ev) => (
                        <tr key={ev.event_id}>
                          <td className="px-3 py-2 soc-mono text-[var(--soc-text)]">{ev.event_id}</td>
                          <td className="px-3 py-2 soc-mono text-[var(--soc-muted)]">{ev.timestamp || 'missing'}</td>
                          <td className="px-3 py-2">
                            <span
                              className={`rounded border px-1.5 py-0.5 text-[10px] ${
                                ev.timestamp_valid === false
                                  ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                                  : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                              }`}
                            >
                              {ev.timestamp_valid === false ? 'invalid/missing' : 'valid'}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-[var(--soc-muted)]">
                            {ev.source_id} → {ev.destination_id}
                          </td>
                          <td className="px-3 py-2 text-[var(--soc-faint)]">{ev.provenance}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {totalPages > 1 && (
                <div className="flex items-center justify-end gap-2 text-[11px]">
                  <button
                    type="button"
                    disabled={safePage === 0}
                    onClick={() => setEvidencePage((p) => Math.max(0, p - 1))}
                    className="pn-btn-secondary h-7 px-2.5 text-[11px]"
                  >
                    Previous
                  </button>
                  <span className="text-[var(--soc-faint)]">
                    Page {safePage + 1} / {totalPages}
                  </span>
                  <button
                    type="button"
                    disabled={safePage + 1 >= totalPages}
                    onClick={() => setEvidencePage((p) => Math.min(totalPages - 1, p + 1))}
                    className="pn-btn-secondary h-7 px-2.5 text-[11px]"
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
          )}

          {tab === 'agents' && (
            <div className="space-y-3">
              <div className="flex items-start gap-2 rounded-lg border border-amber-500/25 bg-amber-500/5 px-3 py-2 text-[11px] text-amber-200">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  Execution status (<strong>completed</strong>) means the agent ran cleanly — it does <strong>not</strong> guarantee its conclusion passed independent QA challenge.
                </span>
              </div>
              {agentEntries.length === 0 ? (
                <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-4 text-center text-[var(--soc-muted)]">
                  No agent contribution records available.
                </div>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                      <tr>
                        <th className="px-3 py-2 font-medium">Agent</th>
                        <th className="px-3 py-2 font-medium">Execution</th>
                        <th className="px-3 py-2 font-medium">Mode</th>
                        <th className="px-3 py-2 font-medium">Confidence</th>
                        <th className="px-3 py-2 font-medium">Evidence Refs</th>
                        <th className="px-3 py-2 font-medium">Summary / Limitations</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--soc-line)]">
                      {agentEntries.map(([aid, info]) => (
                        <tr key={aid}>
                          <td className="px-3 py-2 soc-mono text-[var(--soc-text)]">{aid}</td>
                          <td className="px-3 py-2">
                            <span
                              className={`rounded border px-1.5 py-0.5 text-[10px] ${
                                info?.status === 'failed'
                                  ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                                  : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                              }`}
                            >
                              {info?.status || 'unknown'}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-[var(--soc-faint)]">{info?.execution_mode || 'deterministic'}</td>
                          <td className="px-3 py-2 text-[var(--soc-muted)]">{info?.confidence ?? 'n/a'}</td>
                          <td className="px-3 py-2 text-[var(--soc-muted)]">{(info?.evidence_references || []).length}</td>
                          <td className="px-3 py-2 text-[var(--soc-muted)]">
                            {info?.reasoning_summary || 'No summary recorded.'}
                            {(info?.limitations || []).length > 0 && (
                              <span className="block text-[10px] text-[var(--soc-faint)]">
                                Limit: {info.limitations.join('; ')}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {(selected.agent_disagreements || []).length > 0 && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 space-y-1">
                  <div className="font-semibold text-amber-200">Agent Disagreements</div>
                  {selected.agent_disagreements.map((d, i) => (
                    <div key={`dg-${i}`} className="text-amber-300">[{d.type}] {d.detail}</div>
                  ))}
                </div>
              )}
            </div>
          )}

          {tab === 'qa' && (
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3.5 space-y-2">
              <div className="flex items-center gap-2 font-semibold text-[var(--soc-text)]">
                <AlertTriangle className="h-4 w-4 text-amber-400" aria-hidden="true" />
                Independent Challenge Status: {selected.independent_challenge?.challenge_status || 'unknown'}
              </div>
              {(selected.independent_challenge?.challenges || []).length === 0 ? (
                <div className="text-[var(--soc-muted)]">No QA challenges raised for this report.</div>
              ) : (
                <div className="space-y-1.5">
                  {selected.independent_challenge.challenges.map((c, i) => (
                    <div
                      key={`ch-${i}`}
                      className="rounded border border-amber-500/25 bg-amber-500/5 px-2.5 py-1.5 text-amber-300"
                    >
                      [{c.outcome}] <strong>{c.challenge_type}</strong> ({c.claim_id}): {c.reason}
                    </div>
                  ))}
                </div>
              )}
              {(selected.consensus?.reasons || []).length > 0 && (
                <div className="border-t border-[var(--soc-line)] pt-2 space-y-1">
                  <div className="font-semibold text-[var(--soc-text)]">Consensus Rationale</div>
                  {selected.consensus.reasons.map((r, i) => (
                    <div key={`rs-${i}`} className="text-[11px] text-[var(--soc-muted)]">• {r}</div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
