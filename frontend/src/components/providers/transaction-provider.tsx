import { TransactionContext } from "@/hooks/use-ledger";
import { type ReactNode } from "react";
import { useTransactionStore } from "@/hooks/use-transactions.ts";
import { useAuth } from "@/hooks/use-auth.ts";



export function TransactionProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return <AccountStore key={user?.id ?? "anonymous"} userId={user?.id}>{children}</AccountStore>;
}

function AccountStore({ userId, children }: { userId?: string; children: ReactNode }) {
  const store = useTransactionStore(userId);
  return (
    <TransactionContext.Provider value={store}>
      {children}
    </TransactionContext.Provider>
  );
}
