import { isAxiosError } from "axios";
import { AuthContext } from "@/hooks/use-auth.ts";
import React, { useState, useCallback, useEffect, useRef } from "react";
import apiClient, { clearSession } from "@/lib/api-client.ts";
import { toast } from "sonner";
import { supabase } from "@/lib/supabase.ts";
import type { User as SupabaseUser, Session } from "@supabase/supabase-js";

export interface DeviceInfo {
  id: string;
  name: string;
  type: string;
  browser: string;
  lastActive: string;
  current: boolean;
}

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  phone?: string;
  avatar?: string;
  currency: string;
  timezone?: string;
  language?: string;
  dateFormat?: string;
  joinedAt?: string;
  devices?: DeviceInfo[];
}

export interface AuthContextType {
  user: UserProfile | null;
  supabaseUser: SupabaseUser | null;
  session: Session | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  signIn: (email: string, password: string) => Promise<boolean>;
  signUp: (name: string, email: string, password: string) => Promise<boolean>;
  signInWithGoogle: () => Promise<boolean>;
  signOut: () => Promise<void>;
  updateUser: (updated: Partial<UserProfile>) => void;
}



export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [supabaseUser, setSupabaseUser] = useState<SupabaseUser | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [user, setUser] = useState<UserProfile | null>(() => {
    try {
      if (!sessionStorage.getItem("access_token")) return null;
      const stored = sessionStorage.getItem("user");
      return stored ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  });
  const [isLoading, setIsLoading] = useState(false);
  const googleSyncInFlightRef = useRef<Promise<UserProfile> | null>(null);
  const lastSyncedTokenRef = useRef<string | null>(null);
  const signingOutRef = useRef(false);

  const syncGoogleSessionWithBackend = useCallback(async (currentSession: Session) => {
    const accessToken = currentSession.access_token;
    if (!accessToken) {
      throw new Error("Missing Supabase access token.");
    }

    if (googleSyncInFlightRef.current) {
      return googleSyncInFlightRef.current;
    }

    if (lastSyncedTokenRef.current === accessToken && sessionStorage.getItem("access_token")) {
      const stored = sessionStorage.getItem("user");
      if (stored) {
        try {
          const parsed = JSON.parse(stored) as UserProfile;
          setUser(parsed);
          return parsed;
        } catch {}
      }
    }

    const syncPromise = (async () => {
      try {
        const res = await apiClient.post("/auth/google/", { accessToken });
        const { user: userData, tokens } = res.data;
        if (tokens) {
          sessionStorage.setItem("access_token", tokens.access);
          sessionStorage.setItem("refresh_token", tokens.refresh);
        }
        setUser(userData);
        sessionStorage.setItem("user", JSON.stringify(userData));
        lastSyncedTokenRef.current = accessToken;
        return userData as UserProfile;
      } catch (err) {
        console.error("Google user backend sync error:", err);
        throw err;
      } finally {
        googleSyncInFlightRef.current = null;
      }
    })();

    googleSyncInFlightRef.current = syncPromise;
    return syncPromise;
  }, []);

  useEffect(() => {
    const { data: authListener } = supabase.auth.onAuthStateChange((event, currentSession) => {
      setSession(currentSession);
      setSupabaseUser(currentSession?.user ?? null);

      if ((event === "SIGNED_IN" || event === "INITIAL_SESSION") && currentSession?.access_token) {
        void syncGoogleSessionWithBackend(currentSession).catch((err) => {
          const msg =
            (isAxiosError(err) && err.response?.data?.error) ||
            "Google sign-in completed, but the account could not be connected to the server.";
          toast.error(msg);
        });
      }

      if (event === "SIGNED_OUT") {
        lastSyncedTokenRef.current = null;
        clearSession();
        setUser(null);
      }
    });

    return () => authListener.subscription.unsubscribe();
  }, [syncGoogleSessionWithBackend]);

  const signIn = async (email: string, password: string): Promise<boolean> => {
    const cleanEmail = email.trim().toLowerCase();

    // 1. Direct Django PostgreSQL Backend Auth (Primary)
    try {
      const res = await apiClient.post("/auth/login/", { email: cleanEmail, password });
      const { user: userData, tokens } = res.data;
      if (tokens) {
        sessionStorage.setItem("access_token", tokens.access);
        sessionStorage.setItem("refresh_token", tokens.refresh);
      }
      setUser(userData);
      sessionStorage.setItem("user", JSON.stringify(userData));
      toast.success(`Welcome back, ${userData.name || "User"}!`);
      return true;
    } catch (err) {
      const msg = (isAxiosError(err) && err.response?.data?.error) || "Invalid email or password. Please check your credentials.";
      toast.error(msg);
      return false;
    }
  };

  const signUp = async (name: string, email: string, password: string): Promise<boolean> => {
    const cleanEmail = email.trim().toLowerCase();
    const cleanName = name.trim();

    // 1. Direct Django PostgreSQL Backend Auth (Primary)
    try {
      const res = await apiClient.post("/auth/register/", {
        name: cleanName,
        email: cleanEmail,
        password,
      });
      const { user: userData, tokens } = res.data;
      if (tokens) {
        sessionStorage.setItem("access_token", tokens.access);
        sessionStorage.setItem("refresh_token", tokens.refresh);
      }
      setUser(userData);
      sessionStorage.setItem("user", JSON.stringify(userData));

      toast.success("Account created successfully!");
      return true;
    } catch (err) {
      const msg = (isAxiosError(err) && err.response?.data?.error) || "Registration failed. Please check your details.";
      toast.error(msg);
      return false;
    }
  };

  const signInWithGoogle = async (): Promise<boolean> => {
    try {
      const redirectUrl = `${window.location.origin}/`;
      const { error } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: {
          redirectTo: redirectUrl,
          queryParams: {
            access_type: "offline",
            prompt: "select_account",
          },
        },
      });
      if (error) {
        toast.error(error.message || "Failed to launch Google Sign-In");
        return false;
      }
      return true;
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Google Sign-In error occurred";
      toast.error(msg);
      return false;
    }
  };

  const signOut = async () => {
    if (signingOutRef.current) return;
    signingOutRef.current = true;
    try {
      const hadToken = Boolean(sessionStorage.getItem("access_token"));
      if (hadToken) {
        try {
          await apiClient.post("/auth/sessions/", { action: "logout" });
        } catch {
          // Local session will still be cleared below; avoid noisy duplicate warnings.
        }
      }
      try {
        await supabase.auth.signOut();
      } catch {}
      lastSyncedTokenRef.current = null;
      clearSession();
      setUser(null);
      setSupabaseUser(null);
      setSession(null);
      toast.success("Signed out successfully.", { id: "auth-sign-out" });
    } finally {
      signingOutRef.current = false;
    }
  };

  const updateUser = useCallback((updated: Partial<UserProfile>) => {
    setUser((prev) => {
      if (!prev) return null;
      const next = { ...prev, ...updated };
      sessionStorage.setItem("user", JSON.stringify(next));
      return next;
    });
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        supabaseUser,
        session,
        isAuthenticated: !!user,
        isLoading,
        signIn,
        signUp,
        signInWithGoogle,
        signOut,
        updateUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
