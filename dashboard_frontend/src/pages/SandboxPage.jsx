import { useState } from 'react';
import { ShieldAlert, Terminal } from 'lucide-react';

import { analyzeSandboxArtifact } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const SandboxPage = () => {
  const [artifactName, setArtifactName] = useState('payload.sh');
  const [content, setContent] = useState('');
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleInspect = async (e) => {
    e.preventDefault();
    if (!content.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await analyzeSandboxArtifact({
        artifactName: artifactName.trim(),
        content,
      });
      setReport(res);
    } catch (err) {
      setError(err?.message || 'Unable to inspect artifact.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Static Behavioral Sandbox</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          Sandbox Behavioral Inspector
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Non-executing static behavioral analysis for suspicious scripts, commands, and droppers.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleInspect} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Terminal size={16} />
            Script / Command Input
          </h2>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Artifact Name</span>
            <input
              value={artifactName}
              onChange={(e) => setArtifactName(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <textarea
            rows={5}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Paste script or command line for static behavioral inspection..."
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2.5 font-mono text-[11px]"
          />
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Inspecting...' : 'Run Static Inspection'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!report ? (
            <p className="py-12 text-center text-xs text-[var(--soc-faint)]">
              Submit script or command text to inspect for dropper, reverse-shell, and obfuscation patterns.
            </p>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4">
                <div>
                  <p className="font-mono font-semibold text-[var(--soc-text)]">{report.artifact_name}</p>
                  <p className="mt-0.5 text-[var(--soc-muted)]">Risk Score: {report.risk_score} / 100</p>
                </div>
                <StatusPill status={report.verdict === 'suspicious' ? 'critical' : 'ok'} />
              </div>
              <div className="space-y-2">
                {(report.matched_behaviors || []).map((b, idx) => (
                  <div key={`${b.signature}-${idx}`} className="rounded-lg border border-[var(--soc-line)] p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-mono font-semibold text-[var(--soc-text)]">
                        <ShieldAlert size={14} className="text-[var(--soc-sev-high)]" />
                        {b.signature} ({b.mitre_technique})
                      </span>
                      <StatusPill status={b.severity} />
                    </div>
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

export default SandboxPage;
