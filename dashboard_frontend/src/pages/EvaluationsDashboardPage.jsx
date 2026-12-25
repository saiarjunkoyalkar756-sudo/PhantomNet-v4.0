import { useCallback, useEffect, useState } from 'react';
import { BarChart3, Download, Play, RefreshCw, ShieldCheck } from 'lucide-react';
import {
  fetchGovernanceEvaluationsApi,
  fetchIntegrationContractsApi,
  runGovernanceEvaluationApi,
} from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};
const pct = (val) => `${Math.round((Number(val) || 0) * 1000) / 10}%`;

export default function EvaluationsDashboardPage() {
  const [runs, setRuns] = useState([]);
  const [contracts, setContracts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [evalRes, cRes] = await Promise.all([
        fetchGovernanceEvaluationsApi({ limit: 25 }),
        fetchIntegrationContractsApi(),
      ]);
      setRuns(unwrap(evalRes).items || []);
      setContracts(unwrap(cRes).items || []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load evaluation dashboard.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleRun = async () => {
    setRunning(true);
    setError('');
    setFeedback('');
    try {
      const res = await runGovernanceEvaluationApi();
      const created = unwrap(res);
      setFeedback(`Synthetic evaluation run ${created.evaluation_id || ''} completed (enforcement_executed=false).`);
      await loadAll();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Evaluation run failed.');
    } finally {
      setRunning(false);
    }
  };

  const handleExport = () => {
    const blob = new Blob(
      [JSON.stringify({ exported_at: new Date().toISOString(), simulation_only: true, runs, contracts }, null, 2)],
      { type: 'application/json' },
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'phantomnet-synthetic-evaluations.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const latest = runs[0]?.metrics || null;

  return (
    <div className="space-y-6 p-4 md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-[var(--soc-teal)]" />
            <h1 className="text-xl font-semibold text-[var(--soc-text)]">Defence Evaluation Dashboard</h1>
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
              Synthetic Only
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Repeatable evaluation metrics over labelled synthetic scenarios. Simulated results do NOT prove real-world attack prevention.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={loadAll} disabled={loading} className="pn-btn-secondary inline-flex items-center gap-1.5 text-xs">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <button type="button" onClick={handleExport} disabled={runs.length === 0} className="pn-btn-secondary inline-flex items-center gap-1.5 text-xs disabled:opacity-50">
            <Download className="h-3.5 w-3.5" /> Export JSON
          </button>
          <button type="button" onClick={handleRun} disabled={running} className="pn-btn-primary inline-flex items-center gap-1.5 text-xs disabled:opacity-50">
            <Play className="h-3.5 w-3.5" /> {running ? 'Running...' : 'Run Evaluation'}
          </button>
        </div>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-sm text-rose-200">{error}</div>}
      {feedback && <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-sm text-emerald-200">{feedback}</div>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {[
          { label: 'Decision Accuracy', value: latest ? pct(latest.decision_accuracy) : '—' },
          { label: 'Precision', value: latest ? pct(latest.precision) : '—' },
          { label: 'Recall', value: latest ? pct(latest.recall) : '—' },
          { label: 'Policy Compliance', value: latest ? pct(latest.policy_compliance) : '—' },
          { label: 'Approval Compliance', value: latest ? pct(latest.human_approval_compliance) : '—' },
        ].map((card) => (
          <div key={card.label} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
            <p className="text-[11px] text-[var(--soc-faint)]">{card.label}</p>
            <p className="mt-1 text-xl font-semibold text-[var(--soc-text)]">{card.value}</p>
          </div>
        ))}
      </div>

      <section className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
        <h2 className="mb-3 text-sm font-semibold text-[var(--soc-text)]">Evaluation Run History ({runs.length})</h2>
        {runs.length === 0 ? (
          <p className="py-4 text-center text-xs text-[var(--soc-muted)]">No evaluation runs recorded yet. Click Run Evaluation to execute the synthetic suite.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                <tr>
                  <th className="px-3 py-2">Run ID</th>
                  <th className="px-3 py-2">Actor</th>
                  <th className="px-3 py-2">Accuracy</th>
                  <th className="px-3 py-2">Precision / Recall</th>
                  <th className="px-3 py-2">Evidence</th>
                  <th className="px-3 py-2">Enforcement</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--soc-line)]">
                {runs.map((r) => (
                  <tr key={r.evaluation_id}>
                    <td className="px-3 py-2 font-mono text-[11px] text-[var(--soc-text)]">{r.evaluation_id}</td>
                    <td className="px-3 py-2 text-[var(--soc-muted)]">{r.actor}</td>
                    <td className="px-3 py-2 text-[var(--soc-text)]">{pct(r.metrics?.decision_accuracy)}</td>
                    <td className="px-3 py-2 text-[var(--soc-muted)]">{pct(r.metrics?.precision)} / {pct(r.metrics?.recall)}</td>
                    <td className="px-3 py-2 text-[var(--soc-muted)]">{pct(r.metrics?.evidence_completeness)}</td>
                    <td className="px-3 py-2">
                      <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-300">
                        {r.metrics?.enforcement_executed ? 'unexpected' : 'disabled (simulated)'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
        <div className="mb-3 flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[var(--soc-teal)]" />
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">Integration Contracts ({contracts.length})</h2>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {contracts.map((c) => (
            <div key={c.contract_id} className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3">
              <p className="font-mono text-xs font-semibold text-[var(--soc-text)]">{c.contract_id}</p>
              <p className="mt-0.5 text-[11px] text-[var(--soc-faint)]">v{c.version} · {c.kind} · {c.mode}</p>
              <p className="mt-2 text-xs text-[var(--soc-muted)]">{c.limitations}</p>
              <p className="mt-2 text-[10px] font-medium text-amber-300">
                Enforcement enabled: {c.enforcement_enabled ? 'YES' : 'NO (simulation only)'}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
