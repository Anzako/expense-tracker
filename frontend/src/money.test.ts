import assert from "node:assert/strict";
import test from "node:test";
import { formatMoney, parseAmount } from "./money.ts";

test("parses decimal amounts exactly into integer minor units", () => {
  assert.equal(parseAmount("0,01"), 1);
  assert.equal(parseAmount("12.30"), 1230);
  assert.equal(parseAmount(" 42,9 "), 4290);
  assert.equal(parseAmount("100"), 10000);
  assert.equal(parseAmount("0,10") + parseAmount("0,20"), 30);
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

test("formats integer amounts without decimal money calculations", () => {
  assert.equal(formatMoney(1), "0,01 zł");
  assert.equal(formatMoney(12345), "123,45 zł");
  assert.equal(formatMoney(-30), "−0,30 zł");
  assert.throws(() => formatMoney(1.5));
});
