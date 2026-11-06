import assert from "node:assert/strict";
import test from "node:test";
import { receiptItems, receiptSuggestions } from "./receiptText.ts";

test("categorizes product lines and leaves unfamiliar names for review", () => {
  assert.deepEqual(
    receiptItems(
      "Sklep 12,34\nPARAGON FISKALNY\nMięso mielone 1 x 25,00 25,00 A\nAntyperspirant 20.00 B\nProdukt XYZ 0,00 C\nSUMA PLN 45,00\nGOTÓWKA 50,00",
    ),
    [
      {
        name: "Mięso mielone",
        amount_minor: 2500,
        category: "Zakupy spożywcze",
      },
      {
        name: "Antyperspirant",
        amount_minor: 2000,
        category: "Higiena i kosmetyki",
      },
      { name: "Produkt XYZ", amount_minor: 0, category: "" },
    ],
  );
});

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
