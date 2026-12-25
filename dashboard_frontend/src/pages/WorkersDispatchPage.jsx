import { useCallback, useEffect, useState } from 'react';
import { Cpu, RefreshCw } from 'lucide-react';
import { fetchRuntimeDispatchOverviewApi } from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

export default function WorkersDispatchPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchRuntimeDispatchOverviewApi();
      setData(unwrap(res));
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load worker dispatch overview.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const counts = data?.task_status_counts || {};
  const leases = Array.isArray(data?.active_leases) ? data.active_leases : [];

  return (
    <div className="space-y-6 p-4 md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-[var(--soc-teal)]" />
            <h1 className="text-xl font-semibold text-[var(--soc-text)]">Workers & Dispatch</h1>
            <span className="rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-300">
              {data?.semantics || 'at_least_once_idempotent'}
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            PostgreSQL-backed worker leases and task queue summary. No process-local state is required for correctness.
          </p>
        </div>
        <button type="button" onClick={load} disabled={loading} className="pn-btn-secondary inline-flex items-center gap-1.5 text-xs">
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-sm text-rose-200">{error}</div>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
          <p className="text-xs text-[var(--soc-faint)]">Active Worker Leases</p>
          <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{data?.active_worker_count ?? 0}</p>
        </div>
        {Object.entries(counts).map(([status, count]) => (
          <div key={status} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
            <p className="text-xs capitalize text-[var(--soc-faint)]">{status}</p>
            <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{count}</p>
          </div>
        ))}
      </div>

      <section className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-card)] p-4">
        <h2 className="mb-3 text-sm font-semibold text-[var(--soc-text)]">Durable Worker Leases ({leases.length})</h2>
        {leases.length === 0 ? (
          <p className="py-4 text-center text-xs text-[var(--soc-muted)]">No worker leases currently recorded for this tenant.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--soc-line)] text-[var(--soc-faint)]">
                <tr>
                  <th className="px-3 py-2">Worker ID</th>
                  <th className="px-3 py-2">Intent ID</th>
                  <th className="px-3 py-2">Expires At</th>
                  <th className="px-3 py-2">State</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--soc-line)]">
                {leases.map((l) => (
                  <tr key={`${l.worker_id}-${l.intent_id}`}>
                    <td className="px-3 py-2 font-mono text-[11px] text-[var(--soc-text)]">{l.worker_id}</td>
                    <td className="px-3 py-2 font-mono text-[11px] text-[var(--soc-muted)]">{l.intent_id}</td>
                    <td className="px-3 py-2 text-[var(--soc-muted)]">{l.expires_at || '—'}</td>
                    <td className="px-3 py-2">
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] ${l.active ? 'border-emerald-500/30 text-emerald-300' : 'border-slate-500/30 text-slate-300'}`}>
                        {l.active ? 'active' : 'expired'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
