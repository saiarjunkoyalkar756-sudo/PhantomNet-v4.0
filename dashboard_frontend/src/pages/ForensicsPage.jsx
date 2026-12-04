import { useEffect, useState } from 'react';
import { FileCheck2, Link2, ShieldAlert } from 'lucide-react';

import {
  anchorBlockchainAudit,
  fetchBlockchainChain,
  verifyForensicCustody,
} from '@/services/enterprise.service';
import StatusPill from '@/features/governed-response/StatusPill';

const ForensicsPage = () => {
  const [artifactName, setArtifactName] = useState('auth.log');
  const [content, setContent] = useState('');
  const [expectedSha256, setExpectedSha256] = useState('');
  const [result, setResult] = useState(null);
  const [anchoredBlock, setAnchoredBlock] = useState(null);
  const [chainInfo, setChainInfo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    fetchBlockchainChain()
      .then((res) => {
        if (active) setChainInfo(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleVerify = async (e) => {
    e.preventDefault();
    if (!content.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await verifyForensicCustody({
        artifactName: artifactName.trim(),
        content,
        expectedSha256: expectedSha256.trim() || null,
      });
      setResult(res);
      setAnchoredBlock(null);
    } catch (err) {
      setError(err?.message || 'Unable to verify forensic artifact.');
    } finally {
      setLoading(false);
    }
  };

  const handleAnchor = async () => {
    if (!result) return;
    setError(null);
    try {
      const blk = await anchorBlockchainAudit({
        artifactId: result.artifact_name,
        payloadSha256: result.computed_sha256,
      });
      setAnchoredBlock(blk);
      const refreshed = await fetchBlockchainChain();
      setChainInfo(refreshed);
    } catch (err) {
      setError(err?.message || 'Unable to anchor evidence digest.');
    }
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div>
        <p className="soc-eyebrow">Digital Forensics</p>
        <h1 className="mt-0.5 text-[20px] font-semibold text-[var(--soc-text)]">
          Forensic Evidence Verifier
        </h1>
        <p className="text-[13px] text-[var(--soc-muted)]">
          Compute deterministic SHA-256 digests and HMAC seals for tenant-scoped forensic artifacts.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-3 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <form onSubmit={handleVerify} className="soc-card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--soc-text)]">
            <FileCheck2 size={16} />
            Artifact Verification
          </h2>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Artifact Name</span>
            <input
              value={artifactName}
              onChange={(e) => setArtifactName(e.target.value)}
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-[var(--soc-muted)]">Expected SHA-256 (optional)</span>
            <input
              value={expectedSha256}
              onChange={(e) => setExpectedSha256(e.target.value)}
              placeholder="64-char hex digest..."
              className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-2.5 py-1.5 font-mono"
            />
          </label>
          <textarea
            rows={4}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Paste artifact content or log excerpt..."
            className="w-full rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-2.5 font-mono text-[11px]"
          />
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--soc-blue)] px-3 py-2 font-semibold text-white hover:opacity-90"
          >
            {loading ? 'Verifying...' : 'Verify SHA-256 & Seal'}
          </button>
        </form>

        <section className="soc-card p-5 lg:col-span-2">
          {!result ? (
            <p className="py-12 text-center text-xs text-[var(--soc-faint)]">
              Submit an artifact to compute its SHA-256 hash and HMAC custody signature.
            </p>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] p-4">
                <span className="flex items-center gap-2 font-semibold text-[var(--soc-text)]">
                  {!result.chain_valid && <ShieldAlert size={15} className="text-[var(--soc-sev-critical)]" />}
                  {result.artifact_name}
                </span>
                <StatusPill status={result.chain_valid ? 'ok' : 'critical'} />
              </div>
              <div className="space-y-1.5 rounded-lg border border-[var(--soc-line)] p-3 font-mono text-[11px]">
                <p>SHA-256: {result.computed_sha256}</p>
                <p>HMAC Seal: {result.signature_hex}</p>
              </div>
              <button
                type="button"
                onClick={handleAnchor}
                className="inline-flex items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2 text-xs font-medium text-[var(--soc-text)] hover:bg-[var(--soc-panel-hover)]"
              >
                <Link2 size={14} />
                Anchor to Audit Chain
              </button>
              {anchoredBlock && (
                <div className="rounded-lg border border-[var(--soc-sev-ok-border)] bg-[var(--soc-sev-ok-bg)] p-3 font-mono text-[11px]">
                  Anchored Block #{anchoredBlock.index}: {anchoredBlock.block_hash}
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {chainInfo && (
        <section className="soc-card p-5 text-xs">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[var(--soc-text)]">
              Immutable Audit Chain ({chainInfo.length || 0} blocks)
            </h2>
            <StatusPill status={chainInfo.chain_valid ? 'ok' : 'critical'} />
          </div>
          {(chainInfo.blocks || []).length > 0 && (
            <div className="mt-3 space-y-1.5 font-mono text-[11px]">
              {chainInfo.blocks.slice(-5).reverse().map((blk) => (
                <div
                  key={`${blk.index}-${blk.block_hash}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--soc-line)] bg-[var(--soc-bg)] px-3 py-2"
                >
                  <span className="font-semibold text-[var(--soc-text)]">
                    #{blk.index} · {blk.artifact_id} ({blk.category})
                  </span>
                  <span className="text-[var(--soc-muted)]">{blk.block_hash?.slice(0, 24)}...</span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
};

export default ForensicsPage;
