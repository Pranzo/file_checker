import { Warning } from "@phosphor-icons/react";

/**
 * Themed confirmation dialog — replaces window.confirm across the app so
 * destructive actions feel deliberate and match the design language.
 *
 * Props:
 *  open        boolean
 *  title       string
 *  description string | ReactNode
 *  confirmText string  (default "Delete")
 *  cancelText  string  (default "Cancel")
 *  destructive boolean (default true → red confirm button)
 *  busy        boolean (disable buttons while API call in-flight)
 *  onConfirm   () => void
 *  onCancel    () => void
 */
export default function ConfirmDialog({
  open,
  title,
  description,
  confirmText = "Delete",
  cancelText = "Cancel",
  destructive = true,
  busy = false,
  onConfirm,
  onCancel,
}) {
  if (!open) return null;

  const confirmClass = destructive
    ? "bg-[hsl(var(--destructive))] text-[hsl(var(--destructive-foreground))] border-[hsl(var(--destructive))]"
    : "bg-primary text-primary-foreground border-primary hover:bg-[hsl(var(--primary-hover))]";

  return (
    <div
      className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      onKeyDown={(e) => {
        if (e.key === "Escape" && !busy) onCancel?.();
        if (e.key === "Enter" && !busy) onConfirm?.();
      }}
    >
      <div
        className={`w-full max-w-lg border-2 bg-[hsl(var(--surface))] ${
          destructive ? "border-[hsl(var(--destructive))]" : "border-border"
        }`}
        data-testid="confirm-dialog"
      >
        <div className="border-b border-border px-6 py-4 flex items-center gap-3">
          {destructive && (
            <Warning
              size={22}
              weight="bold"
              className="text-[hsl(var(--destructive))]"
              aria-hidden
            />
          )}
          <div>
            <div className="label-eyebrow">
              {destructive ? "Destructive Action" : "Confirm"}
            </div>
            <h2 className="text-xl font-bold tracking-tight mt-1" data-testid="confirm-dialog-title">
              {title}
            </h2>
          </div>
        </div>
        <div className="p-6 text-sm text-muted-foreground leading-relaxed" data-testid="confirm-dialog-body">
          {description}
        </div>
        <div className="border-t border-border px-6 py-4 flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            disabled={busy}
            data-testid="confirm-dialog-cancel"
            className="label-eyebrow px-4 py-2 border border-border hover:bg-muted disabled:opacity-50"
          >
            {cancelText}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={busy}
            data-testid="confirm-dialog-confirm"
            className={`px-5 py-2 font-bold uppercase tracking-tight text-sm border disabled:opacity-50 ${confirmClass}`}
          >
            {busy ? "Working…" : confirmText}
          </button>
        </div>
      </div>
    </div>
  );
}
