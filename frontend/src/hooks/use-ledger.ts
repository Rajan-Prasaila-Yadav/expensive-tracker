import { createContext, useContext } from "react";
import type { TransactionStore } from "./use-transactions";

export const TransactionContext = createContext<TransactionStore | null>(null);

export function useTransactions(): TransactionStore {
  const ctx = useContext(TransactionContext);
  if (!ctx) throw new Error("useTransactions must be used within TransactionProvider");
  return ctx;
}
