import { Cpu } from 'lucide-react';
import usePlatformStore from '@/store/platformStore';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const ModelProvidersPage = () => {
  const { providers, updateProvider } = usePlatformStore();

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Model Providers"
        title="LLM Provider Configuration"
        description="Optional, user-controlled model providers. Only providers already implemented in backend_api/gateway_service/llm_client.py are listed."
      />

      <DemoNotice message="API keys are never stored in browser state or displayed here. Configure credentials in your backend .env file via PHANTOMNET_AI_PROVIDER and PHANTOMNET_AI_API_KEY." />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {providers.map((prov) => (
          <article key={prov.id} className="soc-card flex flex-col justify-between p-5">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-teal)]">
                    <Cpu size={17} />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-[var(--soc-text)]">{prov.name}</h2>
                    <p className="soc-mono text-[10px] text-[var(--soc-faint)]">{prov.providerKey}</p>
                  </div>
                </div>
                <StatusBadge status={prov.status} />
              </div>

              <p className="mt-3 text-xs leading-relaxed text-[var(--soc-muted)]">
                {prov.description}
              </p>

              <div className="mt-4 space-y-3 border-t border-[var(--soc-line)] pt-3 text-xs">
                <div>
                  <label className="mb-1 block text-[11px] text-[var(--soc-faint)]">
                    Default Model
                  </label>
                  <select
                    value={prov.defaultModel}
                    onChange={(e) => updateProvider(prov.id, { defaultModel: e.target.value })}
                    className="pn-input"
                  >
                    {prov.availableModels.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <p className="text-[11px] text-[var(--soc-faint)]">Endpoint</p>
                  <p className="soc-mono mt-0.5 truncate text-[11px] text-[var(--soc-text)]">
                    {prov.endpoint}
                  </p>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[11px] text-[var(--soc-faint)]">Backend Status</span>
                  <span className="text-[11px] font-medium text-[var(--soc-teal)]">
                    {prov.backendSupport}
                  </span>
                </div>
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between border-t border-[var(--soc-line)] pt-3 text-[11px] text-[var(--soc-faint)]">
              <span>Monthly usage (demo): ${prov.usageUsd.toFixed(2)}</span>
              <span className="soc-mono">budget ${prov.monthlyBudgetUsd}</span>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
};

export default ModelProvidersPage;
