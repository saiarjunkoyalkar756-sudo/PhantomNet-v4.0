import { beforeEach, describe, expect, it, vi } from 'vitest';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import * as platformService from '@/services/platform.service';

vi.mock('@/services/platform.service', () => ({
  fetchPlatformOverview: vi.fn(),
  fetchAgentSessions: vi.fn(),
  createAgentSession: vi.fn(),
  updateAgentSession: vi.fn(),
  fetchTasks: vi.fn(),
  fetchTaskById: vi.fn(),
  createTaskApi: vi.fn(),
  updateTaskApi: vi.fn(),
  fetchTaskSteps: vi.fn(),
  fetchAgentStates: vi.fn(),
  upsertAgentState: vi.fn(),
  fetchMemoryRecords: vi.fn(),
  createMemoryRecordApi: vi.fn(),
  updateMemoryRecordApi: vi.fn(),
  fetchExecutionEvents: vi.fn(),
  appendExecutionEventApi: vi.fn(),
  fetchWorkflowGraph: vi.fn(),
  saveWorkflowGraph: vi.fn(),
}));

const resetToLiveMode = () => {
  useAuthStore.setState({
    demoMode: false,
    accessToken: 'test-token',
    user: { id: 'u1', email: 'op@example.local', role: 'analyst', tenant_id: 't1' },
    loading: false,
  });
  usePlatformStore.setState({
    dataMode: 'live',
    loading: false,
    error: null,
    overviewStats: null,
    tasks: [],
    tasksTotal: 0,
    sessions: [],
    activeSessionId: null,
    memoryRecords: [],
    memoryTotal: 0,
    activityLogs: [],
    workflowNodes: [],
    workflowEdges: [],
  });
};

describe('platformStore live API integration', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetToLiveMode();
  });

  it('syncs overview, tasks, sessions, memory, events, and workflow graph from API', async () => {
    platformService.fetchPlatformOverview.mockResolvedValue({
      active_tasks: 1,
      completed_tasks: 2,
      total_tasks: 3,
      total_sessions: 1,
      total_memory_records: 1,
      total_events: 1,
    });
    platformService.fetchTasks.mockResolvedValue({
      items: [
        {
          id: 'task-1',
          title: 'Plan migration',
          status: 'running',
          priority: 'high',
          agent_key: 'planner',
          progress: 50,
          created_at: '2026-12-23T10:00:00Z',
          steps: [{ id: 's1', title: 'Audit', status: 'completed', duration_ms: 120, note: 'ok' }],
        },
      ],
      total: 12,
    });
    platformService.fetchAgentSessions.mockResolvedValue({
      items: [{ id: 'ses-1', title: 'Session 1', status: 'active', agent_key: 'planner', updated_at: '2026-12-23T10:00:00Z' }],
      total: 1,
    });
    platformService.fetchMemoryRecords.mockResolvedValue({
      items: [{ id: 'mem-1', memory_type: 'semantic', title: 'Fact', content: 'Body', tags: ['db'], confidence: 0.9, updated_at: '2026-12-23T10:00:00Z' }],
      total: 5,
    });
    platformService.fetchExecutionEvents.mockResolvedValue({
      items: [{ id: 'ev-1', level: 'info', actor: 'planner', action: 'task.created', task_id: 'task-1', message: 'Created', created_at: '2026-12-23T10:00:00Z' }],
    });
    platformService.fetchWorkflowGraph.mockResolvedValue({
      nodes: [{ node_key: 'n1', node_type: 'task', label: 'Start', position_x: 10, position_y: 20, attributes: { status: 'running' } }],
      edges: [],
    });

    await usePlatformStore.getState().syncFromApi();
    const state = usePlatformStore.getState();

    expect(state.loading).toBe(false);
    expect(state.error).toBeNull();
    expect(state.dataMode).toBe('live');
    expect(state.tasksTotal).toBe(12);
    expect(state.memoryTotal).toBe(5);
    expect(state.tasks[0].title).toBe('Plan migration');
    expect(state.tasks[0].steps[0].duration).toBe('120ms');
    expect(state.sessions[0].id).toBe('ses-1');
    expect(state.activeSessionId).toBe('ses-1');
    expect(state.workflowNodes[0].id).toBe('n1');
  });

  it('handles empty API responses cleanly', async () => {
    platformService.fetchPlatformOverview.mockResolvedValue({ active_tasks: 0, completed_tasks: 0, total_tasks: 0 });
    platformService.fetchTasks.mockResolvedValue({ items: [], total: 0 });
    platformService.fetchAgentSessions.mockResolvedValue({ items: [], total: 0 });
    platformService.fetchMemoryRecords.mockResolvedValue({ items: [], total: 0 });
    platformService.fetchExecutionEvents.mockResolvedValue({ items: [] });
    platformService.fetchWorkflowGraph.mockResolvedValue({ nodes: [], edges: [] });

    await usePlatformStore.getState().syncFromApi();
    const state = usePlatformStore.getState();

    expect(state.tasks).toEqual([]);
    expect(state.tasksTotal).toBe(0);
    expect(state.sessions).toEqual([]);
    expect(state.activeSessionId).toBeNull();
    expect(state.workflowNodes).toEqual([]);
    expect(state.workflowEdges).toEqual([]);
    expect(state.error).toBeNull();
  });

  it('surfaces real API errors during sync without fake success', async () => {
    platformService.fetchPlatformOverview.mockRejectedValue({ message: 'Backend unreachable' });
    platformService.fetchTasks.mockResolvedValue({ items: [], total: 0 });
    platformService.fetchAgentSessions.mockResolvedValue({ items: [], total: 0 });
    platformService.fetchMemoryRecords.mockResolvedValue({ items: [], total: 0 });
    platformService.fetchExecutionEvents.mockResolvedValue({ items: [] });
    platformService.fetchWorkflowGraph.mockResolvedValue({ nodes: [], edges: [] });

    await usePlatformStore.getState().syncFromApi();
    const state = usePlatformStore.getState();

    expect(state.loading).toBe(false);
    expect(state.error).toBe('Backend unreachable');
  });

  it('creates task and session via API and updates store state', async () => {
    platformService.createAgentSession.mockResolvedValue({
      id: 'ses-new',
      title: 'Audit routes',
      status: 'active',
      agent_key: 'planner',
      updated_at: '2026-12-23T11:00:00Z',
    });
    platformService.createTaskApi.mockResolvedValue({
      id: 'tsk-new',
      title: 'Audit routes',
      status: 'pending',
      priority: 'high',
      agent_key: 'planner',
      agent_session_id: 'ses-new',
      progress: 0,
      created_at: '2026-12-23T11:00:00Z',
      steps: [],
    });

    const result = await usePlatformStore.getState().createTask({
      title: 'Audit routes',
      priority: 'high',
      agentId: 'planner',
      prompt: 'Check RBAC',
    });

    expect(result).toEqual({ taskId: 'tsk-new', sessionId: 'ses-new' });
    expect(platformService.createAgentSession).toHaveBeenCalledTimes(1);
    expect(platformService.createTaskApi).toHaveBeenCalledTimes(1);
    expect(usePlatformStore.getState().tasks[0].id).toBe('tsk-new');
    expect(usePlatformStore.getState().tasksTotal).toBe(1);
  });

  it('returns null and records error when task creation API fails', async () => {
    platformService.createAgentSession.mockRejectedValue({ message: 'Forbidden' });

    const result = await usePlatformStore.getState().createTask({ title: 'Should fail' });

    expect(result).toBeNull();
    expect(usePlatformStore.getState().tasks).toHaveLength(0);
    expect(usePlatformStore.getState().error).toBe('Forbidden');
  });

  it('persists workflow graph to API and reports errors truthfully', async () => {
    const nodes = [{ id: 'n1', position: { x: 10, y: 20 }, data: { title: 'Start', kind: 'task', status: 'pending' } }];
    const edges = [{ id: 'e1', source: 'n1', target: 'n1', label: 'self' }];

    platformService.saveWorkflowGraph.mockResolvedValue({ node_count: 1, edge_count: 1 });
    const ok = await usePlatformStore.getState().persistWorkflowGraph(nodes, edges);
    expect(ok).toEqual({ ok: true, mode: 'live' });
    expect(platformService.saveWorkflowGraph).toHaveBeenCalledTimes(1);

    platformService.saveWorkflowGraph.mockRejectedValue({ message: 'Invalid edge' });
    const failed = await usePlatformStore.getState().persistWorkflowGraph(nodes, edges);
    expect(failed).toEqual({ ok: false, error: 'Invalid edge' });
    expect(usePlatformStore.getState().error).toBe('Invalid edge');
  });

  it('never calls live API mutations when in demo mode', async () => {
    useAuthStore.setState({ demoMode: true, accessToken: null });

    await usePlatformStore.getState().syncFromApi();
    await usePlatformStore.getState().createTask({ title: 'Demo task', agentId: 'agt-planner' });
    await usePlatformStore.getState().persistWorkflowGraph([], []);
    await usePlatformStore.getState().addMemoryRecord({ title: 'Demo mem', type: 'semantic', content: 'Local only' });

    expect(platformService.fetchPlatformOverview).not.toHaveBeenCalled();
    expect(platformService.createAgentSession).not.toHaveBeenCalled();
    expect(platformService.createTaskApi).not.toHaveBeenCalled();
    expect(platformService.saveWorkflowGraph).not.toHaveBeenCalled();
    expect(platformService.createMemoryRecordApi).not.toHaveBeenCalled();
  });
});
