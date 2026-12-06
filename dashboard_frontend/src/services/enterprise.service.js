import api from '@/services/api';

const unwrap = (response) => response?.data ?? response;

export const querySiemLogs = async ({ q = '', sourceFormat = 'all', severity = 'all', limit = 100 } = {}) => {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (sourceFormat && sourceFormat !== 'all') params.set('source_format', sourceFormat);
  if (severity && severity !== 'all') params.set('severity', severity);
  params.set('limit', String(limit));
  return unwrap(await api.get(`/enterprise/siem/logs?${params.toString()}`));
};

export const fetchSiemRules = async () => unwrap(await api.get('/enterprise/siem/rules'));

export const evaluateSiemLogs = async ({ records, sourceFormat = 'auto', persist = true }) =>
  unwrap(
    await api.post('/enterprise/siem/evaluate', {
      records,
      source_format: sourceFormat,
      persist,
    }),
  );

export const analyzeNetworkTelemetry = async ({ flows = [], dnsQueries = [], segmentationRules = [] }) =>
  unwrap(
    await api.post('/enterprise/network/analyze', {
      flows,
      dns_queries: dnsQueries,
      segmentation_rules: segmentationRules,
    }),
  );

export const evaluateAppSecPosture = async ({
  endpoints = [],
  sampleTarget = null,
  samplePayload = null,
  sampleHeaders = null,
}) =>
  unwrap(
    await api.post('/enterprise/appsec/posture', {
      endpoints,
      sample_target: sampleTarget,
      sample_payload: samplePayload,
      sample_headers: sampleHeaders,
    }),
  );

export const requestTriageRecommendation = async ({
  title,
  severity = 'high',
  mitreTechnique = 'T1071.001',
  srcIp = null,
  aiEnabled = null,
}) =>
  unwrap(
    await api.post('/enterprise/ai/triage', {
      title,
      severity,
      mitre_technique: mitreTechnique,
      src_ip: srcIp,
      ai_enabled: aiEnabled,
    }),
  );

export const evaluateCloudPosture = async ({ resources = [] }) =>
  unwrap(await api.post('/enterprise/cloud/posture', { resources }));

export const evaluateCompliancePosture = async ({
  framework = 'soc2',
  mfaEnforced = true,
  hmacAuditEnabled = true,
  siemRetentionDays = 90,
  encryptionAtRest = true,
  tenantIsolationVerified = true,
}) =>
  unwrap(
    await api.post('/enterprise/compliance/evaluate', {
      framework,
      mfa_enforced: mfaEnforced,
      hmac_audit_enabled: hmacAuditEnabled,
      siem_retention_days: siemRetentionDays,
      encryption_at_rest: encryptionAtRest,
      tenant_isolation_verified: tenantIsolationVerified,
    }),
  );

export const lookupThreatIoc = async ({ indicator }) =>
  unwrap(await api.post('/enterprise/threat-intel/lookup', { indicator }));

export const verifyForensicCustody = async ({ artifactName, content, expectedSha256 = null }) =>
  unwrap(
    await api.post('/enterprise/forensics/verify', {
      artifact_name: artifactName,
      content,
      expected_sha256: expectedSha256 || null,
    }),
  );

export const fetchEnterpriseAgents = async () => unwrap(await api.get('/enterprise/agents/inventory'));

export const registerEnterpriseAgentHeartbeat = async ({
  agentId,
  hostname,
  osFamily = 'linux',
  agentVersion = '4.0.0',
  ipAddress = '127.0.0.1',
  status = 'online',
}) =>
  unwrap(
    await api.post('/enterprise/agents/heartbeat', {
      agent_id: agentId,
      hostname,
      os_family: osFamily,
      agent_version: agentVersion,
      ip_address: ipAddress,
      status,
    }),
  );

export const analyzeAttackPaths = async ({ sourceNode, targetNode, edges = [] }) =>
  unwrap(
    await api.post('/enterprise/attack-graph/paths', {
      source_node: sourceNode,
      target_node: targetNode,
      edges,
    }),
  );

export const analyzeSandboxArtifact = async ({ artifactName, content }) =>
  unwrap(
    await api.post('/enterprise/sandbox/analyze', {
      artifact_name: artifactName,
      content,
    }),
  );

export const issueIngestionKey = async ({ name }) =>
  unwrap(await api.post('/enterprise/metering/keys', { name }));

export const listIngestionKeys = async () => unwrap(await api.get('/enterprise/metering/keys'));

export const revokeIngestionKey = async ({ keyId }) =>
  unwrap(await api.delete(`/enterprise/metering/keys/${encodeURIComponent(keyId)}`));

export const fetchTenantUsage = async () => unwrap(await api.get('/enterprise/metering/usage'));

export const auditPackageDependencies = async ({ dependencies = [] }) =>
  unwrap(await api.post('/enterprise/appsec/dependencies', { dependencies }));

export const fetchEnterprisePostureSummary = async () =>
  unwrap(await api.get('/enterprise/posture/summary'));

export const analyzeTlsAndPortScans = async ({ tlsSessions = [], portProbes = [] }) =>
  unwrap(
    await api.post('/enterprise/network/tls-scan', {
      tls_sessions: tlsSessions,
      port_probes: portProbes,
    }),
  );

export const registerWebhookConnector = async ({ name, provider, url, signingSecret }) =>
  unwrap(
    await api.post('/enterprise/integrations/webhooks', {
      name,
      provider,
      url,
      signing_secret: signingSecret,
    }),
  );

export const listWebhookConnectors = async () =>
  unwrap(await api.get('/enterprise/integrations/webhooks'));

export const deleteWebhookConnector = async ({ webhookId }) =>
  unwrap(await api.delete(`/enterprise/integrations/webhooks/${encodeURIComponent(webhookId)}`));

export const testWebhookConnector = async ({ webhookId }) =>
  unwrap(await api.post(`/enterprise/integrations/webhooks/${encodeURIComponent(webhookId)}/test`));

export const anchorBlockchainAudit = async ({ artifactId, payloadSha256, category = 'forensic_evidence' }) =>
  unwrap(
    await api.post('/enterprise/blockchain/anchor', {
      artifact_id: artifactId,
      payload_sha256: payloadSha256,
      category,
    }),
  );

export const fetchBlockchainChain = async () =>
  unwrap(await api.get('/enterprise/blockchain/chain'));

export const fetchSegmentationPolicies = async () =>
  unwrap(await api.get('/enterprise/network/policies'));

export const createSegmentationPolicy = async ({ srcZone, dstZone, allowedPorts }) =>
  unwrap(
    await api.post('/enterprise/network/policies', {
      src_zone: srcZone,
      dst_zone: dstZone,
      allowed_ports: allowedPorts,
    }),
  );

export const deleteSegmentationPolicy = async ({ policyId }) =>
  unwrap(await api.delete(`/enterprise/network/policies/${encodeURIComponent(policyId)}`));

export const fetchBasScenarios = async () =>
  unwrap(await api.get('/enterprise/bas/scenarios'));

export const runBasSimulation = async ({ scenarioId, targetScope, authorized }) =>
  unwrap(
    await api.post('/enterprise/bas/simulate', {
      scenario_id: scenarioId,
      target_scope: targetScope,
      authorized,
    }),
  );

export const fetchRemediationActions = async () =>
  unwrap(await api.get('/enterprise/remediation/actions'));

export const proposeRemediationAction = async ({ agentId, actionType, reason }) =>
  unwrap(
    await api.post('/enterprise/remediation/actions', {
      agent_id: agentId,
      action_type: actionType,
      reason,
    }),
  );

export const approveRemediationAction = async ({ actionId }) =>
  unwrap(await api.post(`/enterprise/remediation/actions/${encodeURIComponent(actionId)}/approve`));

export const rollbackRemediationAction = async ({ actionId }) =>
  unwrap(await api.post(`/enterprise/remediation/actions/${encodeURIComponent(actionId)}/rollback`));

export const fetchDeceptionEvents = async (limit = 20) =>
  unwrap(await api.get(`/enterprise/deception/events?limit=${limit}`));

export const ingestDeceptionEvent = async ({
  honeypotId,
  honeypotType,
  srcIp,
  dstPort,
  payload = '',
}) =>
  unwrap(
    await api.post('/enterprise/deception/ingest', {
      honeypot_id: honeypotId,
      honeypot_type: honeypotType,
      src_ip: srcIp,
      dst_port: dstPort,
      payload,
    }),
  );

export const exportComplianceAuditBundle = async () =>
  unwrap(await api.get('/enterprise/compliance/export'));

export const fetchNetworkTraffic = async (limit = 30) =>
  unwrap(await api.get(`/enterprise/network/traffic?limit=${limit}`));

export const listServerIntegrations = async () =>
  unwrap(await api.get('/enterprise/integrations/servers'));

export const createServerIntegration = async ({
  name,
  hostname,
  ipAddress,
  osFamily = 'linux',
  environment = 'production',
}) =>
  unwrap(
    await api.post('/enterprise/integrations/servers', {
      name,
      hostname,
      ip_address: ipAddress,
      os_family: osFamily,
      environment,
    }),
  );

export const deleteServerIntegration = async ({ serverId }) =>
  unwrap(await api.delete(`/enterprise/integrations/servers/${encodeURIComponent(serverId)}`));

export const fetchSiemCorrelations = async () =>
  unwrap(await api.get('/enterprise/siem/correlations'));

export const fetchThreatIntelIndicators = async (source = '') => {
  const qs = source ? `?source=${encodeURIComponent(source)}` : '';
  return unwrap(await api.get(`/enterprise/threat-intel/indicators${qs}`));
};

export const ingestMispFeed = async (payload) =>
  unwrap(await api.post('/enterprise/threat-intel/feeds/misp', payload));

export const ingestStixFeed = async (payload, source = 'stix2') =>
  unwrap(await api.post(`/enterprise/threat-intel/feeds/stix?source=${encodeURIComponent(source)}`, payload));

export const fetchSoarPlaybooks = async () =>
  unwrap(await api.get('/enterprise/soar/playbooks'));

export const executeSoarPlaybook = async (playbookId, { target, provider = 'jira', evidence = {}, dryRun = false }) =>
  unwrap(
    await api.post(`/enterprise/soar/playbooks/${encodeURIComponent(playbookId)}/execute`, {
      target,
      provider,
      evidence,
      dry_run: dryRun,
    }),
  );

export const fetchSoarExecutions = async () =>
  unwrap(await api.get('/enterprise/soar/executions'));

export const fetchBehavioralAnomalies = async (limit = 50) =>
  unwrap(await api.get('/enterprise/ai/anomalies', { params: { limit } }));

export const nlQuerySiem = async ({ question }) =>
  unwrap(await api.post('/enterprise/ai/nl-query', { question }));

export const runAgenticInvestigation = async ({
  indicator = '',
  srcIp = '',
  host = '',
  question = '',
}) =>
  unwrap(
    await api.post('/enterprise/ai/investigate', {
      indicator,
      src_ip: srcIp,
      host,
      question,
    }),
  );
