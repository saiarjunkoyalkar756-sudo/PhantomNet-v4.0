import { useMemo } from 'react';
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
  GitBranch,
  ListChecks,
  MessageSquare,
  Plus,
  Workflow,
} from 'lucide-react';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

// eslint-disable-next-line no-unused-vars
const MetricCard = ({ label, value, hint, icon: Icon, accent }) => (
  <div className="soc-card p-4 sm:p-5">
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

const OverviewPage = () => {
  const { executionSeries, tasks, agents, sessions, activityLogs, approvals } = usePlatformStore();

  const stats = useMemo(() => {
    const activeTasks = tasks.filter((t) => t.status === 'running' || t.status === 'awaiting_approval').length;
    const completedTasks = tasks.filter((t) => t.status === 'completed').length;
    const runningAgents = agents.filter((a) => a.status === 'running').length;
    const pendingApprovals = approvals.filter((a) => a.status === 'pending').length;
    const avgSuccess =
      agents.length > 0
        ? (agents.reduce((acc, a) => acc + a.successRate, 0) / agents.length).toFixed(1)
        : '0.0';
    return { activeTasks, completedTasks, runningAgents, pendingApprovals, avgSuccess };
  }, [tasks, agents, approvals]);

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-6">
      <PageTitle
        eyebrow="Platform Overview"
        title="Agent Operations Center"
        description="Monitor active tasks, agent sessions, execution trends, and human approval gates across your workspace."
        actions={
          <>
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

      <DemoNotice message="Overview metrics, charts, and activity events are generated from local demo fixtures. Backend APIs remain untouched and ready for wiring." />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Active Tasks"
          value={stats.activeTasks}
          hint={`${stats.pendingApprovals} awaiting approval`}
          icon={ListChecks}
          accent="var(--soc-teal)"
        />
        <MetricCard
          label="Completed Tasks"
          value={stats.completedTasks}
          hint={`${tasks.length} total tracked tasks`}
          icon={CheckCircle2}
          accent="var(--soc-blue)"
        />
        <MetricCard
          label="Running Agents"
          value={`${stats.runningAgents} / ${agents.length}`}
          hint="Core & optional modules"
          icon={Bot}
          accent="var(--soc-violet)"
        />
        <MetricCard
          label="Task Success Rate"
          value={`${stats.avgSuccess}%`}
          hint="Rolling average across agents"
          icon={Workflow}
          accent="var(--soc-sev-ok)"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="soc-card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[var(--soc-text)]">Execution Activity</h2>
              <p className="text-xs text-[var(--soc-faint)]">
                Daily completed vs. active agent tasks (demo series)
              </p>
            </div>
            <Link
              to="/activity"
              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--soc-teal)] hover:underline"
            >
              View logs <ArrowUpRight size={13} />
            </Link>
          </div>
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
                <Area
                  type="monotone"
                  dataKey="completed"
                  name="Completed"
                  stroke="#14b8a6"
                  strokeWidth={2}
                  fill="url(#pnCompletedGrad)"
                />
                <Area
                  type="monotone"
                  dataKey="running"
                  name="Running"
                  stroke="#60a5fa"
                  strokeWidth={2}
                  fill="url(#pnRunningGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="soc-card flex flex-col p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Agent Status</h2>
            <Link to="/agent-management" className="text-xs font-medium text-[var(--soc-teal)] hover:underline">
              Manage
            </Link>
          </div>
          <div className="divide-y divide-[var(--soc-line)]">
            {agents.slice(0, 5).map((agent) => (
              <div key={agent.id} className="flex items-center justify-between gap-3 py-2.5">
                <div className="min-w-0">
                  <p className="truncate text-[13px] font-medium text-[var(--soc-text)]">{agent.name}</p>
                  <p className="truncate text-[11px] text-[var(--soc-faint)]">
                    {agent.model} · {agent.successRate}% ok
                  </p>
                </div>
                <StatusBadge status={agent.status} />
              </div>
            ))}
          </div>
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
          <div className="space-y-2.5">
            {sessions.map((session) => (
              <Link
                key={session.id}
                to="/workspace"
                className="block rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 transition hover:border-[var(--soc-line-strong)] hover:bg-[var(--pn-subtle-fill-hover)]"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="truncate text-[13px] font-medium text-[var(--soc-text)]">
                    {session.title}
                  </p>
                  <StatusBadge status={session.status} />
                </div>
                <p className="mt-1 text-[11px] text-[var(--soc-faint)]">
                  {session.agent} · {session.updatedAt}
                </p>
              </Link>
            ))}
          </div>
        </div>

        <div className="soc-card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Recent Events</h2>
            <Link to="/activity" className="text-xs font-medium text-[var(--soc-teal)] hover:underline">
              Stream
            </Link>
          </div>
          <div className="divide-y divide-[var(--soc-line)]">
            {activityLogs.slice(0, 5).map((log) => (
              <div key={log.id} className="py-2.5">
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="soc-mono font-medium text-[var(--soc-teal)]">{log.action}</span>
                  <span className="soc-mono text-[var(--soc-faint)]">{log.ts}</span>
                </div>
                <p className="mt-1 text-xs leading-snug text-[var(--soc-muted)]">{log.message}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="soc-card flex flex-col gap-4 p-5">
          <div>
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Interactive Graphs</h2>
            <p className="mt-1 text-xs text-[var(--soc-muted)]">
              Explore live task DAGs and force-directed knowledge relationships backed by clean relational graph models.
            </p>
          </div>
          <div className="mt-4 space-y-2.5">
            <Link
              to="/workflows"
              className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3.5 transition hover:border-[var(--pn-active-border)] hover:bg-[var(--pn-active-bg)]"
            >
              <div className="flex items-center gap-3">
                <Workflow size={18} className="text-[var(--soc-teal)]" />
                <div>
                  <p className="text-[13px] font-medium text-[var(--soc-text)]">Task &amp; Agent Graph</p>
                  <p className="text-[11px] text-[var(--soc-faint)]">React Flow DAG with zoom, drag &amp; inspector</p>
                </div>
              </div>
              <ArrowUpRight size={15} className="text-[var(--soc-faint)]" />
            </Link>
            <Link
              to="/exploration-graph"
              className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3.5 transition hover:border-[var(--pn-active-border)] hover:bg-[var(--pn-active-bg)]"
            >
              <div className="flex items-center gap-3">
                <GitBranch size={18} className="text-[var(--soc-blue)]" />
                <div>
                  <p className="text-[13px] font-medium text-[var(--soc-text)]">Exploration Graph</p>
                  <p className="text-[11px] text-[var(--soc-faint)]">D3 force-directed knowledge &amp; evidence web</p>
                </div>
              </div>
              <ArrowUpRight size={15} className="text-[var(--soc-faint)]" />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};

export default OverviewPage;
