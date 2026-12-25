import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Sparkles } from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle } from '@/components/platform/PlatformBadges';

const NewTaskPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const navigate = useNavigate();
  const { agents, createTask } = usePlatformStore();
  const [title, setTitle] = useState('');
  const [priority, setPriority] = useState('medium');
  const [agentId, setAgentId] = useState(agents[0]?.id || 'agt-planner');
  const [prompt, setPrompt] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!title.trim()) return;
    const res = await createTask({ title, priority, agentId, prompt });
    if (res) {
      navigate('/workspace');
    }
  };

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-3xl space-y-6">
      <PageTitle
        eyebrow="New Task"
        title="Launch Agent Task"
        description="Define an objective, assign a primary agent, and initialize a persistent session with step tracking."
      />

      {demoMode && (
        <DemoNotice message="Task creation runs in local demo state only. No external API calls or database writes occur until connected to the backend." />
      )}

      <form onSubmit={handleSubmit} className="soc-card space-y-5 p-6">
        <div>
          <label htmlFor="task-title" className="mb-1.5 block text-xs font-medium text-[var(--soc-text)]">
            Task Title
          </label>
          <input
            id="task-title"
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., Audit authentication routes for tenant isolation"
            className="pn-input"
          />
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="task-agent" className="mb-1.5 block text-xs font-medium text-[var(--soc-text)]">
              Assigned Agent
            </label>
            <select
              id="task-agent"
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="pn-input"
            >
              {agents.map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.name} ({agent.model})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="task-priority" className="mb-1.5 block text-xs font-medium text-[var(--soc-text)]">
              Priority
            </label>
            <select
              id="task-priority"
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              className="pn-input"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="task-prompt" className="mb-1.5 block text-xs font-medium text-[var(--soc-text)]">
            Instructions &amp; Constraints
          </label>
          <textarea
            id="task-prompt"
            rows={5}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe goals, boundaries, required evidence, or files to inspect..."
            className="pn-input resize-y"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--soc-line)] pt-4">
          <span className="inline-flex items-center gap-1.5 text-xs text-[var(--soc-faint)]">
            <Sparkles size={13} className="text-[var(--soc-teal)]" />
            All mutating steps remain approval-bound.
          </span>
          <button type="submit" className="pn-btn-primary">
            Create &amp; Open Workspace
            <ArrowRight size={14} />
          </button>
        </div>
      </form>
    </div>
  );
};

export default NewTaskPage;
