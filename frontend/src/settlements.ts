import { parseAmount } from "./money.ts";

export type SettlementParty = {
  user_id: string;
  participant_id: string;
  display_name: string;
};

export type TransferGrosze = {
  from_participant_id: string;
  to_participant_id: string;
  amount_minor: string;
};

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

export const SAME_PERSON_MESSAGE =
  "Płatnik i odbiorca muszą być różnymi osobami.";

/** First proposed transfer whose both sides have accounts, otherwise the actor. */
export function defaultSettlementParties(
  transfers: readonly TransferGrosze[],
  members: readonly SettlementParty[],
  actorUserId: string,
): { payerUserId: string; receiverUserId: string } {
  for (const transfer of transfers) {
    const payer = memberByParticipant(members, transfer.from_participant_id);
    const receiver = memberByParticipant(members, transfer.to_participant_id);
    if (payer && receiver && payer.user_id !== receiver.user_id) {
      return { payerUserId: payer.user_id, receiverUserId: receiver.user_id };
    }
  }
  const other = members.find((member) => member.user_id !== actorUserId);
  return {
    payerUserId: actorUserId,
    receiverUserId: other?.user_id ?? "",
  };
}

export function settlementPartyError(
  actorUserId: string,
  actorIsOwner: boolean,
  payerUserId: string,
  receiverUserId: string,
): string | null {
  if (!payerUserId || !receiverUserId) return "Wybierz płatnika i odbiorcę.";
  if (payerUserId === receiverUserId) return SAME_PERSON_MESSAGE;
  if (
    !canManageSettlement(actorUserId, actorIsOwner, payerUserId, receiverUserId)
  ) {
    return "Spłatę może zapisać płatnik, odbiorca albo właściciel grupy.";
  }
  return null;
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

export function canManageSettlement(
  actorUserId: string,
  actorIsOwner: boolean,
  payerUserId: string,
  receiverUserId: string,
): boolean {
  if (payerUserId === receiverUserId) return false;
  return (
    actorIsOwner ||
    actorUserId === payerUserId ||
    actorUserId === receiverUserId
  );
}

export function memberByUser<T extends SettlementParty>(
  members: readonly T[],
  userId: string,
): T | undefined {
  return members.find((member) => member.user_id === userId);
}

export function memberByParticipant<T extends SettlementParty>(
  members: readonly T[],
  participantId: string,
): T | undefined {
  return members.find((member) => member.participant_id === participantId);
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
  fromUserId: string | null,
  toUserId: string | null,
): string | null {
  if (!fromUserId || !toUserId) {
    return "Zapis spłaty dotyczy osób, które mają konto w grupie.";
  }
  if (!canManageSettlement(actorUserId, actorIsOwner, fromUserId, toUserId)) {
    return "Tę spłatę może zapisać płatnik, odbiorca albo właściciel grupy.";
  }
  return null;
}
