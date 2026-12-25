import { useCallback, useEffect, useState } from 'react';
import { Check, HelpCircle, ShieldAlert, Sparkles, X } from 'lucide-react';
import { fetchV14CopilotApi, recordV14CopilotDecisionApi } from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

export default function AnalystCopilotPanel({ reportId }) {
  const [copilot, setCopilot] = useState(null);
  const [briefMode, setBriefMode] = useState('executive');
  const [savingId, setSavingId] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!reportId) {
      setCopilot(null);
      return;
    }
    setError('');
    try {
      const res = await fetchV14CopilotApi(reportId);
      setCopilot(unwrap(res));
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load analyst copilot.');
    }
  }, [reportId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDecision = async (stepId, decision) => {
    if (!reportId || savingId) return;
    setSavingId(stepId);
    setError('');
    try {
      await recordV14CopilotDecisionApi(reportId, { step_id: stepId, decision });
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to record recommendation decision.');
    } finally {
      setSavingId('');
    }
  };

  if (!reportId) return null;
  const decisionsByStep = {};
  for (const d of copilot?.decisions || []) {
    if (!decisionsByStep[d.step_id]) decisionsByStep[d.step_id] = d;
  }

  return (
    <div className="rounded-lg border border-[var(--pn-active-border)] bg-[var(--soc-canvas)] p-3.5 space-y-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
          <Sparkles className="h-3.5 w-3.5 text-[var(--soc-teal)]" aria-hidden="true" />
          Analyst Copilot (Deterministic · Offline · Non-Operational)
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setBriefMode('executive')}
            className={`rounded px-2 py-0.5 text-[10px] ${briefMode === 'executive' ? 'bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]' : 'text-[var(--soc-faint)]'}`}
          >
            Executive Brief
          </button>
          <button
            type="button"
            onClick={() => setBriefMode('technical')}
            className={`rounded px-2 py-0.5 text-[10px] ${briefMode === 'technical' ? 'bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]' : 'text-[var(--soc-faint)]'}`}
          >
            Technical Summary
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-300">
          {error}
        </div>
      )}

      {copilot && (
        <div className="space-y-2.5">
          <div className="rounded border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-2 text-[11px] text-[var(--soc-muted)]">
            {briefMode === 'executive' ? copilot.executive_brief : copilot.technical_summary}
          </div>
          <p className="text-[var(--soc-muted)]">{copilot.narrative}</p>

          <div className="grid grid-cols-1 gap-2.5 lg:grid-cols-2">
            <div className="space-y-1">
              <div className="font-semibold text-[var(--soc-text)]">Why the 9 Agents Reached This Conclusion</div>
              {(copilot.why_conclusions || []).map((w, i) => (
                <div key={`w-${i}`} className="text-[11px] text-[var(--soc-muted)]">• {w}</div>
              ))}
            </div>
            <div className="space-y-1">
              <div className="flex items-center gap-1 font-semibold text-[var(--soc-text)]">
                <HelpCircle className="h-3 w-3 text-amber-400" aria-hidden="true" />
                Unresolved Questions
              </div>
              {(copilot.unresolved_questions || []).map((q, i) => (
                <div key={`q-${i}`} className="text-[11px] text-amber-300">• {q}</div>
              ))}
            </div>
          </div>

          {(copilot.separated_hypotheses || []).length > 0 && (
            <div className="space-y-1">
              <div className="flex items-center gap-1 font-semibold text-[var(--soc-text)]">
                <ShieldAlert className="h-3 w-3 text-amber-400" aria-hidden="true" />
                Hypotheses (Not Verified Facts)
              </div>
              {copilot.separated_hypotheses.map((h, i) => (
                <div key={`h-${i}`} className="text-[11px] text-[var(--soc-faint)]">• {h.hypothesis}</div>
              ))}
            </div>
          )}

          <div className="space-y-1.5">
            <div className="font-semibold text-[var(--soc-text)]">Recommended Next Investigative Steps (Non-Operational)</div>
            {(copilot.recommended_investigative_steps || []).map((step) => {
              const dec = decisionsByStep[step.step_id];
              return (
                <div key={step.step_id} className="flex flex-col gap-1.5 rounded border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-2 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <div className="text-[var(--soc-text)]">{step.action}</div>
                    <div className="text-[10px] text-[var(--soc-faint)]">{step.rationale}</div>
                    {dec && (
                      <div className="mt-0.5 text-[10px] font-semibold uppercase text-[var(--soc-teal)]">
                        Analyst decision: {dec.decision} ({dec.actor})
                      </div>
                    )}
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <button
                      type="button"
                      disabled={savingId === step.step_id}
                      onClick={() => handleDecision(step.step_id, 'accepted')}
                      className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-300"
                    >
                      <Check className="inline h-2.5 w-2.5" /> Accept
                    </button>
                    <button
                      type="button"
                      disabled={savingId === step.step_id}
                      onClick={() => handleDecision(step.step_id, 'challenged')}
                      className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-300"
                    >
                      Challenge
                    </button>
                    <button
                      type="button"
                      disabled={savingId === step.step_id}
                      onClick={() => handleDecision(step.step_id, 'rejected')}
                      className="rounded border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-[10px] text-rose-300"
                    >
                      <X className="inline h-2.5 w-2.5" /> Reject
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
