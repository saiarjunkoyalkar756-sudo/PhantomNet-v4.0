import { create } from 'zustand';
import {
  DEMO_ACTIVITY_LOGS,
  DEMO_AGENTS,
  DEMO_APPROVALS,
  DEMO_EXECUTION_SERIES,
  DEMO_FINDINGS,
  DEMO_KNOWLEDGE_GRAPH,
  DEMO_MEMORY_RECORDS,
  DEMO_PROVIDERS,
  DEMO_SESSIONS,
  DEMO_TASKS,
  DEMO_WORKFLOW_EDGES,
  DEMO_WORKFLOW_NODES,
} from '@/data/platformDemoData';
import useAuthStore from '@/store/authStore';
import {
  createAgentSession,
  createMemoryRecordApi,
  createTaskApi,
  fetchAgentSessions,
  fetchExecutionEvents,
  fetchMemoryRecords,
  fetchPlatformOverview,
  fetchTasks,
  fetchWorkflowGraph,
  saveWorkflowGraph,
  sendWorkspaceChatApi,
  updateTaskApi,
} from '@/services/platform.service';

const nowTime = () => new Date().toTimeString().slice(0, 8);
const shortTime = () => new Date().toTimeString().slice(0, 5);
const isDemo = () => Boolean(useAuthStore.getState().demoMode);

const normalizeTask = (t) => ({
  id: t.id,
  title: t.title,
  status: t.status,
  priority: t.priority,
  agentId: t.agent_key,
  agentName: t.agent_key,
  progress: t.progress ?? 0,
  createdAt: t.created_at ? String(t.created_at).slice(0, 16).replace('T', ' ') : '—',
  duration: '—',
  tokens: 0,
  sessionId: t.agent_session_id,
  summary: t.summary || '',
  steps: (t.steps || []).map((s) => ({
    id: s.id,
    title: s.title,
    status: s.status,
    duration: s.duration_ms ? `${s.duration_ms}ms` : '—',
    note: s.note || '',
  })),
  evidence: [],
});

const normalizeSession = (s) => ({
  id: s.id,
  title: s.title,
  status: s.status,
  taskId: null,
  agent: s.agent_key,
  updatedAt: s.updated_at ? String(s.updated_at).slice(0, 16).replace('T', ' ') : '—',
  messages: [],
});

const normalizeMemory = (m) => ({
  id: m.id,
  type: m.memory_type,
  title: m.title,
  content: m.content,
  source: m.source_session_id || 'workspace',
  tags: m.tags || [],
  confidence: m.confidence ?? 1.0,
  updatedAt: m.updated_at ? String(m.updated_at).slice(0, 16).replace('T', ' ') : '—',
});

const normalizeEvent = (e) => ({
  id: e.id,
  ts: e.created_at ? String(e.created_at).slice(11, 19) : nowTime(),
  level: e.level || 'info',
  actor: e.actor,
  action: e.action,
  target: e.task_id || e.session_id || 'platform',
  message: e.message || '',
});

const usePlatformStore = create((set, get) => ({
  dataMode: 'demo',
  loading: false,
  error: null,
  overviewStats: null,
  tasksTotal: DEMO_TASKS.length,
  memoryTotal: DEMO_MEMORY_RECORDS.length,
  executionSeries: DEMO_EXECUTION_SERIES,
  agents: DEMO_AGENTS,
  tasks: DEMO_TASKS,
  sessions: DEMO_SESSIONS,
  activeSessionId: DEMO_SESSIONS[0].id,
  workflowNodes: DEMO_WORKFLOW_NODES,
  workflowEdges: DEMO_WORKFLOW_EDGES,
  knowledgeGraph: DEMO_KNOWLEDGE_GRAPH,
  memoryRecords: DEMO_MEMORY_RECORDS,
  findings: DEMO_FINDINGS,
  approvals: DEMO_APPROVALS,
  providers: DEMO_PROVIDERS,
  activityLogs: DEMO_ACTIVITY_LOGS,

  clearError: () => set({ error: null }),
  setActiveSession: (sessionId) => set({ activeSessionId: sessionId }),

  syncFromApi: async () => {
    if (isDemo()) {
      set({ dataMode: 'demo', loading: false, error: null });
      return;
    }
    set({ loading: true, error: null, dataMode: 'live' });
    try {
      const [overview, taskPage, sessionPage, memoryPage, eventPage, wfGraph] = await Promise.all([
        fetchPlatformOverview(),
        fetchTasks({ limit: 50, offset: 0 }),
        fetchAgentSessions({ limit: 50, offset: 0 }),
        fetchMemoryRecords({ limit: 50, offset: 0 }),
        fetchExecutionEvents({ limit: 100 }),
        fetchWorkflowGraph(),
      ]);
      const tasks = (taskPage?.items || []).map(normalizeTask);
      const sessions = (sessionPage?.items || []).map(normalizeSession);
      const memoryRecords = (memoryPage?.items || []).map(normalizeMemory);
      const activityLogs = (eventPage?.items || []).map(normalizeEvent);
      const wfNodes = (wfGraph?.nodes || []).map((n) => ({
        id: n.node_key,
        type: 'workflow',
        position: { x: n.position_x || 0, y: n.position_y || 0 },
        data: {
          title: n.label,
          subtitle: n.node_type,
          kind: n.node_type,
          status: n.attributes?.status || 'pending',
          agent: n.attributes?.agent || 'planner',
          duration: n.attributes?.duration || '—',
          details: n.attributes?.details || '',
          collapsed: false,
        },
      }));
      const wfEdges = (wfGraph?.edges || []).map((e, i) => ({
        id: `edge-${i}-${e.source_node_key}-${e.target_node_key}`,
        source: e.source_node_key,
        target: e.target_node_key,
        label: e.relation,
        animated: false,
      }));
      set({
        overviewStats: overview,
        tasks,
        tasksTotal: taskPage?.total ?? tasks.length,
        sessions,
        activeSessionId: sessions[0]?.id || null,
        memoryRecords,
        memoryTotal: memoryPage?.total ?? memoryRecords.length,
        activityLogs,
        workflowNodes: wfNodes,
        workflowEdges: wfEdges,
        loading: false,
        error: null,
      });
    } catch (err) {
      set({
        loading: false,
        error: err?.message || 'Unable to load platform data from backend API.',
      });
    }
  },

  persistWorkflowGraph: async (nodes, edges) => {
    if (isDemo()) {
      set({ workflowNodes: nodes, workflowEdges: edges });
      return { ok: true, mode: 'demo' };
    }
    set({ loading: true, error: null });
    try {
      const payload = {
        nodes: nodes.map((n) => ({
          node_key: n.id,
          node_type: n.data?.kind || 'subtask',
          label: n.data?.title || n.id,
          position_x: Number(n.position?.x || 0),
          position_y: Number(n.position?.y || 0),
          attributes: {
            status: n.data?.status || 'pending',
            agent: n.data?.agent || 'planner',
            duration: n.data?.duration || '—',
            details: n.data?.details || '',
          },
        })),
        edges: edges.map((e) => ({
          source_node_key: e.source,
          target_node_key: e.target,
          relation: String(e.label || 'depends_on'),
          weight: 1.0,
        })),
      };
      await saveWorkflowGraph(payload);
      set({ workflowNodes: nodes, workflowEdges: edges, loading: false });
      return { ok: true, mode: 'live' };
    } catch (err) {
      set({ loading: false, error: err?.message || 'Failed to save workflow graph.' });
      return { ok: false, error: err?.message };
    }
  },

  createTask: async ({ title, priority = 'medium', agentId = 'agt-planner', prompt = '' }) => {
    if (!isDemo()) {
      set({ loading: true, error: null });
      try {
        const session = await createAgentSession({ title: title.trim(), agent_key: agentId });
        const task = await createTaskApi({
          title: title.trim(),
          priority,
          agent_key: agentId,
          agent_session_id: session.id,
          summary: prompt.trim(),
        });
        const normTask = normalizeTask(task);
        const normSession = normalizeSession(session);
        set((state) => ({
          tasks: [normTask, ...state.tasks],
          tasksTotal: state.tasksTotal + 1,
          sessions: [normSession, ...state.sessions],
          activeSessionId: normSession.id,
          loading: false,
        }));
        return { taskId: normTask.id, sessionId: normSession.id };
      } catch (err) {
        set({ loading: false, error: err?.message || 'Failed to create task.' });
        return null;
      }
    }

    const id = `tsk-${Math.floor(500 + Math.random() * 499)}`;
    const sessionId = `ses-${Math.floor(910 + Math.random() * 89)}`;
    const agent = get().agents.find((a) => a.id === agentId) || get().agents[0];
    const newTask = {
      id,
      title: title.trim(),
      status: 'running',
      priority,
      agentId: agent.id,
      agentName: agent.name,
      progress: 10,
      createdAt: 'just now',
      duration: '00m 05s',
      tokens: 420,
      sessionId,
      summary: prompt.trim() || 'Initialized in interactive demo workspace. Backend execution is simulated.',
      steps: [
        { id: `${id}-s1`, title: 'Parse objective & constraints', status: 'completed', duration: '00m 02s', note: 'Scoped to active tenant.' },
        { id: `${id}-s2`, title: 'Draft execution plan', status: 'running', duration: '00m 03s', note: `Assigned to ${agent.name}.` },
        { id: `${id}-s3`, title: 'Collect evidence & summarize', status: 'pending', duration: '—', note: 'Waiting on plan.' },
      ],
      evidence: [],
    };
    const newSession = {
      id: sessionId,
      title: title.trim(),
      status: 'active',
      taskId: id,
      agent: agent.name,
      updatedAt: 'just now',
      messages: [
        { id: `msg-${Date.now()}-u`, role: 'user', timestamp: shortTime(), content: prompt.trim() || title.trim() },
        {
          id: `msg-${Date.now()}-a`,
          role: 'assistant',
          timestamp: shortTime(),
          agent: agent.name,
          content: `Demo session created for "${title.trim()}". No external LLM call was executed because this workspace is running in Demo Mode.`,
        },
      ],
    };
    set((state) => ({
      tasks: [newTask, ...state.tasks],
      sessions: [newSession, ...state.sessions],
      activeSessionId: sessionId,
      activityLogs: [
        {
          id: `log-${Date.now()}`,
          ts: nowTime(),
          level: 'info',
          actor: agent.id,
          action: 'task.created',
          target: id,
          message: `Created demo task "${title.trim()}".`,
        },
        ...state.activityLogs,
      ],
    }));
    return { taskId: id, sessionId };
  },

  toggleTaskPause: async (taskId) => {
    const current = get().tasks.find((t) => t.id === taskId);
    if (!current || (current.status !== 'running' && current.status !== 'paused')) return;
    const nextStatus = current.status === 'running' ? 'paused' : 'running';

    if (!isDemo()) {
      try {
        await updateTaskApi(taskId, { status: nextStatus });
        set((state) => ({
          tasks: state.tasks.map((t) => (t.id === taskId ? { ...t, status: nextStatus } : t)),
        }));
      } catch (err) {
        set({ error: err?.message || 'Failed to update task status.' });
      }
      return;
    }

    set((state) => ({
      tasks: state.tasks.map((t) => (t.id === taskId ? { ...t, status: nextStatus } : t)),
      activityLogs: [
        {
          id: `log-${Date.now()}`,
          ts: nowTime(),
          level: nextStatus === 'paused' ? 'warn' : 'info',
          actor: 'operator',
          action: nextStatus === 'paused' ? 'task.paused' : 'task.resumed',
          target: taskId,
          message: `Operator ${nextStatus === 'paused' ? 'paused' : 'resumed'} task ${taskId}.`,
        },
        ...state.activityLogs,
      ],
    }));
  },

  sendWorkspaceMessage: async (sessionId, content) => {
    const trimmed = content.trim();
    if (!trimmed) return;
    const userMsg = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: trimmed,
      timestamp: shortTime(),
    };
    const currentSession = get().sessions.find((s) => s.id === sessionId);
    const history = (currentSession?.messages || []).slice(-10).map((m) => ({
      role: m.role === 'user' ? 'user' : 'assistant',
      content: m.content,
    }));
    set((state) => ({
      sessions: state.sessions.map((s) =>
        s.id === sessionId
          ? { ...s, updatedAt: 'just now', messages: [...(s.messages || []), userMsg] }
          : s
      ),
    }));
    if (!isDemo()) {
      try {
        const res = await sendWorkspaceChatApi({
          session_id: sessionId,
          message: trimmed,
          history,
          agent: currentSession?.agent || 'PhantomNet Agent',
        });
        const data = res?.data?.data ?? res?.data ?? res ?? {};
        const replyMsg = {
          id: `a-${Date.now()}`,
          role: 'assistant',
          agent: data.agent || currentSession?.agent || 'Agent',
          content: data.reply || 'Message recorded.',
          timestamp: shortTime(),
          mode: data.mode,
          provider: data.provider,
          model: data.model,
        };
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? { ...s, updatedAt: 'just now', messages: [...(s.messages || []), replyMsg] }
              : s
          ),
        }));
      } catch (err) {
        const errMsg = {
          id: `e-${Date.now()}`,
          role: 'assistant',
          agent: 'System',
          content: err?.response?.data?.detail || err?.message || 'Unable to reach AI workspace chat endpoint.',
          timestamp: shortTime(),
        };
        set((state) => ({
          error: err?.message || 'Failed to send workspace message.',
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? { ...s, messages: [...(s.messages || []), errMsg] }
              : s
          ),
        }));
      }
      return;
    }
    set((state) => ({
      sessions: state.sessions.map((s) =>
        s.id === sessionId
          ? {
              ...s,
              updatedAt: 'just now',
              messages: [
                ...s.messages,
                { id: `msg-${Date.now()}-u`, role: 'user', timestamp: shortTime(), content: trimmed },
                {
                  id: `msg-${Date.now()}-a`,
                  role: 'assistant',
                  timestamp: shortTime(),
                  agent: s.agent,
                  content: `[Demo Mode] Recorded your instruction: "${trimmed}". In a live deployment this routes to /api/platform/events and the configured model provider.`,
                },
              ],
            }
          : s
      ),
    }));
  },

  toggleAgentStatus: (agentId) => {
    set((state) => ({
      agents: state.agents.map((a) =>
        a.id === agentId ? { ...a, status: a.status === 'running' ? 'paused' : 'running' } : a
      ),
    }));
  },

  decideApproval: (approvalId, decision) => {
    set((state) => {
      const target = state.approvals.find((item) => item.id === approvalId);
      return {
        approvals: state.approvals.map((item) => (item.id === approvalId ? { ...item, status: decision } : item)),
        tasks: target
          ? state.tasks.map((t) =>
              t.id === target.taskId
                ? { ...t, status: decision === 'approved' ? 'completed' : 'paused', progress: decision === 'approved' ? 100 : t.progress }
                : t
            )
          : state.tasks,
      };
    });
  },

  updateProvider: (providerId, patch) => {
    set((state) => ({
      providers: state.providers.map((p) => (p.id === providerId ? { ...p, ...patch } : p)),
    }));
  },

  addMemoryRecord: async ({ title, type, content, tags }) => {
    const tagList = tags
      ? tags.split(',').map((t) => t.trim()).filter(Boolean)
      : ['note'];

    if (!isDemo()) {
      set({ error: null });
      try {
        const created = await createMemoryRecordApi({
          title: title.trim(),
          memory_type: type || 'semantic',
          content: content.trim(),
          tags: tagList,
        });
        set((state) => ({
          memoryRecords: [normalizeMemory(created), ...state.memoryRecords],
          memoryTotal: state.memoryTotal + 1,
        }));
      } catch (err) {
        set({ error: err?.message || 'Failed to save memory record.' });
      }
      return;
    }

    const rec = {
      id: `mem-${Date.now()}`,
      type: type || 'semantic',
      title: title.trim(),
      content: content.trim(),
      source: get().activeSessionId,
      tags: tagList,
      confidence: 1.0,
      updatedAt: 'just now',
    };
    set((state) => ({ memoryRecords: [rec, ...state.memoryRecords] }));
  },

  updateFindingStatus: (findingId, status) => {
    set((state) => ({
      findings: state.findings.map((f) => (f.id === findingId ? { ...f, status } : f)),
    }));
  },
}));

export default usePlatformStore;
