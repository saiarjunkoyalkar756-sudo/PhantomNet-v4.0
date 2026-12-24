import { useMemo, useState } from 'react';
import { Brain, Plus, Search } from 'lucide-react';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle } from '@/components/platform/PlatformBadges';

const KnowledgeMemoryPage = () => {
  const { memoryRecords, addMemoryRecord } = usePlatformStore();
  const [query, setQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [showForm, setShowForm] = useState(false);
  const [title, setTitle] = useState('');
  const [type, setType] = useState('semantic');
  const [content, setContent] = useState('');
  const [tags, setTags] = useState('');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return memoryRecords.filter((m) => {
      if (typeFilter !== 'all' && m.type !== typeFilter) return false;
      if (!q) return true;
      return (
        m.title.toLowerCase().includes(q) ||
        m.content.toLowerCase().includes(q) ||
        m.tags.some((t) => t.toLowerCase().includes(q))
      );
    });
  }, [memoryRecords, query, typeFilter]);

  const handleCreate = (e) => {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;
    addMemoryRecord({ title, type, content, tags });
    setTitle('');
    setContent('');
    setTags('');
    setShowForm(false);
  };

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Knowledge & Memory"
        title="Persistent Memory Records"
        description="Semantic, episodic, and procedural records ranked by hybrid keyword, recency, decayed confidence, and provenance (PostgreSQL-backed)."
        actions={
          <button type="button" onClick={() => setShowForm((v) => !v)} className="pn-btn-primary">
            <Plus size={14} /> Add Memory
          </button>
        }
      />

      <DemoNotice />

      {showForm && (
        <form onSubmit={handleCreate} className="soc-card space-y-3 p-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Memory title"
              className="pn-input sm:col-span-2"
            />
            <select value={type} onChange={(e) => setType(e.target.value)} className="pn-input">
              <option value="semantic">Semantic</option>
              <option value="episodic">Episodic</option>
              <option value="procedural">Procedural</option>
            </select>
          </div>
          <textarea
            rows={3}
            required
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Record durable fact, decision, or learned pattern..."
            className="pn-input"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <input
              type="text"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              placeholder="Tags (comma-separated)"
              className="pn-input max-w-xs"
            />
            <div className="flex gap-2">
              <button type="button" onClick={() => setShowForm(false)} className="pn-btn-secondary">
                Cancel
              </button>
              <button type="submit" className="pn-btn-primary">
                Save Record
              </button>
            </div>
          </div>
        </form>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative max-w-sm flex-1">
          <Search
            size={14}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--soc-faint)]"
          />
          <input
            id="memory-search"
            name="memory-search"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search memory records or tags..."
            className="pn-input pn-input-search"
          />
        </div>
        <div className="flex gap-1.5">
          {['all', 'semantic', 'episodic', 'procedural'].map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTypeFilter(t)}
              className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium capitalize transition ${
                typeFilter === t
                  ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {filtered.map((rec) => (
          <article key={rec.id} className="soc-card p-5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2">
                <Brain size={15} className="text-[var(--soc-teal)]" />
                <h2 className="text-sm font-semibold text-[var(--soc-text)]">{rec.title}</h2>
              </div>
              <span className="rounded-md border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-[var(--soc-muted)]">
                {rec.type}
              </span>
            </div>
            <p className="mt-2.5 text-[13px] leading-relaxed text-[var(--soc-muted)]">
              {rec.content}
            </p>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--soc-line)] pt-3">
              <div className="flex flex-wrap gap-1.5">
                {rec.tags.map((tag) => (
                  <span
                    key={tag}
                    className="rounded border border-[var(--soc-line)] px-1.5 py-0.5 text-[10px] text-[var(--soc-faint)]"
                  >
                    #{tag}
                  </span>
                ))}
              </div>
              <span className="soc-mono text-[10px] text-[var(--soc-faint)]">
                {rec.epistemic_kind || rec.epistemicKind || (rec.type === 'semantic' ? 'fact' : 'summary')} · {rec.source} · {Math.round((rec.effective_confidence ?? rec.confidence) * 100)}% · {rec.updatedAt}
              </span>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
};

export default KnowledgeMemoryPage;
