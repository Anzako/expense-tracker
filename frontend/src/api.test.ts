import assert from "node:assert/strict";
import test from "node:test";
import { listExpenses } from "./api.ts";

test("lists expenses with and without receipt items", async (t) => {
  const item = {
    name: "Chleb",
    category: "Zakupy spożywcze",
    amount_minor: 549,
  };
  const legacyExpense = { id: "legacy", total_minor: 1250 };
  const expenseWithItems = {
    id: "with-items",
    total_minor: 549,
    items: [item],
  };
  t.mock.method(globalThis, "fetch", async () =>
    Response.json([legacyExpense, expenseWithItems]),
  );

  assert.deepEqual(await listExpenses("group", "2026-11"), [
    {
      ...legacyExpense,
      items: [],
      split_mode: "equal",
      item_assignments: [],
    },
    {
      ...expenseWithItems,
      split_mode: "equal",
      item_assignments: [],
    },
  ]);
});
