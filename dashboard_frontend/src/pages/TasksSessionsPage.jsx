import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Pause, Play, Plus, Search } from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  DemoNotice,
  PageTitle,
  SeverityBadge,
  StatusBadge,
} from '@/components/platform/PlatformBadges';

const TasksSessionsPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { tasks, toggleTaskPause, setActiveSession } = usePlatformStore();
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tasks.filter((t) => {
      if (statusFilter !== 'all' && t.status !== statusFilter) return false;
      if (!q) return true;
      return (
        t.title.toLowerCase().includes(q) ||
        t.id.toLowerCase().includes(q) ||
        t.agentName.toLowerCase().includes(q)
      );
    });
  }, [tasks, query, statusFilter]);

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Tasks & Sessions"
        title="Task Queue & History"
        description="Track running, paused, completed, and approval-gated agent tasks."
        actions={
          <Link to="/tasks/new" className="pn-btn-primary">
            <Plus size={14} /> New Task
          </Link>
        }
      />

      {demoMode && <DemoNotice />}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative max-w-sm flex-1">
          <Search
            size={14}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--soc-faint)]"
          />
          <input
            id="tasks-search"
            name="tasks-search"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search tasks, IDs, or agents..."
            className="pn-input pn-input-search"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {['all', 'running', 'paused', 'awaiting_approval', 'completed'].map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium capitalize transition ${
                statusFilter === st
                  ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {st.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      <div className="soc-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-[13px]">
            <thead className="border-b border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[11px] uppercase tracking-wider text-[var(--soc-faint)]">
              <tr>
                <th className="px-4 py-3 font-medium">Task</th>
                <th className="px-4 py-3 font-medium">Agent</th>
                <th className="px-4 py-3 font-medium">Priority</th>
                <th className="px-4 py-3 font-medium">Progress</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--soc-line)]">
              {filtered.map((task) => (
                <tr key={task.id} className="transition hover:bg-[var(--pn-subtle-fill)]">
                  <td className="px-4 py-3.5">
                    <Link
                      to={`/tasks/${task.id}`}
                      className="font-medium text-[var(--soc-text)] hover:text-[var(--soc-teal)] hover:underline"
                    >
                      {task.title}
                    </Link>
                    <div className="soc-mono mt-0.5 text-[11px] text-[var(--soc-faint)]">
                      {task.id} · {task.createdAt} · {task.duration}
                    </div>
                  </td>
                  <td className="px-4 py-3.5 text-[var(--soc-muted)]">{task.agentName}</td>
                  <td className="px-4 py-3.5">
                    <SeverityBadge severity={task.priority === 'high' ? 'high' : task.priority === 'medium' ? 'medium' : 'low'} />
                  </td>
                  <td className="px-4 py-3.5">
                    <div className="flex items-center gap-2">
                      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-[var(--pn-subtle-fill-hover)]">
                        <div
                          className="h-full rounded-full bg-[var(--soc-teal)]"
                          style={{ width: `${task.progress}%` }}
                        />
                      </div>
                      <span className="soc-tabular text-xs text-[var(--soc-muted)]">{task.progress}%</span>
                    </div>
                  </td>
                  <td className="px-4 py-3.5">
                    <StatusBadge status={task.status} />
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      {(task.status === 'running' || task.status === 'paused') && (
                        <button
                          type="button"
                          onClick={() => toggleTaskPause(task.id)}
                          className="pn-btn-secondary h-7 px-2 text-xs"
                          title={task.status === 'running' ? 'Pause task' : 'Resume task'}
                        >
                          {task.status === 'running' ? <Pause size={12} /> : <Play size={12} />}
                        </button>
                      )}
                      <Link
                        to="/workspace"
                        onClick={() => setActiveSession(task.sessionId)}
                        className="pn-btn-secondary h-7 px-2.5 text-xs"
                      >
                        Open
                      </Link>
                    </div>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-[var(--soc-faint)]">
                    No tasks match your current filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default TasksSessionsPage;
