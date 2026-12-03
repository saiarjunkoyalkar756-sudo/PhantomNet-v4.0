import { useState } from 'react';
import { Cloud, ShieldAlert } from 'lucide-react';

import { evaluateCloudPosture } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const CloudSecurityPage = () => {
  const [provider, setProvider] = useState('aws');
  const [resourceType, setResourceType] = useState('s3_bucket');
  const [resourceId, setResourceId] = useState('prod-telemetry-archive');
  const [publicAccess, setPublicAccess] = useState(false);
  const [encrypted, setEncrypted] = useState(true);
  const [imdsv2Required, setImdsv2Required] = useState(true);
  const [wildcardAdmin, setWildcardAdmin] = useState(false);
  const [privilegedContainer, setPrivilegedContainer] = useState(false);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleEvaluate = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await evaluateCloudPosture({
        resources: [
          {
            provider,
            resource_type: resourceType,
            resource_id: resourceId.trim(),
            public_access: publicAccess,
            encrypted,
            imdsv2_required: imdsv2Required,
            wildcard_admin: wildcardAdmin,
            privileged_container: privilegedContainer,
          },
        ],
      });
      setReport(res);
    } catch (err) {
      setError(err?.message || 'Unable to evaluate cloud posture.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Cloud &amp; Kubernetes Posture (CSPM)</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          Multi-Cloud Configuration &amp; Workload Audit
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Evaluate AWS, GCP, Azure, and Kubernetes resources without storing caller credentials in the browser.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleEvaluate} className="soc-card space-y-3 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Cloud size={16} />
            Resource Posture Input
          </h2>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            >
              <option value="aws">AWS</option>
              <option value="gcp">GCP</option>
              <option value="azure">Azure</option>
              <option value="kubernetes">Kubernetes</option>
            </select>
            <select
              value={resourceType}
              onChange={(e) => setResourceType(e.target.value)}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            >
              <option value="s3_bucket">s3_bucket</option>
              <option value="iam_policy">iam_policy</option>
              <option value="ec2_instance">ec2_instance</option>
              <option value="rds_instance">rds_instance</option>
              <option value="k8s_pod">k8s_pod</option>
            </select>
          </div>
          <input
            value={resourceId}
            onChange={(e) => setResourceId(e.target.value)}
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono text-xs"
          />
          <div className="space-y-1.5 text-xs text-[var(--soc-muted)]">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={publicAccess} onChange={(e) => setPublicAccess(e.target.checked)} />
              Public Internet Exposure
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={encrypted} onChange={(e) => setEncrypted(e.target.checked)} />
              Encryption at Rest Enabled
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={imdsv2Required} onChange={(e) => setImdsv2Required(e.target.checked)} />
              IMDSv2 Required (EC2)
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={wildcardAdmin} onChange={(e) => setWildcardAdmin(e.target.checked)} />
              Wildcard IAM Admin (*:*)
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={privilegedContainer} onChange={(e) => setPrivilegedContainer(e.target.checked)} />
              Privileged Container (K8s)
            </label>
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 text-xs font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Evaluating...' : 'Evaluate Cloud Posture'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!report ? (
            <p className="py-12 text-center text-xs text-[var(--soc-faint)]">
              Submit a cloud or Kubernetes resource specification to run CSPM checks.
            </p>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4">
                <div>
                  <p className="text-xs text-[var(--soc-muted)]">Cloud Posture Score</p>
                  <p className="soc-tabular text-2xl font-bold text-[var(--soc-text)]">{report.score} / 100</p>
                </div>
                <div className="rounded-xl border border-[var(--soc-line)] px-4 py-2 text-lg font-bold text-[var(--soc-blue)]">
                  Grade {report.grade}
                </div>
              </div>
              <div className="space-y-2">
                {(report.findings || []).map((f, idx) => (
                  <div key={`${f.control_id}-${idx}`} className="rounded-lg border border-[var(--soc-line)] p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
                        <ShieldAlert size={14} className="text-[var(--soc-sev-high)]" />
                        {f.control_id}: {f.title}
                      </span>
                      <StatusPill status={f.severity} />
                    </div>
                    <p className="mt-1 text-[var(--soc-muted)]">{f.remediation}</p>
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

export default CloudSecurityPage;
