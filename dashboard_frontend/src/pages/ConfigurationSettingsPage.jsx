import { useCallback, useEffect, useState } from 'react';
import { KeyRound, Trash2, BarChart3 } from 'lucide-react';

import PageHeader from '@/components/shared/PageHeader';
import SettingsForm from '@/features/settings/components/SettingsForm';
import {
  fetchTenantUsage,
  issueIngestionKey,
  listIngestionKeys,
  revokeIngestionKey,
} from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const ConfigurationSettingsPage = () => {
  const [keys, setKeys] = useState([]);
  const [usage, setUsage] = useState({});
  const [keyName, setKeyName] = useState('prod-log-shipper');
  const [issuedToken, setIssuedToken] = useState(null);
  const [error, setError] = useState(null);

  const loadMetering = useCallback(async () => {
    try {
      const [keysRes, usageRes] = await Promise.all([listIngestionKeys(), fetchTenantUsage()]);
      setKeys(keysRes?.keys || []);
      setUsage(usageRes?.usage || {});
    } catch (err) {
      setError(err?.message || 'Unable to load tenant metering & ingestion keys.');
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([listIngestionKeys(), fetchTenantUsage()])
      .then(([keysRes, usageRes]) => {
        if (!active) return;
        setKeys(keysRes?.keys || []);
        setUsage(usageRes?.usage || {});
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || 'Unable to load tenant metering & ingestion keys.');
      });
    return () => {
      active = false;
    };
  }, []);

  const handleIssueKey = async (e) => {
    e.preventDefault();
    if (!keyName.trim()) return;
    setError(null);
    try {
      const res = await issueIngestionKey({ name: keyName.trim() });
      setIssuedToken(res?.token || null);
      await loadMetering();
    } catch (err) {
      setError(err?.message || 'Failed to issue ingestion API key.');
    }
  };

  const handleRevoke = async (keyId) => {
    setError(null);
    try {
      await revokeIngestionKey({ keyId });
      await loadMetering();
    } catch (err) {
      setError(err?.message || 'Failed to revoke ingestion API key.');
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-6 p-4 md:p-6 lg:p-8">
      <PageHeader
        title="CONFIGURATION & SETTINGS"
        subtitle="Manage PhantomNet ingestion API keys, usage metering, and tenant settings."
      />

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <BarChart3 size={16} />
            Tenant Usage Metering
          </h2>
          <div className="space-y-2">
            {Object.keys(usage).length === 0 ? (
              <p className="text-[var(--soc-faint)]">No metered events recorded yet in this session.</p>
            ) : (
              Object.entries(usage).map(([metric, count]) => (
                <div
                  key={metric}
                  className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2"
                >
                  <span className="font-mono text-[var(--soc-muted)]">{metric}</span>
                  <span className="soc-tabular font-semibold text-[var(--soc-text)]">{count}</span>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="soc-card space-y-4 p-5 text-xs lg:col-span-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <KeyRound size={16} />
            SIEM Ingestion API Keys
          </h2>
          <form onSubmit={handleIssueKey} className="flex flex-wrap gap-2">
            <input
              value={keyName}
              onChange={(e) => setKeyName(e.target.value)}
              placeholder="Shipper name (e.g. prod-fluentbit)"
              className="flex-1 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 font-mono"
            />
            <button
              type="submit"
              className="rounded-lg bg-[var(--soc-blue)] px-4 py-2 font-semibold text-white hover:opacity-90"
            >
              Issue Key
            </button>
          </form>

          {issuedToken && (
            <div className="rounded-lg border border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] p-3 font-mono text-[11px]">
              Copy your new ingestion key now (shown once): <strong>{issuedToken}</strong>
            </div>
          )}

          <div className="space-y-2">
            {keys.map((k) => (
              <div
                key={k.key_id}
                className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2"
              >
                <div>
                  <span className="font-semibold text-[var(--soc-text)]">{k.name}</span>
                  <span className="ml-2 font-mono text-[var(--soc-muted)]">{k.key_prefix}...</span>
                </div>
                <div className="flex items-center gap-2">
                  <StatusPill status={k.revoked ? 'critical' : 'ok'} />
                  {!k.revoked && (
                    <button
                      type="button"
                      onClick={() => handleRevoke(k.key_id)}
                      className="rounded border border-[var(--soc-line)] p-1 text-[var(--soc-muted)] hover:text-[var(--soc-sev-critical)]"
                      title="Revoke key"
                    >
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <SettingsForm />
    </div>
  );
};

export default ConfigurationSettingsPage;
