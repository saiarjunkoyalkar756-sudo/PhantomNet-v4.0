import { createElement, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  CircleAlert, ClipboardCheck, Play, RefreshCw, RotateCcw,
  ShieldAlert, ShieldCheck, Sparkles, UserCheck,
} from 'lucide-react';

import {
  createContainmentRequest,
  decideContainmentRequest,
  evaluateDefenseDetection,
  executeContainmentRequest,
  fetchAutoResponsePolicy,
  fetchContainmentPreflight,
  fetchContainmentRequests,
  fetchDefensePolicies,
  rollbackContainmentRequest,
  triggerAutoResponseKillSwitch,
  updateAutoResponsePolicy,
  verifyContainmentAudit,
} from '@/services/governedResponse.service';
import { executeSoarPlaybook, fetchSoarExecutions, fetchSoarPlaybooks } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';
import LifecycleStepper from '@/features/governed-response/LifecycleStepper';
import AuditChainPanel from '@/features/governed-response/AuditChainPanel';
import ConfirmActionDialog from '@/features/governed-response/ConfirmActionDialog';
import AutoResponseControlPanel from '@/features/governed-response/AutoResponseControlPanel';
import useAuthStore from '@/store/authStore';

const MetricCard = ({ icon: Icon, label, value, detail, tone = 'blue' }) => {
  const tones = {
    blue: 'border-[var(--soc-sev-low-border)] bg-[var(--soc-sev-low-bg)] text-[var(--soc-blue)]',
    teal: 'border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] text-[var(--soc-teal)]',
    amber: 'border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] text-[var(--soc-sev-medium)]',
    rose: 'border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] text-[var(--soc-sev-critical)]',
  };
  return (
    <section className="soc-card p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--soc-muted)]">{label}</p>
          <p className="soc-tabular mt-3 text-2xl font-semibold tracking-[-0.03em] text-[var(--soc-text)]">
            {value ?? '—'}
          </p>
        </div>
        <div className={`rounded-xl border p-2.5 ${tones[tone]}`}>{createElement(Icon, { size: 19 })}</div>
      </div>
      <p className="mt-4 text-xs leading-5 text-[var(--soc-faint)]">{detail}</p>
    </section>
  );
};

const makeIdempotencyKey = () => window.crypto.randomUUID();

const SOARPage = () => {
  const [searchParams] = useSearchParams();
  const alertIdParam = searchParams.get('alert_id') || '';
  const currentUser = useAuthStore((s) => s.user);
  const [requests, setRequests] = useState([]);
  const [policies, setPolicies] = useState([]);
  const [autoPolicy, setAutoPolicy] = useState(null);
  const [selectedRequestId, setSelectedRequestId] = useState('');
  const [preflight, setPreflight] = useState(null);
  const [auditVerification, setAuditVerification] = useState(null);
  const [auditCheckedAt, setAuditCheckedAt] = useState('');
  const [isAuditLoading, setIsAuditLoading] = useState(false);

  const [action, setAction] = useState('isolate_endpoint');
  const [target, setTarget] = useState('');
  const [assetId, setAssetId] = useState('');
  const [playbookId, setPlaybookId] = useState('');
  const [wazuhAgentId, setWazuhAgentId] = useState('');
  const [approvalReason, setApprovalReason] = useState('');
  const [detectionId, setDetectionId] = useState('');
  const [triageResult, setTriageResult] = useState(null);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isPreflightLoading, setIsPreflightLoading] = useState(false);
  const [isTriageLoading, setIsTriageLoading] = useState(false);
  const [soarPlaybooks, setSoarPlaybooks] = useState([]);
  const [soarExecutions, setSoarExecutions] = useState([]);
  const [selectedPlaybookId, setSelectedPlaybookId] = useState('pb-c2-beacon-containment');
  const [soarTarget, setSoarTarget] = useState('198.51.100.44');
  const [soarProvider, setSoarProvider] = useState('jira');
  const [isSoarRunning, setIsSoarRunning] = useState(false);

  const [confirmState, setConfirmState] = useState({ open: false, type: null });

  const selectedRequest = useMemo(
    () => requests.find((request) => request.request_id === selectedRequestId) || null,
    [requests, selectedRequestId]
  );
  const requestedCount = requests.filter((request) => request.status === 'requested').length;
  const approvedCount = requests.filter((request) => request.status === 'approved').length;

  const preflightBlocked = Boolean(
    preflight && (preflight.allowed === false || preflight.blocked === true || preflight.can_execute === false)
  );
  const preflightBlockReason =
    preflight?.reason || preflight?.message || 'Preflight check blocked this action (fail-closed).';

  const loadPreflight = async (requestId) => {
    if (!requestId) {
      setPreflight(null);
      return;
    }
    setIsPreflightLoading(true);
    try {
      setPreflight(await fetchContainmentPreflight(requestId));
    } catch (requestError) {
      setPreflight({ allowed: false, reason: requestError.message || 'Preflight unavailable (fail-closed).' });
    } finally {
      setIsPreflightLoading(false);
    }
  };

  const loadWorkspace = async ({ refresh = false } = {}) => {
    if (refresh) setIsRefreshing(true);
    try {
      const [requestData, policyData, autoData, pbData, execData] = await Promise.all([
        fetchContainmentRequests(),
        fetchDefensePolicies().catch(() => []),
        fetchAutoResponsePolicy().catch(() => null),
        fetchSoarPlaybooks().catch(() => ({ playbooks: [] })),
        fetchSoarExecutions().catch(() => ({ executions: [] })),
      ]);
      const reqList = Array.isArray(requestData) ? requestData : [];
      setRequests(reqList);
      setPolicies(Array.isArray(policyData) ? policyData : []);
      if (autoData) setAutoPolicy(autoData);
      setSoarPlaybooks(pbData?.playbooks || []);
      setSoarExecutions(execData?.executions || []);
      setSelectedRequestId((current) =>
        current && reqList.some((request) => request.request_id === current)
          ? current
          : reqList[0]?.request_id || ''
      );
      setError('');
    } catch (requestError) {
      setError(requestError.message || 'The governed response control plane is currently unavailable.');
    } finally {
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    loadWorkspace();
  }, []);

  useEffect(() => {
    loadPreflight(selectedRequestId);
  }, [selectedRequestId]);

  const createRequest = async () => {
    setIsLoading(true);
    setError('');
    try {
      const created = await createContainmentRequest({
        action,
        target,
        asset_id: assetId || null,
        playbook_id: playbookId || null,
        alert_id: alertIdParam || null,
        wazuh_agent_id: wazuhAgentId || null,
        idempotency_key: makeIdempotencyKey(),
      });
      await loadWorkspace();
      if (created?.request_id) setSelectedRequestId(created.request_id);
    } catch (requestError) {
      setError(requestError.message || 'Failed to create containment request.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleConfirmAction = async () => {
    if (!selectedRequest) return;
    setIsLoading(true);
    setError('');
    try {
      if (confirmState.type === 'approve') {
        await decideContainmentRequest(selectedRequest.request_id, {
          decision: 'approved',
          reason: approvalReason || 'Analyst approved via SOC console',
        });
      } else if (confirmState.type === 'execute') {
        await executeContainmentRequest(selectedRequest.request_id);
      } else if (confirmState.type === 'rollback') {
        await rollbackContainmentRequest(selectedRequest.request_id);
      }
      setConfirmState({ open: false, type: null });
      await loadWorkspace();
      await loadPreflight(selectedRequest.request_id);
    } catch (requestError) {
      setError(requestError.message || `Failed to ${confirmState.type} containment request.`);
    } finally {
      setIsLoading(false);
    }
  };

  const evaluateTriage = async () => {
    if (!detectionId.trim()) return;
    setIsTriageLoading(true);
    setError('');
    try {
      setTriageResult(await evaluateDefenseDetection(detectionId.trim()));
      await loadWorkspace();
    } catch (requestError) {
      setError(requestError.message || 'Advisory triage evaluation failed.');
    } finally {
      setIsTriageLoading(false);
    }
  };

  const verifyAudit = async () => {
    setIsAuditLoading(true);
    try {
      const res = await verifyContainmentAudit();
      setAuditVerification(res);
      setAuditCheckedAt(new Date().toLocaleTimeString());
    } catch (requestError) {
      setError(requestError.message || 'Audit verification failed.');
    } finally {
      setIsAuditLoading(false);
    }
  };

  return (
    <div className="soc-page soc-grid space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="soc-eyebrow">Governed response</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[var(--soc-text)]">
            Approval-bound containment control plane
          </h1>
        </div>
        <button
          type="button"
          onClick={() => loadWorkspace({ refresh: true })}
          disabled={isRefreshing}
          className="soc-focus inline-flex h-9 items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 text-xs font-medium text-[var(--soc-text)] transition hover:bg-[var(--soc-panel-hover)]"
        >
          <RefreshCw size={14} className={isRefreshing ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div
          className="flex items-start gap-3 rounded-xl border border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] px-4 py-3 text-sm text-[var(--soc-sev-medium)]"
          role="status"
        >
          <CircleAlert size={18} className="mt-0.5 shrink-0" />
          <p>{error}</p>
        </div>
      )}

      {alertIdParam && (
        <div
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--soc-sev-low-border)] bg-[var(--soc-sev-low-bg)] px-4 py-3 text-xs text-[var(--soc-text)]"
          role="status"
        >
          <span>
            You are requesting containment for:{' '}
            <strong className="soc-mono text-[var(--soc-teal)]">{alertIdParam}</strong>
          </span>
          <span className="text-[var(--soc-muted)]">
            Confirm the scoped target below before submitting.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard icon={ClipboardCheck} label="Total requests" value={requests.length} detail="Persisted containment requests" tone="blue" />
        <MetricCard icon={UserCheck} label="Awaiting approval" value={requestedCount} detail="Requires human decision" tone="amber" />
        <MetricCard icon={ShieldCheck} label="Approved" value={approvedCount} detail="Ready for governed execution" tone="teal" />
        <MetricCard icon={Sparkles} label="Defense policies" value={policies.length} detail="Active advisory policies" tone="blue" />
      </div>

      <AutoResponseControlPanel
        policy={autoPolicy}
        loading={isLoading}
        onSave={async (payload) => {
          setIsLoading(true);
          try {
            setAutoPolicy(await updateAutoResponsePolicy(payload));
          } catch (err) {
            setError(err.message || 'Failed to update auto-response policy.');
          } finally {
            setIsLoading(false);
          }
        }}
        onKillSwitch={async () => {
          setIsLoading(true);
          try {
            setAutoPolicy(await triggerAutoResponseKillSwitch());
          } catch (err) {
            setError(err.message || 'Failed to trigger kill switch.');
          } finally {
            setIsLoading(false);
          }
        }}
      />

      <div className="grid gap-4 xl:grid-cols-[1.08fr_0.92fr]">
        <section className="soc-card overflow-hidden">
          <div className="border-b border-[var(--soc-line)] px-5 py-4">
            <p className="soc-eyebrow">Containment request</p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--soc-text)]">
              Create an approval-bound response request
            </h2>
          </div>
          <div className="p-5">
            <div className="grid gap-3 md:grid-cols-2">
              <label className="block">
                <span className="text-xs font-medium text-[var(--soc-muted)]">Canonical action</span>
                <select
                  value={action}
                  onChange={(event) => setAction(event.target.value)}
                  className="soc-focus mt-2 h-10 w-full rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-sm text-[var(--soc-text)]"
                >
                  <option value="isolate_endpoint">Isolate endpoint</option>
                  <option value="release_endpoint">Release endpoint</option>
                  <option value="block_indicator">Block indicator</option>
                </select>
              </label>
              <label className="block">
                <span className="text-xs font-medium text-[var(--soc-muted)]">Scoped target</span>
                <input
                  value={target}
                  onChange={(event) => setTarget(event.target.value)}
                  placeholder="asset or indicator identifier"
                  className="soc-focus mt-2 h-10 w-full rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-sm text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
                />
              </label>
              <label className="block">
                <span className="text-xs font-medium text-[var(--soc-muted)]">Asset reference (optional)</span>
                <input
                  value={assetId}
                  onChange={(event) => setAssetId(event.target.value)}
                  placeholder="tenant asset identifier"
                  className="soc-focus mt-2 h-10 w-full rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-sm text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
                />
              </label>
              <label className="block">
                <span className="text-xs font-medium text-[var(--soc-muted)]">Playbook reference (optional)</span>
                <input
                  value={playbookId}
                  onChange={(event) => setPlaybookId(event.target.value)}
                  placeholder="governed playbook reference"
                  className="soc-focus mt-2 h-10 w-full rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-sm text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
                />
              </label>
            </div>
            <label className="mt-3 block">
              <span className="text-xs font-medium text-[var(--soc-muted)]">Wazuh agent reference (optional)</span>
              <input
                value={wazuhAgentId}
                onChange={(event) => setWazuhAgentId(event.target.value)}
                placeholder="wazuh agent id"
                className="soc-focus mt-2 h-10 w-full rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-sm text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
              />
            </label>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={createRequest}
                disabled={isLoading || !target.trim()}
                className="soc-focus inline-flex h-10 items-center gap-2 rounded-lg bg-[var(--soc-blue)] px-4 text-sm font-semibold text-[#06121c] transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <ClipboardCheck size={15} />
                {isLoading ? 'Recording request…' : 'Create governed request'}
              </button>
              <span className="text-xs text-[var(--soc-faint)]">No adapter is called during request creation.</span>
            </div>
          </div>
        </section>

        <section className="soc-card p-5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <p className="soc-eyebrow">Request inspector</p>
              <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
                Lifecycle &amp; fail-closed gate
              </h2>
            </div>
            {requests.length > 0 && (
              <select
                aria-label="Select containment request"
                value={selectedRequestId}
                onChange={(e) => setSelectedRequestId(e.target.value)}
                className="soc-focus soc-mono h-8 max-w-[200px] rounded-lg border border-[var(--soc-line)] bg-black/20 px-2 text-xs text-[var(--soc-text)]"
              >
                {requests.map((r) => (
                  <option key={r.request_id} value={r.request_id}>
                    {r.action} • {r.request_id.slice(0, 8)}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="mt-4">
            <LifecycleStepper request={selectedRequest} />
          </div>

          {selectedRequest && (
            <div className="mt-4 space-y-3">
              {isPreflightLoading ? (
                <p className="text-xs text-[var(--soc-muted)]">Checking preflight readiness…</p>
              ) : preflightBlocked ? (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-xl border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] p-3 text-xs text-[var(--soc-sev-critical)]"
                >
                  <ShieldAlert size={16} className="mt-0.5 shrink-0" />
                  <div>
                    <p className="font-semibold">Fail-closed: Approve and Execute disabled</p>
                    <p className="mt-0.5 text-[var(--soc-text)]">{preflightBlockReason}</p>
                  </div>
                </div>
              ) : null}

              <input
                value={approvalReason}
                onChange={(e) => setApprovalReason(e.target.value)}
                placeholder="Approval rationale (optional)"
                className="soc-focus h-9 w-full rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-xs text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
              />

              <div className="flex flex-wrap gap-2">
                {selectedRequest.requested_by &&
                  (selectedRequest.requested_by === currentUser?.username ||
                    selectedRequest.requested_by === currentUser?.email) && (
                    <p className="w-full text-xs text-[var(--soc-sev-medium)]">
                      A different person must approve this request
                    </p>
                  )}
                <button
                  type="button"
                  disabled={
                    isLoading ||
                    preflightBlocked ||
                    selectedRequest.status !== 'requested' ||
                    (Boolean(selectedRequest.requested_by) &&
                      (selectedRequest.requested_by === currentUser?.username ||
                        selectedRequest.requested_by === currentUser?.email))
                  }
                  onClick={() => setConfirmState({ open: true, type: 'approve' })}
                  className="soc-focus inline-flex items-center gap-1.5 rounded-lg bg-[var(--soc-teal)] px-3 py-2 text-xs font-semibold text-[#06121c] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <UserCheck size={14} />
                  Approve
                </button>
                <button
                  type="button"
                  disabled={isLoading || preflightBlocked || selectedRequest.status !== 'approved'}
                  onClick={() => setConfirmState({ open: true, type: 'execute' })}
                  className="soc-focus inline-flex items-center gap-1.5 rounded-lg bg-[var(--soc-blue)] px-3 py-2 text-xs font-semibold text-[#06121c] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Play size={14} />
                  Execute
                </button>
                <button
                  type="button"
                  disabled={isLoading || selectedRequest.status !== 'executed'}
                  onClick={() => setConfirmState({ open: true, type: 'rollback' })}
                  className="soc-focus inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] px-3 py-2 text-xs font-semibold text-[var(--soc-sev-medium)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <RotateCcw size={14} />
                  Rollback
                </button>
              </div>
            </div>
          )}
        </section>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.08fr_0.92fr]">
        <section className="soc-card overflow-hidden">
          <div className="border-b border-[var(--soc-line)] px-5 py-4">
            <p className="soc-eyebrow">Automated triage · advisory-only</p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--soc-text)]">
              Evaluate evidence for human review
            </h2>
          </div>
          <div className="p-5">
            <div className="flex flex-col gap-3 sm:flex-row">
              <input
                value={detectionId}
                onChange={(event) => setDetectionId(event.target.value)}
                placeholder="tenant detection identifier"
                className="soc-focus soc-mono h-10 min-w-0 flex-1 rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-sm text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
              />
              <button
                type="button"
                onClick={evaluateTriage}
                disabled={isTriageLoading}
                className="soc-focus inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-[var(--soc-teal)] px-4 text-sm font-semibold text-[#06121c] transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Sparkles size={15} />
                {isTriageLoading ? 'Evaluating…' : 'Evaluate advisory triage'}
              </button>
            </div>
            {triageResult && (
              <div className="mt-4 rounded-xl border border-[var(--soc-sev-low-border)] bg-[var(--soc-sev-low-bg)] p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="soc-mono text-xs text-[var(--soc-text)]">Detection: {triageResult.detection_id}</p>
                  <StatusPill value={triageResult.automatic_enforcement ? 'unexpected enforcement' : 'no automatic enforcement'} />
                </div>
              </div>
            )}
          </div>
        </section>

        <section className="soc-card overflow-hidden">
          <div className="border-b border-[var(--soc-line)] px-5 py-4">
            <p className="soc-eyebrow">Declarative SOAR playbooks · human approval required</p>
            <h2 className="mt-1 text-lg font-semibold text-[var(--soc-text)]">
              Execute governed response playbooks &amp; ticketing
            </h2>
          </div>
          <div className="space-y-4 p-5 text-xs">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
              <select
                value={selectedPlaybookId}
                onChange={(e) => setSelectedPlaybookId(e.target.value)}
                className="rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 py-2 text-[var(--soc-text)]"
              >
                {(soarPlaybooks.length > 0
                  ? soarPlaybooks
                  : [{ playbook_id: 'pb-c2-beacon-containment', name: 'C2 Beacon & Suricata Alert Containment' }]
                ).map((pb) => (
                  <option key={pb.playbook_id} value={pb.playbook_id}>
                    {pb.name}
                  </option>
                ))}
              </select>
              <input
                value={soarTarget}
                onChange={(e) => setSoarTarget(e.target.value)}
                placeholder="Target IP or agent ID"
                className="soc-mono rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 py-2 text-[var(--soc-text)]"
              />
              <select
                value={soarProvider}
                onChange={(e) => setSoarProvider(e.target.value)}
                className="rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 py-2 text-[var(--soc-text)]"
              >
                <option value="jira">Jira Ticketing</option>
                <option value="servicenow">ServiceNow Incident</option>
                <option value="pagerduty">PagerDuty Escalation</option>
                <option value="slack">Slack SOC Channel</option>
              </select>
              <button
                type="button"
                disabled={isSoarRunning || !soarTarget.trim()}
                onClick={async () => {
                  setIsSoarRunning(true);
                  setError('');
                  try {
                    await executeSoarPlaybook(selectedPlaybookId, {
                      target: soarTarget.trim(),
                      provider: soarProvider,
                    });
                    await loadWorkspace({ refresh: true });
                  } catch (err) {
                    setError(err?.message || 'Failed to execute SOAR playbook.');
                  } finally {
                    setIsSoarRunning(false);
                  }
                }}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-[var(--soc-blue)] px-4 py-2 font-semibold text-white hover:opacity-90 disabled:opacity-50"
              >
                <Play size={14} />
                {isSoarRunning ? 'Running…' : 'Run Playbook'}
              </button>
            </div>

            {soarExecutions.length > 0 && (
              <div className="space-y-2">
                <p className="font-semibold text-[var(--soc-muted)]">
                  Recent Playbook Executions ({soarExecutions.length})
                </p>
                {soarExecutions.slice(-5).reverse().map((ex) => (
                  <div
                    key={ex.execution_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] px-3 py-2"
                  >
                    <div>
                      <span className="font-semibold text-[var(--soc-text)]">{ex.playbook_name}</span>
                      <span className="ml-2 font-mono text-[11px] text-[var(--soc-muted)]">
                        target={ex.target} · {ex.provider.toUpperCase()} · action={ex.remediation_action_id}
                      </span>
                    </div>
                    <StatusPill value={ex.requires_human_approval ? 'pending_approval' : 'executed'} />
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <AuditChainPanel
          verification={auditVerification}
          checkedAt={auditCheckedAt}
          loading={isAuditLoading}
          onVerify={verifyAudit}
        />
      </div>

      <ConfirmActionDialog
        open={confirmState.open}
        onOpenChange={(open) => setConfirmState((s) => ({ ...s, open }))}
        actionLabel={confirmState.type || 'action'}
        targetLabel={selectedRequest?.target || selectedRequest?.request_id}
        isSubmitting={isLoading}
        onConfirm={handleConfirmAction}
      />
    </div>
  );
};

export default SOARPage;
