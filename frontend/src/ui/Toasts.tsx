import { createContext, type ReactNode, useCallback, useContext, useState } from "react";

const VISIBLE_MS = 6000;

type Notify = (text: string, kind?: "info" | "error") => void;

const ToastContext = createContext<Notify>(() => {});

export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ id: string; text: string; kind: string }[]>([]);

  const notify = useCallback<Notify>((text, kind = "info") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((current) => [...current.slice(-2), { id, text, kind }]);
    setTimeout(() => setToasts((current) => current.filter((toast) => toast.id !== id)), VISIBLE_MS);
  }, []);

  return (
    <ToastContext value={notify}>
      {children}
      <div className="toasts" role="status">
        {toasts.map((toast) => (
          <p key={toast.id} className={`toast ${toast.kind}`}>
            {toast.text}
          </p>
        ))}
      </div>
    </ToastContext>
  );
}
