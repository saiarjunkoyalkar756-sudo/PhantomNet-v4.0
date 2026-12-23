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


// Phase 1–3 Runtime, Dual Graph, Memory Search, Usage, Tools & Human Interactions
export const startTaskApi = (taskId) => api.post(`/platform/tasks/${taskId}/start`);
export const runTaskApi = (taskId, concurrency = 2) =>
  api.post(`/platform/tasks/${taskId}/run`, null, { params: { concurrency } });
export const pauseTaskApi = (taskId) => api.post(`/platform/tasks/${taskId}/pause`);
export const resumeTaskApi = (taskId) => api.post(`/platform/tasks/${taskId}/resume`);
export const cancelTaskApi = (taskId) => api.post(`/platform/tasks/${taskId}/cancel`);
export const retryTaskApi = (taskId) => api.post(`/platform/tasks/${taskId}/retry`);
export const fetchTaskIntents = (taskId) => api.get(`/platform/tasks/${taskId}/intents`);
export const fetchTaskCheckpoints = (taskId) => api.get(`/platform/tasks/${taskId}/checkpoints`);
export const fetchDualGraphs = () => api.get('/platform/graphs/dual');
export const searchMemoryApi = (params) => api.get('/platform/memory/search', { params });
export const fetchProviderUsageApi = (taskId) =>
  api.get('/platform/usage', { params: taskId ? { task_id: taskId } : undefined });
export const fetchToolsApi = () => api.get('/platform/tools');
export const invokeToolApi = (toolId, input, taskId) =>
  api.post(`/platform/tools/${toolId}/invoke`, { input, task_id: taskId || null });
export const fetchTaskInteractions = (taskId) =>
  api.get(`/platform/tasks/${taskId}/interactions`);
export const respondTaskInteraction = (interactionId, responseText) =>
  api.post(`/platform/interactions/${interactionId}/respond`, { response_text: responseText });

export const fetchProvidersStatusApi = () => api.get('/platform/providers/status');

// Phase 5: Agent Studio, Templates, Conversations & Playground
export const fetchAgentsApi = (params) => api.get('/platform/agents', { params });
export const createAgentApi = (payload) => api.post('/platform/agents', payload);
export const updateAgentApi = (agentId, payload) => api.patch(`/platform/agents/${agentId}`, payload);
export const archiveAgentApi = (agentId) => api.delete(`/platform/agents/${agentId}`);
export const duplicateAgentApi = (agentId) => api.post(`/platform/agents/${agentId}/duplicate`);
export const fetchAgentVersionsApi = (agentId) => api.get(`/platform/agents/${agentId}/versions`);
export const restoreAgentVersionApi = (agentId, versionId) =>
  api.post(`/platform/agents/${agentId}/restore/${versionId}`);
export const fetchTemplatesApi = (category) =>
  api.get('/platform/templates', { params: category ? { category } : undefined });
export const createTemplateApi = (payload) => api.post('/platform/templates', payload);
export const fetchConversationsApi = (agentId) =>
  api.get('/platform/conversations', { params: agentId ? { agent_id: agentId } : undefined });
export const createConversationApi = (payload) => api.post('/platform/conversations', payload);
export const fetchMessagesApi = (conversationId) =>
  api.get(`/platform/conversations/${conversationId}/messages`);
export const postMessageApi = (conversationId, content) =>
  api.post(`/platform/conversations/${conversationId}/messages`, { content });
export const testAgentPlaygroundApi = (agentId, prompt) =>
  api.post('/platform/playground/test', { agent_id: agentId, prompt });
