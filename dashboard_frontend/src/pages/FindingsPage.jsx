import { FileText } from 'lucide-react';
import { Link } from 'react-router-dom';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  DemoNotice,
  PageTitle,
  SeverityBadge,
  StatusBadge,
} from '@/components/platform/PlatformBadges';

const FindingsPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { findings, updateFindingStatus } = usePlatformStore();

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Findings"
        title="Verified Findings & Evidence"
        description="Structured discoveries linked back to source files, contracts, and agent runs."
      />

      {demoMode ? (
        <>
          <DemoNotice message="Demo mode shows local sample findings only. No backend persistence is active in demo mode." />
          <div className="space-y-3">
            {findings.map((finding) => (
              <article key={finding.id} className="soc-card p-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={finding.severity} />
                      <StatusBadge status={finding.status} />
                      <span className="soc-mono text-[11px] text-[var(--soc-faint)]">
                        {finding.id} · {finding.category} · {finding.discoveredAt}
                      </span>
                    </div>
                    <h2 className="text-[15px] font-semibold text-[var(--soc-text)]">{finding.title}</h2>
                    <p className="text-[13px] leading-relaxed text-[var(--soc-muted)]">{finding.summary}</p>
                    <div className="flex items-center gap-1.5 pt-1 text-xs text-[var(--soc-faint)]">
                      <FileText size={13} className="text-[var(--soc-blue)]" />
                      <span className="soc-mono">{finding.evidence}</span>
                      <span>· by {finding.source}</span>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {finding.status !== 'resolved' ? (
                      <button
                        type="button"
                        onClick={() => updateFindingStatus(finding.id, 'resolved')}
                        className="pn-btn-secondary h-8 px-3 text-xs"
                      >
                        Mark Resolved
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => updateFindingStatus(finding.id, 'open')}
                        className="pn-btn-secondary h-8 px-3 text-xs"
                      >
                        Reopen
                      </button>
                    )}
                  </div>
                </div>
              </article>
            ))}
          </div>
        </>
      ) : (
        <div className="soc-card space-y-3 p-8 text-center">
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">
            Generic Findings Table Deferred in Community Edition
          </h2>
          <p className="mx-auto max-w-xl text-xs leading-relaxed text-[var(--soc-muted)]">
            A dedicated backend-backed Findings table for general-purpose productivity tasks is not yet included in this release. Demo fixtures are hidden in authenticated mode so no fabricated findings are presented as real data.
          </p>
          <p className="text-xs text-[var(--soc-faint)]">
            Inspect persisted task outputs, intents, and execution events inside{' '}
            <Link to="/tasks" className="font-medium text-[var(--soc-teal)] hover:underline">
              Tasks &amp; Sessions
            </Link>
            .
          </p>
        </div>
      )}
    </div>
  );
};

export default FindingsPage;
