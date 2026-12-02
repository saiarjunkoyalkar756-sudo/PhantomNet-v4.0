import { AlertTriangle, Clock, ShieldAlert, ShieldCheck } from 'lucide-react';
import { WidgetSkeleton, WidgetError } from './DashboardStates';

const KpiStrip = ({ summary, awaitingApprovalCount, loading, error, onRetry }) => {
  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="soc-card p-5">
            <WidgetSkeleton rows={1} />
          </div>
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <WidgetError
        title="KPI summary unavailable"
        message={`${error} — Retry to refresh active alert metrics.`}
        onRetry={onRetry}
      />
    );
  }

  const totalAlerts = summary?.total_alerts ?? summary?.active_alerts ?? 0;
  const critHigh =
    (summary?.severity_counts?.critical ?? 0) + (summary?.severity_counts?.high ?? 0);
  const meanResponse = summary?.mean_response_time ?? summary?.mttr ?? null;

  const cards = [
    {
      label: 'Active alerts',
      value: totalAlerts.toLocaleString(),
      icon: AlertTriangle,
      accent: 'text-[var(--soc-teal)]',
      border: 'border-[rgba(72,225,193,0.22)]',
    },
    {
      label: 'Critical / High',
      value: critHigh.toLocaleString(),
      icon: ShieldAlert,
      accent: 'text-[var(--soc-sev-critical)]',
      border: 'border-[var(--soc-sev-critical-border)]',
    },
    {
      label: 'Mean response time',
      value: meanResponse != null ? String(meanResponse) : '—',
      icon: Clock,
      accent: 'text-[var(--soc-blue)]',
      border: 'border-[var(--soc-sev-low-border)]',
    },
    {
      label: 'Awaiting approval',
      value: awaitingApprovalCount.toLocaleString(),
      icon: ShieldCheck,
      accent: 'text-[var(--soc-sev-medium)]',
      border: 'border-[var(--soc-sev-medium-border)]',
    },
  ];

  return (
    <section aria-label="Key metrics" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div key={card.label} className={`soc-card soc-card--interactive p-5 ${card.border}`}>
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[var(--soc-muted)]">{card.label}</span>
              <Icon size={17} className={card.accent} />
            </div>
            <p className="soc-tabular mt-3 text-3xl font-bold tracking-tight text-[var(--soc-text)]">
              {card.value}
            </p>
          </div>
        );
      })}
    </section>
  );
};

export default KpiStrip;
