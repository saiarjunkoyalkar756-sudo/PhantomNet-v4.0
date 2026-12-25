import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  Bot,
  Cpu,
  History,
  Layers,
  RefreshCw,
  Shield,
  ShieldAlert,
} from 'lucide-react';

import AIDefenceEnginePanel from '../components/platform/AIDefenceEnginePanel';
import DefenceCorePanel from '../components/platform/DefenceCorePanel';
import SshIncidentsPanel from '../components/platform/SshIncidentsPanel';
import V05InvestigationPanel from '../components/platform/V05InvestigationPanel';
import V06DecisionQualityPanel from '../components/platform/V06DecisionQualityPanel';
import {
  evaluateDetectionsApi,
  fetchDefenceOverviewApi,
  fetchDetectionFindingsApi,
  fetchGovernanceScenariosApi,
  fetchResponseProvidersApi,
  fetchResponseSimulationsApi,
  fetchTelemetryEventsApi,
  fetchTelemetryProvidersApi,
  investigateFindingApi,
  reviewGovernanceScenarioApi,
  runGovernanceScenarioApi,
  simulateResponseApi,
} from '../services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const TABS = [
  { id: 'overview', label: 'Overview', icon: Layers },
  { id: 'telemetry', label: 'Telemetry Sources', icon: Activity },
  { id: 'events', label: 'Events', icon: Activity },
  { id: 'findings', label: 'Detection Findings', icon: ShieldAlert },
  { id: 'scenarios', label: 'Scenarios', icon: Bot },
  { id: 'simulations', label: 'Response Simulations', icon: History },
  { id: 'providers', label: 'Provider Health', icon: Cpu },
];

const DefenceReadinessPage = () => {
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [telProviders, setTelProviders] = useState([]);
  const [telEvents, setTelEvents] = useState([]);
  const [telEventsTotal, setTelEventsTotal] = useState(0);
  const [telEventsLoading, setTelEventsLoading] = useState(false);
  const [telEventsError, setTelEventsError] = useState('');
  const [selectedTelEvent, setSelectedTelEvent] = useState(null);
  const [telEventQ, setTelEventQ] = useState('');
  const [telEventOrigin, setTelEventOrigin] = useState('');
  const [telEventPage, setTelEventPage] = useState(0);
  const telEventLimit = 20;
  const [findings, setFindings] = useState([]);
  const [simulations, setSimulations] = useState([]);
  const [respProviders, setRespProviders] = useState([]);
  const [scenarios, setScenarios] = useState([]);
  const [scenarioCatalog, setScenarioCatalog] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [tick, setTick] = useState(0);

  const reload = useCallback(() => {
    setLoading(true);
    setError('');
    setTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      fetchDefenceOverviewApi(),
      fetchTelemetryProvidersApi(),
      fetchDetectionFindingsApi({ limit: 50 }),
      fetchResponseSimulationsApi({ limit: 50 }),
      fetchResponseProvidersApi(),
      fetchGovernanceScenariosApi({ limit: 50 }),
    ])
      .then(([ovR, tpR, fR, sR, rpR, scR]) => {
        if (cancelled) return;
        if (ovR.status === 'fulfilled') setOverview(unwrap(ovR.value));
        if (tpR.status === 'fulfilled') setTelProviders(unwrap(tpR.value).items || []);
        if (fR.status === 'fulfilled') setFindings(unwrap(fR.value).items || []);
        if (sR.status === 'fulfilled') setSimulations(unwrap(sR.value).items || []);
        if (rpR.status === 'fulfilled') setRespProviders(unwrap(rpR.value).items || []);
        if (scR.status === 'fulfilled') {
          const scData = unwrap(scR.value);
          setScenarios(scData.items || []);
          setScenarioCatalog(scData.catalog || []);
        }
        if (ovR.status === 'rejected') {
          setError(ovR.reason?.response?.data?.detail || 'Unable to load defence readiness status.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [tick]);

  // Fetch telemetry events when Events tab is active or filters change
  useEffect(() => {
    if (tab !== 'events') return;
    let cancelled = false;
    fetchTelemetryEventsApi({
      q: telEventQ || undefined,
      data_origin: telEventOrigin || undefined,
      limit: telEventLimit,
      offset: telEventPage * telEventLimit,
    })
      .then((res) => {
        if (cancelled) return;
        const d = unwrap(res);
        setTelEventsError('');
        setTelEvents(d.items || []);
        setTelEventsTotal(d.total || 0);
      })
      .catch((err) => {
        if (cancelled) return;
        setTelEvents([]);
        setTelEventsTotal(0);
        setTelEventsError(err?.response?.data?.detail || 'Unable to load telemetry events.');
      })
      .finally(() => {
        if (!cancelled) setTelEventsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [tab, telEventQ, telEventOrigin, telEventPage, tick]);

  const handleEvaluate = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await evaluateDetectionsApi();
      const d = unwrap(res);
      setNotice(`Evaluated ${d.evaluated_events} event(s): ${d.created_findings} new finding(s), ${d.suppressed_duplicates} duplicate(s) suppressed.`);
      reload();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Detection evaluation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleInvestigate = async (findingId) => {
    setBusy(true);
    setError('');
    try {
      const res = await investigateFindingApi(findingId);
      setNotice(`Created AI investigation task ${unwrap(res).task_id} for ${findingId}.`);
      reload();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not start investigation.');
    } finally {
      setBusy(false);
    }
  };

  const handleSimulate = async (findingId) => {
    setBusy(true);
    setError('');
    try {
      await simulateResponseApi({
        provider_id: 'simulator-provider',
        action_type: 'simulate_review',
        finding_id: findingId,
        rationale: 'Simulated review outcome from Defence Readiness dashboard.',
      });
      setNotice('Recorded non-executing simulated response (is_simulated=true).');
      reload();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not record simulation.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-[var(--soc-text)]">
              Defence Readiness
            </h1>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-400">
              <Shield className="h-3 w-3" aria-hidden="true" />
              Simulation Only · No Live Enforcement
            </span>
          </div>
          <p className="mt-1 text-sm text-[var(--soc-muted)]">
            Provider-neutral telemetry foundation, deterministic detection rules, AI-assisted investigations, and non-executing response simulations.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={handleEvaluate}
            className="rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3 py-1.5 text-xs font-medium text-[var(--pn-active-text)] disabled:opacity-50"
          >
            Evaluate Rules
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={reload}
            aria-label="Refresh defence readiness"
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5 text-xs text-[var(--soc-muted)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-teal-500/30 bg-teal-500/10 px-4 py-2.5 text-xs text-teal-300">
          {notice}
        </div>
      )}

      <div className="flex flex-wrap gap-1 border-b border-[var(--soc-line)] pb-2" role="tablist">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => {
                setTab(t.id);
                if (t.id === 'events') {
                  setTelEventsLoading(true);
                  setTelEventsError('');
                }
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? 'border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'border border-transparent text-[var(--soc-muted)] hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              {t.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-8 text-center text-sm text-[var(--soc-muted)]">
          Loading defence readiness telemetry…
        </div>
      ) : tab === 'overview' ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: 'Telemetry Events', value: overview?.total_telemetry_events ?? 0 },
              { label: 'Detection Findings', value: overview?.total_findings ?? 0 },
              { label: 'Response Simulations', value: overview?.total_response_simulations ?? 0 },
              {
                label: 'Telemetry Providers Ready',
                value: `${overview?.telemetry_providers_configured ?? 0} / ${overview?.telemetry_providers_total ?? 0}`,
              },
            ].map((k) => (
              <div key={k.label} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
                <p className="text-xs text-[var(--soc-faint)]">{k.label}</p>
                <p className="mt-1 text-2xl font-semibold text-[var(--soc-text)]">{k.value}</p>
              </div>
            ))}
          </div>
          <V06DecisionQualityPanel />
          <V05InvestigationPanel />
          <DefenceCorePanel />
          <AIDefenceEnginePanel />
          <SshIncidentsPanel />
        </div>
      ) : tab === 'telemetry' ? (
        <div className="space-y-2">
          {telProviders.map((p) => (
            <div key={p.provider_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs">
              <div>
                <p className="font-medium text-[var(--soc-text)]">{p.name}</p>
                <p className="text-[var(--soc-faint)]">{p.description}</p>
              </div>
              <span className={`rounded border px-2 py-0.5 ${p.configured ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400' : 'border-slate-500/30 bg-slate-500/10 text-slate-400'}`}>
                {p.status} · {p.data_origin}
              </span>
            </div>
          ))}
        </div>
      ) : tab === 'events' ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={telEventQ}
              onChange={(e) => { setTelEventQ(e.target.value); setTelEventPage(0); }}
              placeholder="Search events…"
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-1.5 text-xs text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
            />
            <select
              value={telEventOrigin}
              onChange={(e) => { setTelEventOrigin(e.target.value); setTelEventPage(0); }}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-1.5 text-xs text-[var(--soc-text)]"
            >
              <option value="">All origins</option>
              <option value="synthetic">Synthetic</option>
              <option value="authorized_provider">Authorized Provider</option>
            </select>
            <span className="text-xs text-[var(--soc-faint)]">
              {telEventsTotal} event(s)
            </span>
          </div>
          {telEventsError && (
            <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
              {telEventsError}
            </div>
          )}
          {telEventsLoading ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-muted)]">
              Loading telemetry events…
            </div>
          ) : telEvents.length === 0 ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
              No telemetry events found. Ingest synthetic telemetry to populate events.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)]">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--soc-line)] text-left text-[var(--soc-faint)]">
                    <th className="px-3 py-2">Event ID</th>
                    <th className="px-3 py-2">Provider</th>
                    <th className="px-3 py-2">Source → Destination</th>
                    <th className="px-3 py-2">Protocol</th>
                    <th className="px-3 py-2">Category</th>
                    <th className="px-3 py-2">Origin</th>
                    <th className="px-3 py-2">Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {telEvents.map((ev) => (
                    <tr
                      key={ev.event_id}
                      onClick={() => setSelectedTelEvent(ev)}
                      className={`cursor-pointer border-b border-[var(--soc-line)] last:border-0 hover:bg-[var(--pn-subtle-fill-hover)] ${selectedTelEvent?.event_id === ev.event_id ? 'bg-[var(--pn-active-bg)]' : ''}`}
                    >
                      <td className="px-3 py-2 font-mono text-[var(--soc-text)]">{ev.event_id}</td>
                      <td className="px-3 py-2 text-[var(--soc-muted)]">{ev.provider_id}</td>
                      <td className="px-3 py-2 text-[var(--soc-text)]">{ev.source_id} → {ev.destination_id}</td>
                      <td className="px-3 py-2 text-[var(--soc-muted)]">{ev.protocol_label}</td>
                      <td className="px-3 py-2 text-[var(--soc-muted)]">{ev.event_category}</td>
                      <td className="px-3 py-2">
                        <span className={`rounded border px-1.5 py-0.5 ${ev.data_origin === 'synthetic' ? 'border-amber-500/30 bg-amber-500/10 text-amber-400' : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'}`}>
                          {ev.data_origin === 'synthetic' ? 'Synthetic' : 'Authorized'}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-[var(--soc-faint)]">{ev.event_timestamp}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {selectedTelEvent && (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium text-[var(--soc-text)]">
                  Telemetry Event Detail: <span className="font-mono">{selectedTelEvent.event_id}</span>
                </p>
                <div className="flex items-center gap-2">
                  <Link to="/evidence" className="text-[var(--soc-teal)] hover:underline">
                    Open Evidence Explorer
                  </Link>
                  <button
                    type="button"
                    onClick={() => setSelectedTelEvent(null)}
                    className="text-[var(--soc-faint)] hover:text-[var(--soc-text)]"
                  >
                    Close
                  </button>
                </div>
              </div>
              <p className="text-[var(--soc-muted)]">
                Provider: <strong className="text-[var(--soc-text)]">{selectedTelEvent.provider_id}</strong> ·
                Origin: <strong className="text-[var(--soc-text)]">{selectedTelEvent.data_origin}</strong> ·
                Direction: {selectedTelEvent.direction} ·
                Provenance: {selectedTelEvent.provenance}
              </p>
              <p className="text-[var(--soc-faint)] font-mono">
                Dedup key: {selectedTelEvent.dedup_key} · Ingested: {selectedTelEvent.ingested_at} · Schema: {selectedTelEvent.schema_version}
              </p>
              {(() => {
                const related = findings.filter((f) => (f.supporting_event_ids || []).includes(selectedTelEvent.event_id));
                return related.length > 0 ? (
                  <div className="border-t border-[var(--soc-line)] pt-2">
                    <p className="font-medium text-[var(--soc-text)]">Related Findings ({related.length})</p>
                    <ul className="mt-1 space-y-1 text-[var(--soc-muted)]">
                      {related.map((f) => (
                        <li key={f.finding_id}>{f.finding_id}: {f.title} ({f.severity})</li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="text-[var(--soc-faint)]">No detection findings currently reference this event.</p>
                );
              })()}
            </div>
          )}
          {telEventsTotal > telEventLimit && (
            <div className="flex items-center justify-between text-xs text-[var(--soc-muted)]">
              <button
                type="button"
                disabled={telEventPage === 0}
                onClick={() => setTelEventPage((p) => Math.max(0, p - 1))}
                className="rounded border border-[var(--soc-line)] px-2.5 py-1 disabled:opacity-40"
              >
                Previous
              </button>
              <span>
                Page {telEventPage + 1} of {Math.ceil(telEventsTotal / telEventLimit)}
              </span>
              <button
                type="button"
                disabled={(telEventPage + 1) * telEventLimit >= telEventsTotal}
                onClick={() => setTelEventPage((p) => p + 1)}
                className="rounded border border-[var(--soc-line)] px-2.5 py-1 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}
        </div>
      ) : tab === 'findings' ? (
        <div className="space-y-2">
          {findings.length === 0 ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
              No detection findings yet. Ingest synthetic telemetry and click &ldquo;Evaluate Rules&rdquo;.
            </div>
          ) : (
            findings.map((f) => (
              <div key={f.finding_id} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-medium text-[var(--soc-text)]">{f.title}</p>
                    <p className="text-[var(--soc-faint)]">
                      {f.rule_id} · {f.rule_version} · severity={f.severity} · confidence={f.confidence} · origin={f.data_origin}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleInvestigate(f.finding_id)}
                      className="inline-flex items-center gap-1 rounded border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-2.5 py-1 text-[var(--pn-active-text)]"
                    >
                      <Bot className="h-3 w-3" aria-hidden="true" />
                      Investigate
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleSimulate(f.finding_id)}
                      className="rounded border border-teal-500/30 bg-teal-500/10 px-2.5 py-1 text-teal-400"
                    >
                      Simulate Review
                    </button>
                  </div>
                </div>
                <p className="text-[var(--soc-muted)]">{f.explanation}</p>
                {f.investigation_task_id && (
                  <Link to={`/tasks/${f.investigation_task_id}`} className="inline-block text-[var(--soc-teal)] hover:underline">
                    Open Investigation Task
                  </Link>
                )}
              </div>
            ))
          )}
        </div>
      ) : tab === 'scenarios' ? (
        <div className="space-y-4">
          <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--soc-muted)]">
              Synthetic Scenario Catalog (Simulation-Only)
            </h3>
            <div className="mt-3 flex flex-wrap gap-2">
              {scenarioCatalog.map((item) => (
                <button
                  key={item.scenario_key}
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    setError('');
                    setNotice('');
                    try {
                      await runGovernanceScenarioApi({ scenario_key: item.scenario_key });
                      setNotice(`Started synthetic scenario '${item.title}' for human approval.`);
                      reload();
                    } catch (err) {
                      setError(err?.response?.data?.detail || 'Failed to start synthetic scenario.');
                    } finally {
                      setBusy(false);
                    }
                  }}
                  className="pn-btn-secondary"
                >
                  Run: {item.title}
                </button>
              ))}
            </div>
          </div>

          {scenarios.length === 0 ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
              No synthetic governance scenarios run yet. Launch one from the catalog above.
            </div>
          ) : (
            <div className="space-y-3">
              {scenarios.map((scn) => (
                <div key={scn.scenario_id} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[var(--soc-text)]">{scn.title}</span>
                    <span className="rounded border border-[var(--soc-line)] px-2 py-0.5 text-[10px] font-medium uppercase text-[var(--soc-muted)]">
                      {scn.status} · is_synthetic=true
                    </span>
                  </div>
                  <p className="text-[var(--soc-muted)]">
                    <span className="font-medium text-[var(--soc-text)]">AI hypothesis:</span> {scn.ai_hypothesis}
                  </p>
                  {scn.verified_facts?.length > 0 && (
                    <ul className="list-disc pl-5 text-[var(--soc-faint)]">
                      {scn.verified_facts.map((f, idx) => <li key={idx}>{f}</li>)}
                    </ul>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--soc-line)] pt-2">
                    <span className="font-mono text-[10px] text-[var(--soc-faint)]">
                      trace={scn.trace_id || '—'} · prov={scn.provenance_hash || '—'} · conf={Math.round((scn.confidence || 0) * 100)}%
                    </span>
                    {['proposed', 'evaluating', 'awaiting_approval'].includes(scn.status) && (
                      <div className="flex gap-2">
                        {['approve', 'reject', 'cancel'].map((action) => (
                          <button
                            key={action}
                            type="button"
                            disabled={busy}
                            onClick={async () => {
                              setBusy(true);
                              setError('');
                              try {
                                await reviewGovernanceScenarioApi(scn.scenario_id, { action, comment: `Operator ${action}` });
                                setNotice(`Scenario '${scn.title}' updated (${action}).`);
                                reload();
                              } catch (err) {
                                setError(err?.response?.data?.detail || `Scenario ${action} failed.`);
                              } finally {
                                setBusy(false);
                              }
                            }}
                            className={action === 'approve' ? 'pn-btn-primary' : 'pn-btn-secondary'}
                          >
                            {action}
                          </button>
                        ))}
                      </div>
                    )}
                    {scn.verification?.verified && (
                      <span className="text-[10px] font-medium text-teal-400">
                        {scn.verification.summary}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : tab === 'simulations' ? (
        <div className="space-y-2">
          {simulations.length === 0 ? (
            <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-6 text-center text-xs text-[var(--soc-faint)]">
              No simulated responses recorded yet.
            </div>
          ) : (
            simulations.map((s) => (
              <div key={s.simulation_id} className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-[var(--soc-text)]">{s.action_type}</span>
                  <span className="rounded border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 text-[10px] text-teal-400">
                    is_simulated: true · verified: false
                  </span>
                </div>
                <p className="mt-1 text-[var(--soc-muted)]">{s.verification?.note}</p>
              </div>
            ))
          )}
        </div>
      ) : (
        <div className="space-y-2">
          {respProviders.map((p) => (
            <div key={p.provider_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--soc-line)] bg-[var(--soc-panel)] p-4 text-xs">
              <div>
                <p className="font-medium text-[var(--soc-text)]">{p.name}</p>
                <p className="text-[var(--soc-faint)]">{p.description}</p>
              </div>
              <span className="rounded border border-[var(--soc-line)] px-2 py-0.5 text-[var(--soc-muted)]">
                {p.status} · enforcement_enabled=false
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default DefenceReadinessPage;
