import { useEffect, useState } from 'react';
import { Terminal, KeyRound } from 'lucide-react';

import { listIngestionKeys } from '@/services/enterprise.service';

const SHIPPER_TEMPLATES = {
  curl: (tenantId) =>
    `curl -X POST https://your-phantomnet-host/api/enterprise/siem/ship \\\n  -H "Content-Type: application/json" \\\n  -H "X-Tenant-ID: ${tenantId}" \\\n  -H "X-PhantomNet-Ingest-Key: <YOUR_PN_ING_KEY>" \\\n  -d '{"records": ["web-01 sshd[123]: Failed password for admin from 203.0.113.10"]}'`,
  vector: (tenantId) =>
    `[sinks.phantomnet_siem]\ntype = "http"\ninputs = ["syslog_source"]\nuri = "https://your-phantomnet-host/api/enterprise/siem/ship"\nencoding.codec = "json"\n[sinks.phantomnet_siem.headers]\nX-Tenant-ID = "${tenantId}"\nX-PhantomNet-Ingest-Key = "\${PHANTOMNET_INGEST_KEY}"`,
  fluentbit: (tenantId) =>
    `[OUTPUT]\n    Name   http\n    Match  *\n    Host   your-phantomnet-host\n    Port   443\n    URI    /api/enterprise/siem/ship\n    Format json\n    Header X-Tenant-ID ${tenantId}\n    Header X-PhantomNet-Ingest-Key \${PHANTOMNET_INGEST_KEY}`,
};

const SiemIntegrationPage = () => {
  const [shipper, setShipper] = useState('curl');
  const [tenantId, setTenantId] = useState('default');
  const [activeKeyCount, setActiveKeyCount] = useState(0);

  useEffect(() => {
    let active = true;
    listIngestionKeys()
      .then((res) => {
        if (!active) return;
        if (res?.tenant_id) setTenantId(res.tenant_id);
        setActiveKeyCount((res?.keys || []).filter((k) => !k.revoked).length);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">SIEM Log Shippers</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          External Log-Shipper Integration
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Stream logs from Vector, Fluent Bit, Filebeat, or CI pipelines into /api/enterprise/siem/ship.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3 text-xs">
        <section className="soc-card space-y-3 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <KeyRound size={16} />
            Shipper Authentication
          </h2>
          <p className="text-[var(--soc-muted)]">
            Active ingestion keys for tenant <span className="font-mono">{tenantId}</span>:{' '}
            <strong>{activeKeyCount}</strong>
          </p>
          <select
            value={shipper}
            onChange={(e) => setShipper(e.target.value)}
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5"
          >
            <option value="curl">cURL / HTTP</option>
            <option value="vector">Vector</option>
            <option value="fluentbit">Fluent Bit</option>
          </select>
        </section>

        <section className="soc-card p-5 lg:col-span-2">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <Terminal size={16} />
            Configuration Template
          </h2>
          <pre className="overflow-x-auto rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4 font-mono text-[11px] text-[var(--soc-text)]">
            {SHIPPER_TEMPLATES[shipper](tenantId)}
          </pre>
        </section>
      </div>
    </div>
  );
};

export default SiemIntegrationPage;
