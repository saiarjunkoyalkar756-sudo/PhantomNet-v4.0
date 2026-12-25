import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Cpu,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  XCircle,
  Zap,
} from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  deleteProviderConfigApi,
  fetchProvidersStatusApi,
  saveProviderConfigApi,
  testProviderConnectionApi,
} from '@/services/platform.service';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const ModelProvidersPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { providers: demoProviders } = usePlatformStore();
  const [liveProviders, setLiveProviders] = useState([]);
  const [activeProvider, setActiveProvider] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const [editingKey, setEditingKey] = useState(null);
  const [apiKey, setApiKey] = useState('');
  const [model, setModel] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [priority, setPriority] = useState(100);
  const [setActive, setSetActive] = useState(true);
  const [saving, setSaving] = useState(false);

  const [testingKey, setTestingKey] = useState(null);
  const [testResults, setTestResults] = useState({});

  const [showAddCustom, setShowAddCustom] = useState(false);
  const [customName, setCustomName] = useState('');
  const [customUrl, setCustomUrl] = useState('');
  const [customModel, setCustomModel] = useState('');
  const [customKey, setCustomKey] = useState('');
  const [customPriority, setCustomPriority] = useState(50);
  const [customSetActive, setCustomSetActive] = useState(true);

  const load = useCallback(async () => {
    if (demoMode) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetchProvidersStatusApi();
      setLiveProviders(res?.items || []);
      setActiveProvider(res?.active_provider || null);
    } catch (err) {
      setError(err?.message || 'Unable to read provider configuration status.');
    } finally {
      setLoading(false);
    }
  }, [demoMode]);

  useEffect(() => {
    load();
  }, [load]);

  const openEditor = (prov) => {
    setEditingKey(prov.provider_key);
    setApiKey('');
    setModel(prov.default_model || '');
    setBaseUrl(prov.base_url || '');
    setPriority(prov.priority ?? 100);
    setSetActive(!activeProvider || prov.active || true);
    setError(null);
    setNotice(null);
  };

  const closeEditor = () => {
    setEditingKey(null);
    setApiKey('');
    setModel('');
    setBaseUrl('');
  };

  const handleSave = async (e, prov) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const payload = {
        model: model.trim() || undefined,
        base_url: baseUrl.trim() || undefined,
        priority: Number(priority) || 100,
        set_active: setActive,
        enabled: true,
      };
      if (apiKey.trim()) {
        payload.api_key = apiKey.trim();
      }
      const res = await saveProviderConfigApi(prov.provider_key, payload);
      setLiveProviders(res?.items || []);
      setActiveProvider(res?.active_provider || null);
      setApiKey('');
      setEditingKey(null);
      setNotice(`Saved encrypted configuration for ${prov.name}. Keys are never returned by the backend.`);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          err?.message ||
          `Unable to save configuration for ${prov.name}.`
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (prov) => {
    setError(null);
    setNotice(null);
    try {
      const res = await deleteProviderConfigApi(prov.provider_key);
      setLiveProviders(res?.items || []);
      setActiveProvider(res?.active_provider || null);
      setTestResults((prev) => {
        const next = { ...prev };
        delete next[prov.provider_key];
        return next;
      });
      setNotice(`Removed dashboard key for ${prov.name}.`);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || `Failed to remove ${prov.name}.`);
    }
  };

  const handleTest = async (prov) => {
    setTestingKey(prov.provider_key);
    setError(null);
    try {
      const res = await testProviderConnectionApi(prov.provider_key);
      setTestResults((prev) => ({ ...prev, [prov.provider_key]: res }));
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [prov.provider_key]: {
          ok: false,
          error_message: err?.response?.data?.detail || err?.message || 'Connection test failed.',
        },
      }));
    } finally {
      setTestingKey(null);
    }
  };

  const handleSaveCustom = async (e) => {
    e.preventDefault();
    const slug = customName
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 28);
    if (!slug) {
      setError('Enter a valid provider display name.');
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const res = await saveProviderConfigApi(`custom_${slug}`, {
        name: customName.trim(),
        base_url: customUrl.trim(),
        model: customModel.trim() || undefined,
        api_key: customKey.trim(),
        priority: Number(customPriority) || 50,
        set_active: customSetActive,
        enabled: true,
      });
      setLiveProviders(res?.items || []);
      setActiveProvider(res?.active_provider || null);
      setCustomName('');
      setCustomUrl('');
      setCustomModel('');
      setCustomKey('');
      setShowAddCustom(false);
      setNotice(`Added custom provider "${customName.trim()}" to encrypted vault.`);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          err?.message ||
          'Unable to add custom provider.'
      );
    } finally {
      setSaving(false);
    }
  };

  const cards = demoMode
    ? demoProviders.map((p) => ({
        provider_key: p.providerKey,
        name: p.name,
        configured: p.status === 'demo_ready',
        active: false,
        requires_api_key: p.providerKey !== 'ollama',
        default_model: p.defaultModel,
        available_models: [p.defaultModel].filter(Boolean),
        env_hint: p.description,
      }))
    : liveProviders;

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Model Providers"
        title="LLM Provider & API Key Manager"
        description="Configure Google Gemini, OpenAI, OpenAI-compatible gateways (OpenRouter, DeepSeek, Groq, vLLM), or local Ollama. API keys are encrypted at rest and strictly write-only."
        actions={
          !demoMode && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowAddCustom((v) => !v)}
                className="pn-btn-primary"
              >
                <Plus size={13} /> Add Provider
              </button>
              <button type="button" onClick={load} className="pn-btn-secondary">
                <RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> Refresh
              </button>
            </div>
          )
        }
      />

      {demoMode && (
        <DemoNotice message="Demo mode shows sample provider metadata. API keys are never stored in browser state or returned by the backend." />
      )}

      {!demoMode && (
        <div className="flex items-start gap-2.5 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-3.5 py-2.5 text-xs text-[var(--soc-muted)]">
          <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--soc-teal)]" />
          <span>
            <strong className="font-semibold text-[var(--soc-text)]">Write-only key vault:</strong>{' '}
            Submitted keys are Fernet-encrypted server-side and never written to browser storage, logs, or GET responses. Only the last 4 characters are shown for confirmation.
            {activeProvider && (
              <>
                {' '}Active runtime provider:{' '}
                <code className="soc-mono font-semibold text-[var(--soc-teal)]">{activeProvider}</code>.
              </>
            )}
          </span>
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-4 py-2.5 text-xs text-[var(--soc-teal)]">
          <CheckCircle2 size={14} />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2.5 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {!demoMode && showAddCustom && (
        <form onSubmit={handleSaveCustom} className="soc-card space-y-3 border-[var(--pn-active-border)] p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Add Custom OpenAI-Compatible Provider
            </h2>
            <button
              type="button"
              onClick={() => setShowAddCustom(false)}
              className="text-xs text-[var(--soc-muted)] hover:text-[var(--soc-text)]"
            >
              Cancel
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="custom-prov-name" className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]">
                Provider Name
              </label>
              <input
                id="custom-prov-name"
                required
                type="text"
                value={customName}
                onChange={(e) => setCustomName(e.target.value)}
                placeholder="e.g., FreeAI"
                className="pn-input text-xs"
              />
            </div>
            <div>
              <label htmlFor="custom-prov-url" className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]">
                Base URL
              </label>
              <input
                id="custom-prov-url"
                required
                type="url"
                value={customUrl}
                onChange={(e) => setCustomUrl(e.target.value)}
                placeholder="https://www.freeai.com/api/v1"
                className="pn-input soc-mono text-xs"
              />
            </div>
            <div>
              <label htmlFor="custom-prov-model" className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]">
                Model ID
              </label>
              <input
                id="custom-prov-model"
                required
                type="text"
                value={customModel}
                onChange={(e) => setCustomModel(e.target.value)}
                placeholder="auto/coding:free"
                className="pn-input soc-mono text-xs"
              />
            </div>
            <div>
              <label htmlFor="custom-prov-key" className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]">
                API Key (write-only, encrypted)
              </label>
              <input
                id="custom-prov-key"
                required
                type="password"
                autoComplete="new-password"
                value={customKey}
                onChange={(e) => setCustomKey(e.target.value)}
                placeholder="Paste API key..."
                className="pn-input soc-mono text-xs"
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-4 pt-1">
            <label className="flex cursor-pointer items-center gap-2 text-xs text-[var(--soc-muted)]">
              <input
                type="checkbox"
                checked={customSetActive}
                onChange={(e) => setCustomSetActive(e.target.checked)}
                className="rounded border-[var(--soc-line)]"
              />
              Set as active runtime provider
            </label>
            <label className="flex items-center gap-2 text-xs text-[var(--soc-muted)]">
              Priority:
              <input
                type="number"
                min={1}
                max={1000}
                value={customPriority}
                onChange={(e) => setCustomPriority(e.target.value)}
                className="pn-input soc-tabular h-7 w-20 text-xs"
              />
            </label>
            <button type="submit" disabled={saving} className="pn-btn-primary ml-auto h-8 px-3 text-xs">
              {saving ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
              Save New Provider
            </button>
          </div>
        </form>
      )}

      {loading && cards.length === 0 ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="soc-skeleton h-48 w-full" />
          <div className="soc-skeleton h-48 w-full" />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {cards.map((prov) => {
            const isEditing = editingKey === prov.provider_key;
            const testRes = testResults[prov.provider_key];
            const showBaseUrl =
              prov.provider_key === 'ollama' ||
              prov.provider_key === 'openai_compatible' ||
              prov.is_custom ||
              String(prov.provider_key || '').startsWith('custom_');
            return (
              <article
                key={prov.provider_key}
                className={`soc-card space-y-4 p-5 ${
                  prov.active ? 'border-[var(--pn-active-border)]' : ''
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-teal)]">
                      <Cpu size={17} />
                    </div>
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <h2 className="text-sm font-semibold text-[var(--soc-text)]">{prov.name}</h2>
                        {prov.active && (
                          <span className="rounded border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-[var(--soc-teal)]">
                            Active
                          </span>
                        )}
                      </div>
                      <p className="soc-mono text-[10px] text-[var(--soc-faint)]">
                        {prov.provider_key}
                        {prov.source ? ` · via ${prov.source}` : ''}
                      </p>
                    </div>
                  </div>
                  <StatusBadge status={prov.configured ? 'active' : 'not_configured'} />
                </div>

                <div className="grid grid-cols-1 gap-3 border-t border-[var(--soc-line)] pt-3 text-xs sm:grid-cols-2">
                  <div>
                    <p className="text-[11px] text-[var(--soc-faint)]">Default Model</p>
                    <p className="soc-mono mt-0.5 text-[var(--soc-text)]">{prov.default_model}</p>
                  </div>
                  <div>
                    <p className="text-[11px] text-[var(--soc-faint)]">API Key Status</p>
                    <p className="soc-mono mt-0.5 text-[var(--soc-text)]">
                      {prov.requires_api_key === false
                        ? 'Not required'
                        : prov.key_hint
                          ? prov.key_hint
                          : 'Not set'}
                    </p>
                  </div>
                  {showBaseUrl && prov.base_url && (
                    <div className="sm:col-span-2">
                      <p className="text-[11px] text-[var(--soc-faint)]">Base URL</p>
                      <p className="soc-mono mt-0.5 truncate text-[var(--soc-muted)]">{prov.base_url}</p>
                    </div>
                  )}
                </div>

                {testRes && (
                  <div
                    className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
                      testRes.ok
                        ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--soc-teal)]'
                        : 'border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] text-[var(--soc-sev-critical)]'
                    }`}
                  >
                    {testRes.ok ? (
                      <CheckCircle2 size={14} className="mt-0.5 shrink-0" />
                    ) : (
                      <XCircle size={14} className="mt-0.5 shrink-0" />
                    )}
                    <span>
                      {testRes.ok
                        ? `Connected to ${testRes.model || prov.default_model} in ${testRes.latency_ms}ms.`
                        : testRes.error_message || `Connection test failed (${testRes.error_code || 'error'}).`}
                    </span>
                  </div>
                )}

                {!demoMode && !isEditing && (
                  <div className="flex flex-wrap items-center gap-2 border-t border-[var(--soc-line)] pt-3">
                    <button
                      type="button"
                      onClick={() => openEditor(prov)}
                      className="pn-btn-primary h-8 px-3 text-xs"
                    >
                      <KeyRound size={13} /> {prov.configured ? 'Update Key / Model' : 'Add API Key'}
                    </button>
                    {prov.configured && (
                      <button
                        type="button"
                        disabled={testingKey === prov.provider_key}
                        onClick={() => handleTest(prov)}
                        className="pn-btn-secondary h-8 px-3 text-xs"
                      >
                        {testingKey === prov.provider_key ? (
                          <Loader2 size={13} className="animate-spin" />
                        ) : (
                          <Zap size={13} />
                        )}
                        Test Connection
                      </button>
                    )}
                    {prov.source === 'dashboard' && (
                      <button
                        type="button"
                        onClick={() => handleDelete(prov)}
                        className="pn-btn-secondary ml-auto h-8 px-2.5 text-xs text-[var(--soc-sev-critical)]"
                        title="Remove dashboard-saved key"
                      >
                        <Trash2 size={13} /> Remove
                      </button>
                    )}
                  </div>
                )}

                {!demoMode && isEditing && (
                  <form
                    onSubmit={(e) => handleSave(e, prov)}
                    className="space-y-3 border-t border-[var(--soc-line)] pt-3"
                  >
                    {prov.requires_api_key !== false && (
                      <div>
                        <label
                          htmlFor={`key-${prov.provider_key}`}
                          className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]"
                        >
                          API Key {prov.key_hint ? `(leave blank to keep ${prov.key_hint})` : ''}
                        </label>
                        <input
                          id={`key-${prov.provider_key}`}
                          name={`api-key-${prov.provider_key}`}
                          type="password"
                          autoComplete="new-password"
                          value={apiKey}
                          onChange={(e) => setApiKey(e.target.value)}
                          placeholder={prov.key_hint ? 'Enter new key to rotate' : 'Paste API key...'}
                          className="pn-input soc-mono text-xs"
                        />
                      </div>
                    )}

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor={`model-${prov.provider_key}`}
                          className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]"
                        >
                          Model
                        </label>
                        <input
                          id={`model-${prov.provider_key}`}
                          name={`model-${prov.provider_key}`}
                          type="text"
                          list={`models-${prov.provider_key}`}
                          value={model}
                          onChange={(e) => setModel(e.target.value)}
                          placeholder={prov.default_model}
                          className="pn-input soc-mono text-xs"
                        />
                        <datalist id={`models-${prov.provider_key}`}>
                          {(prov.available_models || []).map((m) => (
                            <option key={m} value={m} />
                          ))}
                        </datalist>
                      </div>
                      <div>
                        <label
                          htmlFor={`prio-${prov.provider_key}`}
                          className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]"
                        >
                          Priority (lower runs first)
                        </label>
                        <input
                          id={`prio-${prov.provider_key}`}
                          name={`priority-${prov.provider_key}`}
                          type="number"
                          min={1}
                          max={1000}
                          value={priority}
                          onChange={(e) => setPriority(e.target.value)}
                          className="pn-input soc-tabular text-xs"
                        />
                      </div>
                    </div>

                    {showBaseUrl && (
                      <div>
                        <label
                          htmlFor={`url-${prov.provider_key}`}
                          className="mb-1 block text-[11px] font-medium text-[var(--soc-text)]"
                        >
                          Base URL
                        </label>
                        <input
                          id={`url-${prov.provider_key}`}
                          name={`base-url-${prov.provider_key}`}
                          type="url"
                          value={baseUrl}
                          onChange={(e) => setBaseUrl(e.target.value)}
                          placeholder={
                            prov.provider_key === 'ollama'
                              ? 'http://127.0.0.1:11434'
                              : 'https://openrouter.ai/api/v1'
                          }
                          className="pn-input soc-mono text-xs"
                        />
                      </div>
                    )}

                    <label className="flex cursor-pointer items-center gap-2 text-xs text-[var(--soc-muted)]">
                      <input
                        type="checkbox"
                        checked={setActive}
                        onChange={(e) => setSetActive(e.target.checked)}
                        className="rounded border-[var(--soc-line)]"
                      />
                      Set as active runtime provider
                    </label>

                    <div className="flex items-center gap-2 pt-1">
                      <button
                        type="submit"
                        disabled={saving}
                        className="pn-btn-primary h-8 px-3 text-xs"
                      >
                        {saving ? <Loader2 size={13} className="animate-spin" /> : <KeyRound size={13} />}
                        Save Provider
                      </button>
                      <button
                        type="button"
                        onClick={closeEditor}
                        className="pn-btn-secondary h-8 px-3 text-xs"
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                )}

                <p className="text-[11px] text-[var(--soc-faint)]">{prov.env_hint}</p>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default ModelProvidersPage;
