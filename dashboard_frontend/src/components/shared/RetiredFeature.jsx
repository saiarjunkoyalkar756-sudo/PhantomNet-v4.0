import { Link } from 'react-router-dom';
import { Archive } from 'lucide-react';

const RetiredFeature = ({
  featureName = 'This feature',
  message,
  replacementTo = '/soar',
  replacementLabel = 'Governed response',
}) => {
  return (
    <div
      role="status"
      className="soc-card mx-auto my-8 max-w-lg p-6 text-center"
    >
      <div className="mx-auto mb-3 grid h-11 w-11 place-items-center rounded-xl border border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] text-[var(--soc-sev-medium)]">
        <Archive size={20} />
      </div>
      <h2 className="text-base font-semibold text-[var(--soc-text)]">
        {featureName} is retired (410)
      </h2>
      <p className="mt-2 text-xs leading-5 text-[var(--soc-muted)]">
        {message || `${featureName} is not yet available in this deployment.`}
      </p>
      <Link
        to={replacementTo}
        className="soc-focus mt-4 inline-flex items-center justify-center rounded-lg bg-[var(--soc-teal)] px-4 py-2 text-xs font-semibold text-[#06121c] transition hover:opacity-90"
      >
        Use {replacementLabel}
      </Link>
    </div>
  );
};

export default RetiredFeature;
