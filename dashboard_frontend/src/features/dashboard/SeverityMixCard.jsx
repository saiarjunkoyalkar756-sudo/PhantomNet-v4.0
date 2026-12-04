import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';

import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const SEVERITIES = [
  { key: 'critical', label: 'Critical', hex: '#ff6b6b', color: 'var(--soc-sev-critical)' },
  { key: 'high', label: 'High', hex: '#fb923c', color: 'var(--soc-sev-high)' },
  { key: 'medium', label: 'Medium', hex: '#f6c453', color: 'var(--soc-sev-medium)' },
  { key: 'low', label: 'Low', hex: '#69a7ff', color: 'var(--soc-sev-low)' },
  { key: 'info', label: 'Info', hex: '#a1a1aa', color: 'var(--soc-sev-info)' },
];

const DonutTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null;
  const item = payload[0]?.payload;
  return (
    <div className="rounded-lg border border-[var(--soc-line-strong)] bg-[#0d1118]/95 px-2.5 py-1.5 text-xs shadow-lg">
      <span className="font-semibold text-[var(--soc-text)]">{item?.label}: </span>
      <span className="soc-tabular font-mono text-[var(--soc-teal)]">{item?.value}</span>
    </div>
  );
};

const SeverityMixCard = ({ severityCounts, loading, error, onRetry }) => {
  const counts = severityCounts || {};
  const total = SEVERITIES.reduce((acc, s) => acc + (counts[s.key] ?? 0), 0);
  const chartData = SEVERITIES.map((s) => ({
    ...s,
    value: counts[s.key] ?? 0,
  })).filter((s) => s.value > 0);

  return (
    <section className="soc-card p-5" aria-label="Severity mix">
      <p className="soc-eyebrow">Distribution</p>
      <h2 className="mt-1 mb-3 text-base font-semibold text-[var(--soc-text)]">Severity mix</h2>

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
        <div className="space-y-4">
          <div className="relative mx-auto h-[156px] w-[156px]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  dataKey="value"
                  nameKey="label"
                  innerRadius={48}
                  outerRadius={68}
                  paddingAngle={3}
                  stroke="none"
                >
                  {chartData.map((entry) => (
                    <Cell key={entry.key} fill={entry.hex} />
                  ))}
                </Pie>
                <Tooltip content={<DonutTooltip />} />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <span className="soc-tabular text-xl font-bold text-[var(--soc-text)]">
                {total.toLocaleString()}
              </span>
              <span className="text-[10px] uppercase tracking-wider text-[var(--soc-faint)]">
                Total
              </span>
            </div>
          </div>

          <div className="space-y-2">
            {SEVERITIES.map((sev) => {
              const count = counts[sev.key] ?? 0;
              const pct = total > 0 ? Math.round((count / total) * 100) : 0;
              return (
                <div key={sev.key}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="flex items-center gap-1.5 font-medium text-[var(--soc-text)]">
                      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: sev.hex }} />
                      {sev.label}
                    </span>
                    <span className="soc-tabular text-[var(--soc-muted)]">
                      {count.toLocaleString()} ({pct}%)
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.05]">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{ width: `${pct}%`, backgroundColor: sev.color }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
};

export default SeverityMixCard;
