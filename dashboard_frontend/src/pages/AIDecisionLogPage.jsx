import { useCallback, useEffect, useState } from 'react';
import { Activity, Bot, CheckCircle2, RefreshCw, ShieldAlert, Sparkles } from 'lucide-react';

import {
  fetchBehavioralAnomalies,
  requestTriageRecommendation,
  runAgenticInvestigation,
} from '@/services/enterprise.service';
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
  const [invTarget, setInvTarget] = useState('10.0.1.15');
  const [invQuestion, setInvQuestion] = useState('Investigate C2 beaconing and lateral movement');
  const [investigation, setInvestigation] = useState(null);
  const [invLoading, setInvLoading] = useState(false);
  const [anomalies, setAnomalies] = useState([]);

  const loadAnomalies = useCallback(async () => {
    try {
      const res = await fetchBehavioralAnomalies(20);
      setAnomalies(res?.anomalies || []);
    } catch {
      // keep existing state on transient error
    }
  }, []);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  const handleInvestigate = async (e) => {
    e.preventDefault();
    setInvLoading(true);
    setError(null);
    try {
      const target = invTarget.trim();
      const isIp = /^\d{1,3}(\.\d{1,3}){3}$/.test(target);
      const res = await runAgenticInvestigation({
        srcIp: isIp ? target : '',
        indicator: isIp ? '' : target,
        question: invQuestion.trim(),
      });
      setInvestigation(res);
    } catch (err) {
      setError(err?.message || 'Unable to complete agentic investigation.');
    } finally {
      setInvLoading(false);
    }
  };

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

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleInvestigate} className="soc-card space-y-3 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Bot size={16} />
            Agentic 4-Step Investigation
          </h2>
          <p className="text-[11px] text-[var(--soc-muted)]">
            Bounded read-only runner across SIEM logs, Threat Intel, Correlations &amp; ML anomalies. Containment remains approval-bound.
          </p>
          <label className="block space-y-1 text-xs">
            <span className="text-[var(--soc-muted)]">Target IP, Host, or IOC</span>
            <input
              value={invTarget}
              onChange={(e) => setInvTarget(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <label className="block space-y-1 text-xs">
            <span className="text-[var(--soc-muted)]">Investigation Hypothesis</span>
            <input
              value={invQuestion}
              onChange={(e) => setInvQuestion(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            />
          </label>
          <button
            type="submit"
            disabled={invLoading}
            className="w-full rounded-lg bg-[var(--soc-teal)] px-3 py-2 text-xs font-semibold text-white hover:opacity-90"
          >
            {invLoading ? 'Investigating...' : 'Run 4-Step Investigation'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!investigation ? (
            <p className="py-10 text-center text-xs text-[var(--soc-faint)]">
              Launch an investigation to inspect the 4-step tool trace, composite entity risk score, and approval-bound SOAR playbook.
            </p>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3.5">
                <div>
                  <p className="text-[var(--soc-muted)]">Verdict &amp; Recommended Playbook</p>
                  <p className="mt-0.5 font-mono text-sm font-semibold text-[var(--soc-text)]">
                    {investigation.verdict?.toUpperCase()} · {investigation.recommended_playbook_id}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusPill status={investigation.verdict === 'malicious' ? 'critical' : investigation.verdict === 'suspicious' ? 'high' : 'info'} />
                  <span className="rounded border border-[var(--soc-line)] px-2 py-1 font-mono text-[11px]">
                    Risk {investigation.risk_score}/100 · Conf {Math.round((investigation.confidence || 0) * 100)}%
                  </span>
                </div>
              </div>
              <p className="text-sm text-[var(--soc-text)]">{investigation.summary}</p>
              <div className="space-y-1.5">
                {(investigation.steps || []).map((st) => (
                  <div key={st.step} className="flex items-start justify-between gap-2 rounded-lg border border-[var(--soc-line)] p-2.5">
                    <div>
                      <p className="font-mono font-semibold text-[var(--soc-text)]">
                        Step {st.step}: {st.tool}
                      </p>
                      <p className="text-[var(--soc-muted)]">{st.finding}</p>
                    </div>
                    <span className="shrink-0 rounded bg-[var(--soc-bg)] px-2 py-0.5 font-mono text-[10px] text-[var(--soc-muted)]">
                      {st.evidence_count} evidence
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      <section className="soc-card p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Activity size={16} />
            ML Behavioral Anomalies &amp; Entity Risk (Layer 1)
          </h2>
          <button
            type="button"
            onClick={loadAnomalies}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] px-2.5 py-1 text-xs text-[var(--soc-muted)] hover:text-[var(--soc-text)]"
          >
            <RefreshCw size={12} />
            Refresh
          </button>
        </div>
        {anomalies.length === 0 ? (
          <p className="py-6 text-center text-xs text-[var(--soc-faint)]">
            No ML behavioral anomalies recorded yet. Ingest SIEM telemetry to score entity burst, DNS entropy, JA3 rarity, and command-line risk.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
            {anomalies.map((item, idx) => (
              <div key={`${item.entity}-${idx}`} className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-mono font-semibold text-[var(--soc-text)]">
                    <ShieldAlert size={13} />
                    {item.entity}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[11px] text-[var(--soc-muted)]">
                      Risk {item.entity_risk_score}/100
                    </span>
                    <StatusPill status={item.severity} />
                  </div>
                </div>
                <p className="mt-1.5 font-mono text-[11px] text-[var(--soc-muted)]">
                  Signals: {(item.signals || []).join(', ') || item.event_type}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};

export default AIDecisionLogPage;
