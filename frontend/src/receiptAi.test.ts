import assert from "node:assert/strict";
import test from "node:test";
import { analyzeReceipt, type ReceiptAiDraft } from "./api.ts";
import {
  draftForForm,
  receiptFileError,
  shouldShrinkReceipt,
} from "./receiptAi.ts";

const draft = (overrides: Partial<ReceiptAiDraft> = {}): ReceiptAiDraft => ({
  title: "Biedronka",
  merchant: "Biedronka",
  purchase_date: "2026-11-07",
  total_minor: 1500,
  items: [
    {
      name: "Chleb",
      amount_minor: 1500,
      suggested_category: "Zakupy spożywcze",
    },
  ],
  warnings: [],
  ...overrides,
});

test("maps an AI draft onto integer grosze fields", () => {
  assert.deepEqual(draftForForm(draft()), {
    title: "Biedronka",
    totalMinor: 1500,
    date: "2026-11-07",
    category: "Zakupy spożywcze",
    items: [
      {
        name: "Chleb",
        amount_minor: 1500,
        category: "Zakupy spożywcze",
      },
    ],
    warnings: [],
  });
});

test("keeps a sum mismatch visible and does not invent a float amount", () => {
  const applied = draftForForm(
    draft({
      total_minor: 12.5 as unknown as number,
      warnings: ["Suma pozycji nie odpowiada sumie paragonu. Sprawdź kwoty."],
      items: [
        {
          name: "PARAGON FISKALNY",
          amount_minor: 1.5 as unknown as number,
          suggested_category: "Wymyślona",
        },
        {
          name: "Mleko",
          amount_minor: null,
          suggested_category: "zakupy spożywcze",
        },
      ],
    }),
  );
  assert.equal(applied.totalMinor, undefined);
  assert.equal(applied.items.length, 1);
  assert.equal(applied.items[0].name, "Mleko");
  assert.equal(applied.items[0].amount_minor, null);
  assert.equal(applied.items[0].category, "");
  assert.equal(applied.category, undefined);
  assert.ok(
    applied.warnings.some((warning) => warning.includes("Suma pozycji")),
  );
  assert.ok(applied.warnings.some((warning) => warning.includes("groszy")));
});

test("rejects an unusable receipt file and shrinks only oversized photos", () => {
  assert.equal(
    receiptFileError({ size: 0, type: "image/jpeg" }),
    "Wybierz poprawny obraz JPG, PNG lub WebP do 10 MB.",
  );
  assert.equal(receiptFileError({ size: 20, type: "image/png" }), null);
  assert.equal(
    shouldShrinkReceipt({ size: 10 * 1024 * 1024, type: "image/jpeg" }),
    false,
  );
  assert.equal(
    shouldShrinkReceipt({ size: 10 * 1024 * 1024 + 1, type: "image/jpeg" }),
    true,
  );
  assert.equal(
    shouldShrinkReceipt({ size: 12 * 1024 * 1024, type: "text/plain" }),
    false,
  );
});

test("analyzeReceipt posts multipart without a JSON content type", async (t) => {
  let seen: { url: string; init?: RequestInit } | undefined;
  t.mock.method(
    globalThis,
    "fetch",
    async (url: string, init?: RequestInit) => {
      seen = { url, init };
      return Response.json(draft());
    },
  );
  const file = new File([Uint8Array.from([1, 2, 3])], "paragon.jpg", {
    type: "image/jpeg",
  });
  const result = await analyzeReceipt("group-1", file);
  assert.equal(result.total_minor, 1500);
  assert.equal(seen?.url, "/api/groups/group-1/receipts/analyze");
  assert.equal(seen?.init?.method, "POST");
  assert.ok(seen?.init?.body instanceof FormData);
  const headers = new Headers(seen?.init?.headers);
  assert.equal(headers.get("X-CSRF-Protection"), "1");
  assert.equal(headers.get("Content-Type"), null);
});
