import React from 'react';
import { Info } from 'lucide-react';

const STATUS_STYLES = {
  running: 'border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] text-[var(--soc-sev-ok)]',
  active: 'border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] text-[var(--soc-sev-ok)]',
  completed: 'border-[var(--soc-sev-low-border)] bg-[var(--soc-sev-low-bg)] text-[var(--soc-sev-low)]',
  approved: 'border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] text-[var(--soc-sev-ok)]',
  demo_ready: 'border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] text-[var(--soc-sev-ok)]',
  paused: 'border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] text-[var(--soc-sev-medium)]',
  awaiting_approval: 'border-[var(--soc-sev-high-border)] bg-[var(--soc-sev-high-bg)] text-[var(--soc-sev-high)]',
  pending: 'border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] text-[var(--soc-sev-medium)]',
  rejected: 'border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] text-[var(--soc-sev-critical)]',
  failed: 'border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] text-[var(--soc-sev-critical)]',
  open: 'border-[var(--soc-sev-high-border)] bg-[var(--soc-sev-high-bg)] text-[var(--soc-sev-high)]',
  in_progress: 'border-[var(--soc-sev-low-border)] bg-[var(--soc-sev-low-bg)] text-[var(--soc-sev-low)]',
  resolved: 'border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] text-[var(--soc-sev-ok)]',
  idle: 'border-[var(--soc-sev-info-border)] bg-[var(--soc-sev-info-bg)] text-[var(--soc-sev-info)]',
  not_configured: 'border-[var(--soc-sev-info-border)] bg-[var(--soc-sev-info-bg)] text-[var(--soc-sev-info)]',
};

const SEVERITY_STYLES = {
  critical: 'border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] text-[var(--soc-sev-critical)]',
  high: 'border-[var(--soc-sev-high-border)] bg-[var(--soc-sev-high-bg)] text-[var(--soc-sev-high)]',
  medium: 'border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] text-[var(--soc-sev-medium)]',
  low: 'border-[var(--soc-sev-low-border)] bg-[var(--soc-sev-low-bg)] text-[var(--soc-sev-low)]',
  info: 'border-[var(--soc-sev-info-border)] bg-[var(--soc-sev-info-bg)] text-[var(--soc-sev-info)]',
  warn: 'border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] text-[var(--soc-sev-medium)]',
};

const formatLabel = (value) =>
  String(value || 'unknown')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());

export const StatusBadge = ({ status }) => (
  <span
    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium whitespace-nowrap ${
      STATUS_STYLES[status] || STATUS_STYLES.idle
    }`}
  >
    <span className="h-1.5 w-1.5 rounded-full bg-current opacity-85" />
    {formatLabel(status)}
  </span>
);

export const SeverityBadge = ({ severity }) => (
  <span
    className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide whitespace-nowrap ${
      SEVERITY_STYLES[severity] || SEVERITY_STYLES.info
    }`}
  >
    {severity || 'info'}
  </span>
);

export const PageTitle = ({ eyebrow, title, description, actions }) => (
  <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
    <div className="min-w-0">
      {eyebrow && <p className="soc-eyebrow">{eyebrow}</p>}
      <h1 className="mt-1 text-xl font-semibold tracking-tight text-[var(--soc-text)] sm:text-2xl">
        {title}
      </h1>
      {description && (
        <p className="mt-1 max-w-2xl text-[13px] leading-relaxed text-[var(--soc-muted)]">
          {description}
        </p>
      )}
    </div>
    {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

export const DemoNotice = ({ message }) => (
  <div className="flex items-start gap-2.5 rounded-lg border border-[var(--soc-sev-low-border)] bg-[var(--soc-sev-low-bg)] px-3.5 py-2.5 text-xs text-[var(--soc-muted)]">
    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--soc-blue)]" />
    <span>
      <strong className="font-semibold text-[var(--soc-text)]">Demo data:</strong>{' '}
      {message || 'Showing realistic local sample data. Connect the FastAPI backend and configure a model provider for live execution.'}
    </span>
  </div>
);
