import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ArrowUpRight,
  Bot,
  CheckCircle2,
  FileCheck2,
  GitBranch,
  ListChecks,
  MessageSquare,
  Plus,
  Radar,
  RefreshCw,
  ShieldCheck,
  Workflow,
} from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  fetchAgentsApi,
  fetchAgentSessions,
  fetchBudgetSummaryApi,
  fetchEvidenceOverviewApi,
  fetchExecutionEvents,
  fetchGovernanceOverviewApi,
  fetchProvidersStatusApi,
  fetchRuntimeMetricsApi,
  fetchTasks,
  fetchTrafficOverviewApi,
} from '@/services/platform.service';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';
import UnifiedIntelligenceBanner from '@/components/platform/UnifiedIntelligenceBanner';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

// eslint-disable-next-line no-unused-vars
const MetricCard = ({ label, value, hint, icon: Icon, accent, to }) => {
  const inner = (
    <div className="soc-card p-4 sm:p-5 transition hover:border-[var(--soc-line-strong)]">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium text-[var(--soc-muted)]">{label}</p>
        <div
          className="grid h-8 w-8 place-items-center rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)]"
          style={{ color: accent }}
        >
          <Icon size={15} />
        </div>
      </div>
      <p className="soc-tabular mt-3 text-2xl font-semibold tracking-tight text-[var(--soc-text)]">
        {value}
      </p>
      {hint && <p className="mt-1 text-[11px] text-[var(--soc-faint)]">{hint}</p>}
    </div>
  );
  return to ? <Link to={to} className="block">{inner}</Link> : inner;
};

const OverviewPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { executionSeries, tasks: demoTasks, agents: demoAgents, sessions: demoSessions, activityLogs: demoLogs, approvals } = usePlatformStore();

  const [liveLoading, setLiveLoading] = useState(!demoMode);
  const [liveError, setLiveError] = useState(null);
  const [partialWarnings, setPartialWarnings] = useState([]);
  const [liveTasks, setLiveTasks] = useState([]);
  const [liveAgents, setLiveAgents] = useState([]);
  const [liveSessions, setLiveSessions] = useState([]);
  const [liveEvents, setLiveEvents] = useState([]);
  const [liveProviders, setLiveProviders] = useState([]);
  const [trafficOverview, setTrafficOverview] = useState(null);
  const [evidenceOverview, setEvidenceOverview] = useState(null);
  const [governanceOverview, setGovernanceOverview] = useState(null);
  const [runtimeMetrics, setRuntimeMetrics] = useState(null);
  const [budgetSummary, setBudgetSummary] = useState(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const handleRefresh = useCallback(() => {
    setLiveLoading(true);
    setLiveError(null);
    setPartialWarnings([]);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    if (demoMode) return;
    let cancelled = false;

    Promise.allSettled([
      fetchTasks({ limit: 50 }),
      fetchAgentsApi({ limit: 50 }),
      fetchAgentSessions({ limit: 10 }),
      fetchExecutionEvents({ limit: 10 }),
      fetchProvidersStatusApi(),
      fetchTrafficOverviewApi(300),
      fetchEvidenceOverviewApi(),
      fetchGovernanceOverviewApi(),
      fetchRuntimeMetricsApi(),
      fetchBudgetSummaryApi(),
    ])
      .then(([tRes, aRes, sRes, eRes, pRes, trRes, evRes, govRes, rmRes, bsRes]) => {
        if (cancelled) return;
        const warnings = [];
        const pick = (result, label, fallback, setter) => {
          if (result.status === 'fulfilled') {
            setter(result.value);
          } else {
            warnings.push(label);
            setter(fallback);
          }
        };

        pick(tRes, 'Tasks', null, (v) => setLiveTasks(v ? unwrap(v).items || [] : []));
        pick(aRes, 'Agents', null, (v) => setLiveAgents(v ? unwrap(v).items || [] : []));
        pick(sRes, 'Sessions', null, (v) => setLiveSessions(v ? unwrap(v).items || [] : []));
        pick(eRes, 'Events', null, (v) => setLiveEvents(v ? unwrap(v).items || [] : []));
        pick(pRes, 'Providers', null, (v) => setLiveProviders(v ? unwrap(v).items || [] : []));
        pick(trRes, 'Traffic Intelligence', null, (v) => setTrafficOverview(v ? unwrap(v) : null));
        pick(evRes, 'Evidence Explorer', null, (v) => setEvidenceOverview(v ? unwrap(v) : null));
        pick(govRes, 'Decision Governance', null, (v) => setGovernanceOverview(v ? unwrap(v) : null));
        pick(rmRes, 'Runtime Metrics', null, (v) => setRuntimeMetrics(v ? unwrap(v) : null));
        pick(bsRes, 'Budgets', null, (v) => setBudgetSummary(v ? unwrap(v) : null));

        setPartialWarnings(warnings);
        if (tRes.status === 'rejected' && aRes.status === 'rejected') {
          setLiveError(tRes.reason?.message || 'Unable to load workspace overview.');
        }
      })
      .finally(() => {
        if (!cancelled) setLiveLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [demoMode, refreshTick]);

  const tasks = demoMode ? demoTasks : liveTasks;
  const agents = demoMode ? demoAgents : liveAgents;
  const sessions = demoMode ? demoSessions : liveSessions;
  const activityLogs = demoMode ? demoLogs : liveEvents;

  const stats = useMemo(() => {
    const activeTasks = tasks.filter((t) =>
      ['queued', 'planning', 'running', 'waiting_for_input', 'awaiting_approval'].includes(t.status)
    ).length;
    const completedTasks = tasks.filter((t) => t.status === 'completed').length;
    const failedTasks = tasks.filter((t) => t.status === 'failed').length;
    const activeAgents = agents.filter((a) => ['running', 'active'].includes(a.status)).length;
    const configuredProviders = liveProviders.filter((p) => p.configured).length;
    const pendingApprovals = demoMode
      ? approvals.filter((a) => a.status === 'pending').length
      : (governanceOverview?.pending_reviews ?? null);
    const avgSuccess =
      demoMode && agents.length > 0
        ? (agents.reduce((acc, a) => acc + (a.successRate || 0), 0) / agents.length).toFixed(1)
        : null;
    return { activeTasks, completedTasks, failedTasks, activeAgents, configuredProviders, pendingApprovals, avgSuccess };
  }, [demoMode, tasks, agents, liveProviders, approvals, governanceOverview]);

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-6">
      <PageTitle
        eyebrow="Platform Overview"
        title="Agent Operations Center"
        description="Unified view of autonomous agents, tasks, graphs, evidence, synthetic traffic intelligence, governed decisions, and providers."
        actions={
          <>
            {!demoMode && (
              <button
                type="button"
                onClick={handleRefresh}
                disabled={liveLoading}
                className="pn-btn-secondary"
                aria-label="Refresh overview"
              >
                <RefreshCw size={14} className={liveLoading ? 'animate-spin' : ''} />
                Refresh
              </button>
            )}
            <Link to="/workspace" className="pn-btn-secondary">
              <MessageSquare size={14} />
              Open Workspace
            </Link>
            <Link to="/tasks/new" className="pn-btn-primary">
              <Plus size={14} />
              New Task
            </Link>
          </>
        }
      />

      {demoMode && (
        <DemoNotice message="Overview metrics, charts, and activity events are generated from local demo fixtures. Sign in to view persisted PostgreSQL data." />
      )}
      {!demoMode && liveError && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2.5 text-xs text-[var(--soc-sev-critical)]">
          {liveError}
        </div>
      )}
      {!demoMode && !liveError && partialWarnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-amber-400">
          Some optional panels could not be loaded: {partialWarnings.join(', ')}. Showing unavailable states instead of placeholder values.
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Active Tasks"
          value={liveLoading ? '—' : stats.activeTasks}
          hint={demoMode ? `${stats.pendingApprovals} awaiting approval` : `${tasks.length} persisted task(s)`}
          icon={ListChecks}
          accent="var(--soc-teal)"
          to="/tasks"
        />
        <MetricCard
          label="Completed Tasks"
          value={liveLoading ? '—' : stats.completedTasks}
          hint={
            stats.failedTasks > 0
              ? `${stats.failedTasks} failed · ${tasks.length} total`
              : `${tasks.length} total tracked tasks`
          }
          icon={CheckCircle2}
          accent="var(--soc-blue)"
          to="/tasks"
        />
        <MetricCard
          label={demoMode ? 'Running Agents' : 'Active Agents'}
          value={liveLoading ? '—' : `${stats.activeAgents} / ${agents.length}`}
          hint="Tenant-scoped agent definitions"
          icon={Bot}
          accent="var(--soc-violet)"
          to="/agent-management"
        />
        <MetricCard
          label={demoMode ? 'Task Success Rate' : 'Configured Providers'}
          value={
            liveLoading
              ? '—'
              : demoMode
                ? `${stats.avgSuccess}%`
                : `${stats.configuredProviders} / ${liveProviders.length}`
          }
          hint={demoMode ? 'Rolling demo average' : 'Configuration status only (secret-free)'}
          icon={Workflow}
          accent="var(--soc-sev-ok)"
          to="/providers"
        />
      </div>

      {!demoMode && (
        <>
          <UnifiedIntelligenceBanner />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <MetricCard
            label="Synthetic Traffic Events"
            value={liveLoading ? '—' : (trafficOverview?.total_events ?? 'Unavailable')}
            hint={trafficOverview ? 'Synthetic Data Only · Phase C' : 'Module unavailable'}
            icon={Radar}
            accent="#f59e0b"
            to="/traffic-intelligence"
          />
          <MetricCard
            label="Evidence Records"
            value={liveLoading ? '—' : (evidenceOverview?.total_evidence ?? 'Unavailable')}
            hint={evidenceOverview ? 'Unified Reference Graph · Phase D' : 'Module unavailable'}
            icon={FileCheck2}
            accent="#38bdf8"
            to="/evidence"
          />
          <MetricCard
            label="Pending Decisions"
            value={liveLoading ? '—' : (stats.pendingApprovals ?? 'Unavailable')}
            hint={
              governanceOverview
                ? `${governanceOverview.simulated_outcomes ?? 0} simulated · Simulation Only`
                : 'Module unavailable'
            }
            icon={ShieldCheck}
            accent="#14b8a6"
            to="/decisions"
          />
          </div>
        </>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="soc-card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[var(--soc-text)]">
                {demoMode ? 'Execution Activity' : 'Recent Tasks'}
              </h2>
              <p className="text-xs text-[var(--soc-faint)]">
                {demoMode
                  ? 'Daily completed vs. active agent tasks (demo series)'
                  : 'Persisted tasks from PostgreSQL (no synthetic chart data in live mode)'}
              </p>
            </div>
            <Link
              to={demoMode ? '/activity' : '/tasks'}
              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--soc-teal)] hover:underline"
            >
              {demoMode ? 'View logs' : 'All tasks'} <ArrowUpRight size={13} />
            </Link>
          </div>
          {demoMode ? (
            <div className="h-[260px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={executionSeries} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                  <defs>
                    <linearGradient id="pnCompletedGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#14b8a6" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#14b8a6" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="pnRunningGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#60a5fa" stopOpacity={0.22} />
                      <stop offset="95%" stopColor="#60a5fa" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--soc-line)" vertical={false} />
                  <XAxis dataKey="day" stroke="var(--soc-faint)" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis stroke="var(--soc-faint)" fontSize={11} tickLine={false} axisLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--soc-panel)',
                      borderColor: 'var(--soc-line-strong)',
                      borderRadius: '8px',
                      fontSize: '12px',
                      color: 'var(--soc-text)',
                    }}
                  />
                  <Area type="monotone" dataKey="completed" name="Completed" stroke="#14b8a6" strokeWidth={2} fill="url(#pnCompletedGrad)" />
                  <Area type="monotone" dataKey="running" name="Running" stroke="#60a5fa" strokeWidth={2} fill="url(#pnRunningGrad)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : liveLoading ? (
            <div className="soc-skeleton h-40 w-full" />
          ) : tasks.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-8 text-center text-xs text-[var(--soc-faint)]">
              No tasks created yet. Click <Link to="/tasks/new" className="font-medium text-[var(--soc-teal)] hover:underline">New Task</Link> to run your first productivity workflow.
            </div>
          ) : (
            <div className="divide-y divide-[var(--soc-line)]">
              {tasks.slice(0, 6).map((t) => (
                <Link key={t.id} to={`/tasks/${t.id}`} className="flex items-center justify-between gap-3 py-2.5 hover:bg-[var(--pn-subtle-fill)]">
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-medium text-[var(--soc-text)]">{t.title}</p>
                    <p className="text-[11px] text-[var(--soc-faint)]">{t.agent_key || 'planner'} · {t.progress ?? 0}%</p>
                  </div>
                  <StatusBadge status={t.status} />
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="soc-card flex flex-col p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Agent Status</h2>
            <Link to="/agent-management" className="text-xs font-medium text-[var(--soc-teal)] hover:underline">
              Manage
            </Link>
          </div>
          {agents.length === 0 && !liveLoading ? (
            <p className="py-6 text-center text-xs text-[var(--soc-faint)]">
              No agents yet. Create one in <Link to="/agent-management" className="text-[var(--soc-teal)] hover:underline">Agent Studio</Link>.
            </p>
          ) : (
            <div className="divide-y divide-[var(--soc-line)]">
              {agents.slice(0, 5).map((agent) => (
                <div key={agent.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-medium text-[var(--soc-text)]">{agent.name}</p>
                    <p className="truncate text-[11px] text-[var(--soc-faint)]">
                      {demoMode
                        ? `${agent.model} · ${agent.successRate}% ok`
                        : `${agent.model_provider || 'default'} · v${agent.current_version ?? 1}`}
                    </p>
                  </div>
                  <StatusBadge status={agent.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="soc-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Recent Sessions</h2>
            <Link to="/tasks" className="text-xs font-medium text-[var(--soc-teal)] hover:underline">
              All tasks
            </Link>
          </div>
          {sessions.length === 0 && !liveLoading ? (
            <p className="py-6 text-center text-xs text-[var(--soc-faint)]">No sessions recorded yet.</p>
          ) : (
            <div className="space-y-2.5">
              {sessions.slice(0, 5).map((session) => (
                <Link
                  key={session.id}
                  to="/workspace"
                  className="block rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 transition hover:border-[var(--soc-line-strong)] hover:bg-[var(--pn-subtle-fill-hover)]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-[13px] font-medium text-[var(--soc-text)]">{session.title}</p>
                    <StatusBadge status={session.status} />
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--soc-faint)]">
                    {session.agent || session.agent_key || 'agent'} · {session.updatedAt || session.updated_at || ''}
                  </p>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="soc-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Recent Events</h2>
            <Link to="/activity" className="text-xs font-medium text-[var(--soc-teal)] hover:underline">
              Stream
            </Link>
          </div>
          {activityLogs.length === 0 && !liveLoading ? (
            <p className="py-6 text-center text-xs text-[var(--soc-faint)]">No execution events yet.</p>
          ) : (
            <div className="divide-y divide-[var(--soc-line)]">
              {activityLogs.slice(0, 5).map((log) => (
                <div key={log.id} className="py-2.5">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="soc-mono font-medium text-[var(--soc-teal)]">{log.action}</span>
                    <span className="soc-mono text-[var(--soc-faint)]">{log.ts || log.created_at || ''}</span>
                  </div>
                  <p className="mt-1 text-xs leading-snug text-[var(--soc-muted)]">{log.message}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="soc-card flex flex-col gap-4 p-5">
          <div>
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Graphs, Evidence &amp; Governance</h2>
            <p className="mt-1 text-xs text-[var(--soc-muted)]">
              Navigate directly to PhantomNet&rsquo;s PostgreSQL-backed graphs, synthetic traffic engine, evidence explorer, and simulation-only approvals.
            </p>
          </div>
          <div className="space-y-2.5">
            <Link
              to="/workflows"
              className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 transition hover:border-[var(--pn-active-border)] hover:bg-[var(--pn-active-bg)]"
            >
              <div className="flex items-center gap-3">
                <Workflow size={16} className="text-[var(--soc-teal)]" />
                <div>
                  <p className="text-[13px] font-medium text-[var(--soc-text)]">Task &amp; Agent Graph</p>
                  <p className="text-[11px] text-[var(--soc-faint)]">React Flow DAG editor</p>
                </div>
              </div>
              <ArrowUpRight size={15} className="text-[var(--soc-faint)]" />
            </Link>
            <Link
              to="/exploration-graph"
              className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 transition hover:border-[var(--pn-active-border)] hover:bg-[var(--pn-active-bg)]"
            >
              <div className="flex items-center gap-3">
                <GitBranch size={16} className="text-[var(--soc-blue)]" />
                <div>
                  <p className="text-[13px] font-medium text-[var(--soc-text)]">Exploration Graph</p>
                  <p className="text-[11px] text-[var(--soc-faint)]">D3 &amp; accessible list view</p>
                </div>
              </div>
              <ArrowUpRight size={15} className="text-[var(--soc-faint)]" />
            </Link>
            <Link
              to="/evidence"
              className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 transition hover:border-[var(--pn-active-border)] hover:bg-[var(--pn-active-bg)]"
            >
              <div className="flex items-center gap-3">
                <FileCheck2 size={16} className="text-sky-400" />
                <div>
                  <p className="text-[13px] font-medium text-[var(--soc-text)]">Evidence Explorer</p>
                  <p className="text-[11px] text-[var(--soc-faint)]">Cross-entity provenance &amp; timeline</p>
                </div>
              </div>
              <ArrowUpRight size={15} className="text-[var(--soc-faint)]" />
            </Link>
            <Link
              to="/decisions"
              className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 transition hover:border-[var(--pn-active-border)] hover:bg-[var(--pn-active-bg)]"
            >
              <div className="flex items-center gap-3">
                <ShieldCheck size={16} className="text-teal-400" />
                <div>
                  <p className="text-[13px] font-medium text-[var(--soc-text)]">Decision Governance</p>
                  <p className="text-[11px] text-[var(--soc-faint)]">Policy gates &amp; simulated outcomes</p>
                </div>
              </div>
              <ArrowUpRight size={15} className="text-[var(--soc-faint)]" />
            </Link>
          </div>
        </div>
      </div>

      {!demoMode && (
        <div className="soc-card p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[var(--soc-text)]">Runtime Health &amp; Execution Budgets</h2>
              <p className="text-[11px] text-[var(--soc-faint)]">
                Live in-process metrics and tenant token consumption (bounded labels, zero mock data).
              </p>
            </div>
            {!runtimeMetrics && !budgetSummary && (
              <span className="text-[11px] text-[var(--soc-faint)]">Metrics unavailable</span>
            )}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3">
              <p className="text-[var(--soc-faint)]">Queue Depth</p>
              <p className="soc-tabular mt-1 text-base font-semibold text-[var(--soc-text)]">
                {runtimeMetrics ? runtimeMetrics.queue_depth : '—'}
              </p>
            </div>
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3">
              <p className="text-[var(--soc-faint)]">Active Workers</p>
              <p className="soc-tabular mt-1 text-base font-semibold text-[var(--soc-text)]">
                {runtimeMetrics ? runtimeMetrics.active_workers : '—'}
              </p>
            </div>
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3">
              <p className="text-[var(--soc-faint)]">DAG Runs</p>
              <p className="soc-tabular mt-1 text-base font-semibold text-[var(--soc-text)]">
                {runtimeMetrics ? runtimeMetrics.dag_duration_seconds?.count ?? 0 : '—'}
              </p>
            </div>
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3">
              <p className="text-[var(--soc-faint)]">Tenant Tokens Used</p>
              <p className="soc-tabular mt-1 text-base font-semibold text-[var(--soc-text)]">
                {budgetSummary
                  ? `${budgetSummary.tenant_tokens_used}${budgetSummary.limits?.max_tenant_tokens ? ` / ${budgetSummary.limits.max_tenant_tokens}` : ''}`
                  : '—'}
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default OverviewPage;
