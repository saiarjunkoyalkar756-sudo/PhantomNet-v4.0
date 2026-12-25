import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Loader2, Play, RefreshCw, ShieldCheck, Waypoints } from 'lucide-react';
import InteractiveGraphCanvas from '@/components/platform/InteractiveGraphCanvas';
import { fetchV05ReportsApi, runV05InvestigationApi } from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const V05InvestigationPanel = () => {
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchV05ReportsApi({ limit: 10 });
      const data = unwrap(res);
      setReports(Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load V0.5 investigation reports.');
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
      await runV05InvestigationApi({ useLlm: false });
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to run V0.5 investigation.');
    } finally {
      setRunning(false);
    }
  };

  const latest = reports[0] || null;
  const graphNodes = (latest?.evidence_graph?.nodes || []).map((n) => ({
    id: n.id,
    label: n.label,
    type: n.type,
    data: n.meta || {},
  }));
  const graphEdges = (latest?.evidence_graph?.edges || []).map((e, idx) => ({
    id: `e-${idx}`,
    source: e.source,
    target: e.target,
    label: e.label,
  }));

  return (
    <section className="rounded-xl border border-[var(--pn-active-border)] bg-[var(--soc-panel)] p-5 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Waypoints className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              V0.5 Attack-Chain Reconstruction &amp; Evidence Graph
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-400">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              Simulation-Only · enforcement=false
            </span>
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Temporal correlation, provenance-aware D3 evidence graph, contradiction/false-positive notes, and explainable risk across all 9 specialist agents.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button type="button" disabled={running} onClick={handleRun} className="pn-btn-primary h-8 px-3 text-xs">
            {running ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            Run V0.5 Investigation
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={load}
            className="pn-btn-secondary h-8 px-2.5 text-xs"
            aria-label="Refresh V0.5 reports"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</div>
      )}

      {loading ? (
        <div className="text-xs text-[var(--soc-muted)]">Loading V0.5 investigation reports…</div>
      ) : !latest ? (
        <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-4 text-xs text-[var(--soc-muted)]">
          No V0.5 investigation reports persisted yet. Replay logs on Traffic Intelligence, then click{' '}
          <strong>Run V0.5 Investigation</strong>.
        </div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 text-xs space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-2 soc-mono">
              <span className="text-[var(--soc-text)]">{latest.report_id} · {latest.investigation_id}</span>
              <span className="text-[var(--soc-muted)]">
                risk={latest.risk_explanation?.risk_tier} ({latest.risk_explanation?.risk_score}/100) ·
                conf={latest.risk_explanation?.confidence} ·
                completeness={latest.risk_explanation?.evidence_completeness} ·
                qa={latest.qa?.verdict}
              </span>
            </div>
            <div className="text-[var(--soc-muted)]">
              timeline={latest.attack_chain_reconstruction?.event_count ?? 0} event(s) ·
              span={latest.attack_chain_reconstruction?.total_span_seconds ?? 0}s ·
              chains={latest.attack_chain_reconstruction?.chain_count ?? 0} ·
              graph={latest.evidence_graph?.node_count ?? 0} nodes / {latest.evidence_graph?.edge_count ?? 0} edges
            </div>
          </div>

          {graphNodes.length > 0 && (
            <div className="h-[340px] rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] overflow-hidden">
              <InteractiveGraphCanvas nodes={graphNodes} edges={graphEdges} title="V0.5 Evidence Intelligence Graph" />
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 text-xs space-y-1.5">
              <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                <AlertTriangle size={13} className="text-amber-400" />
                Contradictions &amp; False-Positive Notes
              </div>
              {(latest.contradiction_analysis?.contradictions || []).map((c, i) => (
                <div key={`c-${i}`} className="text-rose-300">[{c.type}] {c.detail}</div>
              ))}
              {(latest.contradiction_analysis?.false_positive_notes || []).map((n, i) => (
                <div key={`fp-${i}`} className="text-amber-300">[{n.type}] {n.detail}</div>
              ))}
              {(latest.contradiction_analysis?.contradiction_count ?? 0) === 0 &&
                (latest.contradiction_analysis?.false_positive_note_count ?? 0) === 0 && (
                  <div className="text-[var(--soc-muted)]">None flagged in this offline run.</div>
                )}
            </div>

            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 text-xs space-y-1.5">
              <div className="font-semibold text-[var(--soc-text)]">Explainable Risk Factors</div>
              {(latest.risk_explanation?.risk_factors || []).map((f, i) => (
                <div key={`rf-${i}`} className="text-[var(--soc-muted)]">• {f}</div>
              ))}
              {(latest.risk_explanation?.uncertainty_notes || []).map((u, i) => (
                <div key={`un-${i}`} className="text-[11px] text-[var(--soc-faint)]">Uncertainty: {u}</div>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
};

export default V05InvestigationPanel;
