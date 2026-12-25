import { useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle, SeverityBadge } from '@/components/platform/PlatformBadges';

const ActivityLogsPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { activityLogs } = usePlatformStore();
  const [query, setQuery] = useState('');
  const [level, setLevel] = useState('all');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return activityLogs.filter((log) => {
      if (level !== 'all' && log.level !== level) return false;
      if (!q) return true;
      return (
        log.message.toLowerCase().includes(q) ||
        log.action.toLowerCase().includes(q) ||
        log.actor.toLowerCase().includes(q) ||
        log.target.toLowerCase().includes(q)
      );
    });
  }, [activityLogs, query, level]);

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Activity & Logs"
        title="Execution Audit Stream"
        description="Chronological trail of task transitions, workspace messages, memory updates, and approval decisions."
      />

      {demoMode && <DemoNotice />}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative max-w-sm flex-1">
          <Search
            size={14}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--soc-faint)]"
          />
          <input
            id="logs-search"
            name="logs-search"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter logs by action, actor, or target..."
            className="pn-input pn-input-search"
          />
        </div>
        <div className="flex gap-1.5">
          {['all', 'info', 'warn'].map((lvl) => (
            <button
              key={lvl}
              type="button"
              onClick={() => setLevel(lvl)}
              className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium uppercase transition ${
                level === lvl
                  ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {lvl}
            </button>
          ))}
        </div>
      </div>

      <div className="soc-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[700px] text-left text-[12px]">
            <thead className="border-b border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[10px] uppercase tracking-wider text-[var(--soc-faint)]">
              <tr>
                <th className="px-4 py-2.5 font-medium">Time</th>
                <th className="px-4 py-2.5 font-medium">Level</th>
                <th className="px-4 py-2.5 font-medium">Actor</th>
                <th className="px-4 py-2.5 font-medium">Action</th>
                <th className="px-4 py-2.5 font-medium">Target</th>
                <th className="px-4 py-2.5 font-medium">Message</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--soc-line)]">
              {filtered.map((log) => (
                <tr key={log.id} className="hover:bg-[var(--pn-subtle-fill)]">
                  <td className="soc-mono px-4 py-2.5 text-[var(--soc-faint)]">{log.ts}</td>
                  <td className="px-4 py-2.5">
                    <SeverityBadge severity={log.level} />
                  </td>
                  <td className="soc-mono px-4 py-2.5 text-[var(--soc-text)]">{log.actor}</td>
                  <td className="soc-mono px-4 py-2.5 text-[var(--soc-teal)]">{log.action}</td>
                  <td className="soc-mono px-4 py-2.5 text-[var(--soc-muted)]">{log.target}</td>
                  <td className="px-4 py-2.5 text-[var(--soc-muted)]">{log.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default ActivityLogsPage;
