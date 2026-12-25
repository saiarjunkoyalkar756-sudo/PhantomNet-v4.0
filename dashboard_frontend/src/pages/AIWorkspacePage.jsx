import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bot,
  CheckCircle2,
  Clock,
  FileText,
  Pause,
  Play,
  Plus,
  Send,
  User,
} from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const renderInlineCode = (text) =>
  String(text || '')
    .split(/(`[^`]+`)/g)
    .map((part, idx) =>
      part.startsWith('`') && part.endsWith('`') ? (
        <code
          key={idx}
          className="soc-mono rounded border border-[var(--soc-line)] bg-[var(--pn-subtle-fill-hover)] px-1 py-0.5 text-[11.5px] text-[var(--soc-teal)]"
        >
          {part.slice(1, -1)}
        </code>
      ) : (
        part
      )
    );

const AIWorkspacePage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const {
    sessions,
    activeSessionId,
    setActiveSession,
    tasks,
    sendWorkspaceMessage,
    toggleTaskPause,
  } = usePlatformStore();

  const [draft, setDraft] = useState('');
  const activeSession = sessions.find((s) => s.id === activeSessionId) || sessions[0];
  const linkedTask = tasks.find((t) => t.id === activeSession?.taskId) || tasks[0];

  const handleSend = (e) => {
    e.preventDefault();
    if (!draft.trim() || !activeSession) return;
    sendWorkspaceMessage(activeSession.id, draft);
    setDraft('');
  };

  return (
    <div className="soc-page soc-panel-enter mx-auto flex max-w-[1480px] flex-col gap-4">
      <PageTitle
        eyebrow="AI Workspace"
        title="Conversational Agent Workspace"
        description="Collaborate with persistent agent sessions, track step-by-step progress, and inspect cited evidence."
        actions={
          <Link to="/tasks/new" className="pn-btn-primary">
            <Plus size={14} /> New Task
          </Link>
        }
      />

      {demoMode && (
        <DemoNotice message="Messages entered here are appended locally to simulate session history. Live model inference requires a configured backend provider." />
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Session History */}
        <aside className="soc-card flex flex-col p-3 lg:col-span-3">
          <div className="mb-2 flex items-center justify-between px-1.5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)]">
              Sessions ({sessions.length})
            </p>
            <Link to="/tasks/new" className="text-xs font-medium text-[var(--soc-teal)] hover:underline">
              + New
            </Link>
          </div>
          <div className="custom-scrollbar max-h-[540px] space-y-1.5 overflow-y-auto pr-0.5">
            {sessions.map((session) => {
              const selected = session.id === activeSession?.id;
              return (
                <button
                  key={session.id}
                  type="button"
                  onClick={() => setActiveSession(session.id)}
                  className={`soc-focus w-full rounded-lg border p-3 text-left transition ${
                    selected
                      ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)]'
                      : 'border-transparent bg-[var(--pn-subtle-fill)] hover:border-[var(--soc-line)] hover:bg-[var(--pn-subtle-fill-hover)]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[13px] font-medium text-[var(--soc-text)]">
                      {session.title}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between gap-2">
                    <span className="text-[11px] text-[var(--soc-faint)]">{session.updatedAt}</span>
                    <StatusBadge status={session.status} />
                  </div>
                </button>
              );
            })}
          </div>
        </aside>

        {/* Conversation */}
        <section className="soc-card flex min-h-[560px] flex-col lg:col-span-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--soc-line)] px-4 py-3">
            <div className="min-w-0">
              <h2 className="truncate text-sm font-semibold text-[var(--soc-text)]">
                {activeSession?.title}
              </h2>
              <p className="text-[11px] text-[var(--soc-faint)]">
                {activeSession?.id} · Assigned agent: {activeSession?.agent}
              </p>
            </div>
            {activeSession && <StatusBadge status={activeSession.status} />}
          </div>

          <div className="custom-scrollbar flex-1 space-y-4 overflow-y-auto p-4">
            {activeSession?.messages.map((msg) => {
              const isUser = msg.role === 'user';
              return (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
                >
                  <div
                    className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg border text-xs ${
                      isUser
                        ? 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-text)]'
                        : 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--soc-teal)]'
                    }`}
                  >
                    {isUser ? <User size={14} /> : <Bot size={14} />}
                  </div>
                  <div
                    className={`max-w-[85%] rounded-xl border px-3.5 py-2.5 text-[13px] leading-relaxed ${
                      isUser
                        ? 'border-[var(--soc-line)] bg-[var(--soc-panel-raised)] text-[var(--soc-text)]'
                        : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-text)]'
                    }`}
                  >
                    <div className="mb-1 flex items-center justify-between gap-4 text-[10px] text-[var(--soc-faint)]">
                      <span className="font-semibold uppercase tracking-wider">
                        {isUser ? 'You' : msg.agent || 'Agent'}
                      </span>
                      <span className="soc-mono">{msg.timestamp}</span>
                    </div>
                    <p>{renderInlineCode(msg.content)}</p>
                  </div>
                </div>
              );
            })}
          </div>

          <form onSubmit={handleSend} className="border-t border-[var(--soc-line)] p-3">
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Ask an agent to investigate, plan, or summarize..."
                className="pn-input flex-1"
              />
              <button type="submit" disabled={!draft.trim()} className="pn-btn-primary h-[38px]">
                <Send size={14} />
                <span className="hidden sm:inline">Send</span>
              </button>
            </div>
          </form>
        </section>

        {/* Progress, Timeline & Evidence */}
        <aside className="flex flex-col gap-4 lg:col-span-3">
          {linkedTask && (
            <>
              <div className="soc-card p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)]">
                      Task Progress
                    </p>
                    <h3 className="mt-1 text-[13px] font-semibold text-[var(--soc-text)]">
                      {linkedTask.id}
                    </h3>
                  </div>
                  <StatusBadge status={linkedTask.status} />
                </div>

                <div className="mt-3">
                  <div className="mb-1.5 flex items-center justify-between text-[11px] text-[var(--soc-muted)]">
                    <span>Completion</span>
                    <span className="soc-tabular font-medium text-[var(--soc-text)]">
                      {linkedTask.progress}%
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--pn-subtle-fill-hover)]">
                    <div
                      className="h-full rounded-full bg-[var(--soc-teal)] transition-all duration-300"
                      style={{ width: `${linkedTask.progress}%` }}
                    />
                  </div>
                </div>

                {(linkedTask.status === 'running' || linkedTask.status === 'paused') && (
                  <button
                    type="button"
                    onClick={() => toggleTaskPause(linkedTask.id)}
                    className="pn-btn-secondary mt-3 w-full text-xs"
                  >
                    {linkedTask.status === 'running' ? (
                      <>
                        <Pause size={13} /> Pause Task
                      </>
                    ) : (
                      <>
                        <Play size={13} /> Resume Task
                      </>
                    )}
                  </button>
                )}

                <div className="mt-4 space-y-2.5 border-t border-[var(--soc-line)] pt-3">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)]">
                    Activity Timeline
                  </p>
                  {linkedTask.steps.map((step) => (
                    <div key={step.id} className="flex items-start gap-2.5">
                      {step.status === 'completed' ? (
                        <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-[var(--soc-teal)]" />
                      ) : (
                        <Clock size={14} className="mt-0.5 shrink-0 text-[var(--soc-faint)]" />
                      )}
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-[var(--soc-text)]">{step.title}</p>
                        <p className="text-[11px] text-[var(--soc-faint)]">{step.note}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="soc-card p-4">
                <p className="text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)]">
                  Evidence References ({linkedTask.evidence.length})
                </p>
                {linkedTask.evidence.length === 0 ? (
                  <p className="mt-2 text-xs text-[var(--soc-faint)]">
                    No evidence attached yet.
                  </p>
                ) : (
                  <div className="mt-2.5 space-y-2">
                    {linkedTask.evidence.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-2.5 py-2 text-xs"
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <FileText size={13} className="shrink-0 text-[var(--soc-blue)]" />
                          <span className="soc-mono truncate text-[var(--soc-text)]">{ev.label}</span>
                        </span>
                        <span className="soc-tabular shrink-0 text-[10px] text-[var(--soc-faint)]">
                          {Math.round(ev.confidence * 100)}%
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </aside>
      </div>
    </div>
  );
};

export default AIWorkspacePage;
