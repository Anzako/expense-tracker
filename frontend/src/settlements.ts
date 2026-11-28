import { parseAmount } from "./money.ts";

export type EntryKind = "debt" | "settlement";

export type EntryParty = {
  user_id: string | null;
  participant_id: string;
  display_name: string;
};

export type TransferGrosze = {
  from_participant_id: string;
  to_participant_id: string;
  amount_minor: string;
};

export const SAME_PERSON_MESSAGE = "Strony wpisu muszą być różnymi osobami.";

export const NO_ACCOUNT_MESSAGE =
  "Wpis z osobą bez konta może zapisać albo anulować strona z kontem albo właściciel grupy.";

export const SETTLEMENT_PERMISSION_MESSAGE =
  "Spłatę może zapisać albo anulować tylko płatnik, odbiorca albo właściciel grupy.";

export const DEBT_PERMISSION_MESSAGE =
  "Dług może zapisać albo anulować tylko osoba winna, osoba, której jest winna, albo właściciel grupy.";

export const RETIRED_PARTY_MESSAGE =
  "Osoba wycofana nie może być stroną nowego wpisu.";

/** Local calendar day as YYYY-MM-DD, without UTC conversion. */
export function todayIso(now = new Date()): string {
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/** Show a stored calendar date. The value is not parsed through Date. */
export function formatSettlementDate(isoDate: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate);
  if (!match) return isoDate;
  return `${match[3]}.${match[2]}.${match[1]}`;
}

export function entryKindLabel(kind: EntryKind): "Dług" | "Spłata" {
  return kind === "debt" ? "Dług" : "Spłata";
}

/** A canceled debt is masculine; a canceled repayment stays feminine. */
export function canceledMark(kind: EntryKind): "Anulowany" | "Anulowana" {
  return kind === "debt" ? "Anulowany" : "Anulowana";
}

export function partyLabels(kind: EntryKind): { from: string; to: string } {
  if (kind === "debt") return { from: "Kto jest winien", to: "Komu" };
  return { from: "Płatnik", to: "Odbiorca" };
}

/** First proposed transfer whose both sides are still active, otherwise the actor. */
export function defaultEntryParties(
  transfers: readonly TransferGrosze[],
  participants: readonly EntryParty[],
  actorUserId: string,
): { fromParticipantId: string; toParticipantId: string } {
  for (const transfer of transfers) {
    const from = partyByParticipant(participants, transfer.from_participant_id);
    const to = partyByParticipant(participants, transfer.to_participant_id);
    if (from && to && from.participant_id !== to.participant_id) {
      return {
        fromParticipantId: from.participant_id,
        toParticipantId: to.participant_id,
      };
    }
  }
  const actor = participants.find((person) => person.user_id === actorUserId);
  const other = participants.find(
    (person) => person.participant_id !== actor?.participant_id,
  );
  return {
    fromParticipantId: actor?.participant_id ?? "",
    toParticipantId: other?.participant_id ?? "",
  };
}

export function permissionMessage(
  actorUserId: string,
  actorIsOwner: boolean,
  fromUserId: string | null,
  toUserId: string | null,
  kind: EntryKind,
): string | null {
  if (actorIsOwner) return null;
  const linked = [fromUserId, toUserId].filter((userId): userId is string =>
    Boolean(userId),
  );
  if (linked.includes(actorUserId)) return null;
  if (linked.length < 2) return NO_ACCOUNT_MESSAGE;
  return kind === "debt"
    ? DEBT_PERMISSION_MESSAGE
    : SETTLEMENT_PERMISSION_MESSAGE;
}

export function entryPartyError(
  actorUserId: string,
  actorIsOwner: boolean,
  fromParticipantId: string,
  toParticipantId: string,
  fromUserId: string | null,
  toUserId: string | null,
  kind: EntryKind,
): string | null {
  if (!fromParticipantId || !toParticipantId) return "Wybierz obie osoby.";
  if (fromParticipantId === toParticipantId) return SAME_PERSON_MESSAGE;
  return permissionMessage(
    actorUserId,
    actorIsOwner,
    fromUserId,
    toUserId,
    kind,
  );
}

/** True only for the first caller until `endSubmit`. */
export function beginSubmit(guard: { current: boolean }): boolean {
  if (guard.current) return false;
  guard.current = true;
  return true;
}

export function endSubmit(guard: { current: boolean }): void {
  guard.current = false;
}

export function partyByUser<T extends EntryParty>(
  parties: readonly T[],
  userId: string,
): T | undefined {
  return parties.find((party) => party.user_id === userId);
}

export function partyByParticipant<T extends EntryParty>(
  parties: readonly T[],
  participantId: string,
): T | undefined {
  return parties.find((party) => party.participant_id === participantId);
}

/** Grosze of the current proposed transfer from one person to another. */
export function owedMinor(
  transfers: readonly TransferGrosze[],
  fromParticipantId: string,
  toParticipantId: string,
): bigint {
  return transfers.reduce((sum, transfer) => {
    if (
      transfer.from_participant_id === fromParticipantId &&
      transfer.to_participant_id === toParticipantId
    ) {
      return sum + BigInt(transfer.amount_minor);
    }
    return sum;
  }, 0n);
}

export type AmountProblem = "ok" | "none" | "over";

/** Debts are not capped. A settlement cannot exceed the current proposal. */
export function entryAmountProblem(
  kind: EntryKind,
  amount: bigint,
  proposed: bigint,
): AmountProblem {
  if (kind === "debt") return "ok";
  if (amount <= proposed) return "ok";
  if (proposed <= 0n) return "none";
  return "over";
}

/** Złoty text to integer grosze. Parsing stays in decimal text, not binary float. */
export function settlementAmountMinor(input: string): number {
  return parseAmount(input);
}

/** Proposed-transfer grosze are already an integer string. */
export function fullTransferAmount(amountMinor: string): number {
  if (!/^\d+$/.test(amountMinor)) {
    throw new Error("Kwota przelewu nie jest liczbą groszy.");
  }
  const minor = BigInt(amountMinor);
  if (minor <= 0n) throw new Error("Kwota musi być większa od zera.");
  if (minor > BigInt(Number.MAX_SAFE_INTEGER)) {
    throw new Error("Kwota jest za duża.");
  }
  return Number(minor);
}

export function transferPayBlocker(
  actorUserId: string,
  actorIsOwner: boolean,
  from: EntryParty | undefined,
  to: EntryParty | undefined,
): string | null {
  if (!from || !to) return RETIRED_PARTY_MESSAGE;
  if (from.participant_id === to.participant_id) return SAME_PERSON_MESSAGE;
  return permissionMessage(
    actorUserId,
    actorIsOwner,
    from.user_id,
    to.user_id,
    "settlement",
  );
}
