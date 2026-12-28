import { subMonths, format } from "date-fns";

// ── Types ──────────────────────────────────────────────────────────────────

export type TransactionType = "income" | "expense" | "transfer";
export type TransactionStatus = "completed" | "pending" | "failed" | "cleared";

export type Category = {
  id: string;
  name: string;
  icon: string;
  color: string;
  type: TransactionType | "all";
  budget?: number;
  spent?: number;
};

export type PaymentMethod = {
  id: string;
  name: string;
  type: "bank" | "card" | "wallet" | "cash" | "upi";
  last4?: string;
  icon: string;
  balance?: number;
};

export type IncomeSource = {
  id: string;
  name: string;
  type: "salary" | "freelance" | "business" | "investment" | "other";
  icon: string;
  color: string;
  monthlyAvg: number;
};

export type Transaction = {
  id: string;
  type: TransactionType;
  title: string;
  amount: number;
  date: string;
  time: string;
  categoryId: string;
  paymentMethodId: string;
  sourceId?: string;
  notes?: string;
  status: TransactionStatus;
  tags?: string[];
};

export type Budget = {
  id: string;
  categoryId: string;
  period: "monthly" | "weekly" | "yearly";
  limit: number;
  spent: number;
  startDate: string;
  endDate: string;
};

export type AuditLog = {
  id: string;
  timestamp: string;
  action: string;
  entity: string;
  entityId: string;
  device: string;
  browser: string;
  os: string;
  ip: string;
  result: "success" | "failure" | "warning";
  userId: string;
};

export type Notification = {
  id: string;
  title: string;
  message: string;
  type: "info" | "success" | "warning" | "error";
  read: boolean;
  timestamp: string;
};

// Clean empty arrays — pure database persistence with 0 mock data
export const CATEGORIES: Category[] = [];
export const PAYMENT_METHODS: PaymentMethod[] = [];
export const INCOME_SOURCES: IncomeSource[] = [];
export const TRANSACTIONS: Transaction[] = [];
export const BUDGETS: Budget[] = [];
export const AUDIT_LOGS: AuditLog[] = [];
export const NOTIFICATIONS: Notification[] = [];

// Default clean user
export const MOCK_USER = {
  id: "user-default",
  name: "User",
  email: "",
  phone: "",
  avatar: "",
  currency: "INR",
  timezone: "Asia/Kolkata",
  language: "en",
  joinedAt: new Date().toISOString().slice(0, 10),
  devices: [],
};

// ── Dynamic Helper Functions ───────────────────────────────────────────────

export function getCategoryById(id: string): Category | undefined {
  return CATEGORIES.find((c) => c.id === id);
}

export function getPaymentMethodById(id: string): PaymentMethod | undefined {
  return PAYMENT_METHODS.find((p) => p.id === id);
}

export function getIncomeSourceById(id: string): IncomeSource | undefined {
  return INCOME_SOURCES.find((s) => s.id === id);
}

export function formatCurrency(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(amount);
}

export function netContribution(t: Transaction) {
  if (t.status !== "completed" || t.type === "transfer") return 0;
  return t.type === "income" ? t.amount : -t.amount;
}

export function calcSummary(txs: Transaction[] = []) {
  const cents = { income: 0, expense: 0, transfer: 0 };
  for (const t of txs) {
    if (t.status === "completed") cents[t.type] += Math.round(t.amount * 100);
  }
  return {
    income: cents.income / 100, expense: cents.expense / 100,
    transfer: cents.transfer / 100, balance: (cents.income - cents.expense) / 100,
  };
}

export function budgetSpent(budget: Budget, rows: Transaction[]) {
  return calcSummary(rows.filter(t => t.categoryId === budget.categoryId &&
    t.date.slice(0, 10) >= budget.startDate && t.date.slice(0, 10) <= budget.endDate)).expense;
}

export function trendLabel(current: number, previous: number) {
  if (!previous) return "No prior baseline";
  const pct = 100 * (current - previous) / previous;
  return (pct > 0 ? "+" : "") + pct.toFixed(1) + "% vs prior period";
}

export function getMonthlyData(months = 6, txs: Transaction[] = []) {
  const today = new Date();
  return Array.from({ length: months }, (_, i) => {
    const d = subMonths(today, months - 1 - i);
    const label = format(d, "MMM");
    const monthTxs = txs.filter((t) => {
      if (!t.date) return false;
      const parts = t.date.split("T")[0].split("-");
      if (parts.length === 3) {
        const y = Number(parts[0]);
        const m = Number(parts[1]) - 1;
        return m === d.getMonth() && y === d.getFullYear();
      }
      const td = new Date(t.date);
      return td.getMonth() === d.getMonth() && td.getFullYear() === d.getFullYear();
    });
    const { income, expense } = calcSummary(monthTxs);
    return { label, income, expense, net: income - expense };
  });
}

const VIBRANT_PALETTE = ["#3b82f6", "#10b981", "#f59e0b", "#ec4899", "#8b5cf6", "#06b6d4", "#f97316", "#14b8a6", "#6366f1"];

export function getCategoryExpenseData(txs: Transaction[] = [], categories: Category[] = []) {
  const expenseTxs = txs.filter((t) => t.status === "completed" && t.type === "expense");
  const map: Record<string, number> = {};
  for (const tx of expenseTxs) {
    if (tx.categoryId) {
      map[tx.categoryId] = (map[tx.categoryId] ?? 0) + tx.amount;
    }
  }
  const total = Object.values(map).reduce((s, v) => s + v, 0);
  return Object.entries(map)
    .map(([catId, amount], idx) => {
      const cat = categories.find((c) => c.id === catId) || getCategoryById(catId);
      const displayName = cat?.name || (catId.length > 20 ? "General Expense" : catId);
      const icon = cat?.icon || "📁";
      const color = cat?.color || VIBRANT_PALETTE[idx % VIBRANT_PALETTE.length];
      return {
        id: catId,
        name: displayName,
        icon,
        amount,
        pct: total > 0 ? Math.round((amount / total) * 100) : 0,
        color,
      };
    })
    .sort((a, b) => b.amount - a.amount)
    .slice(0, 6);
}

export function getCategoryIncomeData(txs: Transaction[] = [], categories: Category[] = []) {
  const incomeTxs = txs.filter((t) => t.status === "completed" && t.type === "income");
  const map: Record<string, number> = {};
  for (const tx of incomeTxs) {
    const key = tx.categoryId || tx.sourceId || "general_income";
    map[key] = (map[key] ?? 0) + tx.amount;
  }
  const total = Object.values(map).reduce((s, v) => s + v, 0);
  return Object.entries(map)
    .map(([catId, amount], idx) => {
      const cat = categories.find((c) => c.id === catId) || getCategoryById(catId);
      const displayName = cat?.name || (catId === "general_income" ? "General Income" : catId.length > 20 ? "Income Stream" : catId);
      const icon = cat?.icon || "💰";
      const color = cat?.color || VIBRANT_PALETTE[idx % VIBRANT_PALETTE.length];
      return {
        id: catId,
        name: displayName,
        icon,
        amount,
        pct: total > 0 ? Math.round((amount / total) * 100) : 0,
        color,
      };
    })
    .sort((a, b) => b.amount - a.amount)
    .slice(0, 6);
}
