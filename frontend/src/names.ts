/** Participant names: trim, collapse whitespace, compare without letter case. */

export type NamedPerson = {
  id: string;
  display_name: string;
};

export function normaliseParticipantName(name: string): string {
  return name.trim().replace(/\s+/g, " ");
}

export function participantNameKey(name: string): string {
  return normaliseParticipantName(name).toLocaleLowerCase("pl");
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

/** Prefer the tapped person. A typed existing name selects that person. */
export function choosePayer(
  participants: readonly NamedPerson[],
  query: string,
  selectedId: string | null,
): PayerChoice {
  const selected = selectedId
    ? participants.find((person) => person.id === selectedId)
    : undefined;
  if (
    selected &&
    participantNameKey(selected.display_name) === participantNameKey(query)
  ) {
    return { payer_participant_id: selected.id };
  }
  const match = findParticipantByName(participants, query);
  if (match) return { payer_participant_id: match.id };
  const name = normaliseParticipantName(query);
  if (!name) throw new Error("Wskaż, kto zapłacił.");
  return { payer_name: name };
}
