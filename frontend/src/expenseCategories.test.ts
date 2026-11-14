import assert from "node:assert/strict";
import test from "node:test";
import { expenseCategoryAmounts } from "./expenseCategories.ts";

test("attributes a single receipt to its items and ignores its fallback category", () => {
  const receipt = {
    amount: 4500,
    category: "Pozostałe",
    items: [
      {
        name: "Mięso mielone",
        category: "Zakupy spożywcze",
        amount_minor: 2500,
      },
      {
        name: "Antyperspirant",
        category: "Higiena i kosmetyki",
        amount_minor: 2000,
      },
    ],
  };
  const parts = expenseCategoryAmounts(receipt);
  assert.deepEqual(
    parts.map(({ category, amount_minor }) => [category, amount_minor]),
    [
      ["Zakupy spożywcze", 2500],
      ["Higiena i kosmetyki", 2000],
    ],
  );
  assert.equal(
    parts.reduce((sum, part) => sum + part.amount_minor, 0),
    4500,
  );
  assert.deepEqual(expenseCategoryAmounts({ ...receipt, items: [] }), [
    { category: "Pozostałe", amount_minor: 4500 },
  ]);
});

test("fits category slices to the expense when items and the total differ", () => {
  const parts = expenseCategoryAmounts({
    amount: 250,
    category: "Pozostałe",
    items: [
      { name: "Chleb", category: "Zakupy spożywcze", amount_minor: 100 },
      { name: "Mleko", category: "Zakupy spożywcze", amount_minor: 200 },
    ],
  });
  assert.deepEqual(parts, [
    { category: "Zakupy spożywcze", amount_minor: 250 },
  ]);
  const split = expenseCategoryAmounts({
    amount: 250,
    category: "Pozostałe",
    items: [
      { name: "Chleb", category: "Zakupy spożywcze", amount_minor: 200 },
      { name: "Mydło", category: "Higiena i kosmetyki", amount_minor: 100 },
    ],
  });
  assert.deepEqual(
    split.map(({ category, amount_minor }) => [category, amount_minor]),
    [
      ["Zakupy spożywcze", 167],
      ["Higiena i kosmetyki", 83],
    ],
  );
  assert.equal(
    split.reduce((sum, part) => sum + part.amount_minor, 0),
    250,
  );
});
