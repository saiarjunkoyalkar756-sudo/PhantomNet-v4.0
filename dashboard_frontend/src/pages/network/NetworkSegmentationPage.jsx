import { useEffect, useState } from 'react';
import { ShieldAlert, ShieldCheck, Trash2 } from 'lucide-react';

import {
  analyzeNetworkTelemetry,
  createSegmentationPolicy,
  deleteSegmentationPolicy,
  fetchSegmentationPolicies,
} from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const NetworkSegmentationPage = () => {
  const [srcZone, setSrcZone] = useState('app');
  const [dstZone, setDstZone] = useState('db');
  const [allowedPorts, setAllowedPorts] = useState('5432');
  const [testPort, setTestPort] = useState('22');
  const [findings, setFindings] = useState([]);
  const [policies, setPolicies] = useState([]);
  const [loading, setLoading] = useState(false);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    fetchSegmentationPolicies()
      .then((res) => {
        if (active) setPolicies(res?.policies || []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const parsePorts = () =>
    allowedPorts
      .split(',')
      .map((p) => Number(p.trim()))
      .filter((p) => Number.isFinite(p) && p > 0);

  const handleSavePolicy = async () => {
    setSavingPolicy(true);
    setError(null);
    try {
      await createSegmentationPolicy({
        srcZone: srcZone.trim(),
        dstZone: dstZone.trim(),
        allowedPorts: parsePorts(),
      });
      const res = await fetchSegmentationPolicies();
      setPolicies(res?.policies || []);
    } catch (err) {
      setError(err?.message || 'Unable to save zone policy.');
    } finally {
      setSavingPolicy(false);
    }
  };

  const handleDeletePolicy = async (policyId) => {
    setError(null);
    try {
      await deleteSegmentationPolicy({ policyId });
      setPolicies((prev) => prev.filter((p) => p.policy_id !== policyId));
    } catch (err) {
      setError(err?.message || 'Unable to delete zone policy.');
    }
  };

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
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={loading}
              className="flex-1 rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
            >
              {loading ? 'Checking...' : 'Validate Zone Flow'}
            </button>
            <button
              type="button"
              disabled={savingPolicy}
              onClick={handleSavePolicy}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 font-semibold text-[var(--soc-text)] hover:border-[var(--soc-blue)]"
            >
              {savingPolicy ? 'Saving...' : 'Save Policy'}
            </button>
          </div>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">
            Saved Tenant Zone Policies ({policies.length})
          </h2>
          {policies.length > 0 && (
            <div className="mt-2 mb-4 space-y-1.5">
              {policies.map((p) => (
                <div
                  key={p.policy_id}
                  className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-[var(--soc-text)]">
                      {p.src_zone} → {p.dst_zone}
                    </span>
                    <span className="ml-2 font-mono text-[var(--soc-muted)]">
                      ports: {(p.allowed_ports || []).join(', ') || 'none'}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDeletePolicy(p.policy_id)}
                    className="rounded border border-[var(--soc-line)] p-1 text-[var(--soc-muted)] hover:text-[var(--soc-sev-critical)]"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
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
