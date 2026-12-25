import { useCallback, useEffect, useState } from 'react';
import { GitBranch, Loader2, Play, RefreshCw, ShieldCheck } from 'lucide-react';
import { fetchDefenceCoreRunsApi, runDefenceCoreApi } from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const STATUS_STYLE = {
  completed: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  failed: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  skipped: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
};

const DefenceCorePanel = () => {
  const [runs, setRuns] = useState([]);
  const [useLlm, setUseLlm] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchDefenceCoreRunsApi({ limit: 10 });
      const data = unwrap(res);
      setRuns(Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load Defence Core runs.');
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
      await runDefenceCoreApi({ useLlm });
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to run Defence Core.');
    } finally {
      setRunning(false);
    }
  };

  const latest = runs[0] || null;
  const hasFailedAgent = Boolean(latest?.agent_results?.some((a) => a.status === 'failed'));

  return (
    <section className="rounded-xl border border-[var(--pn-active-border)] bg-[var(--soc-panel)] p-5 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <GitBranch className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Unified 9-Agent Defence Core {latest?.core_version ? `v${latest.core_version}` : 'v0.4.1'}
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-400">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              Simulation-Only · enforcement=false
            </span>
            {hasFailedAgent && (
              <span className="rounded-full border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-[10px] font-medium text-rose-300">
                Degraded (partial agent failure)
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Runs all 9 specialist agents over persisted tenant events with real handoffs, evidence refs, content-checked QA, and deterministic risk scoring.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-1.5 text-xs text-[var(--soc-muted)]">
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
              className="rounded border-[var(--soc-line)]"
            />
            Optional LLM explanation
          </label>
          <button type="button" disabled={running} onClick={handleRun} className="pn-btn-primary h-8 px-3 text-xs">
            {running ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            Run 9-Agent Core
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={load}
            className="pn-btn-secondary h-8 px-2.5 text-xs"
            aria-label="Refresh Defence Core runs"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</div>
      )}

      {loading ? (
        <div className="text-xs text-[var(--soc-muted)]">Loading persisted Defence Core runs…</div>
      ) : !latest ? (
        <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-4 text-xs text-[var(--soc-muted)]">
          No persisted 9-agent runs yet. Replay synthetic or exported logs on Traffic Intelligence, then click{' '}
          <strong>Run 9-Agent Core</strong>.
        </div>
      ) : (
        <div className="space-y-3">
          <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 text-xs space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-2 soc-mono">
              <span className="text-[var(--soc-text)]">{latest.investigation_id}</span>
              <span className="text-[var(--soc-muted)]">
                risk={latest.risk_assessment?.risk_tier} ({latest.risk_assessment?.risk_score}/100) ·
                qa={latest.qa?.verdict} ·
                mode={latest.explanation?.mode} ·
                approval={latest.approval?.status}
              </span>
            </div>
            <div className="text-[var(--soc-muted)]">
              events={latest.event_count} · findings={latest.findings?.length ?? 0} · chains={latest.chains?.length ?? 0} ·
              evidence={latest.evidence_refs?.length ?? 0} · handoffs={latest.agent_handoffs?.length ?? 0} ·
              duration={latest.duration_ms}ms · enforcement_executed=false
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {(latest.agent_results || []).map((ar) => (
              <div key={ar.execution_id} className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 text-xs space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="soc-mono font-medium text-[var(--soc-text)]">{ar.agent_id}</span>
                  <span className={`rounded-full border px-2 py-0.5 text-[10px] ${STATUS_STYLE[ar.status] || STATUS_STYLE.skipped}`}>
                    {ar.status} · {ar.execution_mode}
                  </span>
                </div>
                <p className="text-[var(--soc-muted)]">{ar.reasoning_summary}</p>
                <p className="soc-mono text-[10px] text-[var(--soc-faint)]">
                  conf={ar.confidence} · refs={ar.evidence_references?.length ?? 0} · {ar.duration_ms}ms
                  {ar.limitations?.length ? ` · lim=${ar.limitations[0]}` : ''}
                </p>
              </div>
            ))}
          </div>

          {Array.isArray(latest.agent_handoffs) && latest.agent_handoffs.length > 0 && (
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 text-[11px] soc-mono text-[var(--soc-muted)] space-y-1">
              <div className="font-semibold text-[var(--soc-text)]">Agent Handoffs ({latest.agent_handoffs.length})</div>
              {latest.agent_handoffs.map((h) => (
                <div key={h.handoff_id}>
                  {h.from_agent} → {h.to_agent} ({h.evidence_references?.length ?? 0} evidence refs)
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
};

export default DefenceCorePanel;
