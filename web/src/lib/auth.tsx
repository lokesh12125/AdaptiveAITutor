import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { clearAllDrafts } from "./drafts";
import { api, setToken, setUnauthorizedHandler, getToken } from "./api";
import type { User } from "./types";

interface AuthState {
  user: User | null;
  ready: boolean;
  authEnabled: boolean;
  /** True after the server rejected a stored token (expired or revoked). */
  sessionExpired: boolean;
  login: (username: string, password: string) => Promise<User>;
  signup: (data: { username: string; display_name: string; password: string; email?: string }) => Promise<User>;
  logout: () => void;
  setUser: (user: User) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [authEnabled, setAuthEnabled] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    clearAllDrafts();
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setToken(null);
      setUser(null);
      setSessionExpired(true);
    });
    (async () => {
      try {
        const health = await api.get<{ auth_enabled: boolean }>("/health");
        setAuthEnabled(health.auth_enabled);
        if (!health.auth_enabled || getToken()) {
          const me = await api.get<User & { auth_enabled: boolean }>("/api/auth/me");
          setUser(me);
        }
      } catch {
        setToken(null);
      } finally {
        setReady(true);
      }
    })();
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const result = await api.post<{ access_token: string; user: User }>("/api/auth/login", { username, password });
    setToken(result.access_token);
    setUser(result.user);
    setSessionExpired(false);
    return result.user;
  }, []);

  const signup = useCallback(async (data: { username: string; display_name: string; password: string; email?: string }) => {
    const result = await api.post<{ access_token: string; user: User }>("/api/auth/register", data);
    setToken(result.access_token);
    setUser(result.user);
    setSessionExpired(false);
    return result.user;
  }, []);

  const value = useMemo(
    () => ({ user, ready, authEnabled, sessionExpired, login, signup, logout, setUser }),
    [user, ready, authEnabled, sessionExpired, login, signup, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}

export const isTeacher = (user: User | null) => !!user && (user.role === "teacher" || user.role === "admin");

/** Where a signed-in user's workspace starts. */
export const homeFor = (user: User | null) => (isTeacher(user) ? "/teach" : "/app");
