import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';

const ConfirmActionDialog = ({
  open,
  onOpenChange,
  actionLabel,
  targetLabel,
  description,
  isSubmitting,
  onConfirm,
}) => {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="border-[var(--soc-line-strong)] bg-[var(--soc-panel)] text-[var(--soc-text)]">
        <DialogHeader>
          <DialogTitle className="text-base font-semibold text-[var(--soc-text)]">
            Confirm {actionLabel}
          </DialogTitle>
          <DialogDescription className="text-xs text-[var(--soc-muted)]">
            {description || (
              <>
                You are about to <strong className="text-[var(--soc-text)]">{actionLabel}</strong> on
                target <span className="soc-mono text-[var(--soc-teal)]">{targetLabel || 'unknown'}</span>.
              </>
            )}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="mt-4 gap-2">
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            disabled={isSubmitting}
            className="soc-focus rounded-lg border border-[var(--soc-line)] px-4 py-2 text-xs font-medium text-[var(--soc-muted)] transition hover:text-[var(--soc-text)]"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={isSubmitting}
            className="soc-focus rounded-lg bg-[var(--soc-teal)] px-4 py-2 text-xs font-semibold text-[#06121c] transition hover:opacity-90 disabled:opacity-50"
          >
            {isSubmitting ? 'Processing…' : `Confirm ${actionLabel}`}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default ConfirmActionDialog;
