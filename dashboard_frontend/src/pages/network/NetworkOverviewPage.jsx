import { useCallback, useEffect, useState } from 'react';
import {
  Activity, ArrowDownLeft, ArrowUpRight, Copy, Plus, RefreshCw, Server, ShieldAlert, Trash2,
} from 'lucide-react';
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';

import {
  createServerIntegration,
  deleteServerIntegration,
  fetchDeceptionEvents,
  fetchEnterprisePostureSummary,
  fetchNetworkTraffic,
  fetchSegmentationPolicies,
  listServerIntegrations,
} from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const formatBytes = (bytes = 0) => {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(2)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${bytes} B`;
};

const TrafficTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  const pt = payload[0]?.payload || {};
  return (
    <div className="rounded-xl border border-[var(--soc-line-strong)] bg-[#0d1118]/95 px-3 py-2 text-xs shadow-xl">
      <p className="mb-1 font-mono font-semibold text-[var(--soc-text)]">{label}</p>
      <p className="text-[var(--soc-teal)]">Inbound TCP: {pt.inbound ?? 0}</p>
      <p className="text-[var(--soc-blue)]">Outbound TCP: {pt.outbound ?? 0}</p>
      <p className="mt-1 font-mono text-[11px] text-[var(--soc-muted)]">
        RX {pt.rx_mb ?? 0} MB · TX {pt.tx_mb ?? 0} MB
      </p>
    </div>
  );
};

const NetworkOverviewPage = () => {
  const [summary, setSummary] = useState(null);
  const [netTelemetry, setNetTelemetry] = useState(null);
  const [policies, setPolicies] = useState([]);
  const [deceptionEvents, setDeceptionEvents] = useState([]);
  const [servers, setServers] = useState([]);
  const [srvName, setSrvName] = useState('edge-node-02');
  const [srvHost, setSrvHost] = useState('16.179.197.236');
  const [srvIp, setSrvIp] = useState('16.179.197.236');
  const [srvEnv, setSrvEnv] = useState('production');
  const [enrollOutput, setEnrollOutput] = useState(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const loadAll = useCallback(async () => {
    try {
      const [sumRes, trafRes, polRes, decRes, srvRes] = await Promise.all([
        fetchEnterprisePostureSummary(),
        fetchNetworkTraffic(30),
        fetchSegmentationPolicies(),
        fetchDeceptionEvents(10),
        listServerIntegrations(),
      ]);
      setSummary(sumRes);
      setNetTelemetry(trafRes);
      setPolicies(polRes?.policies || []);
      setDeceptionEvents(decRes?.events || []);
      setServers(srvRes?.servers || []);
      setError(null);
    } catch (err) {
      setError(err?.message || 'Unable to load network telemetry summary.');
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchEnterprisePostureSummary(),
      fetchNetworkTraffic(30),
      fetchSegmentationPolicies(),
      fetchDeceptionEvents(10),
      listServerIntegrations(),
    ])
      .then(([sumRes, trafRes, polRes, decRes, srvRes]) => {
        if (!active) return;
        setSummary(sumRes);
        setNetTelemetry(trafRes);
        setPolicies(polRes?.policies || []);
        setDeceptionEvents(decRes?.events || []);
        setServers(srvRes?.servers || []);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || 'Unable to load network telemetry summary.');
      });
    return () => {
      active = false;
    };
  }, [refreshTick]);

  const handleConnectServer = async (e) => {
    e.preventDefault();
    if (!srvName.trim() || !srvHost.trim() || !srvIp.trim()) return;
    setError(null);
    try {
      const res = await createServerIntegration({
        name: srvName.trim(),
        hostname: srvHost.trim(),
        ipAddress: srvIp.trim(),
        environment: srvEnv,
      });
      setEnrollOutput(res);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Unable to enroll server integration.');
    }
  };

  const handleDeleteServer = async (serverId) => {
    setError(null);
    try {
      await deleteServerIntegration({ serverId });
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Unable to remove server integration.');
    }
  };

  const totals = netTelemetry?.totals || {};
  const series = netTelemetry?.series || [];
  const reportingServers = netTelemetry?.servers || [];
  const usage = summary?.metering?.usage || {};

  return (
    <div className="soc-panel-enter mx-auto max-w-[1440px] space-y-5 p-4 md:p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Networking &amp; Infrastructure</p>
          <h1 className="mt-0.5 text-[22px] font-semibold text-[var(--soc-text)]">
            Network Telemetry Overview
          </h1>
          <p className="text-[13px] text-[var(--soc-muted)]">
            Live host-level inbound/outbound TCP connections, RX/TX throughput, deception canaries, and server enrollment.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRefreshTick((t) => t + 1)}
          className="soc-btn-primary inline-flex items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel-raised)] px-3 py-2 text-xs font-medium text-[var(--soc-text)]"
        >
          <RefreshCw className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {/* Inbound / Outbound KPI Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5 text-xs">
        <section className="soc-card p-4">
          <p className="flex items-center gap-1.5 text-[var(--soc-muted)]">
            <ArrowDownLeft className="h-3.5 w-3.5 text-[var(--soc-teal)]" strokeWidth={1.75} aria-hidden="true" />
            Inbound TCP
          </p>
          <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
            {totals.inbound_connections ?? 0}
          </p>
        </section>
        <section className="soc-card p-4">
          <p className="flex items-center gap-1.5 text-[var(--soc-muted)]">
            <ArrowUpRight className="h-3.5 w-3.5 text-[var(--soc-blue)]" strokeWidth={1.75} aria-hidden="true" />
            Outbound TCP
          </p>
          <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
            {totals.outbound_connections ?? 0}
          </p>
        </section>
        <section className="soc-card p-4">
          <p className="text-[var(--soc-muted)]">Interface RX / TX</p>
          <p className="soc-tabular mt-2 text-lg font-bold text-[var(--soc-text)]">
            {formatBytes(totals.rx_bytes ?? 0)} / {formatBytes(totals.tx_bytes ?? 0)}
          </p>
        </section>
        <section className="soc-card p-4">
          <p className="text-[var(--soc-muted)]">Enrolled Servers</p>
          <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
            {servers.length}{' '}
            <span className="text-xs font-normal text-[var(--soc-muted)]">
              ({totals.reporting_servers ?? 0} reporting)
            </span>
          </p>
        </section>
        <section className="soc-card p-4">
          <p className="text-[var(--soc-muted)]">Zone Policies / Canaries</p>
          <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
            {policies.length} / {usage.deception_hits ?? deceptionEvents.length}
          </p>
        </section>
      </div>

      {/* Inbound vs Outbound Traffic Area Chart */}
      <section className="soc-card p-5">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <p className="soc-eyebrow">Live Socket Telemetry</p>
            <h2 className="mt-0.5 flex items-center gap-2 text-base font-semibold text-[var(--soc-text)]">
              <Activity className="h-4 w-4 text-[var(--soc-teal)]" strokeWidth={1.75} aria-hidden="true" />
              Inbound vs. Outbound Connections Over Time
            </h2>
          </div>
          <span className="text-xs text-[var(--soc-muted)]">{series.length} snapshots</span>
        </div>
        {series.length === 0 ? (
          <p className="py-10 text-center text-xs text-[var(--soc-faint)]">
            Waiting for agent traffic snapshots (ships every 60s from connected servers).
          </p>
        ) : (
          <div className="h-[230px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="inFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#48e1c1" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#48e1c1" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="outFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#69a7ff" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#69a7ff" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: '#a1a1aa', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip content={<TrafficTooltip />} />
                <Area type="monotone" dataKey="inbound" stroke="#48e1c1" fill="url(#inFill)" strokeWidth={2} />
                <Area type="monotone" dataKey="outbound" stroke="#69a7ff" fill="url(#outFill)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* Server Integrations via Dashboard */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleConnectServer} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Server className="h-4 w-4 text-[var(--soc-teal)]" strokeWidth={1.75} aria-hidden="true" />
            Connect Server via Dashboard
          </h2>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Server Label</span>
            <input
              value={srvName}
              onChange={(e) => setSrvName(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Hostname</span>
              <input
                value={srvHost}
                onChange={(e) => setSrvHost(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">IP Address</span>
              <input
                value={srvIp}
                onChange={(e) => setSrvIp(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
              />
            </label>
          </div>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Environment</span>
            <select
              value={srvEnv}
              onChange={(e) => setSrvEnv(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            >
              <option value="production">production</option>
              <option value="staging">staging</option>
              <option value="edge">edge</option>
            </select>
          </label>
          <button
            type="submit"
            className="soc-btn-primary inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white"
          >
            <Plus className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
            Enroll Server &amp; Issue Key
          </button>

          {enrollOutput?.install_command && (
            <div className="space-y-2 rounded-lg border border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] p-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[var(--soc-sev-ok)]">Run on {enrollOutput.server?.hostname}:</span>
                <button
                  type="button"
                  onClick={() => {
                    navigator.clipboard?.writeText(enrollOutput.install_command);
                    setCopied(true);
                    setTimeout(() => setCopied(false), 2000);
                  }}
                  className="inline-flex items-center gap-1 rounded border border-[var(--soc-line)] px-2 py-0.5 text-[10px] text-[var(--soc-text)]"
                >
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
              <pre className="overflow-x-auto font-mono text-[10px] text-[var(--soc-text)] whitespace-pre-wrap break-all">
                {enrollOutput.install_command}
              </pre>
            </div>
          )}
        </form>

        <section className="soc-card p-5 lg:col-span-2 text-xs space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Enrolled Server Integrations ({servers.length})
            </h2>
            <div className="mt-2 space-y-2">
              {servers.length === 0 ? (
                <p className="py-4 text-center text-[var(--soc-faint)]">
                  No external servers enrolled yet. Use the form to issue a scoped shipper key.
                </p>
              ) : (
                servers.map((s) => (
                  <div
                    key={s.server_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2"
                  >
                    <div>
                      <span className="font-semibold text-[var(--soc-text)]">{s.name}</span>
                      <span className="ml-2 font-mono text-[var(--soc-muted)]">
                        {s.hostname} ({s.ip_address}) · {s.environment}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusPill status={s.status} />
                      <button
                        type="button"
                        onClick={() => handleDeleteServer(s.server_id)}
                        className="rounded border border-[var(--soc-line)] p-1 text-[var(--soc-muted)] hover:text-[var(--soc-sev-critical)]"
                        aria-label={`Remove ${s.name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div>
            <h3 className="text-sm font-semibold text-[var(--soc-text)]">
              Live Reporting Hosts ({reportingServers.length})
            </h3>
            <div className="mt-2 space-y-2">
              {reportingServers.map((r) => (
                <div
                  key={r.agent_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 font-mono text-[11px]"
                >
                  <span className="font-semibold text-[var(--soc-text)]">{r.hostname}</span>
                  <span className="text-[var(--soc-muted)]">
                    in={r.inbound_connections} out={r.outbound_connections} rx={formatBytes(r.rx_bytes)} tx={formatBytes(r.tx_bytes)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>

      {/* Recent Honeypot & Deception Events */}
      <section className="soc-card p-5 text-xs">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
          <ShieldAlert className="h-4 w-4 text-[var(--soc-amber)]" strokeWidth={1.75} aria-hidden="true" />
          Recent Honeypot &amp; Deception Events ({deceptionEvents.length})
        </h2>
        <div className="mt-3 space-y-2">
          {deceptionEvents.length === 0 ? (
            <p className="py-6 text-center text-[var(--soc-faint)]">
              No deception canary hits recorded for this tenant yet.
            </p>
          ) : (
            deceptionEvents.map((ev, idx) => (
              <div
                key={`${ev.event_id || idx}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 font-mono text-[11px]"
              >
                <span className="text-[var(--soc-text)]">{ev.message}</span>
                <span className="text-[var(--soc-muted)]">{ev.src_ip || 'unknown'}</span>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
};

export default NetworkOverviewPage;
