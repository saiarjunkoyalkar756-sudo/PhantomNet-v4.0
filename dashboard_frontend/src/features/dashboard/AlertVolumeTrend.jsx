import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const RANGES = [
  { id: '24h', label: '24h' },
  { id: '7d', label: '7d' },
  { id: '30d', label: '30d' },
  { id: 'all', label: 'All' },
];

const AlertVolumeTrend = ({ data, timeRange, onTimeRangeChange, loading, error, onRetry }) => {
  return (
    <section className="soc-card p-5" aria-label="Alert volume trend">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Telemetry</p>
          <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
            Alert volume trend
          </h2>
        </div>
        <div className="flex items-center gap-1 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-1" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => onTimeRangeChange(r.id)}
              aria-pressed={timeRange === r.id}
              className={`soc-focus rounded-md px-2.5 py-1 text-xs font-medium transition ${
                timeRange === r.id
                  ? 'bg-[rgba(72,225,193,0.16)] text-[var(--soc-teal)]'
                  : 'text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <WidgetSkeleton rows={4} />
      ) : error ? (
        <WidgetError title="Trend data unavailable" message={error} onRetry={onRetry} />
      ) : !data || data.length === 0 ? (
        <WidgetEmpty
          title="No alert volume data for this range"
          description="Incoming alerts will appear here stacked by severity."
        />
      ) : (
        <div className="h-64 w-full min-w-0">
          <ResponsiveContainer width="100%" height={256} minWidth={0}>
            <AreaChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
              <XAxis dataKey="label" stroke="#64748b" fontSize={11} tickLine={false} />
              <YAxis stroke="#64748b" fontSize={11} tickLine={false} allowDecimals={false} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0c1320',
                  border: '1px solid rgba(148,163,184,0.25)',
                  borderRadius: '10px',
                  color: '#e8eff9',
                  fontSize: '12px',
                }}
              />
              <Area type="monotone" dataKey="critical" stackId="1" stroke="#ff6b6b" fill="rgba(255,107,107,0.35)" />
              <Area type="monotone" dataKey="high" stackId="1" stroke="#fb923c" fill="rgba(251,146,60,0.3)" />
              <Area type="monotone" dataKey="medium" stackId="1" stroke="#f6c453" fill="rgba(246,196,83,0.25)" />
              <Area type="monotone" dataKey="low" stackId="1" stroke="#69a7ff" fill="rgba(105,167,255,0.22)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
};

export default AlertVolumeTrend;
