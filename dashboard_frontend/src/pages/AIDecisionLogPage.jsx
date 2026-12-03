import { useState } from 'react';
import { Sparkles, CheckCircle2 } from 'lucide-react';

import { requestTriageRecommendation } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const AIDecisionLogPage = () => {
  const [title, setTitle] = useState('Periodic outbound C2 beaconing detected');
  const [severity, setSeverity] = useState('high');
  const [mitreTechnique, setMitreTechnique] = useState('T1071.001');
  const [srcIp, setSrcIp] = useState('10.0.1.15');
  const [aiEnabled, setAiEnabled] = useState(false);
  const [recommendation, setRecommendation] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleTriage = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await requestTriageRecommendation({
        title: title.trim(),
        severity,
        mitreTechnique,
        srcIp: srcIp.trim() || null,
        aiEnabled,
      });
      setRecommendation(res);
    } catch (err) {
      setError(err?.message || 'Unable to generate triage recommendation.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Optional AI Triage Copilot</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          Deterministic &amp; AI-Assisted Alert Triage
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Works deterministically with AI disabled by default; toggle optional AI enrichment per request.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleTriage} className="soc-card space-y-3 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Sparkles size={16} />
            Triage Parameters
          </h2>
          <label className="block space-y-1 text-xs">
            <span className="text-[var(--soc-muted)]">Alert Title</span>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            />
          </label>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Severity</span>
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              >
                <option value="critical">critical</option>
                <option value="high">high</option>
                <option value="medium">medium</option>
                <option value="low">low</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">MITRE Technique</span>
              <select
                value={mitreTechnique}
                onChange={(e) => setMitreTechnique(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
              >
                <option value="T1071.001">T1071.001 (C2 Web)</option>
                <option value="T1071.004">T1071.004 (DNS Tunnel)</option>
                <option value="T1098">T1098 (IAM Priv Esc)</option>
                <option value="T1078">T1078 (Valid Accounts)</option>
                <option value="T1110">T1110 (Brute Force)</option>
              </select>
            </label>
          </div>
          <label className="block space-y-1 text-xs">
            <span className="text-[var(--soc-muted)]">Source IP (optional)</span>
            <input
              value={srcIp}
              onChange={(e) => setSrcIp(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <label className="flex items-center gap-2 text-xs text-[var(--soc-muted)]">
            <input type="checkbox" checked={aiEnabled} onChange={(e) => setAiEnabled(e.target.checked)} />
            Enable Optional AI Enrichment Mode
          </label>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 text-xs font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Generating...' : 'Generate Triage Plan'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!recommendation ? (
            <p className="py-12 text-center text-xs text-[var(--soc-faint)]">
              Submit an alert to generate a priority, recommended containment action, and investigation steps.
            </p>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4">
                <div>
                  <p className="text-[var(--soc-muted)]">Recommended Action</p>
                  <p className="mt-0.5 font-mono text-base font-semibold text-[var(--soc-text)]">
                    {recommendation.recommended_action}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusPill status={recommendation.priority} />
                  <span className="rounded border border-[var(--soc-line)] px-2.5 py-1 font-mono text-[11px]">
                    {recommendation.ai_enabled ? 'AI-Assisted' : 'Deterministic'}
                  </span>
                </div>
              </div>
              <p className="text-sm text-[var(--soc-text)]">{recommendation.summary}</p>
              <ul className="space-y-2">
                {(recommendation.next_steps || []).map((step, idx) => (
                  <li key={idx} className="flex items-start gap-2 rounded-lg border border-[var(--soc-line)] p-2.5">
                    <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-[var(--soc-teal)]" />
                    <span>{step}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

export default AIDecisionLogPage;
