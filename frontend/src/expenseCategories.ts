import type { ReceiptItem } from "./api.ts";

export function expenseCategoryAmounts(expense: {
  items: ReceiptItem[];
  amount: number;
  category: string;
}) {
  return expense.items.length
    ? expense.items
    : [{ category: expense.category, amount_minor: expense.amount }];
}
