import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { ApiError, api, setCsrfToken, type Me, type PublicConfig } from "./api";

type Status = "loading" | "anonymous" | "authenticated";

interface SessionValue {
  status: Status;
  me: Me | null;
  config: PublicConfig | null;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [me, setMe] = useState<Me | null>(null);
  const [config, setConfig] = useState<PublicConfig | null>(null);

  const refresh = useCallback(async () => {
    setStatus("loading");
    try {
      const current = await api.me();
      setCsrfToken(current.csrf_token);
      setMe(current);
      setStatus("authenticated");
    } catch (error) {
      setCsrfToken(null);
      setMe(null);
      setStatus("anonymous");
      if (!(error instanceof ApiError) || error.status !== 401) {
        // A network failure is indistinguishable from signed-out for the shell;
        // the login screen still explains what to do.
        console.warn("session check failed", error);
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
    api
      .config()
      .then(setConfig)
      .catch(() => setConfig(null));
  }, [refresh]);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } catch (error) {
      // A stale CSRF token or a dropped connection must not leave the UI
      // claiming the user is still signed in.
      console.warn("logout request failed", error);
    } finally {
      setCsrfToken(null);
      setMe(null);
      setStatus("anonymous");
    }
  }, []);

  const value = useMemo<SessionValue>(
    () => ({ status, me, config, refresh, signOut }),
    [status, me, config, refresh, signOut],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (value === null) {
    throw new Error("useSession must be used inside <SessionProvider>");
  }
  return value;
}
