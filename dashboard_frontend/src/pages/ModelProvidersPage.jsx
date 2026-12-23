import { useCallback, useEffect, useState } from 'react';
import { Cpu, RefreshCw } from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import { fetchProvidersStatusApi } from '@/services/platform.service';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const ModelProvidersPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { providers: demoProviders } = usePlatformStore();
  const [liveProviders, setLiveProviders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    if (demoMode) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetchProvidersStatusApi();
      setLiveProviders(res?.items || []);
    } catch (err) {
      setError(err?.message || 'Unable to read provider configuration status.');
    } finally {
      setLoading(false);
    }
  }, [demoMode]);

  useEffect(() => {
    load();
  }, [load]);

  const cards = demoMode
    ? demoProviders.map((p) => ({
        provider_key: p.providerKey,
        name: p.name,
        configured: p.status === 'demo_ready',
        default_model: p.defaultModel,
        env_hint: p.description,
      }))
    : liveProviders;

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Model Providers"
        title="LLM Provider Status"
        description="Read-only configuration status for providers implemented in backend_api/gateway_service/llm_client.py. API keys stay strictly in backend .env."
        actions={
          !demoMode && (
            <button type="button" onClick={load} className="pn-btn-secondary">
              <RefreshCw size={13} /> Refresh
            </button>
          )
        }
      />

      {demoMode && (
        <DemoNotice message="Demo mode shows sample provider metadata. API keys are never stored in browser state or returned by the backend." />
      )}
      {error && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2.5 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="soc-skeleton h-40 w-full" />
          <div className="soc-skeleton h-40 w-full" />
          <div className="soc-skeleton h-40 w-full" />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {cards.map((prov) => (
            <article key={prov.provider_key} className="soc-card space-y-3 p-5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-teal)]">
                    <Cpu size={17} />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-[var(--soc-text)]">{prov.name}</h2>
                    <p className="soc-mono text-[10px] text-[var(--soc-faint)]">{prov.provider_key}</p>
                  </div>
                </div>
                <StatusBadge status={prov.configured ? 'active' : 'not_configured'} />
              </div>
              <div className="border-t border-[var(--soc-line)] pt-3 text-xs">
                <p className="text-[11px] text-[var(--soc-faint)]">Default Model</p>
                <p className="soc-mono mt-0.5 text-[var(--soc-text)]">{prov.default_model}</p>
              </div>
              <p className="text-[11px] text-[var(--soc-muted)]">{prov.env_hint}</p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
};

export default ModelProvidersPage;
