import { WidgetError, WidgetSkeleton } from './DashboardStates';

const MitreCoverageCard = ({ coverage, loading, error, onRetry }) => {
  const items = Array.isArray(coverage) ? coverage : [];

  if (loading) {
    return (
      <section className="soc-card p-4" aria-label="MITRE ATT&CK coverage">
        <WidgetSkeleton rows={1} />
      </section>
    );
  }

  if (error) {
    return (
      <section className="soc-card p-4" aria-label="MITRE ATT&CK coverage">
        <WidgetError title="ATT&CK coverage unavailable" message={error} onRetry={onRetry} />
      </section>
    );
  }

  if (items.length === 0) {
    return (
      <section
        className="soc-card flex items-center justify-between gap-3 px-4 py-3 text-xs text-[var(--soc-muted)]"
        aria-label="MITRE ATT&CK coverage"
      >
        <span className="soc-eyebrow">MITRE ATT&amp;CK</span>
        <span>Coverage data isn&apos;t available yet</span>
      </section>
    );
  }

  return (
    <section className="soc-card p-4" aria-label="MITRE ATT&CK coverage">
      <p className="soc-eyebrow">MITRE ATT&amp;CK</p>
      <h2 className="mt-1 mb-3 text-base font-semibold text-[var(--soc-text)]">
        Technique coverage
      </h2>
      <div className="space-y-2">
        {items.map((item) => (
          <div key={item.tactic || item.id} className="flex items-center justify-between text-xs">
            <span className="font-medium text-[var(--soc-text)]">{item.tactic || item.name}</span>
            <span className="soc-tabular soc-mono text-[var(--soc-teal)]">
              {item.count ?? item.score ?? 0}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
};

export default MitreCoverageCard;
