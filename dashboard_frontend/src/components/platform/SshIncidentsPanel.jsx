import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import {
  analyzeSshIncidentsApi,
  fetchSshIncidentAuditApi,
  fetchSshIncidentsApi,
  reviewSshIncidentApi,
  rollbackSshIncidentApi,
  simulateSshIncidentApi,
} from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const SEVERITY_BADGE = {
  critical: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  high: 'border-orange-500/40 bg-orange-500/15 text-orange-300',
  medium: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  low: 'border-slate-500/40 bg-slate-500/15 text-slate-300',
};

const SshIncidentsPanel = () => {
  const [incidents, setIncidents] = useState([]);
  const [auditMap, setAuditMap] = useState({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetchSshIncidentsApi({ limit: 50 });
      const data = unwrap(res);
      setIncidents(Array.isArray(data.items) ? data.items : []);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load SSH incidents.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleAnalyze = async () => {
    setBusyId('analyze');
    setError('');
    setNotice('');
    try {
      const res = await analyzeSshIncidentsApi();
      const data = unwrap(res);
      setNotice(
        `Analyzed ${data.event_count ?? 0} event(s) -> ${data.incident_count ?? 0} SSH incident(s). ` +
          `Spraying: ${data.password_spraying_status || 'unknown'}. (Simulation-only)`
      );
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'SSH analysis failed.');
    } finally {
      setBusyId('');
    }
  };

  const handleAction = async (incId, fn, label) => {
    setBusyId(`${incId}:${label}`);
    setError('');
    setNotice('');
    try {
      await fn();
      setNotice(`${label} recorded for ${incId}. (Simulation-only)`);
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || `${label} failed.`);
    } finally {
      setBusyId('');
    }
  };

  const handleVerifyAudit = async (incId) => {
    setBusyId(`${incId}:audit`);
    setError('');
    try {
      const res = await fetchSshIncidentAuditApi(incId);
      const data = unwrap(res);
      setAuditMap((prev) => ({ ...prev, [incId]: data }));
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Audit verification failed.');
    } finally {
      setBusyId('');
    }
  };

  return (
    <section className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-5 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-400" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">SSH Incidents (Governed Lifecycle)</h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-400">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              Simulation-Only · enforcement=false
            </span>
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Deterministic SSH brute-force, password-spraying, and slow-attempt incidents from replayed logs.
            Every claim cites event IDs; every simulated containment requires human approval and is reversible.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={busyId === 'analyze'}
            onClick={handleAnalyze}
            className="pn-btn-primary h-8 px-3 text-xs"
          >
            {busyId === 'analyze' ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            Analyze SSH Logs
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={load}
            className="pn-btn-secondary h-8 px-2.5 text-xs"
            aria-label="Refresh SSH incidents"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">{error}</div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">{notice}</div>
      )}

      {loading ? (
        <div className="text-xs text-[var(--soc-muted)]">Loading SSH incidents…</div>
      ) : incidents.length === 0 ? (
        <div className="rounded-lg border border-dashed border-[var(--soc-line)] p-4 text-xs text-[var(--soc-muted)]">
          No SSH incidents persisted yet. Replay sanitized SSH/Zeek logs on Traffic Intelligence, then click{' '}
          <strong>Analyze SSH Logs</strong>.
        </div>
      ) : (
        <div className="space-y-3">
          {incidents.map((inc) => {
            const audit = auditMap[inc.incident_id];
            const sevClass = SEVERITY_BADGE[inc.severity] || SEVERITY_BADGE.low;
            return (
              <div
                key={inc.incident_id}
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${sevClass}`}>
                      {inc.severity}
                    </span>
                    <span className="soc-mono text-xs font-medium text-[var(--soc-text)]">{inc.label}</span>
                    <span className="soc-mono text-[11px] text-[var(--soc-muted)]">
                      {inc.source_id} → {inc.destination_id}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] soc-mono">
                    <span className="text-[var(--soc-muted)]">QA: {inc.qa?.verdict || 'unknown'}</span>
                    <span className="text-amber-300">approval: {inc.approval_state}</span>
                    <span className="text-[var(--soc-teal)]">state: {inc.simulated_state}</span>
                  </div>
                </div>

                <div className="text-xs text-[var(--soc-muted)] space-y-1">
                  <div>
                    <strong className="text-[var(--soc-text)]">Proposal:</strong>{' '}
                    {inc.proposal?.reason || 'No proposal details'} · target{' '}
                    <code className="soc-mono text-[var(--soc-teal)]">{inc.proposal?.target}</code> · TTL{' '}
                    {inc.proposal?.expiry_seconds ?? inc.proposal?.ttl_seconds}s ·{' '}
                    <span>compromise_suspected={String(Boolean(inc.compromise_suspected))}</span>
                  </div>
                  <div>
                    <strong className="text-[var(--soc-text)]">Evidence IDs:</strong>{' '}
                    <code className="soc-mono">{(inc.supporting_event_ids || []).join(', ')}</code>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {inc.approval_state === 'awaiting_human_approval' && (
                    <>
                      <button
                        type="button"
                        disabled={Boolean(busyId)}
                        onClick={() =>
                          handleAction(
                            inc.incident_id,
                            () => reviewSshIncidentApi(inc.incident_id, { decision: 'approve', reason: 'Operator reviewed evidence.' }),
                            'Approved'
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-xs text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50"
                      >
                        <CheckCircle2 size={12} /> Approve
                      </button>
                      <button
                        type="button"
                        disabled={Boolean(busyId)}
                        onClick={() =>
                          handleAction(
                            inc.incident_id,
                            () => reviewSshIncidentApi(inc.incident_id, { decision: 'reject', reason: 'Operator rejected proposal.' }),
                            'Rejected'
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-md border border-rose-500/40 bg-rose-500/15 px-2.5 py-1 text-xs text-rose-300 hover:bg-rose-500/25 disabled:opacity-50"
                      >
                        <XCircle size={12} /> Reject
                      </button>
                    </>
                  )}
                  {inc.approval_state === 'approved' && inc.simulated_state === 'normal' && (
                    <button
                      type="button"
                      disabled={Boolean(busyId)}
                      onClick={() =>
                        handleAction(inc.incident_id, () => simulateSshIncidentApi(inc.incident_id), 'Simulated')
                      }
                      className="pn-btn-primary h-7 px-2.5 text-xs"
                    >
                      <Play size={12} /> Simulate Containment
                    </button>
                  )}
                  {inc.simulated_state === 'simulated_blocked' && (
                    <button
                      type="button"
                      disabled={Boolean(busyId)}
                      onClick={() =>
                        handleAction(inc.incident_id, () => rollbackSshIncidentApi(inc.incident_id), 'Rolled back')
                      }
                      className="pn-btn-secondary h-7 px-2.5 text-xs"
                    >
                      <RotateCcw size={12} /> Rollback Simulation
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={Boolean(busyId)}
                    onClick={() => handleVerifyAudit(inc.incident_id)}
                    className="pn-btn-secondary h-7 px-2.5 text-xs"
                  >
                    <ShieldCheck size={12} /> Verify Audit
                  </button>
                </div>

                {audit && (
                  <div className="rounded border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-2 text-[11px] soc-mono text-[var(--soc-muted)]">
                    chain_valid=<strong className={audit.chain_valid ? 'text-emerald-400' : 'text-rose-400'}>{String(audit.chain_valid)}</strong> ·
                    records={audit.chain_length} · signed={String(audit.audit_signed)} · enforcement_executed=false
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};

export default SshIncidentsPanel;
