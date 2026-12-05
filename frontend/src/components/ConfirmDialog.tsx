/**
 * Typed confirmation for destructive actions. A single click is never enough:
 * the confirm button stays disabled until the exact word is typed.
 */

import { useEffect, useRef, useState, type FormEvent } from "react";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  body: string;
  /** The word the user must type (case-insensitive) to enable the button. */
  confirmationWord: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
  error?: string | null;
}

export function ConfirmDialog({
  open,
  title,
  body,
  confirmationWord,
  confirmLabel,
  onConfirm,
  onCancel,
  busy = false,
  error = null,
}: ConfirmDialogProps) {
  const [word, setWord] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setWord("");
      // Move focus to the input so keyboard users land inside the dialog.
      inputRef.current?.focus();
    }
  }, [open]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onCancel();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onCancel]);

  if (!open) {
    return null;
  }

  const ready = word.trim().toLowerCase() === confirmationWord.toLowerCase();

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (ready && !busy) {
      onConfirm();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-slate-950/50 p-4"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onCancel();
        }
      }}
    >
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
        onSubmit={handleSubmit}
        className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900"
      >
        <h2 id="confirm-dialog-title" className="text-lg font-semibold">
          {title}
        </h2>
        <p className="mt-2 text-slate-600 dark:text-slate-300">{body}</p>

        <label htmlFor="confirm-dialog-word" className="mt-4 block text-sm font-medium text-slate-700 dark:text-slate-300">
          Type <span className="font-mono font-semibold">{confirmationWord}</span> to confirm
        </label>
        <input
          id="confirm-dialog-word"
          ref={inputRef}
          value={word}
          onChange={(event) => setWord(event.target.value)}
          autoComplete="off"
          spellCheck={false}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
        />
        {error ? (
          <p className="mt-2 text-sm text-red-700 dark:text-red-400" role="alert">
            {error}
          </p>
        ) : null}

        <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={onCancel}
            className="inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={!ready || busy}
            className="inline-flex min-h-11 items-center justify-center rounded-lg bg-red-700 px-4 text-sm font-medium text-white transition-colors hover:bg-red-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Working…" : confirmLabel}
          </button>
        </div>
      </form>
    </div>
  );
}
