import { useEffect, useState } from 'react';
import { ClipboardList, Download, RefreshCw } from 'lucide-react';

import {
  exportComplianceAuditBundle,
  fetchEnterprisePostureSummary,
} from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const ComplianceReportingPage = () => {
  const [summary, setSummary] = useState(null);
  const [exported, setExported] = useState(null);
  const [error, setError] = useState(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const handleExport = async () => {
    setError(null);
    try {
      const res = await exportComplianceAuditBundle();
      setExported(res);
      const blob = new Blob([JSON.stringify(res, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `phantomnet-compliance-audit-${Date.now()}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err?.message || 'Unable to export compliance audit bundle.');
    }
  };

  useEffect(() => {
    let active = true;
    fetchEnterprisePostureSummary()
      .then((res) => {
        if (!active) return;
        setSummary(res);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || 'Unable to load compliance posture summary.');
      });
    return () => {
      active = false;
    };
  }, [refreshTick]);

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Governance &amp; Audit</p>
          <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
            Enterprise Posture &amp; Audit Summary
          </h1>
          <p className="text-[13px] text-[var(--soc-muted)]">
            Live tenant-scoped telemetry across SIEM rules, agents, ingestion keys, and framework readiness.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleExport}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--soc-blue)] px-3 py-2 text-xs font-semibold text-white hover:opacity-90"
          >
            <Download size={14} />
            Export Signed Audit Bundle
          </button>
          <button
            type="button"
            onClick={() => setRefreshTick((t) => t + 1)}
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-2 text-xs font-medium text-[var(--soc-text)]"
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>
      </div>

      {exported && (
        <div className="rounded-lg border border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] px-4 py-3 font-mono text-[11px]">
          Exported SHA-256: {exported.bundle_sha256} · Anchored Block #{exported.audit_block?.index}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4 text-xs">
          <div className="soc-card p-4">
            <p className="text-[var(--soc-muted)]">Active Sigma Rules</p>
            <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
              {summary.siem?.active_rule_count ?? 0}
            </p>
          </div>
          <div className="soc-card p-4">
            <p className="text-[var(--soc-muted)]">Persisted SIEM Logs</p>
            <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
              {summary.siem?.recent_log_count ?? 0}
            </p>
          </div>
          <div className="soc-card p-4">
            <p className="text-[var(--soc-muted)]">Registered Agents</p>
            <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
              {summary.agents?.registered_count ?? 0}
            </p>
          </div>
          <div className="soc-card p-4">
            <p className="text-[var(--soc-muted)]">Active Ingestion Keys</p>
            <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
              {summary.metering?.active_ingestion_keys ?? 0}
            </p>
          </div>
        </div>
      )}

      {summary?.frameworks && (
        <section className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <ClipboardList size={16} />
            Framework Readiness Snapshot
          </h2>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {Object.entries(summary.frameworks).map(([fw, data]) => (
              <div key={fw} className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] p-3">
                <div>
                  <p className="font-mono font-semibold uppercase text-[var(--soc-text)]">{fw}</p>
                  <p className="text-[var(--soc-muted)]">
                    {data.passed} / {data.total} controls passing ({data.score}%)
                  </p>
                </div>
                <StatusPill status={data.score >= 80 ? 'ok' : 'medium'} />
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
};

export default ComplianceReportingPage;
