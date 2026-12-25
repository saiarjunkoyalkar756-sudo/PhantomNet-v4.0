import { useCallback, useEffect, useState } from 'react';
import { GitCommitHorizontal, History } from 'lucide-react';
import { fetchV13LifecycleApi, transitionV13LifecycleApi } from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const OUTCOMES = [
  { value: '', label: 'Select outcome…' },
  { value: 'confirmed', label: 'Confirmed' },
  { value: 'disputed', label: 'Disputed' },
  { value: 'inconclusive', label: 'Inconclusive' },
  { value: 'false_positive', label: 'False Positive' },
];

const STATE_BADGE = {
  open: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
  investigating: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  reviewed: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  closed: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
};

export default function ReportLifecyclePanel({ reportId }) {
  const [state, setState] = useState(null);
  const [toState, setToState] = useState('');
  const [outcome, setOutcome] = useState('');
  const [owner, setOwner] = useState('');
  const [reason, setReason] = useState('');
  const [closureSummary, setClosureSummary] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!reportId) {
      setState(null);
      return;
    }
    setError('');
    try {
      const res = await fetchV13LifecycleApi(reportId);
      const data = unwrap(res);
      setState(data);
      const next = Array.isArray(data.allowed_next_states) ? data.allowed_next_states : [];
      setToState((prev) => (prev && next.includes(prev) ? prev : next[0] || ''));
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load lifecycle state.');
    }
  }, [reportId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleTransition = async (e) => {
    e.preventDefault();
    if (!reportId || !toState || !reason.trim() || saving) return;
    setSaving(true);
    setError('');
    try {
      const res = await transitionV13LifecycleApi(reportId, {
        to_state: toState,
        reason: reason.trim(),
        review_outcome: outcome || undefined,
        owner: owner.trim() || undefined,
        closure_summary: closureSummary.trim() || undefined,
      });
      const updated = unwrap(res);
      setState(updated);
      const next = Array.isArray(updated.allowed_next_states) ? updated.allowed_next_states : [];
      setToState(next[0] || '');
      setReason('');
      setClosureSummary('');
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Lifecycle transition rejected.');
    } finally {
      setSaving(false);
    }
  };

  if (!reportId) return null;
  const curState = state?.current_state || 'open';
  const nextStates = Array.isArray(state?.allowed_next_states) ? state.allowed_next_states : [];
  const history = Array.isArray(state?.history) ? state.history : [];

  return (
    <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3.5 space-y-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-semibold text-[var(--soc-text)]">
          <History className="h-3.5 w-3.5 text-[var(--soc-teal)]" aria-hidden="true" />
          Investigation Lifecycle &amp; Decision History
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[10px]">
          <span className={`rounded-full border px-2 py-0.5 font-semibold uppercase ${STATE_BADGE[curState] || STATE_BADGE.open}`}>
            {curState}
          </span>
          {state?.current_outcome && (
            <span className="rounded border border-[var(--soc-line)] px-1.5 py-0.5 text-[var(--soc-muted)]">
              outcome: {state.current_outcome}
            </span>
          )}
          {state?.current_owner && (
            <span className="text-[var(--soc-faint)]">owner: {state.current_owner}</span>
          )}
          <span className="text-[var(--soc-faint)]">rev {state?.revision_count ?? 0}</span>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-300">
          {error}
        </div>
      )}

      {nextStates.length > 0 && (
        <form onSubmit={handleTransition} className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <select
            aria-label="Next lifecycle state"
            value={toState}
            onChange={(e) => setToState(e.target.value)}
            className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2 text-xs text-[var(--soc-text)]"
          >
            {nextStates.map((st) => (
              <option key={st} value={st}>Move to: {st}</option>
            ))}
          </select>
          <select
            aria-label="Lifecycle review outcome"
            value={outcome}
            onChange={(e) => setOutcome(e.target.value)}
            className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2 text-xs text-[var(--soc-text)]"
          >
            {OUTCOMES.map((o) => (
              <option key={o.value || 'none'} value={o.value}>{o.label}</option>
            ))}
          </select>
          <input
            type="text"
            aria-label="Review owner"
            value={owner}
            onChange={(e) => setOwner(e.target.value)}
            placeholder="Owner (optional handoff)"
            className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 text-xs text-[var(--soc-text)]"
          />
          <input
            type="text"
            aria-label="Decision reason"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Reason (required)"
            className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 text-xs text-[var(--soc-text)]"
          />
          {toState === 'closed' && (
            <input
              type="text"
              aria-label="Closure summary"
              value={closureSummary}
              onChange={(e) => setClosureSummary(e.target.value)}
              placeholder="Evidence-linked closure summary (required)"
              className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 text-xs text-[var(--soc-text)] sm:col-span-2 lg:col-span-3"
            />
          )}
          <button
            type="submit"
            disabled={saving || !reason.trim()}
            className="pn-btn-primary h-8 px-3 text-xs"
          >
            <GitCommitHorizontal size={13} />
            Record Decision
          </button>
        </form>
      )}

      {history.length === 0 ? (
        <p className="text-[11px] text-[var(--soc-faint)]">No lifecycle transitions recorded yet (implicit state: open).</p>
      ) : (
        <ul className="space-y-1.5">
          {history.map((h) => (
            <li key={h.decision_id} className="rounded border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[var(--soc-faint)]">
                <span className="font-semibold text-[var(--soc-teal)]">
                  #{h.seq} {h.from_state} → {h.to_state}
                  {h.is_reopen ? ' (REOPEN)' : ''}
                  {h.review_outcome ? ` · ${h.review_outcome}` : ''}
                </span>
                <span>{h.actor}{h.owner ? ` → owner:${h.owner}` : ''} · {h.created_at}</span>
              </div>
              <p className="mt-0.5 text-[var(--soc-muted)]">{h.reason}</p>
              {h.closure_summary && (
                <p className="mt-0.5 text-[11px] text-[var(--soc-faint)]">Closure: {h.closure_summary}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
