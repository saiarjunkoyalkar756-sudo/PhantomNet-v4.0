import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const MitreCoverageCard = ({ coverage, loading, error, onRetry }) => {
  const items = Array.isArray(coverage) ? coverage : [];

  return (
    <section className="soc-card p-5" aria-label="MITRE ATT&CK coverage">
      <p className="soc-eyebrow">MITRE ATT&amp;CK</p>
      <h2 className="mt-1 mb-4 text-base font-semibold text-[var(--soc-text)]">
        Technique coverage
      </h2>

      {loading ? (
        <WidgetSkeleton rows={3} />
      ) : error ? (
        <WidgetError title="ATT&CK coverage unavailable" message={error} onRetry={onRetry} />
      ) : items.length === 0 ? (
        <WidgetEmpty
          title="Coverage data isn't available yet"
          description="Real MITRE ATT&CK tactic coverage will render here once the backend summary includes coverage metrics."
        />
      ) : (
        <div className="space-y-2.5">
          {items.map((item) => (
            <div key={item.tactic || item.id} className="flex items-center justify-between text-xs">
              <span className="font-medium text-[var(--soc-text)]">{item.tactic || item.name}</span>
              <span className="soc-tabular soc-mono text-[var(--soc-teal)]">
                {item.count ?? item.score ?? 0}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
};

export default MitreCoverageCard;
