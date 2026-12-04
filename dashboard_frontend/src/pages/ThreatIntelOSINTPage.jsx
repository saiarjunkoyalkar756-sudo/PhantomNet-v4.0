import { useEffect, useState } from 'react';
import { Globe, Search, ShieldAlert } from 'lucide-react';

import {
  fetchThreatIntelIndicators,
  ingestMispFeed,
  ingestStixFeed,
  lookupThreatIoc,
} from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const ThreatIntelOSINTPage = () => {
  const [indicator, setIndicator] = useState('198.51.100.42');
  const [result, setResult] = useState(null);
  const [feedType, setFeedType] = useState('stix2');
  const [feedJson, setFeedJson] = useState(
    '{"type":"bundle","objects":[{"type":"indicator","labels":["c2"],"confidence":90,"pattern":"[domain-name:value = \'c2.badactor.example\']"}]}',
  );
  const [indicators, setIndicators] = useState([]);
  const [feedStatus, setFeedStatus] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const loadIndicators = async () => {
    try {
      const res = await fetchThreatIntelIndicators();
      setIndicators(res?.indicators || []);
    } catch {
      // ignore initial load error
    }
  };

  useEffect(() => {
    loadIndicators();
  }, []);

  const handleIngestFeed = async (e) => {
    e.preventDefault();
    setError(null);
    setFeedStatus('');
    try {
      const parsed = JSON.parse(feedJson);
      const res = feedType === 'misp' ? await ingestMispFeed(parsed) : await ingestStixFeed(parsed, feedType);
      setFeedStatus(`Ingested ${res?.ingested_count ?? 0} indicator(s) from ${feedType.toUpperCase()}.`);
      await loadIndicators();
    } catch (err) {
      setError(err?.message || 'Failed to parse or ingest threat feed JSON.');
    }
  };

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

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleIngestFeed} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <ShieldAlert size={16} />
            MISP / STIX / TAXII Feed Ingestion
          </h2>
          <select
            value={feedType}
            onChange={(e) => setFeedType(e.target.value)}
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 text-xs text-[var(--soc-text)]"
          >
            <option value="stix2">STIX 2.1 Bundle</option>
            <option value="taxii2">TAXII 2.1 Bundle</option>
            <option value="misp">MISP Event JSON</option>
          </select>
          <textarea
            rows={5}
            value={feedJson}
            onChange={(e) => setFeedJson(e.target.value)}
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2.5 font-mono text-[11px] text-[var(--soc-text)]"
          />
          <button
            type="submit"
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            Ingest Feed Indicators
          </button>
          {feedStatus && <p className="text-[11px] text-[var(--soc-teal)]">{feedStatus}</p>}
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-[var(--soc-text)]">
            Active Feed IOCs ({indicators.length})
          </h2>
          {indicators.length === 0 ? (
            <p className="mt-4 text-xs text-[var(--soc-faint)]">
              No MISP/STIX/TAXII indicators ingested yet for this tenant.
            </p>
          ) : (
            <div className="mt-3 space-y-2 max-h-[260px] overflow-y-auto">
              {indicators.map((ind) => (
                <div
                  key={`${ind.source}-${ind.indicator}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--soc-line)] px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-mono font-semibold text-[var(--soc-text)]">{ind.indicator}</span>
                    <span className="ml-2 text-[11px] text-[var(--soc-muted)]">
                      {ind.ioc_type} · {ind.source.toUpperCase()} · conf {ind.confidence}%
                    </span>
                  </div>
                  <span className="font-mono text-[11px] text-[var(--soc-blue)]">{ind.mitre_technique}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

export default ThreatIntelOSINTPage;
