import { describe, expect, it } from "vitest";
import { budgetSpent, calcSummary, netContribution, trendLabel, type Budget, type Transaction } from "./mock-data";

const budget: Budget = {
  id: "b", categoryId: "food", period: "monthly", limit: 150, spent: 999,
  startDate: "2026-12-01", endDate: "2026-12-31",
};
function entry(amount: number, overrides: Partial<Transaction> = {}): Transaction {
  return { id: "t", title: "Food", type: "expense", status: "completed", amount,
    date: "2026-12-15", time: "12:00", categoryId: "food", paymentMethodId: "m", ...overrides };
}

describe("FinanceOS financial definitions", () => {
  it("reconciles the seven-entry study and preserves zero", () => {
    const rows = [entry(80, { date: budget.startDate }), entry(20, { date: budget.endDate }),
      entry(1000, { type: "income" }), entry(40, { categoryId: "travel" }),
      entry(50, { date: "2026-11-30" }), entry(30, { status: "pending" }), entry(300, { type: "transfer" })];
    expect(budgetSpent(budget, rows)).toBe(100);
    expect(rows.reduce((sum, row) => sum + netContribution(row), 0)).toBe(810);
    rows[0].amount = 65;
    expect(budgetSpent(budget, rows)).toBe(85);
    expect(budgetSpent(budget, rows.slice(1))).toBe(20);
    expect(budgetSpent(budget, rows.slice(2))).toBe(0);
  });

  it("keeps decimal amounts and handles missing baselines", () => {
    expect(calcSummary([entry(0.1), entry(0.2)]).expense).toBe(0.3);
    expect(trendLabel(100, 0)).toBe("No prior baseline");
    expect(trendLabel(110, 100)).toBe("+10.0% vs prior period");
  });

  const states = ["completed", "pending", "cleared", "failed"] as const;
  for (const i of states) for (const e of states) for (const t of states) {
    it([i, e, t].join("/"), () => {
      const income = i === "completed" ? 1000 : 0;
      const expense = e === "completed" ? 80 : 0;
      expect(calcSummary([entry(1000, { type: "income", status: i }),
        entry(80, { status: e }), entry(300, { type: "transfer", status: t })]))
        .toEqual({ income, expense, transfer: t === "completed" ? 300 : 0, balance: income - expense });
    });
  }
});
