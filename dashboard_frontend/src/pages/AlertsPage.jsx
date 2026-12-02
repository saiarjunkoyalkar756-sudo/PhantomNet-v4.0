import { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Ban, RefreshCw, ShieldAlert } from 'lucide-react';
import api from '@/services/api';

const MITRE_MAP = {
  T1190: { tactic: 'Initial Access', name: 'Exploit Public-Facing Application' },
  'T1059.007': { tactic: 'Execution', name: 'JavaScript / Cross-Site Scripting' },
  T1110: { tactic: 'Credential Access', name: 'Brute Force' },
  T1083: { tactic: 'Discovery', name: 'File and Directory Discovery' },
  T1059: { tactic: 'Execution', name: 'Command and Scripting Interpreter' },
};

const AlertsPage = () => {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [blockingId, setBlockingId] = useState(null);

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get('/alerts');
      setAlerts(Array.isArray(data) ? data : []);
    } catch {
      setAlerts([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  const handleBlockIp = async (alertId) => {
    setBlockingId(alertId);
    try {
      await api.post(`/alerts/${alertId}/block`);
      await loadAlerts();
    } finally {
      setBlockingId(null);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
      className="min-h-screen bg-[#0d0f12] px-4 py-6 text-slate-100 sm:px-6 lg:px-8"
    >
      <div className="mx-auto max-w-[1520px] space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#262932] bg-[#16181d] px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-lg border border-rose-500/30 bg-rose-500/10 text-rose-400">
              <ShieldAlert size={18} />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-white">Security Alerts &amp; MITRE Mapping</h1>
              <p className="text-xs text-slate-400">
                Real-time PostgreSQL alerts with inline WAF containment and IP blacklisting
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={loadAlerts}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#2a2e39] bg-[#1f222a] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-[#282c36]"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </header>

        <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5">
          {alerts.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#262932] text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="pb-3 font-medium">Alert ID</th>
                    <th className="pb-3 font-medium">Severity</th>
                    <th className="pb-3 font-medium">Attack</th>
                    <th className="pb-3 font-medium">MITRE ATT&amp;CK</th>
                    <th className="pb-3 font-medium">Source IP</th>
                    <th className="pb-3 font-medium">Payload / Path</th>
                    <th className="pb-3 font-medium">Status</th>
                    <th className="pb-3 text-right font-medium">Containment</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#262932]">
                  {alerts.map((a) => {
                    const ed = a.event_data || {};
                    const mitreId = ed.mitre_id || 'T1190';
                    const mitre = MITRE_MAP[mitreId] || { tactic: 'Initial Access', name: a.alert_name };
                    const isBlacklisted = ed.action_taken === 'IP_BLACKLISTED';
                    return (
                      <tr key={a.id} className="hover:bg-white/[0.02]">
                        <td className="py-3 font-mono text-slate-400">{a.id}</td>
                        <td className="py-3">
                          <span
                            className={`rounded px-2 py-0.5 font-mono text-[10px] font-semibold ${
                              a.severity === 'CRITICAL'
                                ? 'bg-rose-500/20 text-rose-400'
                                : 'bg-amber-500/20 text-amber-400'
                            }`}
                          >
                            {a.severity}
                          </span>
                        </td>
                        <td className="py-3 font-medium text-white">{a.alert_name}</td>
                        <td className="py-3">
                          <div className="font-mono text-[11px] text-pink-400">{mitreId}</div>
                          <div className="text-[10px] text-slate-400">{mitre.tactic} · {mitre.name}</div>
                        </td>
                        <td className="py-3 font-mono text-slate-200">{ed.source_ip || '—'}</td>
                        <td className="max-w-[240px] truncate py-3 font-mono text-slate-400" title={ed.payload_snippet}>
                          {ed.payload_snippet || ed.path || '/'}
                        </td>
                        <td className="py-3">
                          <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-rose-300">
                            {ed.action_taken || 'DETECTED'}
                          </span>
                        </td>
                        <td className="py-3 text-right">
                          <button
                            type="button"
                            disabled={isBlacklisted || blockingId === a.id}
                            onClick={() => handleBlockIp(a.id)}
                            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                              isBlacklisted
                                ? 'cursor-not-allowed bg-slate-800 text-slate-500'
                                : 'bg-rose-600 text-white hover:bg-rose-500'
                            }`}
                          >
                            <Ban size={12} />
                            {isBlacklisted ? 'IP Blocked' : blockingId === a.id ? 'Blocking...' : 'Block IP'}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="py-10 text-center text-xs text-slate-500">
              {loading ? 'Loading real-time alerts...' : 'No security alerts recorded yet.'}
            </p>
          )}
        </section>
      </div>
    </motion.div>
  );
};

export default AlertsPage;
