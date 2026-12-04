import { useCallback, useEffect, useState } from 'react';
import { Cpu, RefreshCw } from 'lucide-react';

import { fetchEnterpriseAgents, registerEnterpriseAgentHeartbeat } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const AgentsManagementPage = () => {
  const [agents, setAgents] = useState([]);
  const [agentId, setAgentId] = useState('agent-linux-01');
  const [hostname, setHostname] = useState('prod-web-01');
  const [osFamily, setOsFamily] = useState('linux');
  const [ipAddress, setIpAddress] = useState('10.0.1.25');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadAgents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchEnterpriseAgents();
      setAgents(res?.agents || []);
    } catch (err) {
      setError(err?.message || 'Unable to fetch endpoint agent inventory.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAgents();
  }, [loadAgents]);

  const handleHeartbeat = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      await registerEnterpriseAgentHeartbeat({
        agentId: agentId.trim(),
        hostname: hostname.trim(),
        osFamily,
        ipAddress: ipAddress.trim(),
      });
      await loadAgents();
    } catch (err) {
      setError(err?.message || 'Failed to record agent heartbeat.');
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Endpoint Telemetry</p>
          <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
            Endpoint Agent Fleet Inventory
          </h1>
          <p className="text-[13px] text-[var(--soc-muted)]">
            Tenant-scoped endpoint agent heartbeats, OS posture, and telemetry health.
          </p>
        </div>
        <button
          type="button"
          onClick={loadAgents}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-2 text-xs font-medium text-[var(--soc-text)]"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleHeartbeat} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Cpu size={16} />
            Register Agent Heartbeat
          </h2>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Agent ID</span>
            <input
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Hostname</span>
            <input
              value={hostname}
              onChange={(e) => setHostname(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <select
              value={osFamily}
              onChange={(e) => setOsFamily(e.target.value)}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            >
              <option value="linux">linux</option>
              <option value="windows">windows</option>
              <option value="macos">macos</option>
              <option value="kubernetes">kubernetes</option>
            </select>
            <input
              value={ipAddress}
              onChange={(e) => setIpAddress(e.target.value)}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </div>
          <button
            type="submit"
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            Record Heartbeat
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">Active Agents ({agents.length})</h2>
          <div className="mt-3 space-y-2">
            {agents.length === 0 ? (
              <p className="py-10 text-center text-xs text-[var(--soc-faint)]">
                No endpoint agents have reported heartbeats for this tenant yet.
              </p>
            ) : (
              agents.map((ag) => (
                <div key={ag.agent_id} className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[var(--soc-text)]">
                      {ag.hostname} ({ag.agent_id})
                    </span>
                    <StatusPill status={ag.status === 'online' ? 'ok' : 'medium'} />
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-[var(--soc-muted)]">
                    os={ag.os_family} ip={ag.ip_address} ver={ag.agent_version}
                    {(ag.listening_ports || []).length > 0 && ` ports=${ag.listening_ports.join(',')}`}
                  </p>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
};

export default AgentsManagementPage;
