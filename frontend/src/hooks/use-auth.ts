import { createContext, useContext } from "react";
import type { AuthContextType } from "@/components/providers/auth.tsx";

export const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}

export function useUser() {
  const { user } = useAuth();
  return user;
}
