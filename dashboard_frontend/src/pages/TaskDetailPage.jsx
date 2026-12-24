import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle2,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  Square,
  Zap,
} from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  cancelTaskApi,
  fetchProviderUsageApi,
  fetchTaskById,
  fetchTaskCheckpoints,
  fetchTaskIntents,
  fetchTaskInteractions,
  fetchTaskTimelineApi,
  pauseTaskApi,
  respondTaskInteraction,
  resumeTaskApi,
  retryTaskApi,
  runTaskApi,
  searchMemoryApi,
} from '@/services/platform.service';
import { subscribeTaskEvents } from '@/services/taskEvents';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const TABS = [
  'Overview',
  'Execution Steps',
  'Intents',
  'Events & Logs',
  'Checkpoints',
  'Memory',
  'Human Interactions',
  'Usage',
];

const TaskDetailPage = () => {
  const { taskId } = useParams();
  const demoMode = useAuthStore((s) => s.demoMode);
  const demoTasks = usePlatformStore((s) => s.tasks);
  const demoLogs = usePlatformStore((s) => s.activityLogs);
  const demoMemory = usePlatformStore((s) => s.memoryRecords);

  const [tab, setTab] = useState('Overview');
  const [task, setTask] = useState(null);
  const [intents, setIntents] = useState([]);
  const [checkpoints, setCheckpoints] = useState([]);
  const [events, setEvents] = useState([]);
  const [memories, setMemories] = useState([]);
  const [interactions, setInteractions] = useState([]);
  const [usage, setUsage] = useState({ total_input_tokens: 0, total_output_tokens: 0, items: [] });
  const [timeline, setTimeline] = useState([]);
  const [timelineError, setTimelineError] = useState('');
  const [sseStatus, setSseStatus] = useState('idle');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [replyDrafts, setReplyDrafts] = useState({});

  const loadAll = useCallback(async () => {
    setError(null);
    if (demoMode) {
      const found = demoTasks.find((t) => t.id === taskId) || demoTasks[0];
      setTask(found || null);
      setIntents([]);
      setCheckpoints([]);
      setEvents(demoLogs.filter((l) => l.target === found?.id));
      setMemories(demoMemory);
      setInteractions([]);
      setUsage({ total_input_tokens: 0, total_output_tokens: 0, items: [] });
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [t, intRes, cpRes, memRes, iaRes, uRes, tlRes] = await Promise.allSettled([
        fetchTaskById(taskId),
        fetchTaskIntents(taskId),
        fetchTaskCheckpoints(taskId),
        searchMemoryApi({ limit: 20 }),
        fetchTaskInteractions(taskId),
        fetchProviderUsageApi(taskId),
        fetchTaskTimelineApi(taskId, { limit: 200 }),
      ]);
      if (t.status === 'fulfilled') setTask(t.value);
      if (intRes.status === 'fulfilled') setIntents(intRes.value?.items || []);
      if (cpRes.status === 'fulfilled') setCheckpoints(cpRes.value?.items || []);
      if (memRes.status === 'fulfilled') setMemories(memRes.value?.items || []);
      if (iaRes.status === 'fulfilled') setInteractions(iaRes.value?.items || []);
      if (uRes.status === 'fulfilled') setUsage(uRes.value || { total_input_tokens: 0, total_output_tokens: 0, items: [] });
      if (tlRes.status === 'fulfilled') {
        const td = tlRes.value?.data?.data ?? tlRes.value?.data ?? tlRes.value ?? {};
        setTimeline(td.items || []);
        setTimelineError('');
      } else {
        setTimelineError('Trace timeline unavailable.');
      }
      if (t.status === 'rejected') {
        setError(t.reason?.message || 'Unable to load task details.');
      }
    } catch (err) {
      setError(err?.message || 'Unable to load task details.');
    } finally {
      setLoading(false);
    }
  }, [demoMode, taskId, demoTasks, demoLogs, demoMemory]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (demoMode || !taskId) return undefined;
    const stop = subscribeTaskEvents(taskId, {
      follow: true,
      onStatus: setSseStatus,
      onEvent: (ev) => {
        setEvents((prev) => (prev.some((e) => e.id === ev.id) ? prev : [...prev, ev]));
      },
      onError: () => setSseStatus('disconnected'),
    });
    return stop;
  }, [demoMode, taskId]);

  const runAction = async (fn) => {
    if (demoMode) return;
    setError(null);
    try {
      await fn(taskId);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Task action failed.');
    }
  };

  const handleRespond = async (interactionId) => {
    const text = (replyDrafts[interactionId] || '').trim();
    if (!text) return;
    setError(null);
    try {
      await respondTaskInteraction(interactionId, text);
      setReplyDrafts((prev) => ({ ...prev, [interactionId]: '' }));
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to submit response.');
    }
  };

  if (loading) {
    return (
      <div className="soc-page mx-auto max-w-[1400px] space-y-4">
        <div className="soc-skeleton h-10 w-64" />
        <div className="soc-skeleton h-48 w-full" />
      </div>
    );
  }

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1400px] space-y-5">
      <div className="flex items-center gap-2 text-xs text-[var(--soc-muted)]">
        <Link to="/tasks" className="inline-flex items-center gap-1 hover:text-[var(--soc-text)]">
          <ArrowLeft size={13} /> Back to Tasks
        </Link>
      </div>

      <PageTitle
        eyebrow={`Task Detail · ${taskId}`}
        title={task?.title || 'Task Not Found'}
        description={task?.summary || 'Inspect lifecycle, intents, checkpoints, live events, memory, interactions, and usage.'}
        actions={
          !demoMode && task && (
            <>
              <button type="button" onClick={() => runAction(runTaskApi)} className="pn-btn-primary">
                <Zap size={13} /> Run
              </button>
              <button type="button" onClick={() => runAction(pauseTaskApi)} className="pn-btn-secondary">
                <Pause size={13} /> Pause
              </button>
              <button type="button" onClick={() => runAction(resumeTaskApi)} className="pn-btn-secondary">
                <Play size={13} /> Resume
              </button>
              <button type="button" onClick={() => runAction(cancelTaskApi)} className="pn-btn-secondary">
                <Square size={13} /> Cancel
              </button>
              <button type="button" onClick={() => runAction(retryTaskApi)} className="pn-btn-secondary">
                <RotateCcw size={13} /> Retry
              </button>
              <button type="button" onClick={loadAll} className="pn-btn-secondary">
                <RefreshCw size={13} />
              </button>
            </>
          )
        }
      />

      {demoMode && <DemoNotice message="Viewing local demo task details. Live SSE streaming, intents, checkpoints, and tool executions require an authenticated backend connection." />}
      {error && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2.5 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {task?.checkpoint && (task.checkpoint.trace_id || task.checkpoint.budget_status) && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-surface)] px-4 py-2 text-xs">
          {task.checkpoint.trace_id && (
            <span className="font-mono text-[var(--soc-muted)]">
              Trace: <span className="text-[var(--soc-text)]">{task.checkpoint.trace_id}</span>
            </span>
          )}
          {task.checkpoint.budget_status && (
            <span
              className={`rounded-full px-2.5 py-0.5 font-medium ${
                task.checkpoint.budget_status.status === 'exhausted'
                  ? 'border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] text-[var(--soc-sev-critical)]'
                  : 'border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-text)]'
              }`}
            >
              {task.checkpoint.budget_status.status === 'exhausted'
                ? `Budget exhausted: ${task.checkpoint.budget_status.reason || 'limit reached'}`
                : `Budget OK · ${task.checkpoint.budget_status.task_tokens ?? 0} task tokens · ${task.checkpoint.budget_status.elapsed_sec ?? 0}s`}
            </span>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 border-b border-[var(--soc-line)] pb-2">
        {TABS.map((name) => (
          <button
            key={name}
            type="button"
            onClick={() => setTab(name)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              tab === name
                ? 'border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                : 'border border-transparent text-[var(--soc-muted)] hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]'
            }`}
          >
            {name}
          </button>
        ))}
      </div>

      {tab === 'Overview' && task && (() => {
        const planEv = events.find(
          (e) =>
            e.action === 'planner.plan_created' &&
            e.payload?.plan_source &&
            e.payload.plan_source !== 'reconcile'
        );
        const planSource = planEv?.payload?.plan_source || null;
        const snap = task.checkpoint?.agent_snapshot || null;
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
              <div className="soc-card p-4">
                <p className="text-[11px] text-[var(--soc-faint)]">Status</p>
                <div className="mt-2"><StatusBadge status={task.status} /></div>
              </div>
              <div className="soc-card p-4">
                <p className="text-[11px] text-[var(--soc-faint)]">Progress</p>
                <p className="soc-tabular mt-1.5 text-xl font-semibold text-[var(--soc-text)]">{task.progress ?? 0}%</p>
              </div>
              <div className="soc-card p-4">
                <p className="text-[11px] text-[var(--soc-faint)]">Priority</p>
                <p className="mt-1.5 text-sm font-medium capitalize text-[var(--soc-text)]">{task.priority}</p>
              </div>
              <div className="soc-card p-4">
                <p className="text-[11px] text-[var(--soc-faint)]">Event Stream</p>
                <p className="mt-1.5 text-sm font-medium capitalize text-[var(--soc-teal)]">{demoMode ? 'demo' : sseStatus}</p>
              </div>
            </div>
            {(planSource || snap) && (
              <div className="soc-card flex flex-wrap items-center gap-4 p-4 text-xs">
                {planSource && (
                  <div>
                    <span className="text-[var(--soc-faint)]">Plan source: </span>
                    <span className="font-medium text-[var(--soc-text)]">
                      {planSource === 'llm'
                        ? `LLM (${planEv?.payload?.provider || 'configured'})`
                        : planSource === 'deterministic_fallback'
                          ? 'Deterministic fallback planner'
                          : planSource}
                    </span>
                  </div>
                )}
                {snap && (
                  <div>
                    <span className="text-[var(--soc-faint)]">Pinned agent: </span>
                    <span className="font-medium text-[var(--soc-text)]">
                      {snap.name || snap.agent_id} (v{snap.version_number ?? '?'})
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })()}

      {tab === 'Execution Steps' && (
        <div className="soc-card divide-y divide-[var(--soc-line)]">
          {(task?.steps || []).length === 0 ? (
            <p className="p-6 text-center text-xs text-[var(--soc-faint)]">No persisted steps recorded yet.</p>
          ) : (
            (task?.steps || []).map((s) => (
              <div key={s.id} className="flex items-center justify-between gap-3 px-4 py-3 text-xs">
                <div className="flex items-center gap-2.5">
                  <CheckCircle2 size={14} className="text-[var(--soc-teal)]" />
                  <div>
                    <p className="font-medium text-[var(--soc-text)]">{s.title}</p>
                    {s.note && <p className="text-[var(--soc-faint)]">{s.note}</p>}
                  </div>
                </div>
                <StatusBadge status={s.status} />
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'Intents' && (
        <div className="soc-card divide-y divide-[var(--soc-line)]">
          {intents.length === 0 ? (
            <p className="p-6 text-center text-xs text-[var(--soc-faint)]">No planner intents queued yet.</p>
          ) : (
            intents.map((item) => (
              <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs">
                <div>
                  <p className="font-medium text-[var(--soc-text)]">{item.title}</p>
                  <p className="soc-mono text-[10px] text-[var(--soc-faint)]">
                    {item.idempotency_key} · attempts {item.attempts}/{item.max_attempts}
                  </p>
                </div>
                <StatusBadge status={item.status} />
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'Events & Logs' && (
        <div className="space-y-4">
          <div className="soc-card divide-y divide-[var(--soc-line)]">
            {events.length === 0 ? (
              <p className="p-6 text-center text-xs text-[var(--soc-faint)]">Waiting for execution events...</p>
            ) : (
              events.map((ev) => (
                <div key={ev.id} className="flex items-start justify-between gap-3 px-4 py-2.5 text-xs">
                  <div>
                    <span className="soc-mono font-medium text-[var(--soc-teal)]">{ev.action}</span>
                    <span className="ml-2 text-[var(--soc-muted)]">{ev.message}</span>
                  </div>
                  <span className="soc-mono shrink-0 text-[10px] text-[var(--soc-faint)]">{ev.actor}</span>
                </div>
              ))
            )}
          </div>

          {!demoMode && (
            <div className="soc-card p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--soc-muted)]">
                Chronological Trace Timeline
              </h3>
              {timelineError ? (
                <p className="mt-2 text-xs text-[var(--soc-sev-critical)]">{timelineError}</p>
              ) : timeline.length === 0 ? (
                <p className="mt-2 text-xs text-[var(--soc-faint)]">No persisted trace timeline events yet.</p>
              ) : (
                <div className="mt-2 divide-y divide-[var(--soc-line)]">
                  {timeline.map((ev) => (
                    <div key={ev.id} className="flex flex-wrap items-start justify-between gap-2 py-2 text-xs">
                      <div>
                        <span className="soc-mono font-medium text-[var(--soc-teal)]">{ev.action}</span>
                        <span className="ml-2 text-[var(--soc-muted)]">{ev.message}</span>
                        {ev.payload?.trace_id && (
                          <span className="soc-mono ml-2 text-[10px] text-[var(--soc-faint)]">
                            trace={ev.payload.trace_id}
                          </span>
                        )}
                      </div>
                      <span className="soc-mono shrink-0 text-[10px] text-[var(--soc-faint)]">
                        {ev.actor} · {ev.created_at || ''}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'Checkpoints' && (
        <div className="soc-card divide-y divide-[var(--soc-line)]">
          {checkpoints.length === 0 ? (
            <p className="p-6 text-center text-xs text-[var(--soc-faint)]">No checkpoints saved yet.</p>
          ) : (
            checkpoints.map((cp) => (
              <div key={cp.id} className="flex items-center justify-between gap-3 px-4 py-3 text-xs">
                <div>
                  <p className="soc-mono font-medium text-[var(--soc-text)]">Checkpoint #{cp.sequence_no}</p>
                  <p className="text-[var(--soc-faint)]">{cp.created_at}</p>
                </div>
                <StatusBadge status={cp.task_status} />
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'Memory' && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {memories.length === 0 ? (
            <p className="soc-card p-6 text-center text-xs text-[var(--soc-faint)] md:col-span-2">No memory records found.</p>
          ) : (
            memories.map((m) => (
              <div key={m.id} className="soc-card p-4 text-xs">
                <p className="font-semibold text-[var(--soc-text)]">{m.title}</p>
                <p className="mt-1 text-[var(--soc-muted)]">{m.content}</p>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'Human Interactions' && (
        <div className="space-y-3">
          {interactions.length === 0 ? (
            <p className="soc-card p-6 text-center text-xs text-[var(--soc-faint)]">No clarification or approval requests.</p>
          ) : (
            interactions.map((ia) => (
              <div key={ia.id} className="soc-card space-y-2.5 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <p className="font-medium text-[var(--soc-text)]">{ia.question}</p>
                  <StatusBadge status={ia.status} />
                </div>
                {ia.status === 'pending' ? (
                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      value={replyDrafts[ia.id] || ''}
                      onChange={(e) => setReplyDrafts((p) => ({ ...p, [ia.id]: e.target.value }))}
                      placeholder="Enter response..."
                      className="pn-input flex-1"
                    />
                    <button type="button" onClick={() => handleRespond(ia.id)} className="pn-btn-primary h-[36px]">
                      <Send size={13} /> Respond
                    </button>
                  </div>
                ) : (
                  <p className="text-[var(--soc-muted)]">Response: {ia.response_text}</p>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'Usage' && (
        <div className="soc-card space-y-3 p-5 text-xs">
          <div className="flex flex-wrap gap-6">
            <div>
              <p className="text-[var(--soc-faint)]">Reported Input Tokens</p>
              <p className="soc-tabular text-lg font-semibold text-[var(--soc-text)]">{usage.total_input_tokens}</p>
            </div>
            <div>
              <p className="text-[var(--soc-faint)]">Reported Output Tokens</p>
              <p className="soc-tabular text-lg font-semibold text-[var(--soc-text)]">{usage.total_output_tokens}</p>
            </div>
          </div>
          {usage.items.length === 0 && (
            <p className="text-[var(--soc-faint)]">No LLM provider usage recorded for this task.</p>
          )}
        </div>
      )}
    </div>
  );
};

export default TaskDetailPage;
