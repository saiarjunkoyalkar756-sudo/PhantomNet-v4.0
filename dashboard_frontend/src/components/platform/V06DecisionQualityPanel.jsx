import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Info, Loader2, Play, RefreshCw, Scale, ShieldCheck } from 'lucide-react';
import { fetchV06ReportsApi, runV06AnalysisApi } from '@/services/platform.service';
import { mergeInvestigationSearchParams, readInvestigationContext } from '@/utils/investigationContext';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const OUTCOME_STYLE = {
  consensus: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  disputed: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  insufficient_evidence: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
};

const V06DecisionQualityPanel = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlCtx = readInvestigationContext(searchParams);
  const urlCtxRef = useRef(urlCtx);
  urlCtxRef.current = urlCtx;
  const [reports, setReports] = useState([]);
  const [selectedId, setSelectedId] = useState(urlCtx.reportId || '');
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchV06ReportsApi({ limit: 10 });
      const data = unwrap(res);
      const items = Array.isArray(data.items) ? data.items : [];
      setReports(items);
      const curCtx = urlCtxRef.current;
      setSelectedId((prev) => {
        if (curCtx.reportId) {
          return items.some((r) => r.report_id === curCtx.reportId) ? curCtx.reportId : '';
        }
        if (curCtx.investigationId) {
          const match = items.find((r) => r.investigation_id === curCtx.investigationId);
          return match ? match.report_id : '';
        }
        return prev && items.some((r) => r.report_id === prev) ? prev : items[0]?.report_id || '';
      });
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load V0.6 decision reports.');
    } finally {
      setLoading(false);
    }
  }, []);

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

  useEffect(() => {
    load();
  }, [load]);

  const handleRun = async () => {
    setRunning(true);
    setError('');
    try {
      const res = await runV06AnalysisApi({ useLlm: false });
      const created = unwrap(res);
      if (created?.report_id) {
        setSelectedId(created.report_id);
      }
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to run V0.6 decision quality analysis.');
    } finally {
      setRunning(false);
    }
  };

  const selected = reports.find((r) => r.report_id === selectedId) || reports[0] || null;
  const outcome = selected?.consensus?.outcome || 'insufficient_evidence';
  const agentEntries = Object.entries(selected?.agent_contributions || {});
  const isDegraded =
    outcome === 'disputed' || (selected?.agent_disagreements || []).some((d) => d.type === 'partial_agent_failure');

  return (
    <section className="rounded-xl border border-[var(--pn-active-border)] bg-[var(--soc-panel)] p-5 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Scale className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              V0.6 Decision Quality &amp; Evidence Consensus
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-400">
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
            Evidence-weighted consensus, independent QA challenge, agent disagreements, separated risk vs. confidence, and explicit uncertainty limits across all 9 agents.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {reports.length > 1 && (
            <select
              aria-label="Select historical decision report"
              value={selected?.report_id || ''}
              onChange={(e) => {
                const nextId = e.target.value;
                const match = reports.find((r) => r.report_id === nextId);
                setSelectedId(nextId);
                setSearchParams(
                  mergeInvestigationSearchParams(searchParams, {
                    reportId: nextId,
                    investigationId: match?.investigation_id || '',
                    source: 'defence-readiness',
                  }),
                  { replace: false },
                );
              }}
              className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2 text-xs text-[var(--soc-text)]"
            >
              {reports.map((r) => (
                <option key={r.report_id} value={r.report_id}>
                  {r.report_id} ({r.consensus?.outcome || 'unknown'})
                </option>
              ))}
            </select>
          )}
          <button type="button" disabled={running} onClick={handleRun} className="pn-btn-primary h-8 px-3 text-xs">
            {running ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            Run V0.6 Assessment
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={load}
            className="pn-btn-secondary h-8 px-2.5 text-xs"
            aria-label="Refresh V0.6 reports"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</div>
      )}

      {loading ? (
        <div className="text-xs text-[var(--soc-muted)]">Loading V0.6 decision reports…</div>
      ) : !selected ? (
        <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-4 text-xs text-[var(--soc-muted)]">
          No V0.6 decision reports yet. Replay logs on Traffic Intelligence, then click <strong>Run V0.6 Assessment</strong>.
        </div>
      ) : (
        <div className="space-y-3 text-xs">
          <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1.5">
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
            <div className="soc-mono text-[11px] text-[var(--soc-faint)]">
              severity={selected.risk_intelligence?.severity} ·
              confidence={selected.risk_intelligence?.confidence} ·
              evidence_strength={selected.risk_intelligence?.evidence_strength} ·
              impact={selected.risk_intelligence?.potential_impact} ·
              priority={selected.risk_intelligence?.investigation_priority}
            </div>
            <div className="soc-mono text-[11px] text-[var(--soc-faint)]">
              observed={selected.evidence_intelligence?.observed_relation_count ?? 0} ·
              inferred={selected.evidence_intelligence?.inferred_relation_count ?? 0} ·
              sources={selected.evidence_intelligence?.independent_source_count ?? 0} ·
              duplicates={selected.evidence_intelligence?.duplicate_event_ids ?? 0}
              {selected.consensus?.evidence_status ? ` · status=${selected.consensus.evidence_status}` : ''}
            </div>
            {selected.risk_intelligence?.risk_confidence_explanation && (
              <p className="text-[11px] text-[var(--soc-muted)]">{selected.risk_intelligence.risk_confidence_explanation}</p>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                <AlertTriangle size={13} className="text-amber-400" />
                Independent Challenge ({selected.independent_challenge?.challenge_status})
              </div>
              {(selected.independent_challenge?.challenges || []).length === 0 ? (
                <div className="text-[var(--soc-muted)]">No challenges raised.</div>
              ) : (
                (selected.independent_challenge?.challenges || []).map((c, i) => (
                  <div key={`ch-${i}`} className="text-amber-300">
                    [{c.outcome}] {c.challenge_type}: {c.reason}
                  </div>
                ))
              )}
              {(selected.consensus?.reasons || []).map((r, i) => (
                <div key={`rs-${i}`} className="text-[11px] text-[var(--soc-faint)]">Consensus: {r}</div>
              ))}
            </div>

            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                <CheckCircle2 size={13} className="text-emerald-400" />
                Facts vs. Inferences vs. Hypotheses
              </div>
              {(selected.observed_facts || []).map((f, i) => (
                <div key={`of-${i}`} className="text-[var(--soc-muted)]">Observed: {f}</div>
              ))}
              {(selected.inferences || []).map((inf, i) => (
                <div key={`in-${i}`} className="text-[var(--soc-muted)]">Inferred: {inf}</div>
              ))}
              {(selected.hypotheses || []).map((h, i) => (
                <div key={`hy-${i}`} className="text-[var(--soc-faint)]">Hypothesis: {h}</div>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
              <div className="font-semibold text-[var(--soc-text)]">
                Agent Contributions ({agentEntries.length}) &amp; Disagreements ({(selected.agent_disagreements || []).length})
              </div>
              {agentEntries.length === 0 ? (
                <div className="text-[var(--soc-muted)]">No agent contribution details recorded.</div>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {agentEntries.map(([aid, info]) => (
                    <span
                      key={aid}
                      className={`rounded border px-1.5 py-0.5 soc-mono text-[10px] ${
                        info?.status === 'failed'
                          ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                          : 'border-[var(--soc-line)] text-[var(--soc-muted)]'
                      }`}
                    >
                      {aid}: {info?.status || 'unknown'}
                    </span>
                  ))}
                </div>
              )}
              {(selected.agent_disagreements || []).map((d, i) => (
                <div key={`dg-${i}`} className="text-amber-300">[{d.type}] {d.detail}</div>
              ))}
            </div>

            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                <Info size={13} className="text-[var(--soc-teal)]" />
                Missing Information &amp; Cannot Conclude
              </div>
              {(selected.evidence_intelligence?.missing_evidence || []).length === 0 ? (
                <div className="text-[var(--soc-muted)]">No missing evidence flags.</div>
              ) : (
                <div className="text-amber-300">
                  Missing: {(selected.evidence_intelligence?.missing_evidence || []).join(', ')}
                </div>
              )}
              {(selected.cannot_conclude || []).map((item, i) => (
                <div key={`cc-${i}`} className="text-[11px] text-[var(--soc-faint)]">• {item}</div>
              ))}
              {(selected.evaluation_limitations || []).map((lim, i) => (
                <div key={`el-${i}`} className="text-[11px] text-[var(--soc-faint)]">Limit: {lim}</div>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
};

export default V06DecisionQualityPanel;
