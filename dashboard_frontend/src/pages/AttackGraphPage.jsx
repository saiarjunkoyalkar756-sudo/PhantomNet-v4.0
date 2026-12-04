import { useState } from 'react';
import { GitBranch, ArrowRight } from 'lucide-react';

import { analyzeAttackPaths } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const DEFAULT_EDGES = 'ingress-lb -> api-pod\napi-pod -> worker-pod\nworker-pod -> vault-db\napi-pod -> redis-cache';

const AttackGraphPage = () => {
  const [sourceNode, setSourceNode] = useState('ingress-lb');
  const [targetNode, setTargetNode] = useState('vault-db');
  const [edgesText, setEdgesText] = useState(DEFAULT_EDGES);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleAnalyze = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const edges = edgesText
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          const [src, dst] = line.split('->').map((p) => p.trim());
          return src && dst ? { source: src, target: dst } : null;
        })
        .filter(Boolean);
      const res = await analyzeAttackPaths({
        sourceNode: sourceNode.trim(),
        targetNode: targetNode.trim(),
        edges,
      });
      setResult(res);
    } catch (err) {
      setError(err?.message || 'Unable to analyze attack paths.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Attack Path Engine</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          Lateral Movement &amp; Blast Radius Analyzer
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Compute shortest reachability paths and blast-radius exposure across tenant infrastructure edges.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleAnalyze} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <GitBranch size={16} />
            Graph Topology Input
          </h2>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Entry Node</span>
              <input
                value={sourceNode}
                onChange={(e) => setSourceNode(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--soc-muted)]">Target Node</span>
              <input
                value={targetNode}
                onChange={(e) => setTargetNode(e.target.value)}
                className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
              />
            </label>
          </div>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Edges (source -&gt; target, one per line)</span>
            <textarea
              rows={5}
              value={edgesText}
              onChange={(e) => setEdgesText(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2.5 font-mono text-[11px]"
            />
          </label>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Calculating...' : 'Calculate Attack Path'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!result ? (
            <p className="py-12 text-center text-xs text-[var(--soc-faint)]">
              Submit topology edges to calculate shortest lateral-movement path and blast radius.
            </p>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4">
                <div>
                  <p className="text-[var(--soc-muted)]">Reachability Status</p>
                  <p className="mt-0.5 text-sm font-semibold text-[var(--soc-text)]">
                    {result.reachable ? `Reachable in ${result.hop_count} hops` : 'Target Isolated'}
                  </p>
                </div>
                <StatusPill status={result.reachable ? 'high' : 'ok'} />
              </div>
              {result.reachable && (
                <div className="space-y-3">
                  <div className="rounded-xl border border-[var(--soc-line)] bg-[var(--soc-bg)] p-3">
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[var(--soc-muted)]">
                      Attack Path Topology
                    </p>
                    <svg viewBox="0 0 640 160" className="h-40 w-full" role="img" aria-label="Attack path topology graph">
                      <defs>
                        <marker id="agArrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
                          <path d="M0,0 L0,6 L7,3 z" fill="#ff6b6b" />
                        </marker>
                      </defs>
                      {(result.shortest_path || []).map((node, idx, arr) => {
                        const step = 540 / Math.max(1, arr.length - 1);
                        const cx = arr.length === 1 ? 320 : 50 + idx * step;
                        const cy = 80;
                        const isFirst = idx === 0;
                        const isLast = idx === arr.length - 1;
                        const fill = isFirst ? '#69a7ff' : isLast ? '#ff6b6b' : '#48e1c1';
                        return (
                          <g key={node}>
                            {idx < arr.length - 1 && (
                              <line
                                x1={cx + 26}
                                y1={cy}
                                x2={50 + (idx + 1) * step - 26}
                                y2={cy}
                                stroke="#ff6b6b"
                                strokeWidth={2.2}
                                strokeDasharray="5 3"
                                markerEnd="url(#agArrow)"
                              />
                            )}
                            <circle cx={cx} cy={cy} r={22} fill="rgba(13,17,24,0.95)" stroke={fill} strokeWidth={2.2} />
                            <text x={cx} y={cy + 40} textAnchor="middle" fill="#e4e4e7" fontSize="11" fontFamily="monospace">
                              {node}
                            </text>
                            <text x={cx} y={cy + 4} textAnchor="middle" fill={fill} fontSize="10" fontWeight="700">
                              H{idx}
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--soc-line)] p-3 font-mono">
                    {(result.shortest_path || []).map((node, idx) => (
                      <span key={node} className="inline-flex items-center gap-2">
                        <span className="rounded border border-[var(--soc-line)] px-2 py-0.5">{node}</span>
                        {idx < result.shortest_path.length - 1 && <ArrowRight size={12} />}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <div>
                <p className="mb-1.5 font-semibold text-[var(--soc-text)]">
                  Reachable Blast Radius ({(result.blast_radius_nodes || []).length} nodes)
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {(result.blast_radius_nodes || []).map((n) => (
                    <span key={n} className="rounded border border-[var(--soc-line)] px-2 py-0.5 font-mono text-[11px]">
                      {n}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

export default AttackGraphPage;
