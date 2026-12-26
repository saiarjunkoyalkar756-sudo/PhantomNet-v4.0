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
export const saveProviderConfigApi = (providerKey, payload) =>
  api.put(`/platform/providers/${encodeURIComponent(providerKey)}`, payload);
export const deleteProviderConfigApi = (providerKey) =>
  api.delete(`/platform/providers/${encodeURIComponent(providerKey)}`);
export const testProviderConnectionApi = (providerKey) =>
  api.post(`/platform/providers/${encodeURIComponent(providerKey)}/test`);

// Phase 5: Agent Studio, Templates, Conversations & Playground
export const fetchAgentsApi = (params) => api.get('/platform/agents', { params });
export const createAgentApi = (payload) => api.post('/platform/agents', payload);
export const updateAgentApi = (agentId, payload) => api.patch(`/platform/agents/${agentId}`, payload);
export const archiveAgentApi = (agentId) => api.delete(`/platform/agents/${agentId}`);
export const duplicateAgentApi = (agentId) => api.post(`/platform/agents/${agentId}/duplicate`);
export const fetchAgentVersionsApi = (agentId) => api.get(`/platform/agents/${agentId}/versions`);
export const fetchAgentUsageApi = (agentId) => api.get(`/platform/agents/${agentId}/usage`);
export const restoreAgentVersionApi = (agentId, versionId) =>
  api.post(`/platform/agents/${agentId}/restore/${versionId}`);
export const fetchTemplatesApi = (category) =>
  api.get('/platform/templates', { params: category ? { category } : undefined });
export const createTemplateApi = (payload) => api.post('/platform/templates', payload);
export const fetchConversationsApi = (params) =>
  api.get('/platform/conversations', { params: typeof params === 'string' ? { agent_id: params } : params });
export const createConversationApi = (payload) => api.post('/platform/conversations', payload);
export const updateConversationApi = (conversationId, payload) =>
  api.patch(`/platform/conversations/${conversationId}`, payload);
export const fetchMessagesApi = (conversationId, params) =>
  api.get(`/platform/conversations/${conversationId}/messages`, { params });
export const postMessageApi = (conversationId, content, options = {}) =>
  api.post(
    `/platform/conversations/${conversationId}/messages`,
    {
      content,
      client_message_id: options.clientMessageId || undefined,
      generate_reply: Boolean(options.generateReply),
    },
    options.signal ? { signal: options.signal } : undefined
  );
export const retryMessageApi = (conversationId, messageId, options = {}) =>
  api.post(
    `/platform/conversations/${conversationId}/messages/${messageId}/retry`,
    undefined,
    options.signal ? { signal: options.signal } : undefined
  );
export const testAgentPlaygroundApi = (agentId, prompt, options = {}) =>
  api.post(
    '/platform/playground/test',
    { agent_id: agentId, prompt },
    options.signal ? { signal: options.signal } : undefined
  );

// Phase C: Traffic Intelligence (Synthetic Data Only)
export const fetchTrafficOverviewApi = (windowSeconds = 300) =>
  api.get('/platform/traffic-intelligence/overview', { params: { window_seconds: windowSeconds } });
export const seedTrafficScenarioApi = (scenario = 'all') =>
  api.post('/platform/traffic-intelligence/seed', { scenario });
export const resetTrafficDemoApi = () =>
  api.post('/platform/traffic-intelligence/reset');
export const fetchTrafficEventsApi = (params) =>
  api.get('/platform/traffic-intelligence/events', { params });
export const fetchTrafficCorrelationsApi = (params) =>
  api.get('/platform/traffic-intelligence/correlations', { params });
export const fetchTrafficClassificationsApi = (params) =>
  api.get('/platform/traffic-intelligence/classifications', { params });
export const fetchTrafficEvidenceApi = (params) =>
  api.get('/platform/traffic-intelligence/evidence', { params });
export const createTrafficAnalysisApi = (payload) =>
  api.post('/platform/traffic-intelligence/analyze', payload);
export const fetchNetworkAgentsApi = () =>
  api.get('/platform/traffic-intelligence/network/agents');
export const fetchNetworkAnalyticsApi = () =>
  api.get('/platform/traffic-intelligence/network/analytics');
export const runNetworkAnalysisApi = (depth = 'C') =>
  api.post('/platform/traffic-intelligence/network/analyze', null, { params: { depth } });
export const replayOfflineLogsApi = (records, sourceFormat = 'auto') =>
  api.post('/platform/traffic-intelligence/replay', { records, source_format: sourceFormat });
export const replayUnifiedRawLogsApi = (linesBySource) =>
  api.post('/platform/traffic-intelligence/replay', { lines_by_source: linesBySource });

// Phase D: Unified Evidence Explorer
export const fetchEvidenceOverviewApi = () => api.get('/platform/evidence/overview');
export const searchEvidenceApi = (params) => api.get('/platform/evidence/search', { params });
export const fetchEvidenceTimelineApi = (params) => api.get('/platform/evidence/timeline', { params });
export const fetchEvidenceGraphApi = (params) => api.get('/platform/evidence/graph', { params });
export const fetchEvidenceDetailApi = (evidenceId) =>
  api.get(`/platform/evidence/${encodeURIComponent(evidenceId)}`);

// Phase E: Decision Governance & Simulated Outcomes
export const fetchGovernanceOverviewApi = () => api.get('/platform/decisions/overview');
export const fetchDecisionsApi = (params) => api.get('/platform/decisions', { params });
export const fetchDecisionSimulationsApi = (params) => api.get('/platform/decisions/simulations', { params });
export const createDecisionApi = (payload) => api.post('/platform/decisions', payload);
export const evaluateDecisionApi = (id) => api.post(`/platform/decisions/${id}/evaluate`);
export const approveDecisionApi = (id, payload) => api.post(`/platform/decisions/${id}/approve`, payload);
export const rejectDecisionApi = (id, payload) => api.post(`/platform/decisions/${id}/reject`, payload);
export const clarifyDecisionApi = (id, payload) => api.post(`/platform/decisions/${id}/clarify`, payload);
export const simulateDecisionApi = (id) => api.post(`/platform/decisions/${id}/simulate`);

// Phase H: Defence Readiness (Telemetry, Detection & Simulated Response Providers)
export const fetchDefenceOverviewApi = () => api.get('/platform/defence/overview');
export const fetchTelemetryProvidersApi = () => api.get('/platform/defence/telemetry/providers');
export const fetchTelemetryEventsApi = (params) => api.get('/platform/defence/telemetry/events', { params });
export const ingestTelemetryApi = (events) => api.post('/platform/defence/telemetry/ingest', { events });
export const evaluateDetectionsApi = () => api.post('/platform/defence/detection/evaluate');
export const fetchDetectionFindingsApi = (params) => api.get('/platform/defence/detection/findings', { params });
export const investigateFindingApi = (findingId) =>
  api.post(`/platform/defence/detection/findings/${encodeURIComponent(findingId)}/investigate`);
export const fetchResponseProvidersApi = () => api.get('/platform/defence/response/providers');
export const fetchResponseSimulationsApi = (params) => api.get('/platform/defence/response/simulations', { params });
export const simulateResponseApi = (payload) => api.post('/platform/defence/response/simulate', payload);

// Phase K: Governed Simulation Scenarios
export const fetchGovernanceScenariosApi = (params = {}) => api.get('/platform/governance/scenarios', { params });
export const runGovernanceScenarioApi = (payload) => api.post('/platform/governance/scenarios/run', payload);
export const reviewGovernanceScenarioApi = (scenarioId, payload) =>
  api.post(`/platform/governance/scenarios/${scenarioId}/review`, payload);

// Phase I3/I4: DAG Workflow Validation/Execution & Runtime Observability
export const validateWorkflowDagApi = (payload) =>
  api.post('/platform/workflows/validate', payload);
export const executeWorkflowDagApi = (payload) =>
  api.post('/platform/workflows/execute', payload);
export const fetchRuntimeMetricsApi = () => api.get('/platform/metrics/runtime');
export const fetchBudgetSummaryApi = () => api.get('/platform/budgets/summary');
export const fetchTaskTimelineApi = (taskId, params = {}) =>
  api.get(`/platform/tasks/${taskId}/timeline`, { params });

// Phase J / O4: Memory Lifecycle
export const deduplicateMemoryApi = () => api.post('/platform/memory/deduplicate', {});
export const compactMemoryApi = (payload) => api.post('/platform/memory/compact', payload);
export const cleanupMemoryApi = (payload) => api.post('/platform/memory/cleanup', payload);

// Phase W: Multi-Agent Role Registry, Controlled Delegation & Messaging
export const fetchMultiAgentRolesApi = (params = {}) => api.get('/platform/multi-agent/roles', { params });
export const registerMultiAgentRoleApi = (payload) => api.post('/platform/multi-agent/roles', payload);
export const fetchMultiAgentDelegationsApi = (params = {}) => api.get('/platform/multi-agent/delegations', { params });
export const createMultiAgentDelegationApi = (payload) => api.post('/platform/multi-agent/delegations', payload);
export const cancelMultiAgentDelegationApi = (rootTaskId, payload = {}) =>
  api.post(`/platform/multi-agent/delegations/${rootTaskId}/cancel`, payload);
export const fetchMultiAgentMessagesApi = (params = {}) => api.get('/platform/multi-agent/messages', { params });
export const sendMultiAgentMessageApi = (payload) => api.post('/platform/multi-agent/messages', payload);

// Phase X: Autonomous Investigation Workspace
export const fetchInvestigationsApi = (params = {}) => api.get('/platform/investigations', { params });
export const createInvestigationApi = (payload) => api.post('/platform/investigations', payload);
export const fetchInvestigationDetailApi = (investigationId) =>
  api.get(`/platform/investigations/${encodeURIComponent(investigationId)}`);
export const addInvestigationEntryApi = (investigationId, payload) =>
  api.post(`/platform/investigations/${encodeURIComponent(investigationId)}/entries`, payload);
export const transitionInvestigationStatusApi = (investigationId, payload) =>
  api.post(`/platform/investigations/${encodeURIComponent(investigationId)}/status`, payload);

// Phase Y: Advanced Knowledge & Memory Maturity
export const fetchKnowledgeApi = (params = {}) => api.get('/platform/knowledge', { params });
export const createKnowledgeApi = (payload) => api.post('/platform/knowledge', payload);
export const supersedeKnowledgeApi = (knowledgeId, payload) =>
  api.post(`/platform/knowledge/${encodeURIComponent(knowledgeId)}/supersede`, payload);
export const fetchKnowledgeConflictsApi = () => api.get('/platform/knowledge/conflicts');
export const fetchInvestigationKnowledgeApi = (investigationId, params = {}) =>
  api.get(`/platform/knowledge/investigation/${encodeURIComponent(investigationId)}`, { params });
export const recordInvestigationLessonApi = (payload) => api.post('/platform/knowledge/from-investigation', payload);

// Phase Z: Synthetic Defence Evaluation Dashboard & Integration Contracts
export const fetchGovernanceEvaluationsApi = (params = {}) => api.get('/platform/governance/evaluations', { params });
export const runGovernanceEvaluationApi = () => api.post('/platform/governance/evaluations/run', {});
export const fetchIntegrationContractsApi = () => api.get('/platform/governance/integrations/contracts');

// Phase AB: Resilience & Recovery Planning (Simulation-Only)
export const fetchRecoveryPlansApi = (params = {}) => api.get('/platform/recovery/plans', { params });
export const createRecoveryPlanApi = (payload) => api.post('/platform/recovery/plans', payload);
export const approveRecoveryPlanApi = (planId) =>
  api.post(`/platform/recovery/plans/${encodeURIComponent(planId)}/approve`, {});
export const verifyRecoveryPlanApi = (planId, payload) =>
  api.post(`/platform/recovery/plans/${encodeURIComponent(planId)}/verify`, payload);

// Phase AC: Distributed Runtime & Autonomous Dispatch
export const fetchRuntimeDispatchOverviewApi = () => api.get('/platform/runtime/dispatch/overview');
export const dispatchBatchApi = (payload) => api.post('/platform/runtime/dispatch/batch', payload);
export const aggregateDispatchApi = (parentTaskId) =>
  api.post(`/platform/runtime/dispatch/${parentTaskId}/aggregate`, {});

// Phase AL/AM: Unified Autonomous Intelligence Cycle
export const runIntelligenceCycleApi = (payload = {}) => api.post('/platform/intelligence/run', payload);

// Unified AI Defence Engine (13-stage simulation-only lifecycle)
export const fetchDefenceEngineStatusApi = () => api.get('/platform/defence-engine/status');
export const fetchDefenceEngineRunsApi = (params = {}) => api.get('/platform/defence-engine/runs', { params });
export const runDefenceEngineApi = (payload = {}) => api.post('/platform/defence-engine/run', payload);
export const sendWorkspaceChatApi = (payload) => api.post('/platform/workspace/chat', payload);

// Stage 2: SSH Incidents Lifecycle (Simulation-Only)
export const analyzeSshIncidentsApi = () => api.post('/platform/traffic-intelligence/ssh/analyze', {});
export const fetchSshIncidentsApi = (params = {}) =>
  api.get('/platform/traffic-intelligence/ssh/incidents', { params });
export const reviewSshIncidentApi = (incidentId, payload) =>
  api.post(`/platform/traffic-intelligence/ssh/incidents/${encodeURIComponent(incidentId)}/review`, payload);
export const simulateSshIncidentApi = (incidentId) =>
  api.post(`/platform/traffic-intelligence/ssh/incidents/${encodeURIComponent(incidentId)}/simulate`, {});
export const rollbackSshIncidentApi = (incidentId) =>
  api.post(`/platform/traffic-intelligence/ssh/incidents/${encodeURIComponent(incidentId)}/rollback`, {});
export const fetchSshIncidentAuditApi = (incidentId) =>
  api.get(`/platform/traffic-intelligence/ssh/incidents/${encodeURIComponent(incidentId)}/audit`);

// V0.4.2: Unified 9-Agent Defence Core (Simulation-Only)
export const runDefenceCoreApi = ({ useLlm = false } = {}) =>
  api.post(`/platform/traffic-intelligence/core/analyze?use_llm=${useLlm ? 'true' : 'false'}`, {});
export const fetchDefenceCoreRunsApi = (params = {}) =>
  api.get('/platform/traffic-intelligence/core/runs', { params });

// V0.5: Advanced Threat Intelligence & Investigation Engine (Simulation-Only)
export const runV05InvestigationApi = ({ useLlm = false } = {}) =>
  api.post(`/platform/traffic-intelligence/v05/investigate?use_llm=${useLlm ? 'true' : 'false'}`, {});
export const fetchV05ReportsApi = (params = {}) =>
  api.get('/platform/traffic-intelligence/v05/reports', { params });

// V0.6: Unified AI Defence Intelligence & Decision Quality (Simulation-Only)
export const runV06AnalysisApi = ({ useLlm = false } = {}) =>
  api.post(`/platform/traffic-intelligence/v06/analyze?use_llm=${useLlm ? 'true' : 'false'}`, {});
export const fetchV06ReportsApi = (params = {}) =>
  api.get('/platform/traffic-intelligence/v06/reports', { params });
export const fetchV12AnalystNotesApi = (reportId, params = {}) =>
  api.get(`/platform/traffic-intelligence/v06/reports/${encodeURIComponent(reportId)}/notes`, { params });
export const createV12AnalystNoteApi = (reportId, payload) =>
  api.post(`/platform/traffic-intelligence/v06/reports/${encodeURIComponent(reportId)}/notes`, payload);
export const fetchV13LifecycleApi = (reportId) =>
  api.get(`/platform/traffic-intelligence/v06/reports/${encodeURIComponent(reportId)}/lifecycle`);
export const transitionV13LifecycleApi = (reportId, payload) =>
  api.post(`/platform/traffic-intelligence/v06/reports/${encodeURIComponent(reportId)}/lifecycle`, payload);
export const fetchV14CopilotApi = (reportId) =>
  api.get(`/platform/traffic-intelligence/v06/reports/${encodeURIComponent(reportId)}/copilot`);
export const recordV14CopilotDecisionApi = (reportId, payload) =>
  api.post(`/platform/traffic-intelligence/v06/reports/${encodeURIComponent(reportId)}/copilot/decisions`, payload);
export const fetchV15OrchestrationApi = (params = {}) =>
  api.get('/platform/traffic-intelligence/v06/orchestration', { params });
export const fetchV15IntelligenceMemoryApi = (reportId, params = {}) =>
  api.get(`/platform/traffic-intelligence/v06/reports/${encodeURIComponent(reportId)}/memory`, { params });
