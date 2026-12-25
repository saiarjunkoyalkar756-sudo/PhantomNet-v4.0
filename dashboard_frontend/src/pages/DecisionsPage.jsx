import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CheckCircle2,
  ClipboardCheck,
  History,
  Layers,
  Play,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';

import {
  approveDecisionApi,
  clarifyDecisionApi,
  evaluateDecisionApi,
  fetchDecisionSimulationsApi,
  fetchDecisionsApi,
  fetchGovernanceOverviewApi,
  rejectDecisionApi,
  simulateDecisionApi,
} from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const TABS = [
  { id: 'overview', label: 'Overview', icon: Layers },
  { id: 'explorer', label: 'Decision Explorer', icon: ClipboardCheck },
  { id: 'approvals', label: 'Approval Center', icon: ShieldCheck },
  { id: 'simulations', label: 'Simulation History', icon: History },
];

const STATUS_BADGES = {
  proposed: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
  evaluating: 'border-sky-500/30 bg-sky-500/10 text-sky-400',
  awaiting_approval: 'border-amber-500/30 bg-amber-500/10 text-amber-400',
  approved: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
  rejected: 'border-rose-500/30 bg-rose-500/10 text-rose-400',
  simulated: 'border-teal-500/30 bg-teal-500/10 text-teal-400',
  completed: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400',
  expired: 'border-slate-500/30 bg-slate-500/10 text-slate-400',
  cancelled: 'border-slate-500/30 bg-slate-500/10 text-slate-400',
  failed: 'border-rose-500/30 bg-rose-500/10 text-rose-400',
};

const DecisionsPage = () => {
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [decisions, setDecisions] = useState([]);
  const [simulations, setSimulations] = useState([]);
  const [selected, setSelected] = useState(null);
  const [comment, setComment] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ovRes, listRes, simRes] = await Promise.all([
        fetchGovernanceOverviewApi(),
        fetchDecisionsApi({ status: statusFilter || undefined, limit: 50 }),
        fetchDecisionSimulationsApi({ limit: 50 }),
      ]);
      setOverview(unwrap(ovRes));
      const list = unwrap(listRes).items || [];
      setDecisions(list);
      setSimulations(unwrap(simRes).items || []);
      setSelected((prev) => {
        if (!prev) return prev;
        return list.find((d) => d.decision_id === prev.decision_id) || prev;
      });
    } catch (err) {
      setError(err?.response?.data?.detail || 'Unable to load decision governance records.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const runAction = async (fn) => {
    setBusy(true);
    setError('');
    try {
      const res = await fn();
      setSelected(unwrap(res));
      setComment('');
      await loadAll();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Action failed.');
    } finally {
      setBusy(false);
    }
  };

  const pending = decisions.filter((d) => d.status === 'awaiting_approval');

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-[var(--soc-text)]">
              Decision Governance
            </h1>
            <span className="inline-flex items-center gap-1 rounded-full border border-teal-500/30 bg-teal-500/10 px-2.5 py-0.5 text-[11px] font-medium text-teal-400">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              Simulation Only
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Deterministic policy evaluation, explicit human approval workflows, and harmless simulated outcomes. No live enforcement or blocking.
          </p>
        </div>
        <button
          type="button"
          disabled={loading}
          onClick={loadAll}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-1.5 text-xs text-[var(--soc-muted)] hover:text-[var(--soc-text)]"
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

      <div className="flex flex-wrap gap-1 border-b border-[var(--soc-line)] pb-2" role="tablist">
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
          Loading decision governance data…
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className={selected ? 'lg:col-span-2 space-y-4' : 'lg:col-span-3 space-y-4'}>
            {tab === 'overview' && (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {[
                  { label: 'Total Decisions', value: overview?.total_decisions ?? 0 },
                  { label: 'Pending Reviews', value: overview?.pending_reviews ?? 0 },
                  { label: 'Approved', value: overview?.approved ?? 0 },
                  { label: 'Rejected', value: overview?.rejected ?? 0 },
                  { label: 'Simulated Outcomes', value: overview?.simulated_outcomes ?? 0 },
                ].map((k) => (
                  <div key={k.label} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
                    <p className="text-xs text-[var(--soc-faint)]">{k.label}</p>
                    <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{k.value}</p>
                  </div>
                ))}
              </div>
            )}

            {tab === 'explorer' && (
              <div className="space-y-3">
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                >
                  <option value="">All statuses</option>
                  {Object.keys(STATUS_BADGES).map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
                <div className="space-y-2">
                  {decisions.length === 0 ? (
                    <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
                      No decisions recorded yet.
                    </div>
                  ) : (
                    decisions.map((d) => (
                      <button
                        key={d.decision_id}
                        type="button"
                        onClick={() => setSelected(d)}
                        className="flex w-full items-center justify-between rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-3 text-left hover:bg-[var(--pn-subtle-fill-hover)]"
                      >
                        <div>
                          <p className="text-xs font-medium text-[var(--soc-text)]">{d.title}</p>
                          <p className="text-[11px] text-[var(--soc-faint)]">
                            {d.category} · Confidence: {d.confidence} · v{d.version}
                          </p>
                        </div>
                        <span className={`rounded border px-2 py-0.5 text-[11px] ${STATUS_BADGES[d.status] || ''}`}>
                          {d.status}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}

            {tab === 'approvals' && (
              <div className="space-y-2">
                {pending.length === 0 ? (
                  <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
                    No decisions are awaiting human approval.
                  </div>
                ) : (
                  pending.map((d) => (
                    <button
                      key={d.decision_id}
                      type="button"
                      onClick={() => setSelected(d)}
                      className="flex w-full items-center justify-between rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 text-left"
                    >
                      <div>
                        <p className="text-xs font-medium text-[var(--soc-text)]">{d.title}</p>
                        <p className="text-[11px] text-[var(--soc-muted)]">{d.policy_evaluation?.explanation}</p>
                      </div>
                      <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-400">
                        Review
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}

            {tab === 'simulations' && (
              <div className="space-y-2">
                {simulations.length === 0 ? (
                  <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
                    No simulated outcomes recorded yet.
                  </div>
                ) : (
                  simulations.map((s) => (
                    <div key={s.decision_id} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-[var(--soc-text)]">{s.title}</span>
                        <span className="rounded border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 text-[10px] text-teal-400">
                          is_simulated: true
                        </span>
                      </div>
                      <p className="mt-1 text-[var(--soc-muted)]">{s.simulation?.explanation}</p>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>

          {selected && (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs space-y-3 h-fit">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className={`rounded border px-1.5 py-0.5 text-[10px] ${STATUS_BADGES[selected.status] || ''}`}>
                    {selected.status}
                  </span>
                  <h2 className="mt-1.5 text-sm font-medium text-[var(--soc-text)]">{selected.title}</h2>
                </div>
                <button type="button" onClick={() => setSelected(null)} className="text-[var(--soc-faint)]">
                  Close
                </button>
              </div>
              <p className="text-[var(--soc-muted)]">{selected.description}</p>
              <Link to="/evidence" className="inline-block text-[var(--soc-teal)] hover:underline">
                View linked evidence ({selected.evidence_refs?.length || 0})
              </Link>

              {selected.policy_evaluation && (
                <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-2.5 space-y-1">
                  <p className="font-medium text-[var(--soc-text)]">
                    Policy: {selected.policy_evaluation.policy_id} ({selected.policy_evaluation.result})
                  </p>
                  <p className="text-[var(--soc-muted)]">{selected.policy_evaluation.explanation}</p>
                </div>
              )}

              {selected.status === 'proposed' && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => runAction(() => evaluateDecisionApi(selected.decision_id))}
                  className="w-full rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3 py-1.5 font-medium text-[var(--pn-active-text)]"
                >
                  Run Policy Evaluation
                </button>
              )}

              {selected.status === 'awaiting_approval' && (
                <div className="space-y-2">
                  <textarea
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    placeholder="Reviewer comment…"
                    rows={2}
                    className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2 text-xs text-[var(--soc-text)]"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => runAction(() => approveDecisionApi(selected.decision_id, { comment, expected_version: selected.version }))}
                      className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-400"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Approve
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => runAction(() => rejectDecisionApi(selected.decision_id, { comment, expected_version: selected.version }))}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 font-medium text-rose-400"
                    >
                      <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                      Reject
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => runAction(() => clarifyDecisionApi(selected.decision_id, { comment, expected_version: selected.version }))}
                      className="rounded-lg border border-[var(--soc-line)] px-2.5 py-1 text-[var(--soc-muted)]"
                    >
                      Clarify
                    </button>
                  </div>
                </div>
              )}

              {selected.status === 'approved' && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => runAction(() => simulateDecisionApi(selected.decision_id))}
                  className="inline-flex w-full items-center justify-center gap-1 rounded-lg border border-teal-500/30 bg-teal-500/10 px-3 py-1.5 font-medium text-teal-400"
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  Record Simulated Outcome
                </button>
              )}

              {selected.simulation && (
                <div className="rounded-lg border border-teal-500/30 bg-teal-500/5 p-2.5">
                  <p className="font-medium text-teal-400">Simulated: {selected.simulation.outcome}</p>
                  <p className="mt-1 text-[var(--soc-muted)]">{selected.simulation.explanation}</p>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default DecisionsPage;
