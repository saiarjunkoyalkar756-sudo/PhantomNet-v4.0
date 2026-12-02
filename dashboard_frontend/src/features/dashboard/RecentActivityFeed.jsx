import { Link } from 'react-router-dom';
import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const sevStyle = (severity) => {
  const s = String(severity || 'info').toLowerCase();
  if (s === 'critical') return { color: 'var(--soc-sev-critical)', bg: 'var(--soc-sev-critical-bg)', border: 'var(--soc-sev-critical-border)' };
  if (s === 'high') return { color: 'var(--soc-sev-high)', bg: 'var(--soc-sev-high-bg)', border: 'var(--soc-sev-high-border)' };
  if (s === 'medium') return { color: 'var(--soc-sev-medium)', bg: 'var(--soc-sev-medium-bg)', border: 'var(--soc-sev-medium-border)' };
  if (s === 'low') return { color: 'var(--soc-sev-low)', bg: 'var(--soc-sev-low-bg)', border: 'var(--soc-sev-low-border)' };
  return { color: 'var(--soc-sev-info)', bg: 'var(--soc-sev-info-bg)', border: 'var(--soc-sev-info-border)' };
};

const RecentActivityFeed = ({ events, loading, error, onRetry }) => {
  const list = Array.isArray(events) ? events : [];

  return (
    <section className="soc-card p-5" aria-label="Recent activity feed">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Live stream</p>
          <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
            Recent activity feed
          </h2>
        </div>
        <Link
          to="/alerts"
          className="soc-focus text-xs font-medium text-[var(--soc-teal)] hover:underline"
        >
          View all alerts
        </Link>
      </div>

      {loading ? (
        <WidgetSkeleton rows={4} />
      ) : error ? (
        <WidgetError title="Activity feed unavailable" message={error} onRetry={onRetry} />
      ) : list.length === 0 ? (
        <WidgetEmpty
          title="No recent activity"
          description="Live events from socket.io and polling will appear here."
        />
      ) : (
        <ul className="divide-y divide-[var(--soc-line)]">
          {list.slice(0, 8).map((ev, idx) => {
            const st = sevStyle(ev.severity);
            return (
              <li key={ev.id || idx} className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-[var(--soc-text)]">
                    {ev.alert_name || ev.title || ev.message || 'Security event'}
                  </p>
                  <p className="soc-mono mt-0.5 truncate text-xs text-[var(--soc-muted)]">
                    {ev.id ? `${ev.id} • ` : ''}
                    {ev.source_ip || ev.event_data?.source_ip || 'unknown-src'}
                  </p>
                </div>
                <span
                  className="rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase"
                  style={{ color: st.color, backgroundColor: st.bg, borderColor: st.border }}
                >
                  {ev.severity || 'info'}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};

export default RecentActivityFeed;
