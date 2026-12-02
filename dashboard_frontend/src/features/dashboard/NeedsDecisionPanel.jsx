import { Link } from 'react-router-dom';
import { ArrowRight, ShieldCheck } from 'lucide-react';
import { WidgetEmpty, WidgetError, WidgetSkeleton } from './DashboardStates';

const NeedsDecisionPanel = ({ requests, loading, error, onRetry }) => {
  return (
    <section className="soc-card p-5" aria-label="Needs a decision">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Governed response</p>
          <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
            Needs a decision
          </h2>
        </div>
        <Link
          to="/soar"
          className="soc-focus inline-flex items-center gap-1.5 rounded-lg border border-[rgba(72,225,193,0.28)] bg-[rgba(72,225,193,0.08)] px-3 py-1.5 text-xs font-medium text-[var(--soc-teal)] transition hover:bg-[rgba(72,225,193,0.16)]"
        >
          Review in SOAR
          <ArrowRight size={14} />
        </Link>
      </div>

      {loading ? (
        <WidgetSkeleton rows={2} />
      ) : error ? (
        <WidgetError
          title="Could not load containment requests"
          message={`${error} — Open /soar or retry.`}
          onRetry={onRetry}
        />
      ) : requests.length === 0 ? (
        <WidgetEmpty
          title="No pending containment decisions"
          description="All governed response requests with status 'requested' have been resolved."
        />
      ) : (
        <ul className="divide-y divide-[var(--soc-line)]">
          {requests.slice(0, 5).map((req) => (
            <li key={req.id} className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0">
              <div className="flex min-w-0 items-center gap-3">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] text-[var(--soc-sev-medium)]">
                  <ShieldCheck size={15} />
                </span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-[var(--soc-text)]">
                    {req.action_type || req.playbook_name || 'Containment request'}
                  </p>
                  <p className="soc-mono truncate text-xs text-[var(--soc-muted)]">
                    {req.id} {req.target ? `• ${req.target}` : ''}
                  </p>
                </div>
              </div>
              <Link
                to="/soar"
                className="soc-focus rounded-md border border-[var(--soc-line)] px-2.5 py-1 text-xs font-medium text-[var(--soc-text)] transition hover:border-[var(--soc-teal)] hover:text-[var(--soc-teal)]"
              >
                Decide
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

export default NeedsDecisionPanel;
