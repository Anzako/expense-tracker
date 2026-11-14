import assert from "node:assert/strict";
import test from "node:test";

import { itemSplitShares, keptAssignees } from "./itemSplit.ts";

const people = ["a", "b", "c"];

test("splits one item equally and gives extra grosze to earlier people", () => {
  const shares = itemSplitShares([100], [people], people, 100);
  assert.deepEqual(shares, [34, 33, 33]);
  assert.equal(
    shares.reduce((sum, share) => sum + share, 0),
    100,
  );
});

test("assigns a whole item to one person and zero to the others", () => {
  assert.deepEqual(
    itemSplitShares([2500], [["b"]], people, 2500),
    [0, 2500, 0],
  );
});

test("shares every item across the same people and keeps each remainder", () => {
  const shared = [people.slice(0, 2), people.slice(0, 2), people.slice(0, 2)];
  assert.deepEqual(
    itemSplitShares([1, 1, 1], shared, people.slice(0, 2), 3),
    [3, 0],
  );
});

test("subtracts a general discount in proportion to item totals", () => {
  // A: 100 alone + half of 200 = 200. B: half of 200 = 100.
  // Discount 50. Largest remainder gives B the extra grosz: 33 and 17.
  const shares = itemSplitShares(
    [100, 200],
    [["a"], ["a", "b"]],
    ["a", "b"],
    250,
  );
  assert.deepEqual(shares, [167, 83]);
  assert.equal(
    shares.reduce((sum, share) => sum + share, 0),
    250,
  );
});

test("adds an uncovered amount in proportion to item totals", () => {
  const shares = itemSplitShares(
    [100, 200],
    [["a"], ["a", "b"]],
    ["a", "b"],
    330,
  );
  assert.deepEqual(shares, [220, 110]);
});

test("gives a tied remainder grosz to the earlier person", () => {
  const shares = itemSplitShares([1, 1], [["a"], ["b"]], ["a", "b"], 3);
  assert.deepEqual(shares, [2, 1]);
});

test("splits a three-person discount and gives a tied grosz to the earlier person", () => {
  const shares = itemSplitShares(
    [100, 200, 100],
    [["a"], ["a", "b"], ["c"]],
    ["a", "b", "c"],
    350,
  );
  assert.deepEqual(shares, [175, 87, 88]);
  assert.equal(
    shares.reduce((sum, share) => sum + share, 0),
    350,
  );
});

test("gives none of a discount to a person who has no items", () => {
  assert.deepEqual(itemSplitShares([100], [["a"]], ["a", "b"], 90), [90, 0]);
});

test("keeps every share non-negative when a discount exceeds one person's items", () => {
  const shares = itemSplitShares([1, 100], [["a"], ["b"]], ["a", "b"], 1);
  assert.deepEqual(shares, [0, 1]);
  assert.equal(
    shares.reduce((sum, share) => sum + share, 0),
    1,
  );
});

test("keeps assignments when a new read repeats an item name", () => {
  const previous = [
    { name: "Chleb", assignees: ["ala"] },
    { name: " Mleko ", assignees: ["ala", "ja"] },
  ];
  assert.deepEqual(keptAssignees(previous, "Mleko"), ["ala", "ja"]);
  assert.equal(keptAssignees(previous, "Masło"), undefined);
});

test("rejects a zero item total when the expense still has a cost", () => {
  assert.throws(
    () => itemSplitShares([0, 0], [["a"], ["b"]], ["a", "b"], 100),
    /Suma pozycji wynosi zero/,
  );
});
