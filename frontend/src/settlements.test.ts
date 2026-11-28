import assert from "node:assert/strict";
import test from "node:test";
import {
  DEBT_PERMISSION_MESSAGE,
  NO_ACCOUNT_MESSAGE,
  RETIRED_PARTY_MESSAGE,
  SAME_PERSON_MESSAGE,
  SETTLEMENT_PERMISSION_MESSAGE,
  beginSubmit,
  canceledMark,
  defaultEntryParties,
  endSubmit,
  entryAmountProblem,
  entryKindLabel,
  entryPartyError,
  formatSettlementDate,
  fullTransferAmount,
  owedMinor,
  partyLabels,
  permissionMessage,
  settlementAmountMinor,
  todayIso,
  transferPayBlocker,
} from "./settlements.ts";
import type { EntryParty } from "./settlements.ts";

const antek: EntryParty = {
  user_id: "antek",
  participant_id: "p-antek",
  display_name: "Antek",
};
const ala: EntryParty = {
  user_id: "ala",
  participant_id: "p-ala",
  display_name: "Ala",
};
const ola: EntryParty = {
  user_id: "ola",
  participant_id: "p-ola",
  display_name: "Ola",
};
const guest: EntryParty = {
  user_id: null,
  participant_id: "guest",
  display_name: "Gość",
};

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

test("a debt ignores the proposed transfer cap and a settlement does not", () => {
  assert.equal(entryAmountProblem("debt", 500n, 0n), "ok");
  assert.equal(entryAmountProblem("debt", 1n, 70n), "ok");
  assert.equal(entryAmountProblem("settlement", 70n, 70n), "ok");
  assert.equal(entryAmountProblem("settlement", 71n, 70n), "over");
  assert.equal(entryAmountProblem("settlement", 1n, 0n), "none");
});

test("labels name a debt and a settlement without a category", () => {
  assert.equal(entryKindLabel("debt"), "Dług");
  assert.equal(entryKindLabel("settlement"), "Spłata");
  assert.equal(canceledMark("debt"), "Anulowany");
  assert.equal(canceledMark("settlement"), "Anulowana");
  assert.deepEqual(partyLabels("debt"), {
    from: "Kto jest winien",
    to: "Komu",
  });
  assert.deepEqual(partyLabels("settlement"), {
    from: "Płatnik",
    to: "Odbiorca",
  });
});

test("two accounts: payer, receiver and owner may record either kind", () => {
  assert.equal(
    permissionMessage("ala", false, "ala", "bartek", "settlement"),
    null,
  );
  assert.equal(
    permissionMessage("bartek", false, "ala", "bartek", "debt"),
    null,
  );
  assert.equal(permissionMessage("owner", true, "ala", "bartek", "debt"), null);
  assert.equal(
    permissionMessage("ola", false, "ala", "bartek", "settlement"),
    SETTLEMENT_PERMISSION_MESSAGE,
  );
  assert.equal(
    permissionMessage("ola", false, "ala", "bartek", "debt"),
    DEBT_PERMISSION_MESSAGE,
  );
});

test("a side without an account is managed by the account side or the owner", () => {
  assert.equal(permissionMessage("ala", false, null, "ala", "debt"), null);
  assert.equal(
    permissionMessage("owner", true, null, "ala", "settlement"),
    null,
  );
  assert.equal(
    permissionMessage("ola", false, null, "ala", "debt"),
    NO_ACCOUNT_MESSAGE,
  );
  assert.equal(
    permissionMessage("ola", false, null, null, "settlement"),
    NO_ACCOUNT_MESSAGE,
  );
  assert.equal(permissionMessage("owner", true, null, null, "debt"), null);
});

test("marking a transfer paid allows a person without an account", () => {
  assert.equal(transferPayBlocker("ala", false, ala, antek), null);
  assert.equal(
    transferPayBlocker("ola", false, ala, antek),
    SETTLEMENT_PERMISSION_MESSAGE,
  );
  assert.equal(transferPayBlocker("antek", false, guest, antek), null);
  assert.equal(transferPayBlocker("owner", true, guest, antek), null);
  assert.equal(
    transferPayBlocker("ola", false, guest, antek),
    NO_ACCOUNT_MESSAGE,
  );
  assert.equal(
    transferPayBlocker("owner", true, undefined, antek),
    RETIRED_PARTY_MESSAGE,
  );
});

test("the form defaults to the first active proposed transfer", () => {
  const members = [antek, ala, ola];
  assert.deepEqual(
    defaultEntryParties(
      [
        {
          from_participant_id: "p-ala",
          to_participant_id: "p-antek",
          amount_minor: "500",
        },
      ],
      members,
      "antek",
    ),
    { fromParticipantId: "p-ala", toParticipantId: "p-antek" },
  );
  assert.deepEqual(
    defaultEntryParties(
      [
        {
          from_participant_id: "retired",
          to_participant_id: "p-antek",
          amount_minor: "100",
        },
        {
          from_participant_id: "p-ola",
          to_participant_id: "p-antek",
          amount_minor: "200",
        },
      ],
      members,
      "antek",
    ),
    { fromParticipantId: "p-ola", toParticipantId: "p-antek" },
  );
  assert.deepEqual(
    defaultEntryParties(
      [
        {
          from_participant_id: "guest",
          to_participant_id: "p-antek",
          amount_minor: "100",
        },
      ],
      [guest, ...members],
      "antek",
    ),
    { fromParticipantId: "guest", toParticipantId: "p-antek" },
  );
  assert.deepEqual(defaultEntryParties([], members, "antek"), {
    fromParticipantId: "p-antek",
    toParticipantId: "p-ala",
  });
});

test("the same person is not described as a permission error", () => {
  assert.equal(
    entryPartyError("antek", true, "p-ala", "p-ala", "ala", "ala", "debt"),
    SAME_PERSON_MESSAGE,
  );
  assert.equal(
    entryPartyError(
      "ola",
      false,
      "p-ala",
      "p-bartek",
      "ala",
      "bartek",
      "settlement",
    ),
    SETTLEMENT_PERMISSION_MESSAGE,
  );
  assert.equal(
    entryPartyError("ala", false, "p-ala", "guest", "ala", null, "debt"),
    null,
  );
});

test("a second submit in the same turn does not start another request", () => {
  const guard = { current: false };
  assert.equal(beginSubmit(guard), true);
  assert.equal(beginSubmit(guard), false);
  assert.equal(guard.current, true);
  endSubmit(guard);
  assert.equal(beginSubmit(guard), true);
});

test("formats the settlement day from the calendar text", () => {
  assert.equal(formatSettlementDate("2026-11-07"), "07.11.2026");
  assert.equal(todayIso(new Date(2026, 10, 7)), "2026-11-07");
});
