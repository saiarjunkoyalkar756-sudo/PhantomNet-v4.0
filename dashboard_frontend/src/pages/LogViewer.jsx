import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, Search } from 'lucide-react';

import { querySiemLogs } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const LogViewer = () => {
  const [logs, setLogs] = useState([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await querySiemLogs({ q: query, limit: 100 });
      setLogs(res?.items || []);
    } catch (err) {
      setError(err?.message || 'Unable to load tenant SIEM logs.');
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">SIEM Telemetry</p>
          <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
            Normalized Log Viewer
          </h1>
          <p className="text-[13px] text-[var(--soc-muted)]">
            Query persisted tenant-scoped SIEM logs across CloudTrail, Kubernetes, CEF, Syslog, and JSON.
          </p>
        </div>
        <button
          type="button"
          onClick={loadLogs}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-2 text-xs font-medium text-[var(--soc-text)]"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <section className="soc-card space-y-3 p-5">
        <div className="relative">
          <Search size={14} className="pointer-events-none absolute left-3 top-2.5 text-[var(--soc-faint)]" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter logs by IP, actor, action, or message..."
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] py-2 pl-9 pr-3 text-xs"
          />
        </div>

        <div className="space-y-2">
          {logs.length === 0 ? (
            <p className="py-10 text-center text-xs text-[var(--soc-faint)]">
              No normalized log records match the current filter.
            </p>
          ) : (
            logs.map((ev, idx) => (
              <div
                key={`${ev.timestamp}-${idx}`}
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <StatusPill status={ev.severity} />
                    <span className="font-mono font-semibold text-[var(--soc-text)]">{ev.source_format}</span>
                    <span className="text-[var(--soc-muted)]">{ev.event_type}</span>
                  </div>
                  <span className="soc-tabular text-[var(--soc-faint)]">{ev.timestamp}</span>
                </div>
                <p className="mt-1 font-mono text-[11px] text-[var(--soc-muted)]">
                  {ev.src_ip ? `src=${ev.src_ip} ` : ''}
                  {ev.actor ? `actor=${ev.actor} ` : ''}
                  {ev.message}
                </p>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
};

export default LogViewer;
