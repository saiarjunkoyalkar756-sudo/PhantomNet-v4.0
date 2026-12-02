import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const PlatformHealthCard = ({ services, loading, error, onRetry }) => {
  const list = Array.isArray(services) ? services : [];

  return (
    <section className="soc-card p-5" aria-label="Platform health">
      <p className="soc-eyebrow">Infrastructure</p>
      <h2 className="mt-1 mb-4 text-base font-semibold text-[var(--soc-text)]">Platform health</h2>

      {loading ? (
        <WidgetSkeleton rows={3} />
      ) : error ? (
        <WidgetError title="Platform health unavailable" message={error} onRetry={onRetry} />
      ) : list.length === 0 ? (
        <WidgetEmpty
          title="No service telemetry reported"
          description="Service health probes will appear here when reported by the gateway."
        />
      ) : (
        <ul className="space-y-2.5">
          {list.map((svc) => {
            const ok = ['ok', 'healthy', 'up', 'online'].includes(
              String(svc.status || '').toLowerCase()
            );
            return (
              <li
                key={svc.name}
                className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-white/[0.02] px-3 py-2"
              >
                <span className="text-sm font-medium text-[var(--soc-text)]">{svc.name}</span>
                <span
                  className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase"
                  style={{
                    color: ok ? 'var(--soc-sev-ok)' : 'var(--soc-sev-critical)',
                    backgroundColor: ok ? 'var(--soc-sev-ok-bg)' : 'var(--soc-sev-critical-bg)',
                    borderColor: ok ? 'var(--soc-sev-ok-border)' : 'var(--soc-sev-critical-border)',
                  }}
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{ backgroundColor: ok ? 'var(--soc-sev-ok)' : 'var(--soc-sev-critical)' }}
                  />
                  {svc.status || 'unknown'}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};

export default PlatformHealthCard;
