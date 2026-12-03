import { useState } from 'react';
import { CheckCircle2, ClipboardCheck, XCircle } from 'lucide-react';

import { evaluateCompliancePosture } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const CompliancePage = () => {
  const [framework, setFramework] = useState('soc2');
  const [mfaEnforced, setMfaEnforced] = useState(true);
  const [hmacAuditEnabled, setHmacAuditEnabled] = useState(true);
  const [siemRetentionDays, setSiemRetentionDays] = useState('90');
  const [encryptionAtRest, setEncryptionAtRest] = useState(true);
  const [tenantIsolationVerified, setTenantIsolationVerified] = useState(true);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleEvaluate = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await evaluateCompliancePosture({
        framework,
        mfaEnforced,
        hmacAuditEnabled,
        siemRetentionDays: Number(siemRetentionDays) || 90,
        encryptionAtRest,
        tenantIsolationVerified,
      });
      setReport(res);
    } catch (err) {
      setError(err?.message || 'Unable to evaluate compliance posture.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Compliance &amp; Governance</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          SOC2, ISO-27001, HIPAA &amp; PCI-DSS Readiness
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Evaluate tenant security controls against enterprise compliance frameworks.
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
            <ClipboardCheck size={16} />
            Framework Controls
          </h2>
          <select
            value={framework}
            onChange={(e) => setFramework(e.target.value)}
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
          >
            <option value="soc2">SOC 2 Type II</option>
            <option value="iso_27001">ISO 27001</option>
            <option value="hipaa">HIPAA</option>
            <option value="pci_dss">PCI-DSS</option>
          </select>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">SIEM Retention (days)</span>
            <input
              value={siemRetentionDays}
              onChange={(e) => setSiemRetentionDays(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <div className="space-y-1.5 text-[var(--soc-muted)]">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={mfaEnforced} onChange={(e) => setMfaEnforced(e.target.checked)} />
              MFA &amp; RBAC Enforced
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={hmacAuditEnabled} onChange={(e) => setHmacAuditEnabled(e.target.checked)} />
              HMAC Audit Chain Active
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={encryptionAtRest} onChange={(e) => setEncryptionAtRest(e.target.checked)} />
              Encryption at Rest Enabled
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={tenantIsolationVerified} onChange={(e) => setTenantIsolationVerified(e.target.checked)} />
              Multi-Tenant Isolation Active
            </label>
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Evaluating...' : 'Evaluate Compliance'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!report ? (
            <p className="py-12 text-center text-xs text-[var(--soc-faint)]">
              Select a compliance framework and evaluate tenant control readiness.
            </p>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4">
                <div>
                  <p className="text-xs text-[var(--soc-muted)]">Compliance Posture Score</p>
                  <p className="soc-tabular text-2xl font-bold text-[var(--soc-text)]">{report.score}%</p>
                </div>
                <span className="text-xs font-medium text-[var(--soc-muted)]">
                  {report.passed_count} / {report.total_controls} controls passing
                </span>
              </div>
              <div className="space-y-2">
                {(report.controls || []).map((ctrl) => (
                  <div key={ctrl.control_id} className="rounded-lg border border-[var(--soc-line)] p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                        {ctrl.status === 'pass' ? (
                          <CheckCircle2 size={14} className="text-[var(--soc-teal)]" />
                        ) : (
                          <XCircle size={14} className="text-[var(--soc-sev-critical)]" />
                        )}
                        {ctrl.control_id}: {ctrl.title}
                      </span>
                      <StatusPill status={ctrl.status === 'pass' ? 'ok' : 'critical'} />
                    </div>
                    {ctrl.status === 'fail' && (
                      <p className="mt-1 text-[var(--soc-muted)]">{ctrl.remediation}</p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

export default CompliancePage;
