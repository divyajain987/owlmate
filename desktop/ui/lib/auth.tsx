"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, ApiError, UNAUTHORIZED_EVENT } from "./api";
import { setFlash } from "./flash";
import type { Me } from "./types";

interface AuthState {
  me: Me | null;
  loading: boolean;
  setMe: (me: Me | null) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export const homeFor = (role: Me["role"]) =>
  role === "parent" ? "/parent/" : role === "admin" ? "/admin/" : "/practice/";
const loginFor = (role: Me["role"] | null) =>
  role === "parent" ? "/login/?tab=parent" : role === "admin" ? "/admin-login/" : "/login/";
const LOGIN_PAGES = ["/login/", "/register/", "/verify/", "/forgot/", "/reset/", "/admin-login/"];

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    let alive = true;
    api.get<Me>("/me")
      .then((m) => alive && setMe(m))
      .catch((e) => { if (!(e instanceof ApiError) || e.status !== 401) console.error(e); })
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
  }, []);

  // Any 401 after the first load means the session ended: send the person back to log in.
  useEffect(() => {
    const onUnauthorized = (ev: Event) => {
      const path = (ev as CustomEvent<{ path: string }>).detail?.path ?? "";
      if (path === "/me" || LOGIN_PAGES.includes(pathname)) return;
      const role = me?.role ?? null;
      if (role === "parent") setFlash("For safety, the parent area locks after 20 minutes without use. Please log in again.");
      if (role === "admin") setFlash("For safety, the owner area locks after 20 minutes without use. Please log in again.");
      sessionStorage.removeItem("owlmate:alerts-opened");
      setMe(null);
      router.replace(loginFor(role));
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [me, pathname, router]);

  const logout = useCallback(async () => {
    await api.delete("/session").catch(() => undefined);
    sessionStorage.removeItem("owlmate:alerts-opened"); // the next person to log in gets their reminders opened
    setMe(null);
    router.replace("/login/");
  }, [router]);

  return <AuthContext.Provider value={{ me, loading, setMe, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** For pages meant for one role: returns the person once known, and moves anyone else along. */
export function useRequireRole(role: Me["role"]): Me | null {
  const { me, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (loading) return;
    if (!me) router.replace(loginFor(role));
    else if (me.role !== role) router.replace(homeFor(me.role));
  }, [loading, me, role, router]);
  return me && me.role === role ? me : null;
}
