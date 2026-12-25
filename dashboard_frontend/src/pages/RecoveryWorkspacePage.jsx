import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, LifeBuoy, Plus, RefreshCw, ShieldCheck } from 'lucide-react';
import {
  approveRecoveryPlanApi,
  createRecoveryPlanApi,
  fetchRecoveryPlansApi,
  verifyRecoveryPlanApi,
} from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const statusBadge = (s) => {
  const v = String(s || '').toLowerCase();
  if (v === 'verified' || v === 'approved') return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
  if (v === 'awaiting_approval') return 'border-amber-500/30 bg-amber-500/10 text-amber-300';
  if (v === 'failed' || v === 'cancelled') return 'border-rose-500/30 bg-rose-500/10 text-rose-300';
  return 'border-sky-500/30 bg-sky-500/10 text-sky-300';
};

export default function RecoveryWorkspacePage() {
  const [plans, setPlans] = useState([]);
  const [scenarios, setScenarios] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [form, setForm] = useState({ title: '', scenario_key: 'worker_crash', priority: 'medium' });

  const loadPlans = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchRecoveryPlansApi();
      const data = unwrap(res);
      setPlans(Array.isArray(data.items) ? data.items : []);
      setScenarios(data.scenarios && typeof data.scenarios === 'object' ? data.scenarios : {});
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load recovery plans.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPlans();
  }, [loadPlans]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError('');
    setFeedback('');
    try {
      const res = await createRecoveryPlanApi({
        title: form.title.trim(),
        scenario_key: form.scenario_key,
        priority: form.priority,
      });
      const created = unwrap(res);
      setForm({ title: '', scenario_key: 'worker_crash', priority: 'medium' });
      setFeedback(`Created simulation recovery plan ${created.plan_id || ''}.`);
      await loadPlans();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to create recovery plan.');
    }
  };

  const handleApprove = async (planId) => {
    setError('');
    setFeedback('');
    try {
      await approveRecoveryPlanApi(planId);
      setFeedback(`Approved recovery plan ${planId}.`);
      await loadPlans();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Approval blocked or failed.');
    }
  };

  const handleVerify = async (plan) => {
    const raw = window.prompt(
      'Enter comma-separated verification evidence (required):',
      (plan.verification_criteria || []).join(', '),
    );
    if (!raw || !raw.trim()) return;
    setError('');
    setFeedback('');
    try {
      await verifyRecoveryPlanApi(plan.plan_id, {
        verification_evidence: raw.split(',').map((s) => s.trim()).filter(Boolean),
        lessons_learned: 'Simulated verification recorded from Recovery Workspace.',
      });
      setFeedback(`Verified simulated recovery for ${plan.plan_id}.`);
      await loadPlans();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Verification failed.');
    }
  };

  return (
    <div className="space-y-6 p-4 md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <LifeBuoy className="h-5 w-5 text-[var(--soc-teal)]" />
            <h1 className="text-xl font-semibold text-[var(--soc-text)]">Resilience & Recovery</h1>
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
              Simulation-Only
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Structured recovery plans with human approval gates, self-approval protection, and mandatory verification evidence.
          </p>
        </div>
        <button type="button" onClick={loadPlans} disabled={loading} className="pn-btn-secondary inline-flex items-center gap-1.5 text-xs">
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-sm text-rose-200">{error}</div>}
      {feedback && <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-sm text-emerald-200">{feedback}</div>}

      <form onSubmit={handleCreate} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
          <Plus className="h-4 w-4 text-[var(--soc-teal)]" />
          Create Recovery Plan
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <input
            type="text"
            required
            placeholder="Recovery plan title"
            value={form.title}
            onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
          />
          <select
            value={form.scenario_key}
            onChange={(e) => setForm((f) => ({ ...f, scenario_key: e.target.value }))}
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
          >
            {Object.keys(scenarios).length > 0 ? (
              Object.entries(scenarios).map(([k, v]) => (
                <option key={k} value={k}>{v.title || k}</option>
              ))
            ) : (
              <option value="worker_crash">Worker crash mid-task</option>
            )}
          </select>
          <select
            value={form.priority}
            onChange={(e) => setForm((f) => ({ ...f, priority: e.target.value }))}
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
        </div>
        <button type="submit" className="pn-btn-primary mt-3 text-xs">Create Plan</button>
      </form>

      <div className="space-y-3">
        {plans.length === 0 ? (
          <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-6 text-center text-sm text-[var(--soc-muted)]">
            No recovery plans recorded yet for this tenant.
          </div>
        ) : (
          plans.map((p) => (
            <div key={p.plan_id} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-[var(--soc-text)]">{p.title}</h2>
                  <p className="font-mono text-[11px] text-[var(--soc-faint)]">
                    {p.plan_id} · scenario: {p.scenario_key} · creator: {p.created_by}
                  </p>
                  <p className="mt-1 text-xs text-[var(--soc-muted)]">{p.objective}</p>
                </div>
                <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadge(p.status)}`}>
                  {p.status}
                </span>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[var(--soc-line)] pt-3">
                {p.status === 'awaiting_approval' && (
                  <button type="button" onClick={() => handleApprove(p.plan_id)} className="pn-btn-secondary inline-flex items-center gap-1 text-xs">
                    <ShieldCheck className="h-3.5 w-3.5" /> Approve (Non-Self)
                  </button>
                )}
                {p.status === 'approved' && (
                  <button type="button" onClick={() => handleVerify(p)} className="pn-btn-primary inline-flex items-center gap-1 text-xs">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Verify Simulated Recovery
                  </button>
                )}
                <span className="ml-auto text-[11px] text-[var(--soc-faint)]">
                  Dependencies: {(p.dependencies || []).join(', ') || 'none'}
                </span>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
