import assert from "node:assert/strict";
import test from "node:test";

test("formats large balance totals without rounding grosze", () => {
  assert.equal(formatMoney(9_007_199_254_740_993n), "90 071 992 547 409,93 zł");
});
import {
  equalAmounts,
  formatMoney,
  minorToInput,
  parseAmount,
} from "./money.ts";

test("parses decimal amounts exactly into integer minor units", () => {
  assert.equal(parseAmount("0,01"), 1);
  assert.equal(parseAmount("12.30"), 1230);
  assert.equal(parseAmount(" 42,9 "), 4290);
  assert.equal(parseAmount("100"), 10000);
  assert.equal(parseAmount("0,10") + parseAmount("0,20"), 30);
  assert.equal(parseAmount("999999999,99"), 99_999_999_999);
});

test("rejects invalid, negative, zero and overly precise amounts", () => {
  for (const value of [
    "",
    "0",
    "0,00",
    "-1",
    "1.001",
    "1e3",
    "NaN",
    "1,2,3",
    "1000000000",
  ]) {
    assert.throws(() => parseAmount(value));
  }
});

test("formats grosze back into the amount field", () => {
  assert.equal(minorToInput(1), "0,01");
  assert.equal(minorToInput(100), "1,00");
  assert.equal(minorToInput(1234), "12,34");
  assert.throws(() => minorToInput(0));
  assert.throws(() => minorToInput(1.5));
});

test("formats the largest allowed amount in full", () => {
  assert.equal(formatMoney(99_999_999_999), "999 999 999,99 zł");
  assert.equal(formatMoney(450_000 - 99_999_999_999), "−999 995 499,99 zł");
});

test("formats integer amounts without decimal money calculations", () => {
  assert.equal(formatMoney(1), "0,01 zł");
  assert.equal(formatMoney(12345), "123,45 zł");
  assert.equal(formatMoney(-30), "−0,30 zł");
  assert.throws(() => formatMoney(1.5));
});

test("equal shares allocate extra grosze in order and preserve the total", () => {
  assert.deepEqual(equalAmounts(100, 3), [34, 33, 33]);
  assert.deepEqual(equalAmounts(2, 4), [1, 1, 0, 0]);
  assert.deepEqual(equalAmounts(30, 3), [10, 10, 10]);
  const total = 99_999_999_999;
  const shares = equalAmounts(total, 2);
  assert.deepEqual(shares, [50_000_000_000, 49_999_999_999]);
  assert.equal(
    shares.reduce((sum, share) => sum + share, 0),
    total,
  );
});
