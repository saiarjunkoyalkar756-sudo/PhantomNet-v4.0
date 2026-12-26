import { useCallback, useEffect, useState } from 'react';
import { Activity, Bot, CheckCircle2, Loader2, Network, Play, RefreshCw, ShieldCheck, Upload } from 'lucide-react';
import InteractiveGraphCanvas from '@/components/platform/InteractiveGraphCanvas';
import {
  fetchNetworkAgentsApi,
  fetchNetworkAnalyticsApi,
  replayOfflineLogsApi,
  replayUnifiedRawLogsApi,
  runNetworkAnalysisApi,
} from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const RAW_SOURCE_OPTIONS = [
  {
    id: 'ssh',
    label: 'SSH Auth Log (ssh)',
    placeholder:
      'Dec 25 12:00:01 host sshd[101]: Failed password for invalid user admin from 203.0.113.10 port 51234 ssh2',
  },
  {
    id: 'pfirewall',
    label: 'Windows Firewall (pfirewall)',
    placeholder:
      '2026-12-25 12:00:02 DROP TCP 203.0.113.10 10.0.0.5 51234 22 0 - 0 0 0 - - - RECEIVE',
  },
  {
    id: 'zeek',
    label: 'Zeek conn/dns (zeek)',
    placeholder:
      '{"ts":"2026-12-25T12:00:03Z","id.orig_h":"203.0.113.10","id.resp_h":"10.0.0.53","id.resp_p":53,"proto":"udp","query":"beacon.invalid"}',
  },
  {
    id: 'web',
    label: 'Web Access Log (web)',
    placeholder:
      '203.0.113.10 - - [25/Dec/2026:12:00:04 +0000] "GET /admin/.env HTTP/1.1" 404 128 "-" "curl/8.0"',
  },
];

const buildLinesBySourcePayload = (linesMap) => {
  const payload = {};
  for (const { id } of RAW_SOURCE_OPTIONS) {
    const raw = linesMap[id] || '';
    const lines = raw
      .split(/\r?\n/)
      .map((line) => line.trimEnd())
      .filter((line) => line.trim().length > 0);
    if (lines.length > 0) {
      payload[id] = lines;
    }
  }
  return payload;
};

const NetworkIntelligencePanel = () => {
  const [agentsInfo, setAgentsInfo] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [depth, setDepth] = useState('C');
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [lastRun, setLastRun] = useState(null);
  const [showReplay, setShowReplay] = useState(false);
  const [replayMode, setReplayMode] = useState('json');
  const [replayFormat, setReplayFormat] = useState('auto');
  const [replayText, setReplayText] = useState('');
  const [rawSource, setRawSource] = useState('ssh');
  const [rawLinesBySource, setRawLinesBySource] = useState({
    ssh: '',
    pfirewall: '',
    zeek: '',
    web: '',
  });
  const [replayStatus, setReplayStatus] = useState(null);
  const [replaying, setReplaying] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [aRes, nRes] = await Promise.all([
        fetchNetworkAgentsApi(),
        fetchNetworkAnalyticsApi(),
      ]);
      setAgentsInfo(unwrap(aRes));
      setAnalytics(unwrap(nRes));
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load Network AI Intelligence.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleAnalyze = async () => {
    setRunning(true);
    setError('');
    try {
      const res = await runNetworkAnalysisApi(depth);
      setLastRun(unwrap(res));
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to run network intelligence analysis.');
    } finally {
      setRunning(false);
    }
  };

  const handleReplay = async () => {
    setReplaying(true);
    setError('');
    setReplayStatus(null);
    try {
      if (replayMode === 'raw') {
        const linesBySource = buildLinesBySourcePayload(rawLinesBySource);
        if (Object.keys(linesBySource).length === 0) {
          setError('Paste at least one raw log line for ssh, pfirewall, zeek, or web.');
          setReplaying(false);
          return;
        }
        const res = await replayUnifiedRawLogsApi(linesBySource);
        const data = unwrap(res);
        setReplayStatus(data);
        setRawLinesBySource({ ssh: '', pfirewall: '', zeek: '', web: '' });
        await load();
      } else {
        const parsed = JSON.parse(replayText);
        const records = Array.isArray(parsed) ? parsed : [parsed];
        const res = await replayOfflineLogsApi(records, replayFormat);
        const data = unwrap(res);
        setReplayStatus(data);
        setReplayText('');
        await load();
      }
    } catch (err) {
      setError(
        err instanceof SyntaxError
          ? 'Invalid JSON. Paste a JSON object or array of exported log records.'
          : err?.response?.data?.detail || err?.message || 'Failed to import offline log records.'
      );
    } finally {
      setReplaying(false);
    }
  };

  const rawPayloadPreview = buildLinesBySourcePayload(rawLinesBySource);
  const rawSourceEntries = Object.entries(rawPayloadPreview);
  const totalRawLines = rawSourceEntries.reduce((sum, [, lines]) => sum + lines.length, 0);
  const activeRawMeta = RAW_SOURCE_OPTIONS.find((opt) => opt.id === rawSource) || RAW_SOURCE_OPTIONS[0];
  const isUnifiedReplayStatus = Boolean(
    replayStatus &&
      (replayStatus.mode === 'offline_unified_raw_replay' ||
        replayStatus.deduplicated_count !== undefined ||
        replayStatus.source_counts !== undefined)
  );

  const dq = analytics?.data_quality;
  const ta = analytics?.traffic_analytics;
  const dns = analytics?.dns_analytics;
  const topo = analytics?.topology;
  const findings = Array.isArray(analytics?.behaviour_findings) ? analytics.behaviour_findings : [];

  return (
    <section className="space-y-4 rounded-xl border border-[var(--pn-active-border)] bg-[var(--soc-panel)] p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Network className="h-4 w-4 text-[var(--soc-teal)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Network &amp; Traffic AI Intelligence {agentsInfo?.engine_version ? `v${agentsInfo.engine_version}` : ''}
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-400">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              LIVE_TELEMETRY_DISABLED · ENFORCEMENT_DISABLED
            </span>
          </div>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Metadata-only synthetic analytics across DNS, HTTP/TLS, TCP/UDP, behaviour baselines, evidence-backed topology, and {agentsInfo?.agent_count ?? 9} specialized Network AI agents.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={depth}
            onChange={(e) => setDepth(e.target.value)}
            aria-label="Network analysis depth"
            className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-2.5 py-1.5 text-xs text-[var(--soc-text)]"
          >
            <option value="A">Level A — Basic Analytics (0 agents)</option>
            <option value="B">Level B — Investigative (6 agents)</option>
            <option value="C">Level C — Full Intelligence (9 agents + QA)</option>
          </select>
          <button
            type="button"
            disabled={running}
            onClick={handleAnalyze}
            className="pn-btn-primary h-8 px-3 text-xs"
          >
            {running ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            Run Network AI Analysis
          </button>
          <button
            type="button"
            onClick={() => setShowReplay((v) => !v)}
            className="pn-btn-secondary h-8 px-3 text-xs"
          >
            <Upload size={13} /> Import Logs
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={load}
            className="pn-btn-secondary h-8 px-2.5 text-xs"
            aria-label="Refresh network AI intelligence"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {showReplay && (
        <div className="space-y-2.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-xs font-medium text-[var(--soc-text)]">
                Offline Log Replay (Read-Only · Secrets Scrubbed ·{' '}
                {replayMode === 'raw' ? 'Max 500 Raw Lines' : 'Max 200 Records'})
              </p>
              <div
                role="group"
                aria-label="Offline replay mode"
                className="inline-flex rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] p-0.5"
              >
                <button
                  type="button"
                  aria-pressed={replayMode === 'json'}
                  onClick={() => {
                    setReplayMode('json');
                    setError('');
                  }}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
                    replayMode === 'json'
                      ? 'bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                      : 'text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
                  }`}
                >
                  JSON Records
                </button>
                <button
                  type="button"
                  aria-pressed={replayMode === 'raw'}
                  onClick={() => {
                    setReplayMode('raw');
                    setError('');
                  }}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
                    replayMode === 'raw'
                      ? 'bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                      : 'text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
                  }`}
                >
                  Raw Multi-Source Logs
                </button>
              </div>
            </div>

            {replayMode === 'json' ? (
              <select
                value={replayFormat}
                onChange={(e) => setReplayFormat(e.target.value)}
                aria-label="Offline replay log format"
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2 py-1 text-xs text-[var(--soc-text)]"
              >
                <option value="auto">Auto-detect format</option>
                <option value="suricata">Suricata EVE JSON</option>
                <option value="zeek">Zeek conn/dns JSON</option>
                <option value="nginx">nginx JSON</option>
                <option value="firewall">Firewall JSON</option>
                <option value="generic">Generic flow JSON</option>
              </select>
            ) : (
              <select
                value={rawSource}
                onChange={(e) => setRawSource(e.target.value)}
                aria-label="Raw log source"
                className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2 py-1 text-xs text-[var(--soc-text)]"
              >
                {RAW_SOURCE_OPTIONS.map((opt) => {
                  const count = rawPayloadPreview[opt.id]?.length ?? 0;
                  return (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                      {count > 0 ? ` (${count})` : ''}
                    </option>
                  );
                })}
              </select>
            )}
          </div>

          {replayMode === 'json' ? (
            <textarea
              value={replayText}
              onChange={(e) => setReplayText(e.target.value)}
              rows={4}
              placeholder='[{"timestamp":"2026-12-25T05:00:00Z","event_type":"dns","src_ip":"10.0.0.5","dest_ip":"10.0.0.53","proto":"UDP","app_proto":"dns","dns":{"rrname":"example.invalid","rrtype":"A","rcode":"NOERROR"}}]'
              aria-label="Exported JSON log records"
              className="pn-input soc-mono w-full text-xs"
            />
          ) : (
            <div className="space-y-1.5">
              <textarea
                value={rawLinesBySource[rawSource] || ''}
                onChange={(e) =>
                  setRawLinesBySource((prev) => ({
                    ...prev,
                    [rawSource]: e.target.value,
                  }))
                }
                rows={4}
                placeholder={activeRawMeta.placeholder}
                aria-label="Raw multi-source log lines"
                className="pn-input soc-mono w-full text-xs"
              />
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--soc-faint)]">
                <span>
                  Paste newline-delimited raw lines per source (`ssh`, `pfirewall`, `zeek`, `web`). Switching sources preserves staged lines.
                </span>
                {totalRawLines > 0 && (
                  <span className="soc-mono text-[var(--soc-teal)]">
                    staged: {rawSourceEntries.map(([src, lines]) => `${src}:${lines.length}`).join(' · ')} ({totalRawLines}/500)
                  </span>
                )}
              </div>
            </div>
          )}

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={replaying || (replayMode === 'json' ? !replayText.trim() : totalRawLines === 0)}
              onClick={handleReplay}
              className="pn-btn-primary h-8 px-3 text-xs"
            >
              {replaying ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} />}
              Import &amp; Analyze
            </button>
            <button
              type="button"
              onClick={() => setShowReplay(false)}
              className="pn-btn-secondary h-8 px-2.5 text-xs"
            >
              Close
            </button>
          </div>
        </div>
      )}

      {replayStatus && (
        <div
          role="status"
          aria-live="polite"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3.5 py-2 text-xs text-[var(--soc-text)]"
        >
          <CheckCircle2 size={14} className="text-[var(--soc-teal)]" />
          {isUnifiedReplayStatus ? (
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span>
                Raw multi-source replay imported: <strong>{replayStatus.accepted_count ?? 0}</strong> accepted,{' '}
                <strong>{replayStatus.deduplicated_count ?? 0}</strong> deduplicated,{' '}
                <strong>{replayStatus.skipped_count ?? replayStatus.rejected_count ?? 0}</strong> skipped
              </span>
              {replayStatus.source_counts && Object.keys(replayStatus.source_counts).length > 0 && (
                <span className="soc-mono text-[11px] text-[var(--soc-muted)]">
                  · source_counts:{' '}
                  {Object.entries(replayStatus.source_counts)
                    .map(([src, count]) => `${src}=${count}`)
                    .join(', ')}
                </span>
              )}
              {replayStatus.password_spraying_pseudonymization && (
                <span className="soc-mono text-[11px] text-[var(--soc-muted)]">
                  · pseudonymization={replayStatus.password_spraying_pseudonymization}
                </span>
              )}
              <span className="soc-mono text-[11px] text-[var(--soc-teal)]">
                · enforcement_enabled={String(Boolean(replayStatus.enforcement_enabled))}
              </span>
            </div>
          ) : (
            <span>
              Offline replay imported: <strong>{replayStatus.accepted_count ?? 0}</strong> accepted,{' '}
              <strong>{replayStatus.rejected_count ?? 0}</strong> rejected · enforcement=false
            </span>
          )}
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      {lastRun && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3.5 py-2.5 text-xs text-[var(--soc-text)]">
          <CheckCircle2 size={14} className="text-[var(--soc-teal)]" />
          <span>
            Run <code className="soc-mono">{lastRun.run_id}</code> (Level {lastRun.depth})
            · Agents: {Array.isArray(lastRun.selected_agents) ? lastRun.selected_agents.length : 0}
            · QA: <strong>{lastRun.qa_status}</strong>
            · Findings: {Array.isArray(lastRun.behaviour_findings) ? lastRun.behaviour_findings.length : 0}
            · Enforcement: {String(lastRun.enforcement_executed)}
          </span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
          <p className="text-[11px] text-[var(--soc-faint)]">Data Quality</p>
          <p className="mt-0.5 text-sm font-semibold capitalize text-[var(--soc-text)]">
            {dq?.quality_status || 'empty'}
          </p>
          <p className="text-[10px] text-[var(--soc-faint)]">
            dup:{dq?.duplicate_count ?? 0} · conflict:{dq?.metadata_conflict_count ?? 0}
          </p>
        </div>
        <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
          <p className="text-[11px] text-[var(--soc-faint)]">Unique Flows</p>
          <p className="mt-0.5 text-sm font-semibold text-[var(--soc-text)]">{ta?.flow_count ?? 0}</p>
          <p className="text-[10px] text-[var(--soc-faint)]">sample: {ta?.sample_size ?? 0}</p>
        </div>
        <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
          <p className="text-[11px] text-[var(--soc-faint)]">DNS Events</p>
          <p className="mt-0.5 text-sm font-semibold text-[var(--soc-text)]">{dns?.dns_event_count ?? 0}</p>
          <p className="text-[10px] text-[var(--soc-faint)]">NXDOMAIN: {dns?.nxdomain_count ?? 0}</p>
        </div>
        <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3">
          <p className="text-[11px] text-[var(--soc-faint)]">Topology Graph</p>
          <p className="mt-0.5 text-sm font-semibold text-[var(--soc-text)]">
            {topo?.node_count ?? 0} nodes · {topo?.edge_count ?? 0} edges
          </p>
          <p className="text-[10px] text-[var(--soc-faint)]">evidence-backed only</p>
        </div>
      </div>

      {topo && Array.isArray(topo.nodes) && topo.nodes.length > 0 && (
        <div className="space-y-2 border-t border-[var(--soc-line)] pt-3">
          <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--soc-faint)]">
            <Network size={12} /> Interactive Topology Graph ({topo.node_count} nodes · {topo.edge_count} edges)
          </p>
          <InteractiveGraphCanvas
            nodes={topo.nodes}
            edges={(topo.edges || []).map((e) => ({
              source: e.source,
              target: e.target,
              relation: `${e.protocol_label} (${e.event_count})`,
            }))}
            height={360}
            emptyMessage="No topology relationships yet."
          />
        </div>
      )}

      {findings.length > 0 && (
        <div className="space-y-1.5 border-t border-[var(--soc-line)] pt-3">
          <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--soc-faint)]">
            <Activity size={12} /> Behavioural Deviations ({findings.length})
          </p>
          {findings.map((f) => (
            <div key={f.finding_id} className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] px-3 py-2 text-xs">
              <span className="font-medium text-[var(--soc-text)]">{f.behaviour_category}</span>
              <span className="text-[var(--soc-muted)]"> — {f.deviation_explanation}</span>
              <p className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                severity: {f.severity} · confidence: {f.confidence} · malicious confirmed: {String(f.is_malicious_confirmed)}
              </p>
            </div>
          ))}
        </div>
      )}

      {Array.isArray(agentsInfo?.agents) && agentsInfo.agents.length > 0 && (
        <div className="space-y-1.5 border-t border-[var(--soc-line)] pt-3">
          <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--soc-faint)]">
            <Bot size={12} /> Specialized Network AI Agents ({agentsInfo.agents.length})
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {agentsInfo.agents.map((a) => (
              <div key={a.role_key} className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-2.5 text-[11px]">
                <p className="font-semibold text-[var(--soc-text)]">{a.title}</p>
                <p className="mt-0.5 text-[10px] text-[var(--soc-faint)]">
                  Levels: {(a.depth_levels || []).join(', ')} · No self-approval
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
};

export default NetworkIntelligencePanel;
