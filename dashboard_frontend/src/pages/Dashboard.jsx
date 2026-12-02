import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  Bell,
  CheckCircle2,
  RefreshCw,
  Shield,
  TrendingDown,
  TrendingUp,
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

const KpiCard = ({ label, value, subtext, trend = 'neutral' }) => (
  <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
    <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">
      {label}
    </p>
    <p className="mt-2.5 text-3xl font-semibold tracking-tight text-slate-900">
      {value}
    </p>
    <div className="mt-3 flex items-center gap-1.5 text-xs text-slate-500">
      {trend === 'down' && <TrendingDown size={14} className="text-emerald-600" />}
      {trend === 'up' && <TrendingUp size={14} className="text-rose-600" />}
      {trend === 'neutral' && <CheckCircle2 size={14} className="text-slate-400" />}
      <span>{subtext}</span>
    </div>
  </section>
);

const ChartTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg">
      {label && <p className="font-mono text-[11px] text-slate-500">{label}</p>}
      {payload.map((entry) => (
        <div key={entry.name} className="mt-1 flex items-center justify-between gap-3">
          <span className="text-slate-600">{entry.name}</span>
          <span className="font-mono font-semibold text-slate-900">{entry.value}</span>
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
  const [range, setRange] = useState('1W');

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
  const totalThreats = Number.isFinite(metrics.detections) ? metrics.detections : 0;
  const activeAlerts = Number.isFinite(metrics.active_alerts) ? metrics.active_alerts : 0;
  const responseTime = metrics.response_time || '0.0s';
  const systemsProtected = Number.isFinite(metrics.systems_protected) ? metrics.systems_protected : 1;

  const volumeData = useMemo(() => {
    if (summary?.timeline?.length) return summary.timeline;
    return DAYS.map((d) => ({ time: d, volume: 0 }));
  }, [summary]);

  const coverageData = useMemo(() => {
    const mitres = summary?.top_mitre_techniques ?? [];
    if (mitres.length >= 4) {
      return mitres.slice(0, 4).map((m) => ({
        axis: m.technique_id,
        score: Math.min(100, m.count * 20),
      }));
    }
    return [
      { axis: 'WAF / SQLi', score: totalThreats > 0 ? 95 : 20 },
      { axis: 'XSS Guard', score: totalThreats > 0 ? 90 : 20 },
      { axis: 'Auth / BF', score: totalThreats > 0 ? 85 : 20 },
      { axis: 'Path / RCE', score: totalThreats > 0 ? 90 : 20 },
    ];
  }, [summary, totalThreats]);

  const severityData = useMemo(() => {
    const raw = summary?.severity_distribution ?? [];
    const hasNonZero = raw.some((item) => item.value > 0);
    if (hasNonZero) return raw;
    return [
      { name: 'Critical', value: 0, color: '#111827' },
      { name: 'High', value: 0, color: '#475569' },
      { name: 'Medium', value: 0, color: '#94a3b8' },
      { name: 'No Alerts', value: 1, color: '#e2e8f0' },
    ];
  }, [summary]);

  const heatmapGrid = useMemo(() => {
    if (summary?.activity_heatmap?.length) return summary.activity_heatmap;
    return DAYS.map((day) => ({
      day,
      cells: Array.from({ length: 24 }, () => 0),
    }));
  }, [summary]);

  const recentThreats = useMemo(() => summary?.recent_threats ?? [], [summary]);
  const recentAlerts = useMemo(() => summary?.recent_alerts ?? [], [summary]);

  const getHeatColor = (count) => {
    if (!count || count === 0) return 'bg-slate-100';
    if (count === 1) return 'bg-slate-300';
    if (count <= 3) return 'bg-slate-500';
    return 'bg-[#111827]';
  };

  return (
    <div className="min-h-screen bg-[#f8fafc] px-4 py-5 text-slate-900 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-[1520px] space-y-5">
        {/* Top Status Bar (exact Figma Overview style) */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white px-5 py-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex flex-wrap items-center gap-6 text-xs">
            <div className="flex items-center gap-2">
              <Activity size={15} className="text-slate-700" />
              <span className="text-slate-500">System Health:</span>
              <span className="font-semibold tracking-wide text-slate-900">
                {error ? 'DEGRADED' : 'OPERATIONAL'}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <AlertCircle size={15} className="text-slate-700" />
              <span className="text-slate-500">Threat Level:</span>
              <span
                className={`font-semibold tracking-wide ${
                  activeAlerts > 0 ? 'text-rose-600' : 'text-slate-900'
                }`}
              >
                {activeAlerts >= 5 ? 'CRITICAL' : activeAlerts > 0 ? 'ELEVATED' : 'NORMAL'}
              </span>
            </div>

            <div className="flex items-center gap-2 text-slate-500">
              <Activity size={14} />
              <span>Last 24 Hours</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => navigate('/alerts')}
              className="relative rounded-lg border border-slate-200 bg-white p-2 text-slate-700 transition hover:bg-slate-50"
              aria-label="Open Alerts"
            >
              <Bell size={16} />
              {activeAlerts > 0 && (
                <span className="absolute -right-1.5 -top-1.5 grid h-4 min-w-[16px] place-items-center rounded-full bg-[#111827] px-1 text-[10px] font-semibold text-white">
                  {activeAlerts}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => loadSummary(range)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
            >
              <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} />
              Refresh
            </button>

            <div className="flex items-center gap-2 border-l border-slate-200 pl-3">
              <div className="text-right leading-tight">
                <p className="text-xs font-semibold text-slate-800">SOC Admin</p>
                <p className="text-[10px] text-slate-500">Live Telemetry</p>
              </div>
              <div className="grid h-8 w-8 place-items-center rounded-full bg-slate-200 text-slate-700">
                <Shield size={15} />
              </div>
            </div>
          </div>
        </header>

        {error && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
            {error}
          </div>
        )}

        {/* 4 KPI Cards */}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Total Threats"
            value={formatValue(totalThreats)}
            subtext="Real-time recorded attacks"
            trend={totalThreats > 0 ? 'up' : 'neutral'}
          />
          <KpiCard
            label="Active Alerts"
            value={formatValue(activeAlerts)}
            subtext="PostgreSQL persisted alerts"
            trend={activeAlerts > 0 ? 'up' : 'neutral'}
          />
          <KpiCard
            label="Response Time"
            value={responseTime}
            subtext="Inline WAF block latency"
            trend="down"
          />
          <KpiCard
            label="Systems Protected"
            value={formatValue(systemsProtected)}
            subtext="Active monitored endpoints"
            trend="neutral"
          />
        </div>

        {/* Middle 3-Column Analytics Row */}
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Alert Volume Trend */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-6">
            <div className="mb-4 flex items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-slate-800">Alert Volume Trend</h2>
              <div className="flex items-center gap-1">
                {['1D', '1W', '1M', '1Y'].map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setRange(r)}
                    className={`rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                      range === r
                        ? 'border-[#111827] bg-[#111827] text-white'
                        : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>

            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={volumeData} margin={{ top: 8, right: 12, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="time" stroke="#94a3b8" fontSize={11} tickLine={false} />
                  <YAxis stroke="#94a3b8" fontSize={11} tickLine={false} allowDecimals={false} />
                  <Tooltip content={<ChartTooltip />} />
                  <Line
                    type="monotone"
                    dataKey="volume"
                    name="Alerts"
                    stroke="#111827"
                    strokeWidth={2}
                    dot={{ r: 3.5, fill: '#111827' }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Threat Coverage */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-3">
            <h2 className="mb-2 text-sm font-semibold text-slate-800">Threat Coverage</h2>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={coverageData}>
                  <PolarGrid stroke="#e2e8f0" />
                  <PolarAngleAxis dataKey="axis" stroke="#64748b" fontSize={11} />
                  <Radar
                    name="Coverage"
                    dataKey="score"
                    stroke="#111827"
                    fill="#111827"
                    fillOpacity={0.12}
                  />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Severity Distribution */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-3">
            <h2 className="mb-2 text-sm font-semibold text-slate-800">Severity Distribution</h2>
            <div className="relative h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={severityData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={74}
                    paddingAngle={2}
                  >
                    {severityData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} stroke="none" />
                    ))}
                  </Pie>
                  <Tooltip content={<ChartTooltip />} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-xl font-semibold text-slate-900">
                  {formatValue(totalThreats)}
                </span>
                <span className="text-[11px] text-slate-500">Total</span>
              </div>
            </div>
          </section>
        </div>

        {/* Bottom Row: Activity Heatmap + Recent Threats */}
        <div className="grid gap-4 lg:grid-cols-12">
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-8">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-800">Activity Heatmap</h2>
              <span className="font-mono text-[11px] text-slate-400">UTC 24h × 7d</span>
            </div>

            <div className="space-y-1.5 overflow-x-auto">
              {heatmapGrid.map((row) => (
                <div key={row.day} className="flex items-center gap-2">
                  <span className="w-8 shrink-0 text-[11px] text-slate-500">
                    {row.day}
                  </span>
                  <div className="grid flex-1 grid-cols-24 gap-1">
                    {row.cells.map((count, i) => (
                      <div
                        key={i}
                        className={`h-3.5 rounded-[3px] ${getHeatColor(count)}`}
                        title={`${row.day} ${String(i).padStart(2, '0')}:00 — ${count} alerts`}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-4 flex items-center gap-2 text-[11px] text-slate-500">
              <span>Less</span>
              <span className="h-3 w-3 rounded-[2px] bg-slate-100" />
              <span className="h-3 w-3 rounded-[2px] bg-slate-300" />
              <span className="h-3 w-3 rounded-[2px] bg-slate-500" />
              <span className="h-3 w-3 rounded-[2px] bg-[#111827]" />
              <span>More</span>
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-4">
            <h2 className="mb-3 text-sm font-semibold text-slate-800">Recent Threats</h2>

            {recentThreats.length > 0 ? (
              <div className="divide-y divide-slate-100">
                {recentThreats.slice(0, 6).map((threat) => (
                  <button
                    key={threat.name}
                    type="button"
                    onClick={() => navigate('/alerts')}
                    className="flex w-full items-center justify-between py-2.5 text-left text-xs transition hover:bg-slate-50"
                  >
                    <span className="flex items-center gap-2.5 text-slate-700">
                      <span className="h-2.5 w-2.5 rounded-full bg-[#111827]" />
                      {threat.name}
                    </span>
                    <span className="font-mono font-semibold text-slate-900">
                      {formatValue(threat.count)}
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="flex h-40 flex-col items-center justify-center text-center text-xs text-slate-400">
                No threats recorded yet.
              </div>
            )}
          </section>
        </div>

        {/* Live Attack & Alert Log (real-time PostgreSQL rows) */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-800">
              Live Recorded Attacks &amp; Alerts
            </h2>
            <button
              type="button"
              onClick={() => navigate('/alerts')}
              className="text-xs font-medium text-slate-600 hover:text-slate-900"
            >
              View all alerts →
            </button>
          </div>

          {recentAlerts.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="pb-2.5 font-medium">Alert ID</th>
                    <th className="pb-2.5 font-medium">Severity</th>
                    <th className="pb-2.5 font-medium">Attack Type</th>
                    <th className="pb-2.5 font-medium">Source IP</th>
                    <th className="pb-2.5 font-medium">Target Path</th>
                    <th className="pb-2.5 font-medium">MITRE</th>
                    <th className="pb-2.5 font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {recentAlerts.map((alert) => (
                    <tr key={alert.id} className="hover:bg-slate-50">
                      <td className="py-2.5 font-mono text-slate-600">{alert.id}</td>
                      <td className="py-2.5">
                        <span
                          className={`inline-block rounded px-2 py-0.5 font-mono text-[10px] font-semibold ${
                            alert.severity === 'CRITICAL'
                              ? 'bg-rose-100 text-rose-700'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {alert.severity}
                        </span>
                      </td>
                      <td className="py-2.5 font-medium text-slate-900">{alert.title}</td>
                      <td className="py-2.5 font-mono text-slate-700">{alert.source_ip}</td>
                      <td className="py-2.5 font-mono text-slate-500">{alert.path}</td>
                      <td className="py-2.5 font-mono text-slate-600">{alert.mitre_id}</td>
                      <td className="py-2.5">
                        <span className="rounded bg-[#111827] px-2 py-0.5 font-mono text-[10px] font-semibold text-white">
                          {alert.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="py-6 text-center text-xs text-slate-400">
              No attacks recorded yet. Any SQLi, XSS, Path Traversal, or Brute-Force attack will appear here immediately.
            </p>
          )}
        </section>
      </div>
    </div>
  );
};

export default Dashboard;
