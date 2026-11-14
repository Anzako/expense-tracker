import type { ReceiptItem } from "./api.ts";
import { largestRemainderShares } from "./itemSplit.ts";

export function expenseCategoryAmounts(expense: {
  items: ReceiptItem[];
  amount: number;
  category: string;
}) {
  if (!expense.items.length) {
    return [{ category: expense.category, amount_minor: expense.amount }];
  }
  const totals = new Map<string, number>();
  for (const item of expense.items) {
    totals.set(
      item.category,
      (totals.get(item.category) ?? 0) + item.amount_minor,
    );
  }
  const names = [...totals.keys()];
  const weights = names.map((name) => totals.get(name) ?? 0);
  const itemSum = weights.reduce((sum, weight) => sum + weight, 0);
  if (itemSum === expense.amount) {
    return names.map((category, index) => ({
      category,
      amount_minor: weights[index],
    }));
  }
  if (itemSum <= 0) {
    return [{ category: expense.category, amount_minor: expense.amount }];
  }
  const shares = largestRemainderShares(expense.amount, weights);
  return names.map((category, index) => ({
    category,
    amount_minor: shares[index],
  }));
}
