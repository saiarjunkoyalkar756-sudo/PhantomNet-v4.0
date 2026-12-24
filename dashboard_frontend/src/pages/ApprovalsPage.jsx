import { Check, FileText, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  DemoNotice,
  PageTitle,
  SeverityBadge,
  StatusBadge,
} from '@/components/platform/PlatformBadges';

const ApprovalsPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { approvals, decideApproval } = usePlatformStore();

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Human-in-the-Loop"
        title="Approvals Queue"
        description="Human clarification and confirmation gates for agent workflows."
      />

      {demoMode ? (
        <>
          <DemoNotice message="Demo mode shows local sample approvals only. Decisions update local browser state, not PostgreSQL." />
          <div className="space-y-3">
            {approvals.map((item) => (
              <article key={item.id} className="soc-card p-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={item.status} />
                      <SeverityBadge severity={item.risk} />
                      <span className="soc-mono text-[11px] text-[var(--soc-faint)]">
                        {item.id} · task {item.taskId} · {item.requestedAt}
                      </span>
                    </div>
                    <h2 className="text-[15px] font-semibold text-[var(--soc-text)]">{item.title}</h2>
                    <p className="text-[13px] text-[var(--soc-muted)]">{item.summary}</p>
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      {item.evidence.map((ev) => (
                        <span
                          key={ev}
                          className="soc-mono inline-flex items-center gap-1 rounded-md border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2 py-0.5 text-[11px] text-[var(--soc-muted)]"
                        >
                          <FileText size={11} /> {ev}
                        </span>
                      ))}
                    </div>
                  </div>
                  {item.status === 'pending' && (
                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        type="button"
                        onClick={() => decideApproval(item.id, 'rejected')}
                        className="pn-btn-secondary h-8 px-3 text-xs text-[var(--soc-red)]"
                      >
                        <X size={13} /> Reject
                      </button>
                      <button
                        type="button"
                        onClick={() => decideApproval(item.id, 'approved')}
                        className="pn-btn-primary h-8 px-3 text-xs"
                      >
                        <Check size={13} /> Approve
                      </button>
                    </div>
                  )}
                </div>
              </article>
            ))}
          </div>
        </>
      ) : (
        <div className="soc-card space-y-3 p-8 text-center">
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">
            Cross-Task Approvals Queue Deferred in Community Edition
          </h2>
          <p className="mx-auto max-w-xl text-xs leading-relaxed text-[var(--soc-muted)]">
            Demo approval cards are hidden in authenticated mode. Live human clarification and approval interactions are persisted per task inside the{' '}
            <span className="font-medium text-[var(--soc-text)]">Human Interactions</span> tab of each task detail page.
          </p>
          <p className="text-xs text-[var(--soc-faint)]">
            Open{' '}
            <Link to="/tasks" className="font-medium text-[var(--soc-teal)] hover:underline">
              Tasks &amp; Sessions
            </Link>{' '}
            to respond to pending task interactions.
          </p>
        </div>
      )}
    </div>
  );
};

export default ApprovalsPage;
