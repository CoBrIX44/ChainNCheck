"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

type Toast = { id: number; text: string; undo?: () => void; tone?: "default" | "error" };
type Ctx = { show: (t: Omit<Toast, "id">) => void };

const ToastCtx = createContext<Ctx>({ show: () => {} });
export const useToast = () => useContext(ToastCtx);

const DURATION = 5000;

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);
  const show = useCallback((t: Omit<Toast, "id">) => {
    const id = nextId.current++;
    setToasts((xs) => [...xs.slice(-2), { ...t, id }]);
  }, []);
  const dismiss = (id: number) => setToasts((xs) => xs.filter((x) => x.id !== id));
  return (
    <ToastCtx.Provider value={{ show }}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed bottom-4 left-1/2 z-50 flex -translate-x-1/2 flex-col gap-2">
        {toasts.map((t) => (
          <ToastItem key={t.id} toast={t} onDone={() => dismiss(t.id)} />
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

function ToastItem({ toast, onDone }: { toast: Toast; onDone: () => void }) {
  useEffect(() => {
    const h = setTimeout(onDone, DURATION);
    return () => clearTimeout(h);
  }, [onDone]);
  return (
    <div
      role="status"
      className={
        "pointer-events-auto flex items-center gap-3 rounded-md border px-3 py-2 text-sm shadow-lg " +
        (toast.tone === "error"
          ? "border-sev-critical/40 bg-surface text-sev-critical"
          : "border-border bg-text text-bg")
      }
    >
      <span>{toast.text}</span>
      {toast.undo && (
        <button
          className="font-semibold underline underline-offset-2"
          onClick={() => {
            toast.undo?.();
            onDone();
          }}
        >
          Undo
        </button>
      )}
    </div>
  );
}
