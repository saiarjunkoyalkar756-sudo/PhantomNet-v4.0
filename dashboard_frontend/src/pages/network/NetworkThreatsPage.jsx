import { useState } from 'react';
import { Activity, Network, ShieldAlert } from 'lucide-react';

import { analyzeNetworkTelemetry, analyzeTlsAndPortScans } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const NetworkThreatsPage = () => {
  const [srcIp, setSrcIp] = useState('10.0.1.15');
  const [dstIp, setDstIp] = useState('198.51.100.42');
  const [dstPort, setDstPort] = useState('443');
  const [dnsQuery, setDnsQuery] = useState('');
  const [srcZone, setSrcZone] = useState('app');
  const [dstZone, setDstZone] = useState('db');
  const [allowedPort, setAllowedPort] = useState('5432');
  const [ja3Hash, setJa3Hash] = useState('');
  const [tlsVersion, setTlsVersion] = useState('TLSv1.3');
  const [findings, setFindings] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleAnalyze = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const now = Date.now();
      const portNum = Number(dstPort) || 443;
      const flows = Array.from({ length: 6 }, (_, idx) => ({
        src_ip: srcIp.trim(),
        dst_ip: dstIp.trim(),
        dst_port: portNum,
        protocol: 'TCP',
        timestamp: new Date(now + idx * 30000).toISOString(),
        src_zone: srcZone.trim(),
        dst_zone: dstZone.trim(),
      }));
      const dnsQueries = dnsQuery.trim()
        ? [{ src_ip: srcIp.trim(), query_name: dnsQuery.trim(), record_type: 'TXT', rcode: 'NOERROR' }]
        : [];
      const segmentationRules = [
        {
          src_zone: srcZone.trim(),
          dst_zone: dstZone.trim(),
          allowed_ports: [Number(allowedPort) || 5432],
        },
      ];
      const res = await analyzeNetworkTelemetry({ flows, dnsQueries, segmentationRules });
      let combined = res?.findings || [];
      if (ja3Hash.trim() || tlsVersion !== 'TLSv1.3') {
        const tlsRes = await analyzeTlsAndPortScans({
          tlsSessions: [
            {
              src_ip: srcIp.trim(),
              dst_ip: dstIp.trim(),
              dst_port: portNum,
              ja3_hash: ja3Hash.trim(),
              tls_version: tlsVersion,
            },
          ],
        });
        combined = [...combined, ...(tlsRes?.findings || [])];
      }
      setFindings(combined);
    } catch (err) {
      setError(err?.message || 'Unable to analyze network telemetry.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Networking Layer</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          C2 Beaconing, DNS Tunneling &amp; Micro-Segmentation
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Tenant-scoped NetFlow jitter analysis, Shannon-entropy DNS inspection, and East-West zone policy enforcement.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleAnalyze} className="soc-card space-y-3 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Network size={16} />
            Telemetry Analysis Input
          </h2>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Source IP</span>
              <input
                value={srcIp}
                onChange={(e) => setSrcIp(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Destination IP</span>
              <input
                value={dstIp}
                onChange={(e) => setDstIp(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Dest Port</span>
              <input
                value={dstPort}
                onChange={(e) => setDstPort(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Allowed Zone Port</span>
              <input
                value={allowedPort}
                onChange={(e) => setAllowedPort(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              />
            </label>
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
          <label className="block space-y-1 text-xs">
            <span className="text-[var(--soc-muted)]">Optional DNS Query (Entropy Check)</span>
            <input
              value={dnsQuery}
              onChange={(e) => setDnsQuery(e.target.value)}
              placeholder="e.g. a8f9c2d4e1b7093f8a7c6d5e4f3a2b1c.exfil.example.com"
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono text-[11px]"
            />
          </label>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Optional JA3 Hash</span>
              <input
                value={ja3Hash}
                onChange={(e) => setJa3Hash(e.target.value)}
                placeholder="32-char MD5"
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono text-[11px]"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">TLS Version</span>
              <select
                value={tlsVersion}
                onChange={(e) => setTlsVersion(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              >
                <option value="TLSv1.3">TLSv1.3</option>
                <option value="TLSv1.2">TLSv1.2</option>
                <option value="TLSv1.0">TLSv1.0</option>
              </select>
            </label>
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 text-xs font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Analyzing...' : 'Run Network Detection'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Activity size={16} />
            Network Findings ({findings.length})
          </h2>
          <div className="mt-3 space-y-2">
            {findings.length === 0 ? (
              <p className="py-10 text-center text-xs text-[var(--soc-faint)]">
                Submit flow or DNS telemetry to inspect for C2 beaconing, DNS tunneling, and East-West violations.
              </p>
            ) : (
              findings.map((item, idx) => (
                <div key={`${item.finding_type}-${idx}`} className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ShieldAlert size={14} className="text-[var(--soc-sev-high)]" />
                      <span className="font-semibold text-[var(--soc-text)]">{item.finding_type}</span>
                      <span className="font-mono text-[11px] text-[var(--soc-blue)]">{item.mitre_technique}</span>
                    </div>
                    <StatusPill status={item.severity} />
                  </div>
                  <p className="mt-1.5 text-[var(--soc-muted)]">{item.summary}</p>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
};

export default NetworkThreatsPage;
