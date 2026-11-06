import assert from "node:assert/strict";
import test from "node:test";
import { receiptSuggestions } from "./receiptText.ts";

test("reads the labeled total and a valid date without using tax or change", () => {
  assert.deepEqual(
    receiptSuggestions(
      "12.10.2026\nSUMA PTU 3,45\nSUMA PLN 81,09\nRESZTA 18,91",
    ),
    {
      totalMinor: 8109,
      date: "2026-10-12",
    },
  );
});

test("leaves ambiguous amounts and invalid dates for manual entry", () => {
  assert.deepEqual(
    receiptSuggestions("31.02.2026\nRAZEM 20,00\nDO ZAPŁATY 30,00"),
    {
      totalMinor: undefined,
      date: undefined,
    },
  );
  assert.equal(
    receiptSuggestions("Kawa 15,00\nGOTÓWKA 20,00").totalMinor,
    undefined,
  );
});
