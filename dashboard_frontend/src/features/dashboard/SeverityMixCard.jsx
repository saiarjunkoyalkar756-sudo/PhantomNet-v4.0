import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const SEVERITIES = [
  { key: 'critical', label: 'Critical', color: 'var(--soc-sev-critical)' },
  { key: 'high', label: 'High', color: 'var(--soc-sev-high)' },
  { key: 'medium', label: 'Medium', color: 'var(--soc-sev-medium)' },
  { key: 'low', label: 'Low', color: 'var(--soc-sev-low)' },
  { key: 'info', label: 'Info', color: 'var(--soc-sev-info)' },
];

const SeverityMixCard = ({ severityCounts, loading, error, onRetry }) => {
  const counts = severityCounts || {};
  const total = SEVERITIES.reduce((acc, s) => acc + (counts[s.key] ?? 0), 0);

  return (
    <section className="soc-card p-5" aria-label="Severity mix">
      <p className="soc-eyebrow">Distribution</p>
      <h2 className="mt-1 mb-4 text-base font-semibold text-[var(--soc-text)]">Severity mix</h2>

      {loading ? (
        <WidgetSkeleton rows={4} />
      ) : error ? (
        <WidgetError title="Severity mix unavailable" message={error} onRetry={onRetry} />
      ) : total === 0 ? (
        <WidgetEmpty
          title="No alerts recorded"
          description="Severity distribution will populate once alerts are ingested."
        />
      ) : (
        <div className="space-y-3">
          {SEVERITIES.map((sev) => {
            const count = counts[sev.key] ?? 0;
            const pct = total > 0 ? Math.round((count / total) * 100) : 0;
            return (
              <div key={sev.key}>
                <div className="mb-1 flex items-center justify-between text-xs">
                  <span className="font-medium text-[var(--soc-text)]">{sev.label}</span>
                  <span className="soc-tabular text-[var(--soc-muted)]">
                    {count.toLocaleString()} ({pct}%)
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.05]">
                  <div
                    className="h-full rounded-full transition-all"
                    style={{ width: `${pct}%`, backgroundColor: sev.color }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};

export default SeverityMixCard;
