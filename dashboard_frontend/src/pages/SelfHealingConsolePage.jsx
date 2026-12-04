import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, RotateCcw, ShieldCheck } from 'lucide-react';

import PageHeader from '@/components/shared/PageHeader';
import {
  approveRemediationAction,
  fetchEnterpriseAgents,
  fetchRemediationActions,
  proposeRemediationAction,
  rollbackRemediationAction,
} from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const SelfHealingConsolePage = () => {
  const [agents, setAgents] = useState([]);
  const [actions, setActions] = useState([]);
  const [agentId, setAgentId] = useState('');
  const [actionType, setActionType] = useState('flush_dns_cache');
  const [reason, setReason] = useState('');
  const [error, setError] = useState(null);

  const loadData = useCallback(async () => {
    try {
      const [agRes, actRes] = await Promise.all([
        fetchEnterpriseAgents(),
        fetchRemediationActions(),
      ]);
      const agList = agRes?.agents || [];
      setAgents(agList);
      if (agList.length > 0 && !agentId) setAgentId(agList[0].agent_id);
      setActions(actRes?.actions || []);
      setError(null);
    } catch (err) {
      setError(err?.message || 'Unable to load remediation queue.');
    }
  }, [agentId]);

  useEffect(() => {
    let active = true;
    Promise.all([fetchEnterpriseAgents(), fetchRemediationActions()])
      .then(([agRes, actRes]) => {
        if (!active) return;
        const agList = agRes?.agents || [];
        setAgents(agList);
        if (agList.length > 0) setAgentId((prev) => prev || agList[0].agent_id);
        setActions(actRes?.actions || []);
      })
      .catch((err) => {
        if (active) setError(err?.message || 'Unable to load remediation queue.');
      });
    return () => {
      active = false;
    };
  }, []);

  const handlePropose = async (e) => {
    e.preventDefault();
    if (!agentId.trim() || reason.trim().length < 5) return;
    setError(null);
    try {
      await proposeRemediationAction({
        agentId: agentId.trim(),
        actionType,
        reason: reason.trim(),
      });
      setReason('');
      await loadData();
    } catch (err) {
      setError(err?.message || 'Unable to propose remediation action.');
    }
  };

  const handleApprove = async (actionId) => {
    setError(null);
    try {
      await approveRemediationAction({ actionId });
      await loadData();
    } catch (err) {
      setError(err?.message || 'Unable to approve action.');
    }
  };

  const handleRollback = async (actionId) => {
    setError(null);
    try {
      await rollbackRemediationAction({ actionId });
      await loadData();
    } catch (err) {
      setError(err?.message || 'Unable to roll back action.');
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="GOVERNED ENDPOINT REMEDIATION"
        subtitle="Human-approved, rollback-capable endpoint remediation actions anchored to the immutable audit chain."
      />

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handlePropose} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <ShieldCheck size={16} />
            Propose Governed Action
          </h2>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Target Endpoint Agent</span>
            <input
              list="enterprise-agent-ids"
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              placeholder="agent-ip-..."
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
            <datalist id="enterprise-agent-ids">
              {agents.map((a) => (
                <option key={a.agent_id} value={a.agent_id} />
              ))}
            </datalist>
          </label>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Action Type</span>
            <select
              value={actionType}
              onChange={(e) => setActionType(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            >
              <option value="flush_dns_cache">flush_dns_cache</option>
              <option value="restart_shipper">restart_shipper</option>
              <option value="rotate_ingest_key">rotate_ingest_key</option>
              <option value="quarantine_host">quarantine_host</option>
            </select>
          </label>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Evidence / Justification</span>
            <textarea
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Describe alert or forensic justification..."
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2.5"
            />
          </label>
          <button
            type="submit"
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            Submit for Human Approval
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2 text-xs">
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">
            Remediation Approval Queue ({actions.length})
          </h2>
          <div className="mt-3 space-y-2">
            {actions.length === 0 ? (
              <p className="py-10 text-center text-[var(--soc-faint)]">
                No remediation actions proposed yet.
              </p>
            ) : (
              actions.map((act) => (
                <div
                  key={act.action_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3"
                >
                  <div>
                    <p className="font-semibold text-[var(--soc-text)]">
                      {act.action_type} → <span className="font-mono">{act.agent_id}</span>
                    </p>
                    <p className="mt-0.5 text-[var(--soc-muted)]">{act.reason}</p>
                    {act.audit_block_hash && (
                      <p className="mt-0.5 font-mono text-[10px] text-[var(--soc-faint)]">
                        Audit Block: {act.audit_block_hash.slice(0, 24)}...
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusPill status={act.status} />
                    {act.status === 'pending_approval' && (
                      <button
                        type="button"
                        onClick={() => handleApprove(act.action_id)}
                        className="inline-flex items-center gap-1 rounded border border-[var(--soc-line)] px-2.5 py-1 text-[11px] font-medium text-[var(--soc-text)] hover:border-[var(--soc-blue)]"
                      >
                        <CheckCircle2 size={13} />
                        Approve
                      </button>
                    )}
                    {act.status === 'executed' && (
                      <button
                        type="button"
                        onClick={() => handleRollback(act.action_id)}
                        className="inline-flex items-center gap-1 rounded border border-[var(--soc-line)] px-2.5 py-1 text-[11px] font-medium text-[var(--soc-text)] hover:border-[var(--soc-sev-high)]"
                      >
                        <RotateCcw size={13} />
                        Rollback
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
};

export default SelfHealingConsolePage;
