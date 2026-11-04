/** Participant names: trim, collapse whitespace, compare without letter case.

The same rules as the Python service: U+00A0 and U+202F are spaces, and
İ (U+0130) lowercases to i plus a combining dot.
*/

export type NamedPerson = {
  id: string;
  display_name: string;
};

const NBSP = "\u00a0";
const NNBSP = "\u202f";
const DOTTED_I = "\u0130";
const DOTTED_I_LOWER = "i\u0307";

export function normaliseParticipantName(name: string): string {
  return name
    .replaceAll(NBSP, " ")
    .replaceAll(NNBSP, " ")
    .trim()
    .replace(/\s+/g, " ");
}

export function participantNameKey(name: string): string {
  return normaliseParticipantName(name)
    .replaceAll(DOTTED_I, DOTTED_I_LOWER)
    .toLocaleLowerCase("pl");
}

export function findParticipantByName<T extends NamedPerson>(
  participants: readonly T[],
  name: string,
): T | undefined {
  const key = participantNameKey(name);
  if (!key) return undefined;
  return participants.find(
    (person) => participantNameKey(person.display_name) === key,
  );
}

export function activeNameTaken(
  participants: readonly NamedPerson[],
  name: string,
  exceptId?: string,
): boolean {
  const match = findParticipantByName(participants, name);
  return match !== undefined && match.id !== exceptId;
}

export type PayerChoice =
  { payer_participant_id: string } | { payer_name: string };

export type PayerField = {
  payerId: string | null;
  query: string;
};

/** Current display name of payerId. A retired payer keeps their own id. */
export function initialPayerField(
  participants: readonly NamedPerson[],
  expense: { payerId: string; payer: string } | null,
): PayerField {
  if (!expense) {
    const first = participants[0];
    return { payerId: first?.id ?? null, query: first?.display_name ?? "" };
  }
  const current = participants.find((person) => person.id === expense.payerId);
  if (current) return { payerId: current.id, query: current.display_name };
  return { payerId: expense.payerId, query: expense.payer };
}

/** Keep the selected person when the text still matches them. */
export function choosePayer(
  participants: readonly NamedPerson[],
  query: string,
  selectedId: string | null,
  selectedLabel?: string | null,
): PayerChoice {
  const selected = selectedId
    ? participants.find((person) => person.id === selectedId)
    : undefined;
  const label = selected?.display_name ?? selectedLabel ?? "";
  if (
    selectedId &&
    label &&
    participantNameKey(label) === participantNameKey(query)
  ) {
    return { payer_participant_id: selectedId };
  }
  const match = findParticipantByName(participants, query);
  if (match) return { payer_participant_id: match.id };
  const name = normaliseParticipantName(query);
  if (!name) throw new Error("Wskaż, kto zapłacił.");
  return { payer_name: name };
}
