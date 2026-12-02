import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const WeeklyHeatmapCard = ({ heatmap, loading, error, onRetry }) => {
  const rows = Array.isArray(heatmap) ? heatmap : [];

  return (
    <section className="soc-card p-5" aria-label="Weekly activity heatmap">
      <p className="soc-eyebrow">Cadence</p>
      <h2 className="mt-1 mb-4 text-base font-semibold text-[var(--soc-text)]">
        Weekly activity heatmap
      </h2>

      {loading ? (
        <WidgetSkeleton rows={3} />
      ) : error ? (
        <WidgetError title="Heatmap unavailable" message={error} onRetry={onRetry} />
      ) : rows.length === 0 ? (
        <WidgetEmpty
          title="No weekly heatmap data"
          description="The summary API did not return hourly/daily activity buckets yet."
        />
      ) : (
        <div className="grid grid-cols-7 gap-2">
          {rows.map((cell, idx) => {
            const count = cell.count ?? cell.value ?? 0;
            const intensity = Math.min(1, count / 10);
            return (
              <div
                key={cell.day || idx}
                title={`${cell.day || `Day ${idx + 1}`}: ${count} events`}
                className="flex flex-col items-center justify-center rounded-lg border border-[var(--soc-line)] p-2.5 text-center"
                style={{
                  backgroundColor: `rgba(72, 225, 193, ${0.05 + intensity * 0.35})`,
                }}
              >
                <span className="text-[10px] font-semibold uppercase text-[var(--soc-muted)]">
                  {cell.day || `D${idx + 1}`}
                </span>
                <span className="soc-tabular mt-1 text-sm font-bold text-[var(--soc-text)]">
                  {count}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};

export default WeeklyHeatmapCard;
