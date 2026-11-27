import assert from "node:assert/strict";
import test from "node:test";
import {
  canManageSettlement,
  formatSettlementDate,
  fullTransferAmount,
  owedMinor,
  settlementAmountMinor,
  todayIso,
  transferPayBlocker,
} from "./settlements.ts";

test("parses złoty text into grosze without binary float", () => {
  assert.equal(settlementAmountMinor("12,99"), 1299);
  assert.equal(settlementAmountMinor("0,10"), 10);
  assert.equal(settlementAmountMinor("10,10"), 1010);
  assert.equal(settlementAmountMinor("1"), 100);
  assert.throws(() => settlementAmountMinor("12.999"));
  assert.throws(() => settlementAmountMinor("0"));
  assert.throws(() => settlementAmountMinor("1.005"));
});

test("reads a proposed transfer as exact grosze", () => {
  assert.equal(fullTransferAmount("51"), 51);
  assert.equal(fullTransferAmount("101"), 101);
  assert.throws(() => fullTransferAmount("50.5"));
  assert.throws(() => fullTransferAmount("1e2"));
  assert.throws(() => fullTransferAmount("-20"));
  assert.throws(() => fullTransferAmount("0"));
});

test("owed amount follows only the proposed direction", () => {
  const transfers = [
    {
      from_participant_id: "ala",
      to_participant_id: "ja",
      amount_minor: "50",
    },
    {
      from_participant_id: "ola",
      to_participant_id: "ja",
      amount_minor: "20",
    },
  ];
  assert.equal(owedMinor(transfers, "ala", "ja"), 50n);
  assert.equal(owedMinor(transfers, "ja", "ala"), 0n);
  assert.equal(owedMinor(transfers, "ala", "bartek"), 0n);
});

test("payer, receiver and owner may record a settlement", () => {
  assert.equal(canManageSettlement("ala", false, "ala", "bartek"), true);
  assert.equal(canManageSettlement("bartek", false, "ala", "bartek"), true);
  assert.equal(canManageSettlement("owner", true, "ala", "bartek"), true);
  assert.equal(canManageSettlement("ola", false, "ala", "bartek"), false);
  assert.equal(canManageSettlement("ala", true, "ala", "ala"), false);
});

test("a transfer can be marked paid only for members with accounts", () => {
  assert.equal(transferPayBlocker("ala", false, "ala", "bartek"), null);
  assert.equal(
    transferPayBlocker("ola", false, "ala", "bartek"),
    "Tę spłatę może zapisać płatnik, odbiorca albo właściciel grupy.",
  );
  assert.equal(
    transferPayBlocker("owner", true, null, "bartek"),
    "Zapis spłaty dotyczy osób, które mają konto w grupie.",
  );
});

test("formats the settlement day from the calendar text", () => {
  assert.equal(formatSettlementDate("2026-11-07"), "07.11.2026");
  assert.equal(todayIso(new Date(2026, 10, 7)), "2026-11-07");
});
