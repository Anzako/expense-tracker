import { equalAmounts } from "./money.ts";

/** Keep a person's assignment when a new read has the same item name. */
export function keptAssignees(
  previous: readonly { name: string; assignees?: string[] }[],
  name: string,
): string[] | undefined {
  return previous.find((row) => row.name.trim() === name.trim())?.assignees;
}

/**
 * Per-person grosze for a receipt split by item.
 *
 * Each item is divided equally among the people assigned to it. Those people
 * are ordered by their place in `participantIds` (the expense allocation
 * order). The first `amount % n` people each receive one extra grosz.
 *
 * `expenseTotal - sum(itemAmounts)` is then shared in proportion to each
 * person's item total, using the largest-remainder method. Extra grosze go
 * to the largest fractional parts. A tie goes to the earlier person. Someone
 * with no item total receives none of that difference.
 *
 * The result is integer grosze and sums to `expenseTotal`.
 */
export function itemSplitShares(
  itemAmounts: readonly number[],
  assignees: readonly (readonly string[])[],
  participantIds: readonly string[],
  expenseTotal: number,
): number[] {
  if (participantIds.length < 1) {
    throw new Error("Podział wymaga co najmniej jednej osoby.");
  }
  if (!Number.isSafeInteger(expenseTotal) || expenseTotal <= 0) {
    throw new Error("Kwota wydatku musi być większa od zera.");
  }
  if (!itemAmounts.length || assignees.length !== itemAmounts.length) {
    throw new Error("Liczba przypisań musi odpowiadać liczbie pozycji.");
  }
  const indexOf = new Map(participantIds.map((id, index) => [id, index]));
  const totals = participantIds.map(() => 0n);
  let itemSum = 0n;
  itemAmounts.forEach((amount, itemIndex) => {
    if (!Number.isSafeInteger(amount) || amount < 0) {
      throw new Error("Kwota pozycji nie może być ujemna.");
    }
    itemSum += BigInt(amount);
    const people = [...new Set(assignees[itemIndex] ?? [])]
      .flatMap((id) => {
        const index = indexOf.get(id);
        return index === undefined ? [] : [index];
      })
      .sort((left, right) => left - right);
    if (people.length === 0) {
      throw new Error(
        "Każda pozycja musi być przypisana co najmniej jednej osobie.",
      );
    }
    const parts = equalAmounts(amount, people.length);
    people.forEach((person, partIndex) => {
      totals[person] += BigInt(parts[partIndex]);
    });
  });
  if (itemSum === 0n) {
    throw new Error(
      "Suma pozycji wynosi zero, więc nie można rozdzielić kwoty wydatku.",
    );
  }
  const adjustments = proportionalShares(
    BigInt(expenseTotal) - itemSum,
    totals,
  );
  return totals.map((total, index) => {
    const share = total + adjustments[index];
    if (share < 0n || share > BigInt(Number.MAX_SAFE_INTEGER)) {
      throw new Error(
        "Nie udało się rozdzielić kwoty wydatku na całkowite grosze.",
      );
    }
    return Number(share);
  });
}

/** Split a non-negative amount in proportion to weights. The shares sum to it. */
export function largestRemainderShares(
  total: number,
  weights: readonly number[],
): number[] {
  if (!Number.isSafeInteger(total) || total < 0) {
    throw new Error("Kwota musi być nieujemną całkowitą liczbą groszy.");
  }
  if (weights.some((weight) => !Number.isSafeInteger(weight) || weight < 0)) {
    throw new Error("Kwota pozycji nie może być ujemna.");
  }
  return proportionalShares(
    BigInt(total),
    weights.map((weight) => BigInt(weight)),
  ).map((share) => Number(share));
}

function proportionalShares(total: bigint, weights: bigint[]): bigint[] {
  if (total === 0n) return weights.map(() => 0n);
  const weightSum = weights.reduce((sum, weight) => sum + weight, 0n);
  if (weightSum <= 0n) {
    throw new Error(
      "Suma pozycji wynosi zero, więc nie można rozdzielić kwoty wydatku.",
    );
  }
  const sign = total > 0n ? 1n : -1n;
  const magnitude = total < 0n ? -total : total;
  const bases = weights.map((weight) => (magnitude * weight) / weightSum);
  const remainders = weights.map((weight, index) => ({
    remainder: (magnitude * weight) % weightSum,
    index,
  }));
  let leftover = magnitude - bases.reduce((sum, base) => sum + base, 0n);
  remainders.sort((left, right) => {
    if (left.remainder === right.remainder) return left.index - right.index;
    return left.remainder > right.remainder ? -1 : 1;
  });
  let cursor = 0;
  while (leftover > 0n) {
    bases[remainders[cursor].index] += 1n;
    leftover -= 1n;
    cursor += 1;
  }
  return bases.map((base) => base * sign);
}
