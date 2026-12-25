import { createElement, useCallback, useEffect, useState } from 'react';
import {
  Bot,
  GitBranch,
  MessageSquare,
  Plus,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import {
  cancelMultiAgentDelegationApi,
  fetchMultiAgentDelegationsApi,
  fetchMultiAgentMessagesApi,
  fetchMultiAgentRolesApi,
  registerMultiAgentRoleApi,
  runIntelligenceCycleApi,
} from '../services/platform.service';

const unwrapItems = (res) => {
  const payload = res?.data?.data ?? res?.data ?? res ?? {};
  return Array.isArray(payload.items) ? payload.items : [];
};

const statusBadge = (status) => {
  const s = String(status || 'unknown').toLowerCase();
  if (s === 'active' || s === 'completed') return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
  if (s === 'queued' || s === 'pending' || s === 'running' || s === 'recorded') return 'bg-sky-500/15 text-sky-300 border-sky-500/30';
  if (s === 'cancelled' || s === 'paused' || s === 'deprecated') return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
  if (s === 'failed' || s === 'budget_exhausted') return 'bg-rose-500/15 text-rose-300 border-rose-500/30';
  return 'bg-slate-500/15 text-slate-300 border-slate-500/30';
};

export default function MultiAgentWorkspacePage() {
  const [tab, setTab] = useState('roles');
  const [roles, setRoles] = useState([]);
  const [delegations, setDelegations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [cancellingId, setCancellingId] = useState('');
  const [runningCycle, setRunningCycle] = useState(false);
  const [lastCycle, setLastCycle] = useState(null);

  const [roleForm, setRoleForm] = useState({
    role_key: '',
    name: '',
    description: '',
    capabilities: '',
    allowed_delegate_roles: '',
  });
  const [submittingRole, setSubmittingRole] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [rolesRes, delRes, msgRes] = await Promise.all([
        fetchMultiAgentRolesApi(),
        fetchMultiAgentDelegationsApi(),
        fetchMultiAgentMessagesApi(),
      ]);
      setRoles(unwrapItems(rolesRes));
      setDelegations(unwrapItems(delRes));
      setMessages(unwrapItems(msgRes));
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load multi-agent workspace.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleRegisterRole = async (e) => {
    e.preventDefault();
    setSubmittingRole(true);
    setError('');
    setFeedback('');
    try {
      await registerMultiAgentRoleApi({
        role_key: roleForm.role_key.trim(),
        name: roleForm.name.trim(),
        description: roleForm.description.trim(),
        capabilities: roleForm.capabilities.split(',').map((s) => s.trim()).filter(Boolean),
        allowed_delegate_roles: roleForm.allowed_delegate_roles.split(',').map((s) => s.trim()).filter(Boolean),
      });
      setRoleForm({ role_key: '', name: '', description: '', capabilities: '', allowed_delegate_roles: '' });
      setFeedback('Custom agent role registered.');
      await loadAll();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Could not register role.');
    } finally {
      setSubmittingRole(false);
    }
  };

  const handleRunCycle = async () => {
    if (runningCycle) return;
    setRunningCycle(true);
    setError('');
    setFeedback('');
    try {
      const res = await runIntelligenceCycleApi({ query: 'synthetic' });
      const data = res?.data?.data ?? res?.data ?? res ?? {};
      setLastCycle(data);
      setFeedback(
        `Intelligence cycle ${data.investigation_id || ''} halted at ${data.status || 'awaiting_approval'} (QA: ${data.qa_gate?.verdict || 'n/a'}, dispatched: ${data.dispatched_count ?? 0}, handoffs: ${data.handoff_count ?? 0}).`,
      );
      await loadAll();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Intelligence cycle execution failed.');
    } finally {
      setRunningCycle(false);
    }
  };

  const handleCancelTree = async (rootTaskId) => {
    setCancellingId(rootTaskId);
    setError('');
    setFeedback('');
    try {
      const res = await cancelMultiAgentDelegationApi(rootTaskId, { reason: 'Cancelled from Multi-Agent Workspace' });
      const count = res?.data?.data?.cancelled_count ?? res?.data?.cancelled_count ?? res?.cancelled_count ?? 0;
      setFeedback(`Propagated cancellation across ${count} task(s).`);
      await loadAll();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to cancel delegation tree.');
    } finally {
      setCancellingId('');
    }
  };

  return (
    <div className="space-y-6 p-4 md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Bot className="h-5 w-5 text-[var(--soc-teal)]" />
            <h1 className="text-xl font-semibold text-[var(--soc-text)]">Multi-Agent Workspace</h1>
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
              Simulation-Only
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Governed agent role registry, bounded parent-child delegations, budgets, trace IDs, and structured agent messages.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleRunCycle}
            disabled={runningCycle}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--soc-teal)] px-3 py-1.5 text-xs font-medium text-slate-950 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${runningCycle ? 'animate-spin' : ''}`} />
            {runningCycle ? 'Running Cycle...' : 'Run Intelligence Cycle'}
          </button>
          <button
            type="button"
            onClick={loadAll}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-3 py-1.5 text-xs font-medium text-[var(--soc-text)] hover:bg-[var(--pn-subtle-fill-hover)] disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
          <p className="text-xs text-[var(--soc-faint)]">Registered Roles</p>
          <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{roles.length}</p>
        </div>
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
          <p className="text-xs text-[var(--soc-faint)]">Active / Recorded Delegations</p>
          <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{delegations.length}</p>
        </div>
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
          <p className="text-xs text-[var(--soc-faint)]">Agent Messages</p>
          <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{messages.length}</p>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-200">
          {error}
        </div>
      )}
      {feedback && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-200">
          {feedback}
        </div>
      )}
      {lastCycle && (
        <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-card)] px-4 py-3 text-xs text-[var(--soc-muted)]">
          <span className="font-semibold text-[var(--soc-text)]">Last Cycle:</span>{' '}
          <span className="font-mono">{lastCycle.investigation_id}</span> · QA:{' '}
          <span className="font-medium text-amber-300">{lastCycle.qa_gate?.verdict || 'n/a'}</span> · Status:{' '}
          {lastCycle.status} · Dispatched: {lastCycle.dispatched_count ?? 0} · Handoffs: {lastCycle.handoff_count ?? 0} · Enforcement: disabled
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-[var(--soc-line)] pb-2">
        {[
          { id: 'roles', label: 'Role Registry', icon: ShieldCheck },
          { id: 'delegations', label: 'Delegations', icon: GitBranch },
          { id: 'messages', label: 'Agent Messages', icon: MessageSquare },
        ].map(({ id, label, icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              tab === id
                ? 'border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                : 'border border-transparent text-[var(--soc-muted)] hover:bg-[var(--pn-subtle-fill-hover)]'
            }`}
          >
            {createElement(icon, { className: 'h-3.5 w-3.5' })}
            {label}
          </button>
        ))}
      </div>

      {tab === 'roles' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {roles.map((role) => (
              <div key={role.role_key} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-[var(--soc-text)]">{role.name}</h2>
                    <p className="font-mono text-[11px] text-[var(--soc-faint)]">
                      {role.role_key} · v{role.version}
                    </p>
                  </div>
                  <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadge(role.lifecycle_state)}`}>
                    {role.lifecycle_state}
                  </span>
                </div>
                <p className="mt-2 text-xs text-[var(--soc-muted)]">{role.description}</p>
                <div className="mt-3 flex flex-wrap gap-1">
                  {(role.capabilities || []).map((cap) => (
                    <span
                      key={cap}
                      className="rounded border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--soc-muted)]"
                    >
                      {cap}
                    </span>
                  ))}
                </div>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--soc-line)] pt-2 text-[11px] text-[var(--soc-faint)]">
                  <span>
                    Delegates: {(role.allowed_delegate_roles || []).length > 0 ? role.allowed_delegate_roles.join(', ') : 'none'}
                  </span>
                  {role.requires_human_approval && (
                    <span className="font-medium text-amber-300">Approval gate</span>
                  )}
                </div>
              </div>
            ))}
          </div>

          <form onSubmit={handleRegisterRole} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
              <Plus className="h-4 w-4 text-[var(--soc-teal)]" />
              Register Custom Tenant Role
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <input
                type="text"
                required
                placeholder="role_key (e.g. compliance_review)"
                value={roleForm.role_key}
                onChange={(e) => setRoleForm((f) => ({ ...f, role_key: e.target.value }))}
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
              />
              <input
                type="text"
                required
                placeholder="Display Name"
                value={roleForm.name}
                onChange={(e) => setRoleForm((f) => ({ ...f, name: e.target.value }))}
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
              />
              <input
                type="text"
                placeholder="Capabilities (comma-separated)"
                value={roleForm.capabilities}
                onChange={(e) => setRoleForm((f) => ({ ...f, capabilities: e.target.value }))}
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
              />
              <input
                type="text"
                placeholder="Allowed delegate roles (comma-separated)"
                value={roleForm.allowed_delegate_roles}
                onChange={(e) => setRoleForm((f) => ({ ...f, allowed_delegate_roles: e.target.value }))}
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
              />
              <textarea
                placeholder="Responsibility description"
                value={roleForm.description}
                onChange={(e) => setRoleForm((f) => ({ ...f, description: e.target.value }))}
                rows={2}
                className="md:col-span-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
              />
            </div>
            <button
              type="submit"
              disabled={submittingRole}
              className="mt-3 rounded-lg bg-[var(--soc-teal)] px-4 py-1.5 text-xs font-medium text-slate-950 disabled:opacity-50"
            >
              {submittingRole ? 'Registering...' : 'Register Role'}
            </button>
          </form>
        </div>
      )}

      {tab === 'delegations' && (
        <div className="overflow-x-auto rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)]">
          {delegations.length === 0 ? (
            <p className="p-6 text-center text-sm text-[var(--soc-muted)]">
              No delegations recorded yet for this tenant.
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                <tr>
                  <th className="px-4 py-2.5">Delegation</th>
                  <th className="px-4 py-2.5">Parent / Child Task</th>
                  <th className="px-4 py-2.5">Depth</th>
                  <th className="px-4 py-2.5">Trace ID</th>
                  <th className="px-4 py-2.5">Budget</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--soc-line)]">
                {delegations.map((d) => (
                  <tr key={d.id || d.child_task_id}>
                    <td className="px-4 py-2.5 font-medium text-[var(--soc-text)]">
                      {d.from_role} → {d.to_role}
                      <div className="text-[11px] font-normal text-[var(--soc-muted)]">{d.goal}</div>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--soc-muted)]">
                      <div>P: {String(d.parent_task_id || '').slice(0, 8)}</div>
                      <div>C: {String(d.child_task_id || '').slice(0, 8)}</div>
                    </td>
                    <td className="px-4 py-2.5 text-[var(--soc-muted)]">{d.depth}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--soc-muted)]">{d.trace_id}</td>
                    <td className="px-4 py-2.5 text-[var(--soc-muted)]">
                      {d.budget?.max_tokens ?? '—'} tok / {d.budget?.max_duration_sec ?? '—'}s
                    </td>
                    <td className="px-4 py-2.5">
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadge(d.status)}`}>
                        {d.status}
                      </span>
                      {d.failure_reason && (
                        <div className="mt-1 text-[10px] text-rose-300">{d.failure_reason}</div>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      {!['cancelled', 'completed', 'failed'].includes(String(d.status)) && (
                        <button
                          type="button"
                          disabled={cancellingId === d.parent_task_id}
                          onClick={() => handleCancelTree(d.parent_task_id)}
                          className="inline-flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-[10px] font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
                        >
                          <XCircle className="h-3 w-3" />
                          Cancel Tree
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === 'messages' && (
        <div className="overflow-x-auto rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)]">
          {messages.length === 0 ? (
            <p className="p-6 text-center text-sm text-[var(--soc-muted)]">
              No inter-agent messages recorded yet for this tenant.
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                <tr>
                  <th className="px-4 py-2.5">Route</th>
                  <th className="px-4 py-2.5">Type</th>
                  <th className="px-4 py-2.5">Trace ID</th>
                  <th className="px-4 py-2.5">Hops</th>
                  <th className="px-4 py-2.5">Provenance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--soc-line)]">
                {messages.map((m) => (
                  <tr key={m.message_id}>
                    <td className="px-4 py-2.5 font-medium text-[var(--soc-text)]">
                      {m.sender_role} → {m.recipient_role}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadge(m.message_type === 'failure' ? 'failed' : m.status)}`}>
                        {m.message_type}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--soc-muted)]">{m.trace_id}</td>
                    <td className="px-4 py-2.5 text-[var(--soc-muted)]">{m.hop_count}</td>
                    <td className="px-4 py-2.5 text-[var(--soc-muted)]">{m.provenance}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}
