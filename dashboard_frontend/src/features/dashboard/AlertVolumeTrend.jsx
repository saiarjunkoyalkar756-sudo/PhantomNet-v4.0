import { useState } from 'react';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';

import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const RANGES = ['1D', '1W', '1M'];

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((sum, p) => sum + (Number(p.value) || 0), 0);
  return (
    <div className="rounded-xl border border-[var(--soc-line-strong)] bg-[#0d1118]/95 px-3 py-2 text-xs shadow-xl backdrop-blur-md">
      <p className="mb-1 font-semibold text-[var(--soc-text)]">
        {label} · <span className="soc-tabular text-[var(--soc-teal)]">{total} total</span>
      </p>
      <div className="space-y-0.5">
        {payload.map((entry) => (
          <div key={entry.dataKey} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 capitalize text-[var(--soc-muted)]">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
              {entry.dataKey}
            </span>
            <span className="soc-tabular font-mono font-medium text-[var(--soc-text)]">{entry.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

const AlertVolumeTrend = ({
  data,
  loading,
  error,
  onRetry,
  timeRange = '1W',
  onTimeRangeChange,
}) => {
  const [chartType, setChartType] = useState('bar');
  const buckets = (Array.isArray(data) ? data.slice(-31) : []).map((b, idx) => {
    const critical = b.critical ?? 0;
    const high = b.high ?? 0;
    const medium = b.medium ?? 0;
    const low = b.low ?? 0;
    const count = b.count ?? critical + high + medium + low;
    return {
      label: b.label || b.day || `T${idx + 1}`,
      critical,
      high,
      medium,
      low: low > 0 ? low : Math.max(0, count - critical - high - medium),
    };
  });

  return (
    <section className="soc-card p-5" aria-label="Alert volume trend">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="soc-eyebrow">Telemetry</p>
          <h2 className="mt-0.5 text-base font-semibold text-[var(--soc-text)]">
            Alert volume &amp; severity trend
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-0.5 text-[11px]">
            {['bar', 'area'].map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setChartType(mode)}
                className={`rounded-md px-2 py-1 capitalize transition ${
                  chartType === mode
                    ? 'bg-[var(--soc-panel-raised)] font-semibold text-[var(--soc-teal)]'
                    : 'text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
                }`}
              >
                {mode}
              </button>
            ))}
          </div>
          {onTimeRangeChange && (
            <div className="inline-flex rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-0.5 text-[11px]">
              {RANGES.map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => onTimeRangeChange(r)}
                  className={`rounded-md px-2 py-1 font-mono transition ${
                    timeRange === r
                      ? 'bg-[var(--soc-panel-raised)] font-semibold text-[var(--soc-text)]'
                      : 'text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
                  }`}
                >
                  {r}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {loading ? (
        <WidgetSkeleton rows={4} />
      ) : error ? (
        <WidgetError title="Trend data unavailable" message={error} onRetry={onRetry} />
      ) : buckets.length === 0 ? (
        <WidgetEmpty title="No alerts in this period" />
      ) : (
        <div className="h-[245px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            {chartType === 'bar' ? (
              <BarChart data={buckets} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: '#a1a1aa', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
                <Bar dataKey="critical" stackId="sev" fill="#ff6b6b" radius={[0, 0, 0, 0]} />
                <Bar dataKey="high" stackId="sev" fill="#fb923c" radius={[0, 0, 0, 0]} />
                <Bar dataKey="medium" stackId="sev" fill="#f6c453" radius={[0, 0, 0, 0]} />
                <Bar dataKey="low" stackId="sev" fill="#48e1c1" radius={[4, 4, 0, 0]} />
              </BarChart>
            ) : (
              <AreaChart data={buckets} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="socCritFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#ff6b6b" stopOpacity={0.38} />
                    <stop offset="95%" stopColor="#ff6b6b" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="socHighFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#fb923c" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#fb923c" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="socTealFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#48e1c1" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#48e1c1" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: '#a1a1aa', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip content={<CustomTooltip />} />
                <Area type="monotone" dataKey="critical" stackId="1" stroke="#ff6b6b" fill="url(#socCritFill)" strokeWidth={2} />
                <Area type="monotone" dataKey="high" stackId="1" stroke="#fb923c" fill="url(#socHighFill)" strokeWidth={2} />
                <Area type="monotone" dataKey="medium" stackId="1" stroke="#f6c453" fill="rgba(246,196,83,0.18)" strokeWidth={1.75} />
                <Area type="monotone" dataKey="low" stackId="1" stroke="#48e1c1" fill="url(#socTealFill)" strokeWidth={2} />
              </AreaChart>
            )}
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
};

export default AlertVolumeTrend;
