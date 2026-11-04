import assert from "node:assert/strict";
import test from "node:test";
import {
  budgetRemainingMinor,
  budgetSpentPercent,
  formatOptionalBudget,
  groupIndexAfterSwipe,
  parseOptionalBudget,
  selectedGroupId,
  swipeDirection,
} from "./groups.ts";

const groups = [{ id: "home" }, { id: "trip" }, { id: "personal" }];

test("swipe needs a mostly horizontal move past the threshold", () => {
  assert.equal(swipeDirection(-80, 10), "next");
  assert.equal(swipeDirection(80, -10), "previous");
  assert.equal(swipeDirection(-48, 0), "next");
  assert.equal(swipeDirection(-47, 0), null);
  assert.equal(swipeDirection(-80, 80), null);
  assert.equal(swipeDirection(-80, -90), null);
  assert.equal(swipeDirection(0, -120), null);
  assert.equal(swipeDirection(Number.NaN, 10), null);
});

test("swipe does not wrap past the first or last group", () => {
  assert.equal(groupIndexAfterSwipe(3, 0, "previous"), 0);
  assert.equal(groupIndexAfterSwipe(3, 0, "next"), 1);
  assert.equal(groupIndexAfterSwipe(3, 2, "next"), 2);
  assert.equal(groupIndexAfterSwipe(3, 1, "previous"), 0);
  assert.equal(groupIndexAfterSwipe(0, 0, "next"), 0);
});

test("selected group falls back to the first when storage is empty or stale", () => {
  assert.equal(selectedGroupId(groups, "trip"), "trip");
  assert.equal(selectedGroupId(groups, "missing"), "home");
  assert.equal(selectedGroupId(groups, null), "home");
  assert.equal(selectedGroupId(groups, ""), "home");
  assert.equal(selectedGroupId([], "home"), null);
});

test("optional budget parses złoty text into grosze and formats it back", () => {
  assert.equal(parseOptionalBudget(""), null);
  assert.equal(parseOptionalBudget("   "), null);
  assert.equal(parseOptionalBudget("12,50"), 1250);
  assert.equal(parseOptionalBudget("800"), 80000);
  assert.equal(formatOptionalBudget(null), "");
  assert.equal(formatOptionalBudget(1250), "12,50 zł");
  assert.equal(formatOptionalBudget(450000), "4 500,00 zł");
  assert.throws(() => parseOptionalBudget("0"));
  assert.throws(() => parseOptionalBudget("1.001"));
  assert.throws(() => parseOptionalBudget("12,345"));
});

test("budget bar uses integer grosze and hides nothing above the cap", () => {
  assert.equal(budgetSpentPercent(0, 10000), 0);
  assert.equal(budgetSpentPercent(5000, 10000), 50);
  assert.equal(budgetSpentPercent(1, 3), 33);
  assert.equal(budgetSpentPercent(15000, 10000), 100);
  assert.equal(budgetSpentPercent(-10, 10000), 0);
  assert.equal(budgetRemainingMinor(2500, 10000), 7500);
  assert.equal(budgetRemainingMinor(12000, 10000), -2000);
  assert.throws(() => budgetSpentPercent(1.5, 100));
  assert.throws(() => budgetSpentPercent(10, 0));
  assert.throws(() => budgetRemainingMinor(1.2, 100));
});
