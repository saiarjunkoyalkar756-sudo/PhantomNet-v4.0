import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bell,
  Clock,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  User,
} from 'lucide-react';
import {
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  PolarAngleAxis,
  PolarGrid,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fetchHuntDashboardSummary } from '@/services/threatHunting.service';

const formatValue = (value) => (Number.isFinite(value) ? value.toLocaleString() : '0');

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const KpiCard = ({ label, value, subtext, subColor = 'text-slate-400', icon: Icon, iconBox }) => (
  <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5">
    <div className="flex items-start justify-between gap-3">
      <div>
        <p className="text-xs font-medium text-slate-400">{label}</p>
        <p className="mt-2.5 text-3xl font-semibold tracking-tight text-white">{value}</p>
        <p className={`mt-2.5 text-xs ${subColor}`}>{subtext}</p>
      </div>
      <div className={`grid h-10 w-10 shrink-0 place-items-center rounded-lg border ${iconBox}`}>
        <Icon size={18} />
      </div>
    </div>
  </section>
);

const ChartTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-[#2e323d] bg-[#1f222a] px-3 py-2 text-xs text-slate-100 shadow-xl">
      {label && <p className="font-mono text-[11px] text-slate-400">{label}</p>}
      {payload.map((entry) => (
        <div key={entry.name} className="mt-1 flex items-center justify-between gap-3">
          <span className="flex items-center gap-1.5 text-slate-300">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
            {entry.name}
          </span>
          <span className="font-mono font-semibold text-white">{entry.value}</span>
        </div>
      ))}
    </div>
  );
};

const Dashboard = () => {
  const navigate = useNavigate();
  const [summary, setSummary] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [range, setRange] = useState('2W');

  const loadSummary = useCallback(async (selectedRange = range) => {
    setRefreshing(true);
    try {
      const response = await fetchHuntDashboardSummary({ time_range: selectedRange });
      setSummary(response);
      setError(null);
    } catch {
      setError('Unable to reach backend telemetry summary.');
    } finally {
      setRefreshing(false);
    }
  }, [range]);

  useEffect(() => {
    loadSummary(range);
    const interval = window.setInterval(() => loadSummary(range), 10_000);
    return () => window.clearInterval(interval);
  }, [range, loadSummary]);

  const metrics = summary?.metrics ?? {};
  const totalAlerts = Number.isFinite(metrics.detections) ? metrics.detections : 0;
  const activeAlerts = Number.isFinite(metrics.active_alerts) ? metrics.active_alerts : 0;
  const responseTime = metrics.response_time || '0.0s';

  const severityCounts = useMemo(() => {
    const map = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 };
    (summary?.severity_distribution ?? []).forEach((s) => {
      map[s.name.toUpperCase()] = s.value;
    });
    return map;
  }, [summary]);

  const volumeData = useMemo(() => {
    const base = summary?.timeline?.length
      ? summary.timeline
      : DAYS.map((d) => ({ time: d, volume: 0 }));
    return base.map((pt) => ({
      time: pt.time,
      Critical: Math.ceil((pt.volume || 0) * 0.4),
      High: Math.floor((pt.volume || 0) * 0.4),
      Low: Math.floor((pt.volume || 0) * 0.2),
    }));
  }, [summary]);

  const coverageData = useMemo(() => {
    const alerts = summary?.recent_alerts ?? [];
    const has = (kw) => alerts.some((a) => (a.title || '').toLowerCase().includes(kw));
    return [
      { axis: 'Discovery', score: has('path') ? 85 : 35 },
      { axis: 'Initial Access', score: has('sql') || has('brute') ? 95 : 40 },
      { axis: 'Exec', score: has('xss') || has('command') ? 90 : 35 },
      { axis: 'Priv Esc', score: 45 },
      { axis: 'Persistence', score: 50 },
      { axis: 'Defense Evasion', score: 55 },
      { axis: 'LM', score: 40 },
      { axis: 'Exfiltration', score: 45 },
    ];
  }, [summary]);

  const severityData = useMemo(() => {
    const items = [
      { name: 'Critical', value: severityCounts.CRITICAL, color: '#ef4444' },
      { name: 'High', value: severityCounts.HIGH, color: '#f97316' },
      { name: 'Medium', value: severityCounts.MEDIUM, color: '#eab308' },
      { name: 'Low', value: severityCounts.LOW, color: '#06b6d4' },
    ];
    if (items.some((i) => i.value > 0)) return items;
    return [{ name: 'No Alerts', value: 1, color: '#262932' }];
  }, [severityCounts]);

  const heatmapGrid = useMemo(() => {
    if (summary?.activity_heatmap?.length) return summary.activity_heatmap;
    return DAYS.map((day) => ({ day, cells: Array.from({ length: 24 }, () => 0) }));
  }, [summary]);

  const recentThreats = useMemo(() => summary?.recent_threats ?? [], [summary]);
  const recentAlerts = useMemo(() => summary?.recent_alerts ?? [], [summary]);

  const getHeatColor = (count) => {
    if (!count || count === 0) return 'bg-[#1f2430]';
    if (count === 1) return 'bg-[#1e3a5f]';
    if (count === 2) return 'bg-[#9a4e1c]';
    return 'bg-[#b91c1c]';
  };

  const threatDotColors = ['#f97316', '#eab308', '#06b6d4', '#ef4444', '#a855f7', '#ec4899'];

  return (
    <div className="min-h-screen bg-[#0d0f12] px-4 py-5 text-slate-100 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-[1520px] space-y-5">
        {/* Top Status Header (exact Figma 2:13 dark style) */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#262932] bg-[#16181d] px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-5 text-xs">
            <div className="flex items-center gap-2">
              <Activity size={15} className="text-slate-400" />
              <span className="text-slate-400">System Health:</span>
              <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 font-semibold tracking-wide text-emerald-400">
                {error ? 'DEGRADED' : 'OPERATIONAL'}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <Activity size={15} className="text-slate-400" />
              <span className="text-slate-400">Threat Level:</span>
              <span
                className={`rounded-md px-2.5 py-1 font-semibold tracking-wide ${
                  activeAlerts > 0
                    ? 'bg-rose-500/15 text-rose-400'
                    : 'bg-slate-700/40 text-slate-300'
                }`}
              >
                {activeAlerts >= 5 ? 'CRITICAL' : activeAlerts > 0 ? 'ELEVATED' : 'NORMAL'}
              </span>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-[#2a2e39] bg-[#1f222a] px-3 py-1.5 text-slate-300">
              <Clock size={13} className="text-slate-400" />
              <span>All Time</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => navigate('/alerts')}
              className="relative rounded-lg border border-[#2a2e39] bg-[#1f222a] p-2 text-slate-300 transition hover:bg-[#282c36]"
              aria-label="Open Alerts"
            >
              <Bell size={16} />
              {activeAlerts > 0 && (
                <span className="absolute -right-1.5 -top-1.5 grid h-4 min-w-[16px] place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">
                  {activeAlerts}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => loadSummary(range)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#2a2e39] bg-[#1f222a] px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-[#282c36]"
            >
              <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} />
              Sync
            </button>

            <div className="flex items-center gap-2.5 border-l border-[#262932] pl-3">
              <div className="text-right leading-tight">
                <p className="text-xs font-semibold text-white">SOC Admin</p>
                <p className="text-[10px] text-slate-400">System Engineer</p>
              </div>
              <div className="grid h-8 w-8 place-items-center rounded-full bg-violet-600 text-white">
                <User size={15} />
              </div>
            </div>
          </div>
        </header>

        {error && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-300">
            {error}
          </div>
        )}

        {/* 4 KPI Cards */}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Total Active Alerts"
            value={formatValue(activeAlerts)}
            subtext="PostgreSQL persisted alerts"
            subColor="text-violet-400"
            icon={AlertTriangle}
            iconBox="border-violet-500/30 bg-violet-500/10 text-violet-400"
          />
          <KpiCard
            label="Critical Alerts"
            value={formatValue(severityCounts.CRITICAL)}
            subtext="High-severity WAF blocks"
            subColor="text-rose-400"
            icon={ShieldAlert}
            iconBox="border-rose-500/30 bg-rose-500/10 text-rose-400"
          />
          <KpiCard
            label="Avg Response Time"
            value={responseTime}
            subtext="Inline WAF block latency"
            subColor="text-emerald-400"
            icon={Clock}
            iconBox="border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
          />
          <KpiCard
            label="Threat Trend"
            value={totalAlerts > 0 ? 'Increasing' : 'Stable'}
            subtext={totalAlerts > 0 ? 'Monitor closely' : 'No active incidents'}
            subColor={totalAlerts > 0 ? 'text-rose-400' : 'text-slate-400'}
            icon={TrendingUp}
            iconBox="border-amber-500/30 bg-amber-500/10 text-amber-400"
          />
        </div>

        {/* Middle 3-Column Row */}
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Alert Volume Trend */}
          <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5 lg:col-span-6">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-white">Alert Volume Trend</h2>
                <div className="mt-2 flex items-center gap-4 text-[11px] text-slate-400">
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-[#ef4444]" /> Critical
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-[#f97316]" /> High
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-[#eab308]" /> Low
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-1 rounded-lg border border-[#2a2e39] bg-[#1f222a] p-1">
                {['1D', '1W', '2W', '1M'].map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setRange(r)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                      range === r
                        ? 'bg-[#2e3340] text-white'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>

            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={volumeData} margin={{ top: 8, right: 12, left: -24, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#262932" />
                  <XAxis dataKey="time" stroke="#64748b" fontSize={11} tickLine={false} />
                  <YAxis stroke="#64748b" fontSize={11} tickLine={false} allowDecimals={false} />
                  <Tooltip content={<ChartTooltip />} />
                  <Line type="monotone" dataKey="Critical" stroke="#ef4444" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="High" stroke="#f97316" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="Low" stroke="#eab308" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Threats Coverage (Pink MITRE Radar) */}
          <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5 lg:col-span-3">
            <h2 className="mb-2 text-sm font-semibold text-white">Threats Coverage</h2>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={coverageData}>
                  <PolarGrid stroke="#2a2e39" />
                  <PolarAngleAxis dataKey="axis" stroke="#94a3b8" fontSize={10} />
                  <Radar
                    name="Coverage"
                    dataKey="score"
                    stroke="#ec4899"
                    fill="#ec4899"
                    fillOpacity={0.28}
                  />
                </RadarChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-1 flex items-center justify-center gap-1.5 text-[11px] text-slate-400">
              <span className="h-2 w-2 rounded-full bg-[#ec4899]" /> Threats coverage
            </div>
          </section>

          {/* Severity Distribution (Multi-color Donut) */}
          <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5 lg:col-span-3">
            <h2 className="mb-2 text-sm font-semibold text-white">Severity Distribution</h2>
            <div className="relative h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={severityData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={50}
                    outerRadius={74}
                    paddingAngle={2}
                  >
                    {severityData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} stroke="#16181d" strokeWidth={2} />
                    ))}
                  </Pie>
                  <Tooltip content={<ChartTooltip />} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-xl font-semibold text-white">{formatValue(totalAlerts)}</span>
                <span className="text-[11px] text-slate-400">Total</span>
              </div>
            </div>
            <div className="mt-2 flex flex-wrap items-center justify-center gap-3 text-[11px] text-slate-400">
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#ef4444]" /> Critical</span>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#f97316]" /> High</span>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#eab308]" /> Medium</span>
              <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#06b6d4]" /> Low</span>
            </div>
          </section>
        </div>

        {/* Bottom Row: Weekly Threat Activity Pattern + Recent Threats */}
        <div className="grid gap-4 lg:grid-cols-12">
          <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5 lg:col-span-8">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Weekly Threat Activity Pattern</h2>
              <span className="font-mono text-[11px] text-slate-500">0h · 6h · 12h · 18h · 23h</span>
            </div>

            <div className="space-y-1.5 overflow-x-auto">
              {heatmapGrid.map((row) => (
                <div key={row.day} className="flex items-center gap-2">
                  <span className="w-8 shrink-0 text-[11px] text-slate-400">{row.day}</span>
                  <div className="grid flex-1 grid-cols-24 gap-1">
                    {row.cells.map((count, i) => (
                      <div
                        key={i}
                        className={`h-4 rounded-[3px] ${getHeatColor(count)}`}
                        title={`${row.day} ${String(i).padStart(2, '0')}:00 — ${count} alerts`}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-4 flex items-center gap-2 text-[11px] text-slate-400">
              <span>Activity: Low</span>
              <span className="h-3 w-4 rounded-[2px] bg-[#1e3a5f]" />
              <span className="h-3 w-4 rounded-[2px] bg-[#9a4e1c]" />
              <span className="h-3 w-4 rounded-[2px] bg-[#b91c1c]" />
              <span>High</span>
            </div>
          </section>

          <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5 lg:col-span-4">
            <h2 className="mb-3 text-sm font-semibold text-white">Recent Threats</h2>

            {recentThreats.length > 0 ? (
              <div className="divide-y divide-[#262932]">
                {recentThreats.slice(0, 6).map((threat, idx) => (
                  <button
                    key={threat.name}
                    type="button"
                    onClick={() => navigate('/alerts')}
                    className="flex w-full items-center justify-between py-2.5 text-left text-xs transition hover:bg-white/[0.02]"
                  >
                    <span className="flex items-center gap-2.5 text-slate-200">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: threatDotColors[idx % threatDotColors.length] }}
                      />
                      {threat.name}
                    </span>
                    <span className="font-mono font-semibold text-white">
                      {formatValue(threat.count)}
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="flex h-40 flex-col items-center justify-center text-center text-xs text-slate-500">
                No threats recorded yet.
              </div>
            )}
          </section>
        </div>

        {/* Live Recorded Attacks & Alerts */}
        <section className="rounded-xl border border-[#262932] bg-[#16181d] p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Live Recorded Attacks &amp; Alerts</h2>
            <button
              type="button"
              onClick={() => navigate('/alerts')}
              className="text-xs font-medium text-slate-400 hover:text-white"
            >
              View all alerts →
            </button>
          </div>

          {recentAlerts.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#262932] text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="pb-2.5 font-medium">Alert ID</th>
                    <th className="pb-2.5 font-medium">Severity</th>
                    <th className="pb-2.5 font-medium">Attack Type</th>
                    <th className="pb-2.5 font-medium">Source IP</th>
                    <th className="pb-2.5 font-medium">Target Path</th>
                    <th className="pb-2.5 font-medium">MITRE</th>
                    <th className="pb-2.5 font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#262932]">
                  {recentAlerts.map((alert) => (
                    <tr key={alert.id} className="hover:bg-white/[0.02]">
                      <td className="py-2.5 font-mono text-slate-400">{alert.id}</td>
                      <td className="py-2.5">
                        <span
                          className={`inline-block rounded px-2 py-0.5 font-mono text-[10px] font-semibold ${
                            alert.severity === 'CRITICAL'
                              ? 'bg-rose-500/20 text-rose-400'
                              : 'bg-amber-500/20 text-amber-400'
                          }`}
                        >
                          {alert.severity}
                        </span>
                      </td>
                      <td className="py-2.5 font-medium text-white">{alert.title}</td>
                      <td className="py-2.5 font-mono text-slate-300">{alert.source_ip}</td>
                      <td className="py-2.5 font-mono text-slate-400">{alert.path}</td>
                      <td className="py-2.5 font-mono text-slate-300">{alert.mitre_id}</td>
                      <td className="py-2.5">
                        <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-rose-300">
                          {alert.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="py-6 text-center text-xs text-slate-500">
              No attacks recorded yet.
            </p>
          )}
        </section>
      </div>
    </div>
  );
};

export default Dashboard;
