import { useState, useCallback, useEffect, useRef } from "react";
import {
  type Transaction,
  type Category,
  type IncomeSource,
  type PaymentMethod,
} from "@/lib/mock-data.ts";
import apiClient from "@/lib/api-client.ts";
import { toast } from "sonner";
import { format } from "date-fns";

export function makeTxId() {
  return `tx-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
}

export type NewTransaction = Omit<Transaction, "id">;

export interface TransactionStore {
  transactions: Transaction[];
  categories: Category[];
  incomeSources: IncomeSource[];
  paymentMethods: PaymentMethod[];
  loading: boolean;
  metadataLoading: boolean;
  fetchTransactions: () => Promise<void>;
  fetchAllMetadata: () => Promise<void>;
  addTransaction: (data: NewTransaction) => Promise<Transaction>;
  updateTransaction: (id: string, data: Partial<NewTransaction>) => Promise<void>;
  deleteTransaction: (id: string) => Promise<void>;
  duplicateTransaction: (tx: Transaction) => Promise<Transaction>;
  saveCategory: (data: Omit<Category, "id">, existing: Category | null) => Promise<void>;
  deleteCategory: (id: string) => Promise<void>;
  saveIncomeSource: (data: Omit<IncomeSource, "id">, existing: IncomeSource | null) => Promise<void>;
  deleteIncomeSource: (id: string) => Promise<void>;
  savePaymentMethod: (data: Omit<PaymentMethod, "id">, existing: PaymentMethod | null) => Promise<void>;
  deletePaymentMethod: (id: string) => Promise<void>;
}

function readMetaCache<T>(key: string): T[] {
  try {
    const raw = sessionStorage.getItem(key);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeMetaCache<T>(key: string, data: T[]) {
  try {
    sessionStorage.setItem(key, JSON.stringify(data));
  } catch {}
}

async function fetchListWithRetry<T>(endpoint: string, attempts = 3): Promise<T[]> {
  let lastErr: unknown;
  for (let i = 0; i < attempts; i++) {
    try {
      const res = await apiClient.get(endpoint);
      const raw = res.data?.results ?? res.data;
      if (Array.isArray(raw)) return raw as T[];
      return [];
    } catch (err) {
      lastErr = err;
      if (i < attempts - 1) {
        await new Promise((r) => setTimeout(r, 350 * (i + 1)));
      }
    }
  }
  throw lastErr;
}

export function useTransactionStore(userId?: string): TransactionStore {
  const cachePrefix = userId ? `meta:${userId}:` : "";
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [categories, setCategories] = useState<Category[]>(() =>
    cachePrefix ? readMetaCache<Category>(`${cachePrefix}categories`) : []
  );
  const [incomeSources, setIncomeSources] = useState<IncomeSource[]>(() =>
    cachePrefix ? readMetaCache<IncomeSource>(`${cachePrefix}incomeSources`) : []
  );
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethod[]>(() =>
    cachePrefix ? readMetaCache<PaymentMethod>(`${cachePrefix}paymentMethods`) : []
  );
  const [loading, setLoading] = useState(Boolean(userId));
  const [metadataLoading, setMetadataLoading] = useState(Boolean(userId));
  const generation = useRef(0);
  const metadataInFlight = useRef<Promise<void> | null>(null);

  const fetchTransactions = useCallback(async () => {
    try {
      const requestId = ++generation.current;

      const res = await apiClient.get("/transactions/");
      const data = res.data?.results ?? res.data;
      if (generation.current === requestId && Array.isArray(data)) {
        setTransactions(data);
      }
    } catch {
      toast.error("Transaction history unavailable. Refresh to retry.", { id: "tx-load-err" });
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchAllMetadata = useCallback(async () => {
    if (!userId) return;
    if (metadataInFlight.current) return metadataInFlight.current;

    const promise = (async () => {
      setMetadataLoading(true);
      try {
        const [catsRes, srcsRes, pmsRes] = await Promise.allSettled([
          fetchListWithRetry<Category>("/categories/"),
          fetchListWithRetry<IncomeSource>("/income-sources/"),
          fetchListWithRetry<PaymentMethod>("/payment-methods/"),
        ]);

        if (catsRes.status === "fulfilled") {
          setCategories(catsRes.value);
          writeMetaCache(`${cachePrefix}categories`, catsRes.value);
        }
        if (srcsRes.status === "fulfilled") {
          setIncomeSources(srcsRes.value);
          writeMetaCache(`${cachePrefix}incomeSources`, srcsRes.value);
        }
        if (pmsRes.status === "fulfilled") {
          setPaymentMethods(pmsRes.value);
          writeMetaCache(`${cachePrefix}paymentMethods`, pmsRes.value);
        }

        if (
          catsRes.status === "rejected" &&
          srcsRes.status === "rejected" &&
          pmsRes.status === "rejected"
        ) {
          toast.error("Could not load categories and accounts. Retrying when you open a form.", {
            id: "meta-load-err",
          });
        }
      } finally {
        setMetadataLoading(false);
        metadataInFlight.current = null;
      }
    })();

    metadataInFlight.current = promise;
    return promise;
  }, [userId, cachePrefix]);

  // Fetch only after authentication, and again whenever a different account
  // signs in. This makes the database—not a phone's localStorage—the source
  // of every visible record.
  useEffect(() => {
    if (!userId) return;
    const load = async () => {
      await Promise.all([fetchTransactions(), fetchAllMetadata()]);
    };
    void load();

  }, [userId, fetchTransactions, fetchAllMetadata]);

  // ─── WRITE: Optimistic update + API persist ───

  const addTransaction = useCallback(async (data: NewTransaction): Promise<Transaction> => {
    try {
      const res = await apiClient.post("/transactions/", data);
      const saved: Transaction = { ...data, ...res.data, id: res.data.id };
      generation.current++;
      setTransactions((prev) => [saved, ...prev]);
      void fetchAllMetadata();
      toast.success("Transaction saved!");
      return saved;
    } catch (err) {
      console.error("[API] Failed to save transaction:");
      toast.error("Could not save transaction to the cloud. Please try again.");
      throw err;
    }
  }, [fetchAllMetadata]);

  const updateTransaction = useCallback(async (id: string, data: Partial<NewTransaction>) => {
    try {
      const updated = await apiClient.put(`/transactions/${id}/`, data);
      generation.current++;
      setTransactions((prev) => prev.map((t) => (t.id === id ? { ...t, ...data, ...updated.data } : t)));
      toast.success("Transaction updated!");
    } catch (err) {
      console.error("[API] Failed to update transaction:");
      toast.error("Could not update transaction in the cloud.");
      throw err;
    }
  }, []);

  const deleteTransaction = useCallback(async (id: string) => {
    try {
      await apiClient.delete(`/transactions/${id}/`);
      generation.current++;
      setTransactions((prev) => prev.filter((t) => t.id !== id));
      toast.success("Transaction deleted!");
    } catch (err) {
      console.error("[API] Failed to delete transaction:");
      toast.error("Could not delete transaction from the cloud.");
      throw err;
    }
  }, []);

  const duplicateTransaction = useCallback(async (tx: Transaction): Promise<Transaction> => {
    try {
      const res = await apiClient.post(`/transactions/${tx.id}/duplicate/`);
      const dupe: Transaction = { ...tx, ...res.data, id: res.data.id, title: `${tx.title} (Copy)`, date: format(new Date(), "yyyy-MM-dd"), time: format(new Date(), "HH:mm") };
      generation.current++;
      setTransactions((prev) => [dupe, ...prev]);
      toast.success("Transaction duplicated!");
      return dupe;
    } catch (err) {
      console.error("[API] Failed to duplicate transaction:");
      toast.error("Could not duplicate transaction in the cloud.");
      throw err;
    }
  }, []);

  // ─── CATEGORY CRUD ───

  const saveCategory = useCallback(async (data: Omit<Category, "id">, existing: Category | null) => {
    if (existing) {
      try {
        const res = await apiClient.put(`/categories/${existing.id}/`, data);
        setCategories((prev) => {
          const next = prev.map((c) => (c.id === existing.id ? { ...c, ...data, ...res.data } : c));
          if (cachePrefix) writeMetaCache(`${cachePrefix}categories`, next);
          return next;
        });
        toast.success("Category updated!");
      } catch (err) {
        console.error("[API] Failed to update category:");
        toast.error("Could not update category in the cloud.");
        throw err;
      }
    } else {
      try {
        const res = await apiClient.post("/categories/", data);
        const newCat: Category = { ...data, ...res.data, id: res.data.id };
        setCategories((prev) => {
          const next = [...prev, newCat];
          if (cachePrefix) writeMetaCache(`${cachePrefix}categories`, next);
          return next;
        });
        toast.success("Category created!");
      } catch (err) {
        console.error("[API] Failed to create category:");
        toast.error("Could not create category in the cloud.");
        throw err;
      }
    }
  }, [cachePrefix]);

  const deleteCategory = useCallback(async (id: string) => {
    try {
      await apiClient.delete(`/categories/${id}/`);
      setCategories((prev) => {
        const next = prev.filter((c) => c.id !== id);
        if (cachePrefix) writeMetaCache(`${cachePrefix}categories`, next);
        return next;
      });
      toast.success("Category deleted!");
    } catch (err) {
      console.error("[API] Failed to delete category:");
      toast.error("Could not delete category from the cloud.");
      throw err;
    }
  }, [cachePrefix]);

  // ─── INCOME SOURCE CRUD ───

  const saveIncomeSource = useCallback(async (data: Omit<IncomeSource, "id">, existing: IncomeSource | null) => {
    if (existing) {
      try {
        const res = await apiClient.put(`/income-sources/${existing.id}/`, data);
        setIncomeSources((prev) => {
          const next = prev.map((s) => (s.id === existing.id ? { ...s, ...data, ...res.data } : s));
          if (cachePrefix) writeMetaCache(`${cachePrefix}incomeSources`, next);
          return next;
        });
        toast.success("Income source updated!");
      } catch (err) {
        console.error("[API] Failed to update income source:");
        toast.error("Could not update income source in the cloud.");
        throw err;
      }
    } else {
      try {
        const res = await apiClient.post("/income-sources/", data);
        const newSrc: IncomeSource = { ...data, ...res.data, id: res.data.id };
        setIncomeSources((prev) => {
          const next = [...prev, newSrc];
          if (cachePrefix) writeMetaCache(`${cachePrefix}incomeSources`, next);
          return next;
        });
        toast.success("Income source created!");
      } catch (err) {
        console.error("[API] Failed to create income source:");
        toast.error("Could not create income source in the cloud.");
        throw err;
      }
    }
  }, [cachePrefix]);

  const deleteIncomeSource = useCallback(async (id: string) => {
    try {
      await apiClient.delete(`/income-sources/${id}/`);
      setIncomeSources((prev) => {
        const next = prev.filter((s) => s.id !== id);
        if (cachePrefix) writeMetaCache(`${cachePrefix}incomeSources`, next);
        return next;
      });
      toast.success("Income source deleted!");
    } catch (err) {
      console.error("[API] Failed to delete income source:");
      toast.error("Could not delete income source from the cloud.");
      throw err;
    }
  }, [cachePrefix]);

  // ─── PAYMENT METHOD CRUD ───

  const savePaymentMethod = useCallback(async (data: Omit<PaymentMethod, "id">, existing: PaymentMethod | null) => {
    if (existing) {
      try {
        const res = await apiClient.put(`/payment-methods/${existing.id}/`, data);
        setPaymentMethods((prev) => {
          const next = prev.map((p) => (p.id === existing.id ? { ...p, ...data, ...res.data } : p));
          if (cachePrefix) writeMetaCache(`${cachePrefix}paymentMethods`, next);
          return next;
        });
        toast.success("Payment method updated!");
      } catch (err) {
        console.error("[API] Failed to update payment method:");
        toast.error("Could not update payment method in the cloud.");
        throw err;
      }
    } else {
      try {
        const res = await apiClient.post("/payment-methods/", data);
        const newPm: PaymentMethod = { ...data, ...res.data, id: res.data.id };
        setPaymentMethods((prev) => {
          const next = [...prev, newPm];
          if (cachePrefix) writeMetaCache(`${cachePrefix}paymentMethods`, next);
          return next;
        });
        toast.success("Payment method created!");
      } catch (err) {
        console.error("[API] Failed to create payment method:");
        toast.error("Could not create payment method in the cloud.");
        throw err;
      }
    }
  }, [cachePrefix]);

  const deletePaymentMethod = useCallback(async (id: string) => {
    try {
      await apiClient.delete(`/payment-methods/${id}/`);
      setPaymentMethods((prev) => {
        const next = prev.filter((p) => p.id !== id);
        if (cachePrefix) writeMetaCache(`${cachePrefix}paymentMethods`, next);
        return next;
      });
      toast.success("Payment method deleted!");
    } catch (err) {
      console.error("[API] Failed to delete payment method:");
      toast.error("Could not delete payment method from the cloud.");
      throw err;
    }
  }, [cachePrefix]);

  return {
    transactions,
    categories,
    incomeSources,
    paymentMethods,
    loading,
    metadataLoading,
    fetchTransactions,
    fetchAllMetadata,
    addTransaction,
    updateTransaction,
    deleteTransaction,
    duplicateTransaction,
    saveCategory,
    deleteCategory,
    saveIncomeSource,
    deleteIncomeSource,
    savePaymentMethod,
    deletePaymentMethod,
  };
}
