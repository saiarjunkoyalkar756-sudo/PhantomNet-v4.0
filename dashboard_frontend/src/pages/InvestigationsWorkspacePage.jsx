import { useCallback, useEffect, useState } from 'react';
import { FileSearch, Plus, RefreshCw, ShieldAlert, CheckCircle2, Sparkles } from 'lucide-react';
import UnifiedInvestigationHub from '../components/platform/UnifiedInvestigationHub';
import {
  addInvestigationEntryApi,
  createInvestigationApi,
  fetchInvestigationDetailApi,
  fetchInvestigationsApi,
  transitionInvestigationStatusApi,
} from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const badgeClass = (value) => {
  const v = String(value || '').toLowerCase();
  if (v === 'open' || v === 'in_review') return 'border-sky-500/30 bg-sky-500/10 text-sky-300';
  if (v === 'awaiting_approval' || v === 'medium' || v === 'high') return 'border-amber-500/30 bg-amber-500/10 text-amber-300';
  if (v === 'critical') return 'border-rose-500/30 bg-rose-500/10 text-rose-300';
  if (v === 'closed') return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
  return 'border-slate-500/30 bg-slate-500/10 text-slate-300';
};

export default function InvestigationsWorkspacePage() {
  const [items, setItems] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  const [createForm, setCreateForm] = useState({ title: '', summary: '', severity: 'medium', evidence_refs: '' });
  const [entryForm, setEntryForm] = useState({
    kind: 'verified_fact',
    statement: '',
    confidence: '0.8',
    uncertainty: '',
    evidence_refs: '',
  });

  const loadList = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchInvestigationsApi();
      const data = unwrap(res);
      setItems(Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load investigations.');
    } finally {
      setLoading(false);
    }
  }, []);

  const openDetail = useCallback(async (invId) => {
    setError('');
    try {
      const res = await fetchInvestigationDetailApi(invId);
      setSelected(unwrap(res));
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load investigation detail.');
    }
  }, []);

  useEffect(() => {
    loadList();
  }, [loadList]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError('');
    setFeedback('');
    try {
      const res = await createInvestigationApi({
        title: createForm.title.trim(),
        summary: createForm.summary.trim(),
        severity: createForm.severity,
        evidence_refs: createForm.evidence_refs.split(',').map((s) => s.trim()).filter(Boolean),
      });
      const created = unwrap(res);
      setCreateForm({ title: '', summary: '', severity: 'medium', evidence_refs: '' });
      setFeedback(`Opened investigation ${created.investigation_id}.`);
      await loadList();
      if (created.investigation_id) await openDetail(created.investigation_id);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Could not create investigation.');
    }
  };

  const handleAddEntry = async (e) => {
    e.preventDefault();
    if (!selected) return;
    setError('');
    setFeedback('');
    try {
      await addInvestigationEntryApi(selected.investigation_id, {
        kind: entryForm.kind,
        statement: entryForm.statement.trim(),
        confidence: Number(entryForm.confidence),
        uncertainty: entryForm.uncertainty.trim(),
        evidence_refs: entryForm.evidence_refs.split(',').map((s) => s.trim()).filter(Boolean),
      });
      setEntryForm((f) => ({ ...f, statement: '', uncertainty: '', evidence_refs: '' }));
      setFeedback('Investigation entry recorded.');
      await openDetail(selected.investigation_id);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Could not add entry.');
    }
  };

  const handleStatus = async (newStatus) => {
    if (!selected) return;
    setError('');
    setFeedback('');
    try {
      await transitionInvestigationStatusApi(selected.investigation_id, { status: newStatus });
      setFeedback(`Status updated to ${newStatus}.`);
      await loadList();
      await openDetail(selected.investigation_id);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Status transition failed.');
    }
  };

  return (
    <div className="space-y-6 p-4 md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <FileSearch className="h-5 w-5 text-[var(--soc-teal)]" />
            <h1 className="text-xl font-semibold text-[var(--soc-text)]">Investigation Workspace</h1>
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
              Evidence-First · Simulation-Only
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Structured investigations separating verified facts from AI hypotheses, uncertainty, evidence references, and audit timelines.
          </p>
        </div>
        <button
          type="button"
          onClick={loadList}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-3 py-1.5 text-xs font-medium text-[var(--soc-text)] hover:bg-[var(--pn-subtle-fill-hover)] disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-200">
          {error}
        </div>
      )}
      {feedback && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-200">
          {feedback}
        </div>
      )}

      <UnifiedInvestigationHub />

      <form onSubmit={handleCreate} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
          <Plus className="h-4 w-4 text-[var(--soc-teal)]" />
          Open Investigation
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <input
            type="text"
            required
            placeholder="Investigation title"
            value={createForm.title}
            onChange={(e) => setCreateForm((f) => ({ ...f, title: e.target.value }))}
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
          />
          <select
            value={createForm.severity}
            onChange={(e) => setCreateForm((f) => ({ ...f, severity: e.target.value }))}
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
          <input
            type="text"
            placeholder="Evidence IDs (comma-separated)"
            value={createForm.evidence_refs}
            onChange={(e) => setCreateForm((f) => ({ ...f, evidence_refs: e.target.value }))}
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
          />
          <textarea
            placeholder="Summary of synthetic observation"
            value={createForm.summary}
            onChange={(e) => setCreateForm((f) => ({ ...f, summary: e.target.value }))}
            rows={2}
            className="md:col-span-3 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs text-[var(--soc-text)]"
          />
        </div>
        <button
          type="submit"
          className="mt-3 rounded-lg bg-[var(--soc-teal)] px-4 py-1.5 text-xs font-medium text-slate-950"
        >
          Create Investigation
        </button>
      </form>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
          <h2 className="mb-3 text-sm font-semibold text-[var(--soc-text)]">Cases ({items.length})</h2>
          {items.length === 0 ? (
            <p className="text-xs text-[var(--soc-muted)]">No investigations recorded yet for this tenant.</p>
          ) : (
            <div className="space-y-2">
              {items.map((inv) => (
                <button
                  key={inv.investigation_id}
                  type="button"
                  onClick={() => openDetail(inv.investigation_id)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    selected?.investigation_id === inv.investigation_id
                      ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)]'
                      : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] hover:bg-[var(--pn-subtle-fill-hover)]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-[var(--soc-text)]">{inv.title}</span>
                    <span className={`rounded-full border px-1.5 py-0.5 text-[10px] ${badgeClass(inv.status)}`}>
                      {inv.status}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-[11px] text-[var(--soc-faint)]">
                    <span className="font-mono">{inv.investigation_id}</span>
                    <span className={`rounded border px-1 text-[10px] ${badgeClass(inv.severity)}`}>{inv.severity}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-4 lg:col-span-2">
          {!selected ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-6 text-center text-sm text-[var(--soc-muted)]">
              Select an investigation to inspect verified facts, AI hypotheses, evidence references, and audit timeline.
            </div>
          ) : (
            <>
              <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-[var(--soc-text)]">{selected.title}</h2>
                    <p className="mt-0.5 font-mono text-[11px] text-[var(--soc-faint)]">
                      {selected.investigation_id} · Trace: {selected.trace_id}
                    </p>
                    <p className="mt-2 text-xs text-[var(--soc-muted)]">{selected.summary}</p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {['in_review', 'awaiting_approval', 'closed'].map((st) => (
                      <button
                        key={st}
                        type="button"
                        onClick={() => handleStatus(st)}
                        className="rounded border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2 py-1 text-[11px] text-[var(--soc-text)] hover:bg-[var(--pn-subtle-fill-hover)]"
                      >
                        Mark {st.replace('_', ' ')}
                      </button>
                    ))}
                  </div>
                </div>
                {selected.evidence_refs?.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {selected.evidence_refs.map((ref) => (
                      <span
                        key={ref}
                        className="rounded border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2 py-0.5 font-mono text-[10px] text-[var(--soc-muted)]"
                      >
                        {ref}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="rounded-xl border border-emerald-500/25 bg-[var(--soc-card)] p-4">
                  <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                    <CheckCircle2 className="h-4 w-4" />
                    Verified Facts ({selected.verified_facts?.length || 0})
                  </div>
                  {(selected.verified_facts || []).length === 0 ? (
                    <p className="text-xs text-[var(--soc-faint)]">No verified facts recorded yet.</p>
                  ) : (
                    <ul className="space-y-2 text-xs text-[var(--soc-muted)]">
                      {selected.verified_facts.map((f) => (
                        <li key={f.entry_id} className="rounded border border-[var(--soc-line)] p-2">
                          <div className="text-[var(--soc-text)]">{f.statement}</div>
                          <div className="mt-1 text-[10px] text-[var(--soc-faint)]">
                            Confidence: {Math.round(f.confidence * 100)}% · Source: {f.provenance}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-xl border border-amber-500/25 bg-[var(--soc-card)] p-4">
                  <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                    <Sparkles className="h-4 w-4" />
                    AI Hypotheses ({selected.ai_hypotheses?.length || 0})
                  </div>
                  {(selected.ai_hypotheses || []).length === 0 ? (
                    <p className="text-xs text-[var(--soc-faint)]">No hypotheses recorded yet.</p>
                  ) : (
                    <ul className="space-y-2 text-xs text-[var(--soc-muted)]">
                      {selected.ai_hypotheses.map((h) => (
                        <li key={h.entry_id} className="rounded border border-[var(--soc-line)] p-2">
                          <div className="text-[var(--soc-text)]">{h.statement}</div>
                          <div className="mt-1 text-[10px] text-[var(--soc-faint)]">
                            Confidence: {Math.round(h.confidence * 100)}% · Uncertainty: {h.uncertainty || 'unspecified'}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <form onSubmit={handleAddEntry} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
                <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[var(--soc-text)]">
                  <ShieldAlert className="h-4 w-4 text-[var(--soc-teal)]" />
                  Record Fact or Hypothesis
                </div>
                <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                  <select
                    value={entryForm.kind}
                    onChange={(e) => setEntryForm((f) => ({ ...f, kind: e.target.value }))}
                    className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                  >
                    <option value="verified_fact">Verified Fact</option>
                    <option value="ai_hypothesis">AI Hypothesis</option>
                  </select>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.05"
                    value={entryForm.confidence}
                    onChange={(e) => setEntryForm((f) => ({ ...f, confidence: e.target.value }))}
                    className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                  />
                  <input
                    type="text"
                    placeholder="Evidence refs (comma-separated)"
                    value={entryForm.evidence_refs}
                    onChange={(e) => setEntryForm((f) => ({ ...f, evidence_refs: e.target.value }))}
                    className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                  />
                  <input
                    type="text"
                    required
                    placeholder="Statement"
                    value={entryForm.statement}
                    onChange={(e) => setEntryForm((f) => ({ ...f, statement: e.target.value }))}
                    className="md:col-span-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                  />
                  <input
                    type="text"
                    placeholder="Uncertainty note"
                    value={entryForm.uncertainty}
                    onChange={(e) => setEntryForm((f) => ({ ...f, uncertainty: e.target.value }))}
                    className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
                  />
                </div>
                <button
                  type="submit"
                  className="mt-2 rounded-lg bg-[var(--soc-teal)] px-3 py-1.5 text-xs font-medium text-slate-950"
                >
                  Add Entry
                </button>
              </form>

              <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
                <h3 className="mb-2 text-xs font-semibold text-[var(--soc-text)]">
                  Audit Timeline ({selected.timeline?.length || 0})
                </h3>
                {(selected.timeline || []).length === 0 ? (
                  <p className="text-xs text-[var(--soc-faint)]">No matching execution events yet.</p>
                ) : (
                  <ul className="space-y-1.5 text-xs">
                    {selected.timeline.map((ev) => (
                      <li key={ev.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--soc-line)] pb-1.5">
                        <span className="font-mono text-[11px] text-[var(--soc-teal)]">{ev.action}</span>
                        <span className="flex-1 text-[var(--soc-muted)]">{ev.message}</span>
                        <span className="text-[10px] text-[var(--soc-faint)]">{ev.actor}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
