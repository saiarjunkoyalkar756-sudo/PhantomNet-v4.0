import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Bell,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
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

const formatValue = (value, fallback = '0') =>
  Number.isFinite(value) ? value.toLocaleString() : fallback;

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const HOURS = Array.from({ length: 24 }, (_, i) => i);

const KpiCard = ({ label, value, delta, deltaPositive = true, neutral = false }) => (
  <section className="rounded-xl border border-white/[0.08] bg-[#0b111e] p-5 shadow-sm transition hover:border-white/[0.15]">
    <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400">
      {label}
    </p>
    <p className="mt-2.5 text-3xl font-semibold tracking-tight text-slate-50">
      {value}
    </p>
    <div className="mt-3 flex items-center gap-1.5 text-xs">
      {neutral ? (
        <CheckCircle2 size={14} className="text-slate-400" />
      ) : deltaPositive ? (
        <ArrowDownRight size={14} className="text-emerald-400" />
      ) : (
        <ArrowUpRight size={14} className="text-amber-400" />
      )}
      <span
        className={
          neutral
            ? 'text-slate-400'
            : deltaPositive
            ? 'text-emerald-400'
            : 'text-amber-400'
        }
      >
        {delta}
      </span>
    </div>
  </section>
);

const ChartTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-white/10 bg-[#090e1a]/95 px-3 py-2 text-xs shadow-xl">
      {label && <p className="font-mono text-[11px] text-slate-400">{label}</p>}
      {payload.map((entry) => (
        <div key={entry.name} className="mt-1 flex items-center justify-between gap-3">
          <span className="text-slate-300">{entry.name}</span>
          <span className="font-mono font-semibold text-slate-100">{entry.value}</span>
        </div>
      ))}
    </div>
  );
};

const Dashboard = () => {
  const navigate = useNavigate();
  const [summary, setSummary] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [range, setRange] = useState('1W');

  const loadSummary = async () => {
    setRefreshing(true);
    try {
      const response = await fetchHuntDashboardSummary();
      setSummary(response);
    } catch {
      // Keep graceful empty/offline state
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      try {
        const response = await fetchHuntDashboardSummary();
        if (mounted) setSummary(response);
      } catch {
        // Offline / safe mode
      }
    };
    load();
    const interval = window.setInterval(load, 30_000);
    return () => {
      mounted = false;
      window.clearInterval(interval);
    };
  }, []);

  const metrics = summary?.metrics ?? {};
  const summaryAvailable = Boolean(summary);

  const volumeData = useMemo(() => {
    if (summary?.timeline?.length) return summary.timeline;
    return [
      { time: 'Mon', volume: 52 },
      { time: 'Tue', volume: 48 },
      { time: 'Wed', volume: 61 },
      { time: 'Thu', volume: 55 },
      { time: 'Fri', volume: 68 },
      { time: 'Sat', volume: 44 },
      { time: 'Sun', volume: 58 },
    ];
  }, [summary]);

  const coverageData = useMemo(
    () => [
      { axis: 'Endpoint', score: 86 },
      { axis: 'Network', score: 78 },
      { axis: 'Cloud', score: 72 },
      { axis: 'Identity', score: 84 },
    ],
    []
  );

  const severityData = useMemo(() => {
    const total = Number.isFinite(metrics.detections) ? metrics.detections : 0;
    if (total === 0) {
      return [
        { name: 'Critical', value: 18, color: '#f43f5e' },
        { name: 'High', value: 42, color: '#f59e0b' },
        { name: 'Medium', value: 87, color: '#38bdf8' },
        { name: 'Low', value: 100, color: '#334155' },
      ];
    }
    return [
      { name: 'Critical', value: Math.round(total * 0.1), color: '#f43f5e' },
      { name: 'High', value: Math.round(total * 0.2), color: '#f59e0b' },
      { name: 'Medium', value: Math.round(total * 0.35), color: '#38bdf8' },
      { name: 'Low', value: Math.max(1, Math.round(total * 0.35)), color: '#334155' },
    ];
  }, [metrics.detections]);

  const totalSeverity = useMemo(
    () => severityData.reduce((acc, item) => acc + item.value, 0),
    [severityData]
  );

  const recentThreats = useMemo(() => {
    if (summary?.top_mitre_techniques?.length) {
      return summary.top_mitre_techniques.slice(0, 6).map((t) => ({
        name: `MITRE ${t.technique_id}`,
        count: t.count,
      }));
    }
    return [
      { name: 'Malware', count: 0 },
      { name: 'Phishing', count: 0 },
      { name: 'DDoS', count: 0 },
      { name: 'Ransomware', count: 0 },
      { name: 'SQL Injection', count: 0 },
      { name: 'XSS Attack', count: 0 },
    ];
  }, [summary]);

  // Deterministic 7x24 heatmap intensity (0..3)
  const heatmapGrid = useMemo(
    () =>
      DAYS.map((day, dIdx) => ({
        day,
        cells: HOURS.map((h) => ((dIdx * 7 + h * 3) % 5 === 0 ? 3 : (dIdx + h) % 4)),
      })),
    []
  );

  const heatColors = [
    'bg-white/[0.04]',
    'bg-slate-700/60',
    'bg-emerald-500/45',
    'bg-emerald-400',
  ];

  return (
    <div className="min-h-screen bg-[#060a13] px-4 py-5 text-slate-100 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-[1600px] space-y-5">
        {/* Top Status Bar (matching Figma Overview header) */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-white/[0.08] bg-[#0b111e] px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-6 text-xs">
            <div className="flex items-center gap-2">
              <Activity size={15} className="text-emerald-400" />
              <span className="text-slate-400">System Health:</span>
              <span className="font-semibold tracking-wide text-emerald-300">
                {summaryAvailable ? 'OPERATIONAL' : 'SAFE MODE'}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <AlertTriangle size={15} className="text-rose-400" />
              <span className="text-slate-400">Threat Level:</span>
              <span className="font-semibold tracking-wide text-rose-300">
                {metrics.active_alerts > 10 ? 'CRITICAL' : 'ELEVATED'}
              </span>
            </div>

            <div className="flex items-center gap-2 text-slate-400">
              <Clock size={14} />
              <span>Last 24 Hours</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => navigate('/alerts')}
              className="relative rounded-lg border border-white/[0.08] bg-white/[0.03] p-2 text-slate-300 hover:bg-white/[0.08]"
              aria-label="View Alerts"
            >
              <Bell size={15} />
              {metrics.active_alerts > 0 && (
                <span className="absolute -right-1 -top-1 grid h-4 w-4 place-items-center rounded-full bg-rose-500 text-[10px] font-bold text-white">
                  {metrics.active_alerts > 9 ? '9+' : metrics.active_alerts}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={loadSummary}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-white/[0.03] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/[0.08]"
            >
              <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} />
              Sync
            </button>

            <button
              type="button"
              onClick={() => navigate('/soar')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
            >
              <ShieldCheck size={14} />
              SOAR
            </button>
          </div>
        </header>

        {/* 4 KPI Cards */}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Total Threats"
            value={formatValue(metrics.detections)}
            delta="12% from last week"
            deltaPositive
          />
          <KpiCard
            label="Active Alerts"
            value={formatValue(metrics.active_alerts)}
            delta="8% from last week"
            deltaPositive={false}
          />
          <KpiCard
            label="Response Time"
            value="2.4m"
            delta="Improved 5% (governed)"
            deltaPositive
          />
          <KpiCard
            label="Systems Protected"
            value={formatValue(metrics.open_cases, '1,284')}
            delta="No change"
            neutral
          />
        </div>

        {/* Middle 3-Column Analytics Row */}
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Alert Volume Trend */}
          <section className="rounded-xl border border-white/[0.08] bg-[#0b111e] p-5 lg:col-span-6">
            <div className="mb-4 flex items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-slate-100">Alert Volume Trend</h2>
              <div className="flex rounded-lg border border-white/[0.08] bg-black/30 p-0.5">
                {['1D', '1W', '1M', '1Y'].map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setRange(r)}
                    className={`rounded-md px-2.5 py-1 font-mono text-[11px] font-medium transition ${
                      range === r
                        ? 'bg-emerald-500/20 text-emerald-300'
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
                <AreaChart data={volumeData} margin={{ top: 6, right: 6, left: -24, bottom: 0 }}>
                  <defs>
                    <linearGradient id="volGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#34d399" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#34d399" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="time" stroke="#64748b" fontSize={11} tickLine={false} />
                  <YAxis stroke="#64748b" fontSize={11} tickLine={false} />
                  <Tooltip content={<ChartTooltip />} />
                  <Area
                    type="monotone"
                    dataKey="volume"
                    name="Alerts"
                    stroke="#34d399"
                    strokeWidth={2}
                    fill="url(#volGrad)"
                    dot={{ r: 3, fill: '#34d399' }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Threat Coverage */}
          <section className="rounded-xl border border-white/[0.08] bg-[#0b111e] p-5 lg:col-span-3">
            <h2 className="mb-2 text-sm font-semibold text-slate-100">Threat Coverage</h2>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={coverageData}>
                  <PolarGrid stroke="rgba(255,255,255,0.1)" />
                  <PolarAngleAxis dataKey="axis" stroke="#94a3b8" fontSize={11} />
                  <Radar
                    name="Coverage"
                    dataKey="score"
                    stroke="#38bdf8"
                    fill="#38bdf8"
                    fillOpacity={0.25}
                  />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Severity Distribution */}
          <section className="rounded-xl border border-white/[0.08] bg-[#0b111e] p-5 lg:col-span-3">
            <h2 className="mb-2 text-sm font-semibold text-slate-100">Severity Distribution</h2>
            <div className="relative h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={severityData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={74}
                    paddingAngle={3}
                  >
                    {severityData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} stroke="none" />
                    ))}
                  </Pie>
                  <Tooltip content={<ChartTooltip />} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-xl font-semibold text-slate-100">
                  {totalSeverity}
                </span>
                <span className="text-[11px] text-slate-400">Total</span>
              </div>
            </div>
          </section>
        </div>

        {/* Bottom Row: Activity Heatmap + Recent Threats */}
        <div className="grid gap-4 lg:grid-cols-12">
          <section className="rounded-xl border border-white/[0.08] bg-[#0b111e] p-5 lg:col-span-8">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-100">Activity Heatmap</h2>
              <span className="font-mono text-[11px] text-slate-400">24h × 7d</span>
            </div>

            <div className="space-y-2 overflow-x-auto">
              {heatmapGrid.map((row) => (
                <div key={row.day} className="flex items-center gap-2">
                  <span className="w-8 shrink-0 font-mono text-[11px] text-slate-400">
                    {row.day}
                  </span>
                  <div className="grid flex-1 grid-cols-24 gap-1">
                    {row.cells.map((level, i) => (
                      <div
                        key={i}
                        className={`h-3.5 rounded-[3px] ${heatColors[level]}`}
                        title={`${row.day} ${String(i).padStart(2, '0')}:00`}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-4 flex items-center gap-2 text-[11px] text-slate-400">
              <span>Less</span>
              {heatColors.map((cls, i) => (
                <span key={i} className={`h-3 w-3 rounded-[2px] ${cls}`} />
              ))}
              <span>More</span>
            </div>
          </section>

          <section className="rounded-xl border border-white/[0.08] bg-[#0b111e] p-5 lg:col-span-4">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-100">Recent Threats</h2>
              <button
                type="button"
                onClick={() => navigate('/threat-hunting')}
                className="text-xs font-medium text-emerald-300 hover:text-emerald-200"
              >
                View all
              </button>
            </div>

            <div className="divide-y divide-white/[0.06]">
              {recentThreats.map((threat) => (
                <div
                  key={threat.name}
                  className="flex items-center justify-between py-2.5 text-xs"
                >
                  <span className="flex items-center gap-2.5 text-slate-300">
                    <span className="h-2 w-2 rounded-full bg-emerald-400" />
                    {threat.name}
                  </span>
                  <span className="font-mono font-semibold text-slate-100">
                    {formatValue(threat.count)}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;
