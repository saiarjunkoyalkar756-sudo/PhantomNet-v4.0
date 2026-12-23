import { Bot, Pause, Play } from 'lucide-react';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const AgentManagementPage = () => {
  const { agents, toggleAgentStatus } = usePlatformStore();

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Agent Registry"
        title="Agent Management"
        description="Inspect core and optional module agents, their assigned models, capabilities, and execution metrics."
      />

      <DemoNotice />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {agents.map((agent) => (
          <article key={agent.id} className="soc-card flex flex-col justify-between p-5">
            <div>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <div className="grid h-9 w-9 place-items-center rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--soc-teal)]">
                    <Bot size={17} />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-[var(--soc-text)]">{agent.name}</h2>
                    <p className="text-[11px] text-[var(--soc-faint)]">{agent.role}</p>
                  </div>
                </div>
                <StatusBadge status={agent.status} />
              </div>

              <p className="mt-3 text-xs leading-relaxed text-[var(--soc-muted)]">
                {agent.description}
              </p>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {agent.capabilities.map((cap) => (
                  <span
                    key={cap}
                    className="soc-mono rounded-md border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2 py-0.5 text-[10px] text-[var(--soc-muted)]"
                  >
                    {cap}
                  </span>
                ))}
              </div>
            </div>

            <div className="mt-4 border-t border-[var(--soc-line)] pt-3">
              <div className="grid grid-cols-3 gap-2 text-center">
                <div>
                  <p className="soc-tabular text-sm font-semibold text-[var(--soc-text)]">
                    {agent.tasksCompleted}
                  </p>
                  <p className="text-[10px] text-[var(--soc-faint)]">Completed</p>
                </div>
                <div>
                  <p className="soc-tabular text-sm font-semibold text-[var(--soc-text)]">
                    {agent.successRate}%
                  </p>
                  <p className="text-[10px] text-[var(--soc-faint)]">Success</p>
                </div>
                <div>
                  <p className="soc-tabular text-sm font-semibold text-[var(--soc-text)]">
                    {agent.avgLatencySec}s
                  </p>
                  <p className="text-[10px] text-[var(--soc-faint)]">Latency</p>
                </div>
              </div>

              <div className="mt-3 flex items-center justify-between gap-2">
                <span className="soc-mono truncate text-[11px] text-[var(--soc-faint)]">
                  {agent.provider} / {agent.model}
                </span>
                <button
                  type="button"
                  onClick={() => toggleAgentStatus(agent.id)}
                  className="pn-btn-secondary h-7 px-2.5 text-xs"
                >
                  {agent.status === 'running' ? (
                    <>
                      <Pause size={12} /> Pause
                    </>
                  ) : (
                    <>
                      <Play size={12} /> Activate
                    </>
                  )}
                </button>
              </div>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
};

export default AgentManagementPage;
