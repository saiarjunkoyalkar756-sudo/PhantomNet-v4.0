import { useCallback, useEffect, useState } from 'react';
import { Bot, CheckCircle2, Loader2, Play, RefreshCw, ShieldCheck } from 'lucide-react';
import {
  fetchDefenceEngineRunsApi,
  fetchDefenceEngineStatusApi,
  runDefenceEngineApi,
} from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const AIDefenceEnginePanel = () => {
  const [status, setStatus] = useState(null);
  const [runs, setRuns] = useState([]);
  const [trafficScenario, setTrafficScenario] = useState('mixed_activity');
  const [useLlm, setUseLlm] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [lastRun, setLastRun] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [sRes, rRes] = await Promise.all([
        fetchDefenceEngineStatusApi(),
        fetchDefenceEngineRunsApi({ limit: 10 }),
      ]);
      setStatus(unwrap(sRes));
      const rData = unwrap(rRes);
      setRuns(Array.isArray(rData.items) ? rData.items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load AI Defence Engine status.');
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
      const res = await runDefenceEngineApi({
        traffic_scenario: trafficScenario,
        use_llm: useLlm,
        expected_review_required: true,
      });
      const data = unwrap(res);
      setLastRun(data);
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to execute AI Defence Engine cycle.');
    } finally {
      setRunning(false);
    }
  };

  return (
    <section className="rounded-xl border border-[var(--pn-active-border)] bg-[var(--soc-panel)] p-5 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Bot className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              AI Defence Engine {status?.engine_version ? `v${status.engine_version}` : ''}
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-400">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              Simulation-Only · enforcement=false
            </span>
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Unified 13-stage lifecycle coordinating {status?.specialist_agent_count ?? 10} specialist agents with mandatory human approval and deterministic offline fallback.
            {status?.active_provider ? (
              <> Active provider: <code className="soc-mono text-[var(--soc-teal)]">{status.active_provider}</code>.</>
            ) : (
              ' No LLM provider active (deterministic fallback mode).'
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={trafficScenario}
            onChange={(e) => setTrafficScenario(e.target.value)}
            aria-label="Defence engine synthetic scenario"
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
          >
            <option value="mixed_activity">Mixed anomaly scenario</option>
            <option value="repeated_connection_pattern">Repeated connections</option>
            <option value="unusual_frequency">Unusual frequency</option>
            <option value="unexpected_protocol_distribution">Unexpected protocol</option>
            <option value="normal_app_activity">Normal app activity</option>
          </select>
          <label className="inline-flex items-center gap-1.5 text-xs text-[var(--soc-muted)]">
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
              className="rounded border-[var(--soc-line)]"
            />
            Use LLM summary
          </label>
          <button
            type="button"
            disabled={running}
            onClick={handleRun}
            className="pn-btn-primary h-8 px-3 text-xs"
          >
            {running ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            Run 13-Stage Cycle
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={load}
            className="pn-btn-secondary h-8 px-2.5 text-xs"
            aria-label="Refresh AI Defence Engine"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      {lastRun && (
        <div className="rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3.5 py-2.5 text-xs text-[var(--soc-text)]">
          <div className="flex flex-wrap items-center gap-2 font-medium">
            <CheckCircle2 size={14} className="text-[var(--soc-teal)]" />
            <span>
              Run <code className="soc-mono">{lastRun.run_id}</code> completed ({lastRun.stage_count}/13 stages)
            </span>
            <span className="text-[var(--soc-muted)]">
              · Risk: {lastRun.risk_assessment?.risk_tier} ({lastRun.risk_assessment?.risk_score}/100)
              · QA: {lastRun.qa_gate?.verdict || 'n/a'}
              · Mode: {lastRun.reasoning?.mode}
              · Enforcement: {String(lastRun.enforcement_executed)}
            </span>
          </div>
          {lastRun.recommendation?.rationale && (
            <p className="mt-1.5 text-[var(--soc-muted)]">{lastRun.recommendation.rationale}</p>
          )}
        </div>
      )}

      {Array.isArray(status?.specialist_agents) && status.specialist_agents.length > 0 && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {status.specialist_agents.map((agent) => (
            <div
              key={agent.role_key}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-2.5 text-[11px]"
            >
              <p className="font-semibold text-[var(--soc-text)]">{agent.title}</p>
              <p className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                {agent.produces_verified_facts ? 'Verified facts' : 'Analysis / advisory'} · No self-approval
              </p>
            </div>
          ))}
        </div>
      )}

      <div className="border-t border-[var(--soc-line)] pt-3">
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[var(--soc-faint)]">
          Recent Persisted Engine Runs ({runs.length})
        </p>
        {runs.length === 0 ? (
          <p className="text-xs text-[var(--soc-faint)]">
            No AI Defence Engine runs recorded yet for this tenant.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-xs">
              <thead className="border-b border-[var(--soc-line)] text-[10px] uppercase text-[var(--soc-faint)]">
                <tr>
                  <th className="py-1.5 pr-3 font-medium">Run ID</th>
                  <th className="py-1.5 pr-3 font-medium">Scenario</th>
                  <th className="py-1.5 pr-3 font-medium">Stages</th>
                  <th className="py-1.5 pr-3 font-medium">Risk</th>
                  <th className="py-1.5 pr-3 font-medium">QA / Approval</th>
                  <th className="py-1.5 font-medium">Enforcement</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--soc-line)]">
                {runs.map((r) => (
                  <tr key={r.run_id}>
                    <td className="soc-mono py-2 pr-3 text-[var(--soc-text)]">{r.run_id}</td>
                    <td className="py-2 pr-3 text-[var(--soc-muted)]">{r.traffic_scenario || r.scenario_key}</td>
                    <td className="soc-tabular py-2 pr-3 text-[var(--soc-muted)]">{r.stage_count}/13</td>
                    <td className="py-2 pr-3 capitalize text-[var(--soc-text)]">
                      {r.risk_assessment?.risk_tier || '—'} ({r.risk_assessment?.risk_score ?? '—'})
                    </td>
                    <td className="py-2 pr-3 text-[var(--soc-muted)]">
                      {r.qa_gate?.verdict || '—'} · {r.approval?.status || 'awaiting_human_approval'}
                    </td>
                    <td className="soc-mono py-2 text-[var(--soc-faint)]">
                      {r.enforcement_executed ? 'executed' : 'disabled (simulated)'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
};

export default AIDefenceEnginePanel;
