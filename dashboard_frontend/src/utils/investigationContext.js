const SAFE_ID_RE = /^[A-Za-z0-9._:-]{1,96}$/;

const sanitizeId = (value) => {
  const raw = String(value ?? '').trim();
  return raw && SAFE_ID_RE.test(raw) ? raw : '';
};

export function readInvestigationContext(searchParams) {
  if (!searchParams) {
    return { investigationId: '', reportId: '', evidenceId: '', source: '', hasInvalid: false };
  }
  const rawInv = searchParams.get('investigation_id');
  const rawRpt = searchParams.get('report_id');
  const rawEv = searchParams.get('evidence_id');
  const rawSrc = searchParams.get('source');

  const investigationId = sanitizeId(rawInv);
  const reportId = sanitizeId(rawRpt);
  const evidenceId = sanitizeId(rawEv);
  const source = sanitizeId(rawSrc);

  const hasInvalid =
    (rawInv !== null && rawInv.trim() !== '' && !investigationId) ||
    (rawRpt !== null && rawRpt.trim() !== '' && !reportId) ||
    (rawEv !== null && rawEv.trim() !== '' && !evidenceId);

  return { investigationId, reportId, evidenceId, source, hasInvalid };
}

export function buildInvestigationPath(basePath, ctx = {}) {
  const params = new URLSearchParams();
  const inv = sanitizeId(ctx.investigationId ?? ctx.investigation_id);
  const rpt = sanitizeId(ctx.reportId ?? ctx.report_id);
  const ev = sanitizeId(ctx.evidenceId ?? ctx.evidence_id);
  const src = sanitizeId(ctx.source);

  if (inv) params.set('investigation_id', inv);
  if (rpt) params.set('report_id', rpt);
  if (ev) params.set('evidence_id', ev);
  if (src) params.set('source', src);

  const qs = params.toString();
  return qs ? `${basePath}?${qs}` : basePath;
}

export function mergeInvestigationSearchParams(currentParams, patch = {}) {
  const next = new URLSearchParams(currentParams || undefined);
  const entries = [
    ['investigation_id', patch.investigationId ?? patch.investigation_id],
    ['report_id', patch.reportId ?? patch.report_id],
    ['evidence_id', patch.evidenceId ?? patch.evidence_id],
    ['source', patch.source],
  ];
  for (const [key, val] of entries) {
    if (val === undefined) continue;
    const clean = sanitizeId(val);
    if (clean) next.set(key, clean);
    else next.delete(key);
  }
  return next;
}
