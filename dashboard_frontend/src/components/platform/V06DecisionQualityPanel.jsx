import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Loader2, Play, RefreshCw, Scale, ShieldCheck } from 'lucide-react';
import { fetchV06ReportsApi, runV06AnalysisApi } from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const OUTCOME_STYLE = {
  consensus: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  disputed: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  insufficient_evidence: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
};

const V06DecisionQualityPanel = () => {
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchV06ReportsApi({ limit: 10 });
      const data = unwrap(res);
      setReports(Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load V0.6 decision reports.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleRun = async () => {
    setRunning(true);
    setError('');
    try {
      await runV06AnalysisApi({ useLlm: false });
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to run V0.6 decision quality analysis.');
    } finally {
      setRunning(false);
    }
  };

  const latest = reports[0] || null;
  const outcome = latest?.consensus?.outcome || 'insufficient_evidence';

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
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Evidence-weighted consensus, independent QA challenge, agent disagreements, and separated risk vs. confidence across all 9 agents.
          </p>
        </div>

        <div className="flex items-center gap-2">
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
      ) : !latest ? (
        <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-4 text-xs text-[var(--soc-muted)]">
          No V0.6 decision reports yet. Replay logs on Traffic Intelligence, then click <strong>Run V0.6 Assessment</strong>.
        </div>
      ) : (
        <div className="space-y-3 text-xs">
          <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="soc-mono text-[var(--soc-text)]">{latest.report_id} · {latest.investigation_id}</span>
              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${OUTCOME_STYLE[outcome] || OUTCOME_STYLE.insufficient_evidence}`}>
                {outcome}
              </span>
            </div>
            <p className="text-[var(--soc-muted)]">{latest.executive_summary}</p>
            <div className="soc-mono text-[11px] text-[var(--soc-faint)]">
              severity={latest.risk_intelligence?.severity} ·
              confidence={latest.risk_intelligence?.confidence} ·
              evidence_strength={latest.risk_intelligence?.evidence_strength} ·
              impact={latest.risk_intelligence?.potential_impact} ·
              priority={latest.risk_intelligence?.investigation_priority}
            </div>
            <div className="soc-mono text-[11px] text-[var(--soc-faint)]">
              observed={latest.evidence_intelligence?.observed_relation_count ?? 0} ·
              inferred={latest.evidence_intelligence?.inferred_relation_count ?? 0} ·
              sources={latest.evidence_intelligence?.independent_source_count ?? 0} ·
              duplicates={latest.evidence_intelligence?.duplicate_event_ids ?? 0}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                <AlertTriangle size={13} className="text-amber-400" />
                Independent Challenge ({latest.independent_challenge?.challenge_status})
              </div>
              {(latest.independent_challenge?.challenges || []).length === 0 ? (
                <div className="text-[var(--soc-muted)]">No challenges raised.</div>
              ) : (
                (latest.independent_challenge?.challenges || []).map((c, i) => (
                  <div key={`ch-${i}`} className="text-amber-300">
                    [{c.outcome}] {c.challenge_type}: {c.reason}
                  </div>
                ))
              )}
            </div>

            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                <CheckCircle2 size={13} className="text-emerald-400" />
                Facts vs. Inferences vs. Hypotheses
              </div>
              {(latest.observed_facts || []).map((f, i) => (
                <div key={`of-${i}`} className="text-[var(--soc-muted)]">Observed: {f}</div>
              ))}
              {(latest.inferences || []).map((inf, i) => (
                <div key={`in-${i}`} className="text-[var(--soc-muted)]">Inferred: {inf}</div>
              ))}
              {(latest.hypotheses || []).map((h, i) => (
                <div key={`hy-${i}`} className="text-[var(--soc-faint)]">Hypothesis: {h}</div>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
};

export default V06DecisionQualityPanel;
