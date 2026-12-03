import { AlertTriangle, Clock, ShieldAlert, ShieldCheck } from 'lucide-react';
import { WidgetSkeleton } from './DashboardStates';

const KpiStrip = ({ summary, awaitingApprovalCount, loading, error }) => {
  if (loading) {
    return (
      <div className="soc-card grid grid-cols-2 divide-x divide-y divide-[var(--soc-line)] lg:grid-cols-4 lg:divide-y-0">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="p-4">
            <WidgetSkeleton rows={1} />
          </div>
        ))}
      </div>
    );
  }

  const hasError = Boolean(error);
  const totalAlerts = hasError ? null : (summary?.total_alerts ?? summary?.active_alerts ?? null);
  const critHigh = hasError
    ? null
    : summary?.severity_counts
    ? (summary.severity_counts.critical ?? 0) + (summary.severity_counts.high ?? 0)
    : null;
  const meanResponse = hasError ? null : (summary?.mean_response_time ?? summary?.mttr ?? null);
  const awaiting = hasError || awaitingApprovalCount == null ? null : awaitingApprovalCount;

  const cells = [
    {
      label: 'Active alerts',
      value: totalAlerts != null ? totalAlerts.toLocaleString() : '—',
      context: hasError ? "Couldn't load" : totalAlerts != null ? 'Open in current window' : 'No data',
      icon: AlertTriangle,
      tone: 'text-[var(--soc-teal)]',
    },
    {
      label: 'Critical / High',
      value: critHigh != null ? critHigh.toLocaleString() : '—',
      context:
        hasError
          ? "Couldn't load"
          : critHigh != null && totalAlerts != null
          ? `${critHigh} of ${totalAlerts} are critical or high`
          : 'No severity data',
      icon: ShieldAlert,
      tone: 'text-[var(--soc-sev-critical)]',
    },
    {
      label: 'Mean response time',
      value: meanResponse != null ? String(meanResponse) : '—',
      context: hasError ? "Couldn't load" : 'Not reported by backend',
      icon: Clock,
      tone: 'text-[var(--soc-blue)]',
    },
    {
      label: 'Awaiting approval',
      value: awaiting != null ? awaiting.toLocaleString() : '—',
      context: hasError ? "Couldn't load" : 'Pending human decision',
      icon: ShieldCheck,
      tone: 'text-[var(--soc-sev-medium)]',
    },
  ];

  return (
    <section
      aria-label="Key metrics"
      className="soc-card grid grid-cols-2 divide-x divide-y divide-[var(--soc-line)] lg:grid-cols-4 lg:divide-y-0"
    >
      {cells.map((cell) => {
        const Icon = cell.icon;
        return (
          <div key={cell.label} className="p-4" title={hasError ? "Couldn't load" : undefined}>
            <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--soc-muted)]">
              <Icon size={14} className={cell.tone} aria-hidden="true" />
              <span>{cell.label}</span>
            </div>
            <p className="soc-tabular mt-2 text-[28px] font-semibold leading-8 tracking-tight text-[var(--soc-text)]">
              {cell.value}
            </p>
            <p className="mt-1 truncate text-[12px] leading-4 text-[var(--soc-faint)]">
              {cell.context}
            </p>
          </div>
        );
      })}
    </section>
  );
};

export default KpiStrip;
