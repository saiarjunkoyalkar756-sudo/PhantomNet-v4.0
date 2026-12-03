import { useState } from 'react';
import { ShieldAlert, ShieldCheck } from 'lucide-react';

import { analyzeNetworkTelemetry } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const NetworkSegmentationPage = () => {
  const [srcZone, setSrcZone] = useState('app');
  const [dstZone, setDstZone] = useState('db');
  const [allowedPorts, setAllowedPorts] = useState('5432');
  const [testPort, setTestPort] = useState('22');
  const [findings, setFindings] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleEvaluate = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const ports = allowedPorts
        .split(',')
        .map((p) => Number(p.trim()))
        .filter((p) => Number.isFinite(p) && p > 0);
      const res = await analyzeNetworkTelemetry({
        flows: [
          {
            src_ip: '10.10.1.5',
            dst_ip: '10.20.2.10',
            dst_port: Number(testPort) || 22,
            protocol: 'TCP',
            src_zone: srcZone.trim(),
            dst_zone: dstZone.trim(),
          },
        ],
        segmentationRules: [
          {
            src_zone: srcZone.trim(),
            dst_zone: dstZone.trim(),
            allowed_ports: ports,
          },
        ],
      });
      setFindings(res?.findings || []);
    } catch (err) {
      setError(err?.message || 'Unable to evaluate micro-segmentation policy.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Micro-Segmentation</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          East-West Zone Policy &amp; Lateral Movement Guard
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Validate East-West zone traffic against allowed port policies to detect unauthorized lateral movement.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleEvaluate} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <ShieldCheck size={16} />
            Zone Policy Simulation
          </h2>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Source Zone</span>
              <input
                value={srcZone}
                onChange={(e) => setSrcZone(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Dest Zone</span>
              <input
                value={dstZone}
                onChange={(e) => setDstZone(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              />
            </label>
          </div>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Allowed Ports (comma-separated)</span>
            <input
              value={allowedPorts}
              onChange={(e) => setAllowedPorts(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Observed Flow Port</span>
            <input
              value={testPort}
              onChange={(e) => setTestPort(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Checking...' : 'Validate Zone Flow'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">
            Policy Evaluation Results ({findings.length})
          </h2>
          <div className="mt-3 space-y-2">
            {findings.length === 0 ? (
              <p className="py-10 text-center text-xs text-[var(--soc-faint)]">
                No East-West policy violations detected for the evaluated flow.
              </p>
            ) : (
              findings.map((item, idx) => (
                <div key={`${item.finding_type}-${idx}`} className="rounded-lg border border-[var(--soc-line)] p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                      <ShieldAlert size={14} className="text-[var(--soc-sev-high)]" />
                      {item.finding_type} ({item.mitre_technique})
                    </span>
                    <StatusPill status={item.severity} />
                  </div>
                  <p className="mt-1 text-[var(--soc-muted)]">{item.summary}</p>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
};

export default NetworkSegmentationPage;
