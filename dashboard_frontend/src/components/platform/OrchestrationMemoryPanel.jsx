import { useCallback, useEffect, useState } from 'react';
import { History, Layers } from 'lucide-react';
import { fetchV15IntelligenceMemoryApi, fetchV15OrchestrationApi } from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const TIER_STYLE = {
  p1: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  p2: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  p3: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  p4: 'border-slate-500/30 bg-slate-500/10 text-slate-300',
};

export default function OrchestrationMemoryPanel({ reportId, onSelectReport }) {
  const [orch, setOrch] = useState(null);
  const [memory, setMemory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [oRes, mRes] = await Promise.all([
        fetchV15OrchestrationApi({ limit: 10 }),
        reportId ? fetchV15IntelligenceMemoryApi(reportId, { limit: 5 }) : Promise.resolve(null),
      ]);
      setOrch(unwrap(oRes));
      setMemory(mRes ? (Array.isArray(unwrap(mRes).items) ? unwrap(mRes).items : []) : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load orchestration queue or memory.');
    } finally {
      setLoading(false);
    }
  }, [reportId]);

  useEffect(() => {
    load();
  }, [load]);

  const queue = Array.isArray(orch?.prioritized_queue) ? orch.prioritized_queue : [];
  const dist = orch?.lifecycle_distribution || {};

  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 text-xs">
      <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
            <Layers className="h-3.5 w-3.5 text-[var(--soc-teal)]" aria-hidden="true" />
            Prioritized Investigation Queue ({queue.length})
          </div>
          <span className="soc-mono text-[10px] text-[var(--soc-faint)]">
            open:{dist.open ?? 0} · inv:{dist.investigating ?? 0} · rev:{dist.reviewed ?? 0} · cls:{dist.closed ?? 0}
          </span>
        </div>
        {error ? (
          <div role="alert" className="rounded border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-[11px] text-rose-300">
            {error}
          </div>
        ) : loading ? (
          <div className="text-[11px] text-[var(--soc-muted)]">Loading prioritized queue…</div>
        ) : queue.length === 0 ? (
          <div className="text-[11px] text-[var(--soc-faint)]">No investigations in queue yet.</div>
        ) : (
          <ul className="space-y-1.5">
            {queue.slice(0, 5).map((item) => (
              <li key={item.report_id} className="rounded border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5">
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectReport?.(item.report_id)}
                    className="soc-mono text-[11px] text-[var(--soc-text)] hover:underline"
                  >
                    {item.report_id}
                  </button>
                  <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${TIER_STYLE[item.priority_tier] || TIER_STYLE.p4}`}>
                    {item.priority_tier} ({item.priority_score})
                  </span>
                </div>
                <div className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                  {item.severity} · {item.outcome} · {item.lifecycle_state}
                  {item.owner ? ` · owner:${item.owner}` : ''}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3 space-y-2">
        <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
          <History className="h-3.5 w-3.5 text-[var(--soc-teal)]" aria-hidden="true" />
          Historical Intelligence Memory ({memory.length})
        </div>
        <p className="text-[10px] text-[var(--soc-faint)]">
          Prior tenant-scoped matches only — never treated as current facts.
        </p>
        {loading ? (
          <div className="text-[11px] text-[var(--soc-muted)]">Loading memory matches…</div>
        ) : memory.length === 0 ? (
          <div className="text-[11px] text-[var(--soc-faint)]">No matching prior reports found for this tenant.</div>
        ) : (
          <ul className="space-y-1.5">
            {memory.map((m) => (
              <li key={m.report_id} className="rounded border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5">
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectReport?.(m.report_id)}
                    className="soc-mono text-[11px] text-[var(--soc-text)] hover:underline"
                  >
                    {m.report_id}
                  </button>
                  <span className="rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-300">
                    historical_only
                  </span>
                </div>
                <div className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                  {m.historical_severity} · {m.historical_outcome}
                  {(m.shared_sources || []).length > 0 ? ` · shared: ${m.shared_sources.join(', ')}` : ''}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
