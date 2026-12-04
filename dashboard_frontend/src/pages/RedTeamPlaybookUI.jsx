import { useEffect, useState } from 'react';
import { Play, ShieldCheck } from 'lucide-react';

import PageHeader from '@/components/shared/PageHeader';
import { fetchBasScenarios, runBasSimulation } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const RedTeamPlaybookUI = () => {
  const [scenarios, setScenarios] = useState([]);
  const [selectedId, setSelectedId] = useState('BAS-AUTH-001');
  const [targetScope, setTargetScope] = useState('lab-endpoint-01');
  const [authorized, setAuthorized] = useState(false);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    fetchBasScenarios()
      .then((res) => {
        if (!active) return;
        const list = res?.scenarios || [];
        setScenarios(list);
        if (list.length > 0) setSelectedId(list[0].scenario_id);
      })
      .catch((err) => {
        if (active) setError(err?.message || 'Unable to load BAS scenarios.');
      });
    return () => {
      active = false;
    };
  }, []);

  const handleRun = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await runBasSimulation({
        scenarioId: selectedId,
        targetScope: targetScope.trim(),
        authorized,
      });
      setResult(res);
    } catch (err) {
      setError(err?.message || 'Simulation blocked or failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="SECURITY VALIDATION (BAS)"
        subtitle="Controlled, non-destructive telemetry validation with lab-only target safeguards and audit-chain provenance."
      />

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleRun} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <ShieldCheck size={16} />
            Authorized BAS Fixture
          </h2>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Scenario</span>
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
            >
              {scenarios.map((s) => (
                <option key={s.scenario_id} value={s.scenario_id}>
                  {s.scenario_id} · {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Lab Target Scope (lab-* / .test / RFC 5737)</span>
            <input
              value={targetScope}
              onChange={(e) => setTargetScope(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <label className="flex items-center gap-2 text-[var(--soc-text)]">
            <input
              type="checkbox"
              checked={authorized}
              onChange={(e) => setAuthorized(e.target.checked)}
            />
            <span>I confirm explicit authorization for this non-live lab scope</span>
          </label>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            <Play size={14} />
            {loading ? 'Running Fixture...' : 'Run Governed Simulation'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2 text-xs">
          {!result ? (
            <p className="py-12 text-center text-[var(--soc-faint)]">
              Select a baseline telemetry fixture and confirm lab authorization to validate detection rules.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3">
                <span className="font-semibold text-[var(--soc-text)]">
                  {result.scenario?.scenario_id} · {result.target_scope}
                </span>
                <StatusPill status={result.detection_count > 0 ? 'ok' : 'medium'} />
              </div>
              <div className="rounded-lg border border-[var(--soc-line)] p-3 font-mono text-[11px]">
                <p>SIEM Detections: {result.detection_count}</p>
                <p>Network Findings: {(result.network_findings || []).length}</p>
                <p>Audit Chain Block #{result.audit_block?.index}: {result.audit_block?.block_hash}</p>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

export default RedTeamPlaybookUI;
