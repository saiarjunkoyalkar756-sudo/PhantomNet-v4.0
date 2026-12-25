import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  Bot,
  FileCheck2,
  Radar,
  Scale,
  ShieldCheck,
} from 'lucide-react';
import { fetchV06ReportsApi } from '@/services/platform.service';
import { buildInvestigationPath, readInvestigationContext } from '@/utils/investigationContext';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const LIFECYCLE_STEPS = [
  { label: 'Traffic & Events', to: '/traffic-intelligence', icon: Radar },
  { label: '9-Agent Analysis', to: '/defence-readiness', icon: Bot },
  { label: 'Evidence & Graph', to: '/evidence', icon: FileCheck2 },
  { label: 'Investigation & QA', to: '/investigations', icon: Scale },
  { label: 'Decisions (Simulated)', to: '/decisions', icon: ShieldCheck },
];

export default function UnifiedIntelligenceBanner() {
  const [searchParams] = useSearchParams();
  const urlCtx = readInvestigationContext(searchParams);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const fetchLimit = urlCtx.reportId || urlCtx.investigationId ? 20 : 1;
    fetchV06ReportsApi({ limit: fetchLimit, offset: 0 })
      .then((res) => {
        if (!active) return;
        const items = Array.isArray(unwrap(res).items) ? unwrap(res).items : [];
        setReports(items);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.response?.data?.detail || err?.message || 'Intelligence summary unavailable.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [urlCtx.reportId, urlCtx.investigationId]);

  const requestedMatched =
    urlCtx.reportId
      ? reports.find((r) => r.report_id === urlCtx.reportId)
      : urlCtx.investigationId
        ? reports.find((r) => r.investigation_id === urlCtx.investigationId)
        : null;
  const contextMissing =
    !loading && !error && (Boolean(urlCtx.reportId || urlCtx.investigationId) && !requestedMatched);
  const latest = requestedMatched || (urlCtx.reportId || urlCtx.investigationId ? null : reports[0] || null);
  const navCtx = {
    investigationId: latest?.investigation_id || urlCtx.investigationId,
    reportId: latest?.report_id || urlCtx.reportId,
    source: 'overview',
  };

  const agentEntries = Object.values(latest?.agent_contributions || {});
  const completedAgents = agentEntries.filter((a) => a?.status === 'completed').length;
  const failedAgents = agentEntries.filter((a) => a?.status === 'failed').length;
  const outcome = latest?.consensus?.outcome || 'none';

  return (
    <section
      aria-label="Unified Intelligence Overview"
      className="rounded-xl border border-[var(--pn-active-border)] bg-[var(--soc-panel)] p-5 space-y-4"
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Scale className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Unified AI Defence Intelligence
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              Simulation-Only · enforcement=false
            </span>
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Cross-domain view linking network/traffic/DNS/security events, all 9 specialist agents, evidence provenance, and explainable risk vs. confidence.
          </p>
        </div>

        <Link
          to={buildInvestigationPath('/investigations', navCtx)}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3 py-1.5 text-xs font-medium text-[var(--pn-active-text)] hover:opacity-90"
        >
          Open Investigation Hub
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      <nav aria-label="Investigation lifecycle" className="flex flex-wrap items-center gap-1.5">
        {LIFECYCLE_STEPS.map((step, idx) => {
          const Icon = step.icon;
          return (
            <div key={step.label} className="flex items-center gap-1.5">
              <Link
                to={buildInvestigationPath(step.to, navCtx)}
                className="inline-flex items-center gap-1.5 rounded-md border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1 text-[11px] text-[var(--soc-muted)] hover:border-[var(--soc-line-strong)] hover:text-[var(--soc-text)]"
              >
                <Icon className="h-3 w-3 text-[var(--soc-teal)]" aria-hidden="true" />
                {step.label}
              </Link>
              {idx < LIFECYCLE_STEPS.length - 1 && (
                <ArrowRight className="h-3 w-3 text-[var(--soc-faint)]" aria-hidden="true" />
              )}
            </div>
          );
        })}
      </nav>

      {urlCtx.hasInvalid && (
        <div role="alert" className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Ignored malformed investigation/report identifier in URL.
        </div>
      )}

      {error ? (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      ) : loading ? (
        <div role="status" className="text-xs text-[var(--soc-muted)]">Loading latest intelligence report…</div>
      ) : contextMissing ? (
        <div role="alert" className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Requested investigation/report context was not found for this tenant.{' '}
          <Link to="/overview" className="underline">Show latest report</Link>.
        </div>
      ) : !latest ? (
        <div className="rounded-lg border border-dashed border-[var(--soc-line)] px-3 py-2.5 text-xs text-[var(--soc-muted)]">
          No persisted investigation report yet. Replay offline logs in{' '}
          <Link to="/traffic-intelligence" className="text-[var(--soc-teal)] hover:underline">Traffic Intelligence</Link>, then run analysis in{' '}
          <Link to="/investigations" className="text-[var(--soc-teal)] hover:underline">Investigation Workspace</Link>.
        </div>
      ) : (
        <div className="space-y-2">
          <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4 text-xs">
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
              <div className="text-[10px] text-[var(--soc-faint)]">Latest Outcome</div>
              <div className="mt-0.5 font-semibold uppercase text-[var(--soc-text)]">{outcome}</div>
              <div className="mt-0.5 soc-mono text-[10px] text-[var(--soc-faint)] truncate">{latest.investigation_id}</div>
            </div>
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
              <div className="text-[10px] text-[var(--soc-faint)]">Severity / Confidence</div>
              <div className="mt-0.5 font-semibold text-[var(--soc-text)]">
                <span className="uppercase">{latest.risk_intelligence?.severity || 'low'}</span>
                {' · '}
                {latest.risk_intelligence?.confidence ?? 0}
              </div>
              <div className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                Strength: {latest.evidence_intelligence?.quality || 'none'}
              </div>
            </div>
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
              <div className="text-[10px] text-[var(--soc-faint)]">Specialist Agents</div>
              <div className="mt-0.5 font-semibold text-[var(--soc-text)]">
                {completedAgents} / {latest.agent_count ?? agentEntries.length} completed
              </div>
              <div className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                {failedAgents > 0 ? `${failedAgents} failed (isolated)` : 'All completed cleanly'}
              </div>
            </div>
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
              <div className="text-[10px] text-[var(--soc-faint)]">Cross-Domain Evidence</div>
              <div className="mt-0.5 font-semibold text-[var(--soc-text)]">
                {latest.evidence_intelligence?.observed_relation_count ?? 0} obs · {latest.evidence_intelligence?.inferred_relation_count ?? 0} inf
              </div>
              <div className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                {latest.evidence_intelligence?.independent_source_count ?? 0} source(s) · {latest.evidence_intelligence?.duplicate_event_ids ?? 0} dup
              </div>
            </div>
          </div>
          {latest.risk_intelligence?.risk_confidence_explanation && (
            <p className="text-[11px] text-[var(--soc-muted)]">
              {latest.risk_intelligence.risk_confidence_explanation}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
