import { AlertCircle, Inbox, RefreshCw } from 'lucide-react';

export const WidgetSkeleton = ({ rows = 3, className = '' }) => (
  <div className={`animate-pulse space-y-3 ${className}`} aria-busy="true" aria-label="Loading widget">
    <div className="h-4 w-1/3 rounded bg-white/[0.06]" />
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-10 w-full rounded-lg bg-white/[0.04]" />
    ))}
  </div>
);

export const WidgetError = ({ title = 'Failed to load data', message, onRetry }) => (
  <div
    role="alert"
    className="flex flex-col items-start justify-between gap-3 rounded-xl border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] p-4 sm:flex-row sm:items-center"
  >
    <div className="flex items-start gap-3">
      <AlertCircle size={18} className="mt-0.5 shrink-0 text-[var(--soc-sev-critical)]" />
      <div>
        <p className="text-sm font-semibold text-[var(--soc-text)]">{title}</p>
        <p className="mt-0.5 text-xs text-[var(--soc-muted)]">
          {message || 'Check backend connectivity or retry.'}
        </p>
      </div>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="soc-focus inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[var(--soc-line-strong)] bg-[var(--soc-panel)] px-3 py-1.5 text-xs font-medium text-[var(--soc-text)] transition hover:bg-[var(--soc-panel-hover)]"
      >
        <RefreshCw size={13} />
        Retry
      </button>
    )}
  </div>
);

export const WidgetEmpty = ({ title = 'No data available', description }) => (
  <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--soc-line)] bg-white/[0.015] px-4 py-8 text-center">
    <Inbox size={22} className="mb-2 text-[var(--soc-faint)]" />
    <p className="text-sm font-medium text-[var(--soc-text)]">{title}</p>
    {description && <p className="mt-1 max-w-sm text-xs text-[var(--soc-muted)]">{description}</p>}
  </div>
);
