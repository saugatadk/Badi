import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";
import { ApiError, messageOf, request } from "./api";
import { Dialog } from "./ui/Dialog";

const STORAGE_KEY = "badi.operator-token";

interface Operator {
  signedIn: boolean;
  signIn: () => void;
  signOut: () => void;
  /** Sends a write request. Opens the sign-in dialog if the token is missing or rejected. */
  send: <T>(path: string, body?: unknown) => Promise<T>;
}

const OperatorContext = createContext<Operator | null>(null);

export function useOperator(): Operator {
  const operator = useContext(OperatorContext);
  if (!operator) throw new Error("useOperator needs an OperatorProvider");
  return operator;
}

export function OperatorProvider({ children }: { children: ReactNode }) {
  // Session storage, so that closing the tab signs the operator out.
  const [token, setToken] = useState(() => sessionStorage.getItem(STORAGE_KEY) ?? "");
  const [asking, setAsking] = useState(false);

  const store = useCallback((value: string) => {
    if (value) sessionStorage.setItem(STORAGE_KEY, value);
    else sessionStorage.removeItem(STORAGE_KEY);
    setToken(value);
  }, []);

  const operator = useMemo<Operator>(
    () => ({
      signedIn: token !== "",
      signIn: () => setAsking(true),
      signOut: () => store(""),
      send: async <T,>(path: string, body: unknown = {}) => {
        try {
          return await request<T>(path, { body, token });
        } catch (error) {
          if (error instanceof ApiError && error.status === 401) {
            store("");
            setAsking(true);
          }
          throw error;
        }
      },
    }),
    [token, store],
  );

  return (
    <OperatorContext value={operator}>
      {children}
      {asking && (
        <SignInDialog
          onClose={() => setAsking(false)}
          onToken={(value) => {
            store(value);
            setAsking(false);
          }}
        />
      )}
    </OperatorContext>
  );
}

function SignInDialog({ onClose, onToken }: { onClose: () => void; onToken: (token: string) => void }) {
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);

  async function submit() {
    setChecking(true);
    setError("");
    try {
      await request("/api/auth/check", { token: value.trim() });
      onToken(value.trim());
    } catch (failure) {
      const rejected = failure instanceof ApiError && failure.status === 401;
      setError(rejected ? "That token was not accepted." : messageOf(failure));
      setChecking(false);
    }
  }

  return (
    <Dialog title="Operator sign-in" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <p>
          Anyone can view the map. Asking questions, filing reports and changing the network need the operator
          token set on the server as <code>BADI_OPERATOR_TOKEN</code>.
        </p>
        <label className="field">
          Operator token
          <input
            type="password"
            autoComplete="current-password"
            required
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={checking}>
            {checking ? "Checking…" : "Sign in"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
