import { useState } from 'react';
import { Globe, Search } from 'lucide-react';

import { lookupThreatIoc } from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const ThreatIntelOSINTPage = () => {
  const [indicator, setIndicator] = useState('198.51.100.42');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleLookup = async (e) => {
    e.preventDefault();
    if (!indicator.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await lookupThreatIoc({ indicator: indicator.trim() });
      setResult(res);
    } catch (err) {
      setError(err?.message || 'Unable to inspect IOC.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Threat Intelligence</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          Threat Intelligence IOC Lookup
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Advisory-only deterministic IOC classification for IPv4, IPv6, domains, and SHA-256 digests.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleLookup} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Globe size={16} />
            Indicator Input
          </h2>
          <div className="relative">
            <Search size={14} className="pointer-events-none absolute left-3 top-2.5 text-[var(--soc-faint)]" />
            <input
              value={indicator}
              onChange={(e) => setIndicator(e.target.value)}
              placeholder="IP, domain, or SHA-256..."
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] py-2 pl-9 pr-3 font-mono"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Inspecting...' : 'Inspect Indicator'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!result ? (
            <p className="py-10 text-center text-xs text-[var(--soc-faint)]">
              Enter an IP address, domain, or SHA-256 hash to run advisory IOC inspection.
            </p>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4">
                <div>
                  <p className="font-mono text-sm font-semibold text-[var(--soc-text)]">{result.indicator}</p>
                  <p className="mt-0.5 text-[var(--soc-muted)]">
                    Type: {result.ioc_type} · Classification: {result.classification}
                  </p>
                </div>
                <StatusPill status={result.risk_level} />
              </div>
              <p className="text-[var(--soc-text)]">{result.advisory_summary}</p>
              <div className="flex flex-wrap gap-1.5">
                {(result.signals || []).map((sig) => (
                  <span key={sig} className="rounded border border-[var(--soc-line)] px-2 py-0.5 font-mono text-[11px]">
                    {sig}
                  </span>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

export default ThreatIntelOSINTPage;
