import { useMemo, useState } from 'react';
import { Brain, Plus, Search, Trash2 } from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import { cleanupMemoryApi, compactMemoryApi, deduplicateMemoryApi } from '@/services/platform.service';
import { DemoNotice, PageTitle } from '@/components/platform/PlatformBadges';
import StructuredKnowledgePanel from '@/components/platform/StructuredKnowledgePanel';

const KnowledgeMemoryPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { memoryRecords, addMemoryRecord, syncFromApi } = usePlatformStore();
  const [lifecycleMsg, setLifecycleMsg] = useState(null);
  const [lifecycleErr, setLifecycleErr] = useState(null);
  const [lifecycleBusy, setLifecycleBusy] = useState(false);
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

      {demoMode && <DemoNotice />}

      {!demoMode && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-4 py-2.5 text-xs">
          <span className="text-[var(--soc-muted)]">
            Memory lifecycle (pinned records are always preserved):
          </span>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={lifecycleBusy}
              className="pn-btn-secondary"
              onClick={async () => {
                setLifecycleBusy(true);
                setLifecycleErr(null);
                try {
                  const res = await deduplicateMemoryApi();
                  const data = res?.data?.data ?? res?.data ?? res ?? {};
                  setLifecycleMsg(`Duplicate scan complete: ${data.group_count ?? 0} duplicate group(s) found.`);
                } catch (err) {
                  setLifecycleErr(err?.response?.data?.detail || 'Duplicate scan unavailable.');
                } finally {
                  setLifecycleBusy(false);
                }
              }}
            >
              Find Duplicates
            </button>
            <button
              type="button"
              disabled={lifecycleBusy}
              className="pn-btn-secondary"
              onClick={async () => {
                const candidateIds = filtered.map((m) => m.id).filter(Boolean).slice(0, 20);
                if (candidateIds.length < 2) {
                  setLifecycleErr('Compaction requires at least 2 visible memory records.');
                  setLifecycleMsg(null);
                  return;
                }
                if (
                  !window.confirm(
                    `Compact ${candidateIds.length} visible memory record(s) into one provenance-preserving summary? Original records will be kept.`
                  )
                ) {
                  return;
                }
                setLifecycleBusy(true);
                setLifecycleErr(null);
                try {
                  const res = await compactMemoryApi({
                    title: `Compacted Summary (${candidateIds.length} records)`,
                    memory_ids: candidateIds,
                    delete_sources: false,
                  });
                  const data = res?.data?.data ?? res?.data ?? res ?? {};
                  setLifecycleMsg(
                    `Compacted ${(data.source_ids || candidateIds).length} record(s) into summary ${data.compacted_id || ''} (originals preserved).`
                  );
                  if (typeof syncFromApi === 'function') {
                    await syncFromApi();
                  }
                } catch (err) {
                  setLifecycleErr(err?.response?.data?.detail || 'Memory compaction failed or is unavailable.');
                } finally {
                  setLifecycleBusy(false);
                }
              }}
            >
              Compact Visible ({filtered.length})
            </button>
            <button
              type="button"
              disabled={lifecycleBusy}
              className="pn-btn-secondary"
              onClick={async () => {
                setLifecycleBusy(true);
                setLifecycleErr(null);
                try {
                  const res = await cleanupMemoryApi({ max_age_days: 90, dry_run: true });
                  const data = res?.data?.data ?? res?.data ?? res ?? {};
                  setLifecycleMsg(`Cleanup preview (90d TTL): ${data.eligible_count ?? 0} unpinned record(s) eligible.`);
                } catch (err) {
                  setLifecycleErr(err?.response?.data?.detail || 'Cleanup preview unavailable.');
                } finally {
                  setLifecycleBusy(false);
                }
              }}
            >
              Preview Cleanup (90d)
            </button>
            <button
              type="button"
              disabled={lifecycleBusy}
              className="pn-btn-secondary"
              onClick={async () => {
                if (!window.confirm('Purge unpinned memory records older than 90 days?')) return;
                setLifecycleBusy(true);
                setLifecycleErr(null);
                try {
                  const res = await cleanupMemoryApi({ max_age_days: 90, dry_run: false });
                  const data = res?.data?.data ?? res?.data ?? res ?? {};
                  setLifecycleMsg(`Cleanup complete: purged ${data.deleted_count ?? 0} expired unpinned record(s).`);
                } catch (err) {
                  setLifecycleErr(err?.response?.data?.detail || 'Cleanup failed.');
                } finally {
                  setLifecycleBusy(false);
                }
              }}
            >
              <Trash2 size={12} /> Purge Expired
            </button>
          </div>
        </div>
      )}
      {lifecycleMsg && (
        <div className="rounded-lg border border-teal-500/30 bg-teal-500/10 px-4 py-2 text-xs text-teal-400">
          {lifecycleMsg}
        </div>
      )}
      {lifecycleErr && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2 text-xs text-[var(--soc-sev-critical)]">
          {lifecycleErr}
        </div>
      )}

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

      {!demoMode && <StructuredKnowledgePanel />}
    </div>
  );
};

export default KnowledgeMemoryPage;
