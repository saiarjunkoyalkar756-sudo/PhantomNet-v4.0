import { useEffect, useState } from 'react';
import { Activity, RefreshCw } from 'lucide-react';

import { fetchEnterprisePostureSummary } from '@/services/enterprise.service';

const NetworkOverviewPage = () => {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState(null);
  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    let active = true;
    fetchEnterprisePostureSummary()
      .then((res) => {
        if (!active) return;
        setSummary(res);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || 'Unable to load network telemetry summary.');
      });
    return () => {
      active = false;
    };
  }, [refreshTick]);

  const usage = summary?.metering?.usage || {};

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Networking Layer</p>
          <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
            Network Telemetry Overview
          </h1>
          <p className="text-[13px] text-[var(--soc-muted)]">
            Tenant-scoped NetFlow, DNS entropy, and endpoint telemetry metrics.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRefreshTick((t) => t + 1)}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-2 text-xs font-medium text-[var(--soc-text)]"
        >
          <RefreshCw size={14} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3 text-xs">
        <section className="soc-card p-5">
          <p className="flex items-center gap-2 text-[var(--soc-muted)]">
            <Activity size={14} />
            Analyzed NetFlow Records
          </p>
          <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
            {usage.network_flows_analyzed ?? 0}
          </p>
        </section>
        <section className="soc-card p-5">
          <p className="text-[var(--soc-muted)]">Inspected DNS Queries</p>
          <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
            {usage.dns_queries_analyzed ?? 0}
          </p>
        </section>
        <section className="soc-card p-5">
          <p className="text-[var(--soc-muted)]">Monitored Endpoints</p>
          <p className="soc-tabular mt-2 text-2xl font-bold text-[var(--soc-text)]">
            {summary?.agents?.registered_count ?? 0}
          </p>
        </section>
      </div>
    </div>
  );
};

export default NetworkOverviewPage;
