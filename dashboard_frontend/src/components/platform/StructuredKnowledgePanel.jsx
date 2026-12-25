import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, BookOpen, Plus, RefreshCw } from 'lucide-react';
import {
  createKnowledgeApi,
  fetchKnowledgeApi,
  fetchKnowledgeConflictsApi,
  supersedeKnowledgeApi,
} from '@/services/platform.service';

const TYPES = [
  'all',
  'verified_fact',
  'hypothesis',
  'observation',
  'lesson_learned',
  'investigation_summary',
  'recommendation',
  'policy_rule',
  'historical_decision',
  'superseded',
];

export default function StructuredKnowledgePanel() {
  const [items, setItems] = useState([]);
  const [conflicts, setConflicts] = useState([]);
  const [query, setQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [includeSuperseded, setIncludeSuperseded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [form, setForm] = useState({
    title: '',
    content: '',
    knowledge_type: 'observation',
    subject_key: '',
    evidence_refs: '',
    confidence: '0.7',
  });

  const loadKnowledge = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = { include_superseded: includeSuperseded };
      if (query.trim()) params.q = query.trim();
      if (typeFilter !== 'all') params.knowledge_type = typeFilter;
      const [kRes, cRes] = await Promise.all([
        fetchKnowledgeApi(params),
        fetchKnowledgeConflictsApi(),
      ]);
      const kData = kRes?.data?.data ?? kRes?.data ?? kRes ?? {};
      const cData = cRes?.data?.data ?? cRes?.data ?? cRes ?? {};
      setItems(Array.isArray(kData.items) ? kData.items : []);
      setConflicts(Array.isArray(cData.items) ? cData.items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Structured knowledge API unavailable.');
    } finally {
      setLoading(false);
    }
  }, [includeSuperseded, query, typeFilter]);

  useEffect(() => {
    loadKnowledge();
  }, [loadKnowledge]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError('');
    setFeedback('');
    try {
      await createKnowledgeApi({
        title: form.title.trim(),
        content: form.content.trim(),
        knowledge_type: form.knowledge_type,
        subject_key: form.subject_key.trim(),
        confidence: Number(form.confidence),
        evidence_refs: form.evidence_refs.split(',').map((s) => s.trim()).filter(Boolean),
      });
      setForm({ title: '', content: '', knowledge_type: 'observation', subject_key: '', evidence_refs: '', confidence: '0.7' });
      setFeedback('Structured knowledge record saved.');
      await loadKnowledge();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to save knowledge record.');
    }
  };

  const handleSupersede = async (item) => {
    const nextContent = window.prompt(`New version content for "${item.title}":`, item.content);
    if (!nextContent || !nextContent.trim()) return;
    setError('');
    setFeedback('');
    try {
      await supersedeKnowledgeApi(item.knowledge_id, {
        title: `${item.title} (v${(item.version || 1) + 1})`,
        content: nextContent.trim(),
      });
      setFeedback(`Superseded ${item.knowledge_id} while preserving version history.`);
      await loadKnowledge();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Supersession failed.');
    }
  };

  return (
    <section className="space-y-4 rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <BookOpen size={16} className="text-[var(--soc-teal)]" />
            <h2 className="text-base font-semibold text-[var(--soc-text)]">Structured Knowledge & Versioning</h2>
          </div>
          <p className="mt-0.5 text-xs text-[var(--soc-muted)]">
            Hybrid keyword/tag/recency/confidence/provenance retrieval (no external vector DB required). Facts and hypotheses remain separate.
          </p>
        </div>
        <button type="button" onClick={loadKnowledge} disabled={loading} className="pn-btn-secondary inline-flex items-center gap-1.5 text-xs">
          <RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> Refresh Knowledge
        </button>
      </div>

      {conflicts.length > 0 && (
        <div role="alert" className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          <div className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle size={14} />
            {conflicts.length} potential knowledge contradiction(s) detected
          </div>
          <ul className="mt-1 space-y-0.5 text-[11px]">
            {conflicts.slice(0, 3).map((c, idx) => (
              <li key={`${c.subject_key}-${idx}`}>
                Subject <span className="font-mono">{c.subject_key}</span>: {c.record_a?.title} vs {c.record_b?.title} ({c.reason})
              </li>
            ))}
          </ul>
        </div>
      )}

      {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{error}</div>}
      {feedback && <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">{feedback}</div>}

      <div className="flex flex-wrap items-center gap-2">
        <input
          type="text"
          placeholder="Search structured knowledge..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-1.5 text-xs text-[var(--soc-text)]"
        />
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
        >
          {TYPES.map((t) => (
            <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>
          ))}
        </select>
        <label className="inline-flex items-center gap-1.5 text-xs text-[var(--soc-muted)]">
          <input
            type="checkbox"
            checked={includeSuperseded}
            onChange={(e) => setIncludeSuperseded(e.target.checked)}
          />
          Show superseded history
        </label>
      </div>

      <form onSubmit={handleCreate} className="grid grid-cols-1 gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 md:grid-cols-3">
        <input
          type="text"
          required
          placeholder="Knowledge title"
          value={form.title}
          onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
          className="rounded border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
        />
        <select
          value={form.knowledge_type}
          onChange={(e) => setForm((f) => ({ ...f, knowledge_type: e.target.value }))}
          className="rounded border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
        >
          {TYPES.filter((t) => t !== 'all' && t !== 'superseded').map((t) => (
            <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Subject key (for conflict detection)"
          value={form.subject_key}
          onChange={(e) => setForm((f) => ({ ...f, subject_key: e.target.value }))}
          className="rounded border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
        />
        <input
          type="text"
          required
          placeholder="Content (facts stay distinct from hypotheses)"
          value={form.content}
          onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
          className="md:col-span-2 rounded border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
        />
        <button type="submit" className="pn-btn-primary inline-flex items-center justify-center gap-1 text-xs">
          <Plus size={13} /> Save Knowledge
        </button>
      </form>

      {items.length === 0 ? (
        <p className="py-3 text-center text-xs text-[var(--soc-faint)]">No structured knowledge records match the current filter.</p>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {items.map((item) => (
            <article key={item.knowledge_id} className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-xs font-semibold text-[var(--soc-text)]">{item.title}</h3>
                  <p className="font-mono text-[10px] text-[var(--soc-faint)]">
                    {item.knowledge_id} · v{item.version} · {item.provenance}
                  </p>
                </div>
                <div className="flex flex-wrap gap-1">
                  <span className="rounded border border-[var(--soc-line)] px-1.5 py-0.5 text-[10px] text-[var(--soc-muted)]">
                    {item.knowledge_type}
                  </span>
                  <span className={`rounded border px-1.5 py-0.5 text-[10px] ${
                    item.verification_status === 'verified'
                      ? 'border-emerald-500/30 text-emerald-300'
                      : item.lifecycle_state === 'superseded'
                        ? 'border-amber-500/30 text-amber-300'
                        : 'border-sky-500/30 text-sky-300'
                  }`}>
                    {item.verification_status}
                  </span>
                </div>
              </div>
              <p className="mt-2 text-xs text-[var(--soc-muted)]">{item.content}</p>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--soc-line)] pt-2 text-[10px] text-[var(--soc-faint)]">
                <span>
                  Confidence: {Math.round((item.effective_confidence ?? item.confidence) * 100)}%
                  {item.investigation_id ? ` · Inv: ${item.investigation_id}` : ''}
                </span>
                {item.lifecycle_state !== 'superseded' && (
                  <button
                    type="button"
                    onClick={() => handleSupersede(item)}
                    className="rounded border border-[var(--soc-line)] px-2 py-0.5 text-[10px] text-[var(--soc-text)] hover:bg-[var(--pn-subtle-fill-hover)]"
                  >
                    Supersede
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
