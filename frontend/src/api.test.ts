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
  t.mock.method(globalThis, "fetch", async (path: string) => {
    assert.equal(path, "/api/groups/group/expenses?month=2026-11");
    return Response.json([legacyExpense, expenseWithItems]);
  });

  const page = await listExpenses("group", { month: "2026-11" });
  assert.equal(page.totalCount, 2);
  assert.equal(page.totalMinor, 1799n);
  assert.deepEqual(page.expenses, [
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

test("sends optional year, trimmed search and offset and reads full totals", async (t) => {
  t.mock.method(globalThis, "fetch", async (path: string) => {
    assert.equal(
      path,
      "/api/groups/group/expenses?year=2024&q=Ola+%26+Marta&offset=200",
    );
    return Response.json([], {
      headers: { "X-Total-Count": "42", "X-Total-Minor": "9007199254740993" },
    });
  });
  assert.deepEqual(
    await listExpenses("group", {
      year: "2024",
      q: " Ola & Marta ",
      offset: 200,
    }),
    { expenses: [], totalCount: 42, totalMinor: 9007199254740993n },
  );
});

test("omits period and blank search for the full history", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () =>
    Response.json([]),
  );
  await listExpenses("group");
  await listExpenses("group", { q: "  " });
  await listExpenses("group", { q: " starszy " });
  assert.deepEqual(
    fetch.mock.calls.map(({ arguments: args }) => args[0]),
    [
      "/api/groups/group/expenses",
      "/api/groups/group/expenses",
      "/api/groups/group/expenses?q=starszy",
    ],
  );
});
