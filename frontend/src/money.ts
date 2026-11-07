/** Monetary values are always integer grosze; decimal input is parsed as text. */
export function parseAmount(input: string, allowZero = false): number {
  const match = /^(\d{1,9})(?:[,.](\d{1,2}))?$/.exec(input.trim());
  if (!match)
    throw new Error(
      "Wpisz kwotę, np. 42,90 (maksymalnie 2 miejsca po przecinku).",
    );
  const cents = (match[2] ?? "").padEnd(2, "0");
  const minor = BigInt(match[1]) * 100n + BigInt(cents);
  if (!allowZero && minor === 0n)
    throw new Error("Kwota musi być większa od zera.");
  if (minor > BigInt(Number.MAX_SAFE_INTEGER)) {
    throw new Error("Kwota jest za duża.");
  }
  return Number(minor);
}

/** Format grosze for the amount field, without floating-point division. */
export function minorToInput(amount: number, allowZero = false): string {
  if (!Number.isSafeInteger(amount) || (allowZero ? amount < 0 : amount <= 0)) {
    throw new Error("Kwota musi być dodatnią całkowitą liczbą groszy.");
  }
  const whole = BigInt(amount) / 100n;
  const cents = String(amount % 100).padStart(2, "0");
  return `${whole},${cents}`;
}

function groupThousands(value: bigint): string {
  return value.toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

export function formatMoney(amount: number | bigint): string {
  if (typeof amount === "number" && !Number.isSafeInteger(amount))
    throw new Error("Kwota musi być całkowitą liczbą groszy.");
  const minor = BigInt(amount);
  const absolute = minor < 0n ? -minor : minor;
  const whole = groupThousands(absolute / 100n);
  const cents = String(absolute % 100n).padStart(2, "0");
  return `${amount < 0 ? "−" : ""}${whole},${cents} zł`;
}

// BigInt division truncates exactly, including amounts with a remainder.
export function equalAmounts(totalMinor: number, count: number): number[] {
  const total = BigInt(totalMinor);
  const divisor = BigInt(count);
  const base = total / divisor;
  const remainder = total % divisor;
  return Array.from({ length: count }, (_, index) =>
    Number(base + (BigInt(index) < remainder ? 1n : 0n)),
  );
}
