import {
  Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';

import { WidgetError, WidgetSkeleton } from './DashboardStates';

const MitreTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null;
  const item = payload[0]?.payload;
  return (
    <div className="rounded-lg border border-[var(--soc-line-strong)] bg-[#0d1118]/95 px-3 py-1.5 text-xs shadow-lg">
      <span className="font-mono font-semibold text-[var(--soc-text)]">{item?.name}: </span>
      <span className="soc-tabular font-mono text-[var(--soc-teal)]">{item?.count} hits</span>
    </div>
  );
};

const MitreCoverageCard = ({ coverage, loading, error, onRetry }) => {
  const items = (Array.isArray(coverage) ? coverage : []).map((item) => ({
    name: item.tactic || item.name || item.id,
    count: item.count ?? item.score ?? 0,
  }));

  if (loading) {
    return (
      <section className="soc-card p-4" aria-label="MITRE ATT&CK coverage">
        <WidgetSkeleton rows={1} />
      </section>
    );
  }

  if (error) {
    return (
      <section className="soc-card p-4" aria-label="MITRE ATT&CK coverage">
        <WidgetError title="ATT&CK coverage unavailable" message={error} onRetry={onRetry} />
      </section>
    );
  }

  if (items.length === 0) {
    return (
      <section
        className="soc-card flex items-center justify-between gap-3 px-4 py-3 text-xs text-[var(--soc-muted)]"
        aria-label="MITRE ATT&CK coverage"
      >
        <span className="soc-eyebrow">MITRE ATT&amp;CK</span>
        <span>Coverage data isn&apos;t available yet</span>
      </section>
    );
  }

  return (
    <section className="soc-card p-5" aria-label="MITRE ATT&CK coverage">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div>
          <p className="soc-eyebrow">MITRE ATT&amp;CK</p>
          <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
            Observed technique coverage ({items.length})
          </h2>
        </div>
      </div>
      <div className="h-[180px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={items} layout="vertical" margin={{ top: 4, right: 16, left: 10, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" horizontal={false} />
            <XAxis type="number" allowDecimals={false} tick={{ fill: '#71717a', fontSize: 11 }} axisLine={false} tickLine={false} />
            <YAxis type="category" dataKey="name" width={92} tick={{ fill: '#e4e4e7', fontSize: 11 }} axisLine={false} tickLine={false} />
            <Tooltip content={<MitreTooltip />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
            <Bar dataKey="count" fill="#48e1c1" radius={[0, 4, 4, 0]} barSize={16} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
};

export default MitreCoverageCard;
