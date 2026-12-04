import { useState } from 'react';
import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const WeeklyHeatmapCard = ({ heatmap, loading, error, onRetry }) => {
  const rows = Array.isArray(heatmap) ? heatmap : [];
  const [hovered, setHovered] = useState(null);
  const maxVal = Math.max(1, ...rows.map((c) => c.count ?? c.value ?? 0));

  return (
    <section className="soc-card p-5" aria-label="Weekly activity heatmap">
      <div className="mb-4 flex items-center justify-between gap-2">
        <div>
          <p className="soc-eyebrow">Cadence</p>
          <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
            Weekly activity heatmap
          </h2>
        </div>
        {hovered && (
          <span className="rounded-md border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2 py-0.5 font-mono text-[11px] text-[var(--soc-teal)]">
            {hovered}
          </span>
        )}
      </div>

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
        <div className="space-y-4">
          <div className="grid grid-cols-7 gap-2">
            {rows.map((cell, idx) => {
              const count = cell.count ?? cell.value ?? 0;
              const intensity = count / maxVal;
              const label = cell.day || `D${idx + 1}`;
              return (
                <div
                  key={label}
                  onMouseEnter={() => setHovered(`${label}: ${count} events`)}
                  onMouseLeave={() => setHovered(null)}
                  title={`${label}: ${count} events`}
                  className="flex cursor-default flex-col items-center justify-center rounded-xl border border-[var(--soc-line)] p-2.5 text-center transition-all duration-150 hover:scale-[1.04] hover:border-[var(--soc-line-strong)]"
                  style={{
                    backgroundColor:
                      count > 0
                        ? `rgba(72, 225, 193, ${0.12 + intensity * 0.42})`
                        : 'rgba(255, 255, 255, 0.02)',
                  }}
                >
                  <span className="text-[10px] font-semibold uppercase text-[var(--soc-muted)]">
                    {label}
                  </span>
                  <span className="soc-tabular mt-1.5 text-sm font-bold text-[var(--soc-text)]">
                    {count}
                  </span>
                </div>
              );
            })}
          </div>
          <div className="flex items-center justify-between text-[10px] text-[var(--soc-faint)]">
            <span>Idle</span>
            <div className="flex items-center gap-1">
              {[0.05, 0.2, 0.35, 0.55].map((alpha) => (
                <span
                  key={alpha}
                  className="h-2.5 w-5 rounded-sm border border-[var(--soc-line)]"
                  style={{ backgroundColor: `rgba(72, 225, 193, ${alpha})` }}
                />
              ))}
            </div>
            <span>Peak ({maxVal})</span>
          </div>
        </div>
      )}
    </section>
  );
};

export default WeeklyHeatmapCard;
