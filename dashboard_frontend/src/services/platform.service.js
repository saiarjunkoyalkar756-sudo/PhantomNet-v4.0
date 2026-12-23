/**
 * Tenant-scoped REST API client for the generic AI Agent Platform.
 * Uses the existing axios instance in `./api` (handles auth headers and response envelopes).
 */
import api from './api';

export const fetchPlatformOverview = () => api.get('/platform/overview');

export const fetchAgentSessions = ({ status, limit = 50, offset = 0 } = {}) =>
  api.get('/platform/agent-sessions', { params: { status, limit, offset } });

export const createAgentSession = (payload) =>
  api.post('/platform/agent-sessions', payload);

export const updateAgentSession = (sessionId, payload) =>
  api.patch(`/platform/agent-sessions/${sessionId}`, payload);

export const fetchTasks = ({ status, limit = 50, offset = 0 } = {}) =>
  api.get('/platform/tasks', { params: { status, limit, offset } });

export const fetchTaskById = (taskId) =>
  api.get(`/platform/tasks/${taskId}`);

export const createTaskApi = (payload) =>
  api.post('/platform/tasks', payload);

export const updateTaskApi = (taskId, payload) =>
  api.patch(`/platform/tasks/${taskId}`, payload);

export const fetchTaskSteps = (taskId) =>
  api.get(`/platform/tasks/${taskId}/steps`);

export const fetchAgentStates = (sessionId) =>
  api.get(`/platform/agent-sessions/${sessionId}/states`);

export const upsertAgentState = (sessionId, stateKey, stateValue) =>
  api.put(`/platform/agent-sessions/${sessionId}/states/${encodeURIComponent(stateKey)}`, {
    state_value: stateValue,
  });

export const fetchMemoryRecords = ({ memoryType, limit = 50, offset = 0 } = {}) =>
  api.get('/platform/memory', { params: { memory_type: memoryType, limit, offset } });

export const createMemoryRecordApi = (payload) =>
  api.post('/platform/memory', payload);

export const updateMemoryRecordApi = (recordId, payload) =>
  api.patch(`/platform/memory/${recordId}`, payload);

export const fetchExecutionEvents = ({ taskId, sessionId, limit = 100 } = {}) =>
  api.get('/platform/events', { params: { task_id: taskId, session_id: sessionId, limit } });

export const appendExecutionEventApi = (payload) =>
  api.post('/platform/events', payload);

export const fetchWorkflowGraph = () =>
  api.get('/platform/workflows/graph');

export const saveWorkflowGraph = (payload) =>
  api.put('/platform/workflows/graph', payload);
