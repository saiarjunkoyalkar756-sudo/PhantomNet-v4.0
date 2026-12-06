import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, Search, ShieldCheck, Sparkles } from 'lucide-react';

import { evaluateSiemLogs, fetchSiemCorrelations, fetchSiemRules, nlQuerySiem, querySiemLogs } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const SOURCE_FORMATS = ['all', 'suricata_eve', 'cloudtrail', 'k8s_audit', 'cef', 'syslog', 'json'];
const SEVERITIES = ['all', 'critical', 'high', 'medium', 'info'];

const SIEMPage = () => {
  const [logs, setLogs] = useState([]);
  const [rules, setRules] = useState([]);
  const [correlations, setCorrelations] = useState([]);
  const [query, setQuery] = useState('');
  const [sourceFormat, setSourceFormat] = useState('all');
  const [severity, setSeverity] = useState('all');
  const [rawInput, setRawInput] = useState('');
  const [nlQuestion, setNlQuestion] = useState('');
  const [nlStatus, setNlStatus] = useState('');
  const [nlLoading, setNlLoading] = useState(false);
  const [detections, setDetections] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadSiemData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [logRes, ruleRes, corrRes] = await Promise.all([
        querySiemLogs({ q: query, sourceFormat, severity, limit: 100 }),
        fetchSiemRules(),
        fetchSiemCorrelations().catch(() => ({ correlations: [] })),
      ]);
      setLogs(logRes?.items || []);
      setRules(ruleRes?.rules || []);
      setCorrelations(corrRes?.correlations || []);
    } catch (err) {
      setError(err?.message || 'Unable to load SIEM telemetry.');
    } finally {
      setLoading(false);
    }
  }, [query, sourceFormat, severity]);

  useEffect(() => {
    loadSiemData();
  }, [loadSiemData]);

  const handleIngestEvaluate = async (e) => {
    e.preventDefault();
    if (!rawInput.trim()) return;
    setError(null);
    try {
      const lines = rawInput
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          if (line.startsWith('{')) {
            try {
              return JSON.parse(line);
            } catch {
              return line;
            }
          }
          return line;
        });
      const res = await evaluateSiemLogs({ records: lines, persist: true });
      setDetections(res?.detections || []);
      setRawInput('');
      await loadSiemData();
    } catch (err) {
      setError(err?.message || 'Failed to evaluate SIEM log batch.');
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Enterprise SIEM</p>
          <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
            Log search &amp; Sigma detection engine
          </h1>
          <p className="text-[13px] text-[var(--soc-muted)]">
            Tenant-scoped multi-format log normalization (CloudTrail, Kubernetes, CEF, Syslog, JSON).
          </p>
        </div>
        <button
          type="button"
          onClick={loadSiemData}
          disabled={loading}
          className="soc-focus inline-flex items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-2 text-xs font-medium text-[var(--soc-text)] hover:bg-[var(--soc-panel-hover)]"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="soc-card p-5 lg:col-span-2">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!nlQuestion.trim()) return;
              setNlLoading(true);
              setError(null);
              try {
                const res = await nlQuerySiem({ question: nlQuestion.trim() });
                const f = res?.filters || {};
                setQuery(f.search || '');
                setSourceFormat(f.format || 'all');
                setSeverity(f.severity || 'all');
                setLogs(res?.events || []);
                setNlStatus(`${f.mode || 'deterministic'}: ${f.explanation || 'Filter applied'}`);
              } catch (err) {
                setError(err?.message || 'Unable to translate natural-language query.');
              } finally {
                setNlLoading(false);
              }
            }}
            className="mb-3 flex flex-wrap items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2.5"
          >
            <Sparkles size={14} className="shrink-0 text-[var(--soc-blue)]" />
            <input
              type="text"
              value={nlQuestion}
              onChange={(e) => setNlQuestion(e.target.value)}
              placeholder="Ask AI: e.g. 'show critical wazuh powershell events from 10.0.1.15'"
              className="flex-1 min-w-[220px] bg-transparent text-xs text-[var(--soc-text)] outline-none"
            />
            <button
              type="submit"
              disabled={nlLoading}
              className="rounded-md bg-[var(--soc-blue)] px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90"
            >
              {nlLoading ? 'Translating...' : 'Ask AI'}
            </button>
          </form>
          {nlStatus && (
            <p className="mb-3 text-[11px] font-mono text-[var(--soc-muted)]">{nlStatus}</p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search size={14} className="pointer-events-none absolute left-3 top-2.5 text-[var(--soc-faint)]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search actor, IP, action, or message..."
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] py-2 pl-9 pr-3 text-xs text-[var(--soc-text)]"
              />
            </div>
            <select
              value={sourceFormat}
              onChange={(e) => setSourceFormat(e.target.value)}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 text-xs text-[var(--soc-text)]"
            >
              {SOURCE_FORMATS.map((fmt) => (
                <option key={fmt} value={fmt}>
                  Format: {fmt}
                </option>
              ))}
            </select>
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 text-xs text-[var(--soc-text)]"
            >
              {SEVERITIES.map((sev) => (
                <option key={sev} value={sev}>
                  Severity: {sev}
                </option>
              ))}
            </select>
          </div>

          <div className="mt-4 space-y-2">
            {logs.length === 0 ? (
              <p className="py-8 text-center text-xs text-[var(--soc-faint)]">
                No normalized SIEM events match the current filter.
              </p>
            ) : (
              logs.map((ev, idx) => (
                <div
                  key={`${ev.timestamp}-${idx}`}
                  className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <StatusPill status={ev.severity} />
                      <span className="font-mono font-medium text-[var(--soc-text)]">{ev.source_format}</span>
                      <span className="text-[var(--soc-muted)]">{ev.event_type}</span>
                    </div>
                    <span className="soc-tabular text-[var(--soc-faint)]">{ev.timestamp}</span>
                  </div>
                  <p className="mt-1.5 font-mono text-[11px] text-[var(--soc-muted)]">
                    {ev.src_ip ? `src=${ev.src_ip} ` : ''}
                    {ev.actor ? `actor=${ev.actor} ` : ''}
                    {ev.action ? `action=${ev.action} ` : ''}
                    {ev.message}
                  </p>
                </div>
              ))
            )}
          </div>
        </section>

        <div className="space-y-4">
          <section className="soc-card p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
              <ShieldCheck size={16} />
              Active Sigma Rules ({rules.length})
            </h2>
            <ul className="mt-3 space-y-2">
              {rules.map((rule) => (
                <li key={rule.rule_id} className="rounded-lg border border-[var(--soc-line)] p-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-[var(--soc-blue)]">{rule.mitre_technique}</span>
                    <StatusPill status={rule.severity} />
                  </div>
                  <p className="mt-1 font-medium text-[var(--soc-text)]">{rule.title}</p>
                </li>
              ))}
            </ul>
          </section>

          <section className="soc-card p-5">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">Ingest &amp; Evaluate Logs</h2>
            <form onSubmit={handleIngestEvaluate} className="mt-3 space-y-2">
              <textarea
                rows={4}
                value={rawInput}
                onChange={(e) => setRawInput(e.target.value)}
                placeholder="Paste JSON, CloudTrail, K8s Audit, CEF, or Syslog lines (one per line)..."
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2.5 font-mono text-[11px] text-[var(--soc-text)]"
              />
              <button
                type="submit"
                className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 text-xs font-semibold text-white hover:opacity-90"
              >
                Normalize &amp; Run Sigma Rules
              </button>
            </form>
            {detections.length > 0 && (
              <div className="mt-3 space-y-1.5">
                <p className="text-xs font-semibold text-[var(--soc-sev-high)]">
                  Detections ({detections.length})
                </p>
                {detections.map((d, i) => (
                  <div key={`${d.rule_id}-${i}`} className="rounded border border-[var(--soc-line)] p-2 text-[11px]">
                    <span className="font-semibold">{d.title}</span> ({d.mitre_technique})
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="soc-card p-5">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Correlated Incidents ({correlations.length})
            </h2>
            {correlations.length === 0 ? (
              <p className="mt-2 text-xs text-[var(--soc-faint)]">
                No multi-stage correlations triggered in the current 15m window.
              </p>
            ) : (
              <ul className="mt-3 space-y-2">
                {correlations.map((c, idx) => (
                  <li key={`${c.correlation_id}-${idx}`} className="rounded-lg border border-[var(--soc-line)] p-2.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-[var(--soc-blue)]">
                        {(c.mitre_tactics || []).join(' → ')}
                      </span>
                      <StatusPill status={c.severity} />
                    </div>
                    <p className="mt-1 font-medium text-[var(--soc-text)]">{c.title}</p>
                    <p className="mt-0.5 text-[11px] text-[var(--soc-muted)]">{c.evidence_summary}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
};

export default SIEMPage;
