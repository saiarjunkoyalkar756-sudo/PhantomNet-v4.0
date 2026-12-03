import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const AlertVolumeTrend = ({ data, loading, error, onRetry }) => {
  const buckets = Array.isArray(data) ? data.slice(-31) : [];
  const maxVal = Math.max(
    1,
    ...buckets.map(
      (b) => (b.critical ?? 0) + (b.high ?? 0) + (b.medium ?? 0) + (b.low ?? 0)
    )
  );

  return (
    <section className="soc-card p-4" aria-label="Alert volume trend">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="soc-eyebrow">Telemetry</p>
          <h2 className="mt-0.5 text-base font-semibold text-[var(--soc-text)]">
            Alert volume trend
          </h2>
        </div>
        <span className="rounded-md border border-[var(--soc-line)] px-2 py-0.5 text-[11px] font-medium text-[var(--soc-muted)]">
          Last 7 days
        </span>
      </div>

      {loading ? (
        <WidgetSkeleton rows={4} />
      ) : error ? (
        <WidgetError title="Trend data unavailable" message={error} onRetry={onRetry} />
      ) : buckets.length === 0 ? (
        <WidgetEmpty title="No alerts in this period" />
      ) : (
        <div className="h-[240px] w-full">
          <svg
            viewBox={`0 0 ${Math.max(1, buckets.length) * 40} 180`}
            className="h-full w-full"
            role="img"
            aria-label="Alert volume bar chart"
          >
            {buckets.map((b, idx) => {
              const c = b.critical ?? 0;
              const h = b.high ?? 0;
              const m = b.medium ?? 0;
              const l = b.low ?? 0;
              const total = c + h + m + l;
              const barH = Math.round((total / maxVal) * 130);
              const x = idx * 40 + 8;
              const y = 148 - barH;
              return (
                <g key={b.label || idx}>
                  <title>{`${b.label}: ${total} alerts (C:${c} H:${h} M:${m} L:${l})`}</title>
                  <rect
                    x={x}
                    y={y}
                    width={24}
                    height={Math.max(2, barH)}
                    rx={4}
                    fill={total > 0 ? '#48e1c1' : 'rgba(148,163,184,0.18)'}
                  />
                  <text
                    x={x + 12}
                    y={168}
                    textAnchor="middle"
                    fill="#94a3b8"
                    fontSize="10"
                  >
                    {b.label}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </section>
  );
};

export default AlertVolumeTrend;
