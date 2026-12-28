import { isAxiosError } from "axios";
import { AuthContext } from "@/hooks/use-auth.ts";
import React, { useState, useCallback } from "react";
import apiClient, { clearSession } from "@/lib/api-client.ts";
import { toast } from "sonner";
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
    toast.error("Google sign-in is temporarily unavailable.");
    return false;
  };

  const signOut = async () => {
    try {
      await apiClient.post("/auth/sessions/", { action: "logout" });
    } catch {
      toast.warning("Signed out locally. Server revocation could not be confirmed.");
    }
    clearSession();
    setUser(null);
    setSupabaseUser(null);
    setSession(null);
    toast.success("Signed out successfully.");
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
