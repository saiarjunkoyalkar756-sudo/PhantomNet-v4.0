import { useCallback, useEffect, useState } from 'react';
import { Play, Wrench } from 'lucide-react';
import useAuthStore from '@/store/authStore';
import { fetchToolsApi, invokeToolApi } from '@/services/platform.service';
import { DemoNotice, PageTitle } from '@/components/platform/PlatformBadges';

const ToolsPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const [tools, setTools] = useState([]);
  const [selected, setSelected] = useState(null);
  const [formValues, setFormValues] = useState({});
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);

  const loadTools = useCallback(async () => {
    if (demoMode) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetchToolsApi();
      const list = res?.items || [];
      setTools(list);
      setSelected(list[0] || null);
    } catch (err) {
      setError(err?.message || 'Unable to load productivity tools.');
    } finally {
      setLoading(false);
    }
  }, [demoMode]);

  useEffect(() => {
    loadTools();
  }, [loadTools]);

  const handleInvoke = async (e) => {
    e.preventDefault();
    if (!selected || demoMode) return;
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const props = selected.input_schema?.properties || {};
      const payload = {};
      Object.entries(props).forEach(([key, spec]) => {
        const raw = formValues[key];
        if (spec.type === 'integer') {
          payload[key] = raw ? Number.parseInt(raw, 10) : spec.default || 10;
        } else if (spec.type === 'array') {
          payload[key] = String(raw || '').split('\n').map((s) => s.trim()).filter(Boolean);
        } else {
          payload[key] = raw || '';
        }
      });
      const res = await invokeToolApi(selected.tool_id, payload);
      setResult(res);
    } catch (err) {
      setError(err?.message || 'Tool invocation failed.');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Productivity Tools"
        title="Authorized Tool Registry"
        description="Permission-controlled document and reporting utilities audited in tool_executions."
      />

      {demoMode && (
        <DemoNotice message="Sign in with a backend connection to discover and execute live productivity tools." />
      )}
      {error && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2.5 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {!demoMode && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="soc-card space-y-2 p-4 lg:col-span-4">
            {loading && <div className="soc-skeleton h-20 w-full" />}
            {!loading && tools.length === 0 && (
              <p className="text-xs text-[var(--soc-faint)]">No tools registered.</p>
            )}
            {tools.map((t) => (
              <button
                key={t.tool_id}
                type="button"
                onClick={() => {
                  setSelected(t);
                  setFormValues({});
                  setResult(null);
                  setError(null);
                }}
                className={`w-full rounded-lg border p-3 text-left transition ${
                  selected?.tool_id === t.tool_id
                    ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)]'
                    : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] hover:border-[var(--soc-line-strong)]'
                }`}
              >
                <div className="flex items-center gap-2">
                  <Wrench size={14} className="text-[var(--soc-teal)]" />
                  <span className="text-sm font-medium text-[var(--soc-text)]">{t.name}</span>
                </div>
                <p className="mt-1 text-xs text-[var(--soc-muted)]">{t.description}</p>
                <p className="soc-mono mt-1.5 text-[10px] text-[var(--soc-faint)]">
                  {t.tool_id} · requires {t.required_capability}
                </p>
              </button>
            ))}
          </div>

          <div className="soc-card space-y-4 p-5 lg:col-span-8">
            {selected ? (
              <form onSubmit={handleInvoke} className="space-y-4">
                <div>
                  <h2 className="text-sm font-semibold text-[var(--soc-text)]">{selected.name}</h2>
                  <p className="text-xs text-[var(--soc-muted)]">{selected.description}</p>
                </div>
                {Object.entries(selected.input_schema?.properties || {}).map(([key, spec]) => (
                  <div key={key}>
                    <label className="mb-1 block text-xs font-medium capitalize text-[var(--soc-text)]">
                      {key.replace(/_/g, ' ')}
                    </label>
                    {spec.type === 'integer' ? (
                      <input
                        type="number"
                        value={formValues[key] ?? spec.default ?? ''}
                        onChange={(e) => setFormValues((p) => ({ ...p, [key]: e.target.value }))}
                        className="pn-input max-w-xs"
                      />
                    ) : spec.type === 'array' || key === 'text' ? (
                      <textarea
                        rows={4}
                        value={formValues[key] || ''}
                        onChange={(e) => setFormValues((p) => ({ ...p, [key]: e.target.value }))}
                        placeholder={spec.type === 'array' ? 'One item per line...' : 'Enter text...'}
                        className="pn-input"
                      />
                    ) : (
                      <input
                        type="text"
                        value={formValues[key] || ''}
                        onChange={(e) => setFormValues((p) => ({ ...p, [key]: e.target.value }))}
                        className="pn-input"
                      />
                    )}
                  </div>
                ))}
                <button type="submit" disabled={running} className="pn-btn-primary">
                  <Play size={13} /> {running ? 'Running...' : 'Run Tool'}
                </button>
              </form>
            ) : (
              <p className="text-xs text-[var(--soc-faint)]">Select a tool to run.</p>
            )}

            {result && (
              <div className="border-t border-[var(--soc-line)] pt-4">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--soc-teal)]">
                  Output ({result.duration_ms}ms)
                </p>
                <div className="mt-2 rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-3 text-xs text-[var(--soc-text)]">
                  {result.output?.markdown ? (
                    <pre className="whitespace-pre-wrap font-mono text-xs">{result.output.markdown}</pre>
                  ) : (
                    <pre className="whitespace-pre-wrap font-mono text-xs">{JSON.stringify(result.output, null, 2)}</pre>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default ToolsPage;
