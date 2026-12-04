const StatusPill = ({ value, status }) => {
  const resolved = value ?? status ?? 'unknown';
  const normalized = String(resolved).toLowerCase();
  let style = {
    color: 'var(--soc-sev-info)',
    backgroundColor: 'var(--soc-sev-info-bg)',
    borderColor: 'var(--soc-sev-info-border)',
  };

  if (
    normalized === 'ok' ||
    normalized === 'online' ||
    normalized === 'active' ||
    normalized.includes('verified') ||
    normalized.includes('approved') ||
    normalized.includes('recorded') ||
    normalized.includes('intact') ||
    normalized.includes('valid') ||
    normalized.includes('ready') ||
    normalized.includes('executed')
  ) {
    style = {
      color: 'var(--soc-sev-ok)',
      backgroundColor: 'var(--soc-sev-ok-bg)',
      borderColor: 'var(--soc-sev-ok-border)',
    };
  } else if (
    normalized === 'critical' ||
    normalized === 'high' ||
    normalized.includes('failed') ||
    normalized.includes('rejected') ||
    normalized.includes('refused') ||
    normalized.includes('not intact') ||
    normalized.includes('invalid') ||
    normalized.includes('blocked')
  ) {
    style = {
      color: 'var(--soc-sev-critical)',
      backgroundColor: 'var(--soc-sev-critical-bg)',
      borderColor: 'var(--soc-sev-critical-border)',
    };
  } else if (
    normalized === 'medium' ||
    normalized.includes('proposed') ||
    normalized.includes('pending') ||
    normalized.includes('requested') ||
    normalized.includes('rolled_back')
  ) {
    style = {
      color: 'var(--soc-sev-medium)',
      backgroundColor: 'var(--soc-sev-medium-bg)',
      borderColor: 'var(--soc-sev-medium-border)',
    };
  } else if (normalized === 'low') {
    style = {
      color: 'var(--soc-sev-low)',
      backgroundColor: 'var(--soc-sev-low-bg)',
      borderColor: 'var(--soc-sev-low-border)',
    };
  }

  return (
    <span
      className="inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.09em]"
      style={style}
    >
      {String(resolved).replaceAll('_', ' ')}
    </span>
  );
};

export default StatusPill;
