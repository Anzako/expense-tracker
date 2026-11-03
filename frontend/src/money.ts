/** Monetary values are always integer grosze; decimal input is parsed as text. */
export function parseAmount(input: string): number {
  const match = /^(\d{1,9})(?:[,.](\d{1,2}))?$/.exec(input.trim());
  if (!match)
    throw new Error(
      "Wpisz kwotę, np. 42,90 (maksymalnie 2 miejsca po przecinku).",
    );
  const amount =
    Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0"));
  if (amount <= 0) throw new Error("Kwota musi być większa od zera.");
  return amount;
}

/** Format grosze for the amount field, without floating-point division. */
export function minorToInput(amount: number): string {
  if (!Number.isSafeInteger(amount) || amount <= 0) {
    throw new Error("Kwota musi być dodatnią całkowitą liczbą groszy.");
  }
  const whole = Math.trunc(amount / 100);
  const cents = String(amount % 100).padStart(2, "0");
  return `${whole},${cents}`;
}

function groupThousands(value: number): string {
  return value.toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

export function formatMoney(amount: number): string {
  if (!Number.isSafeInteger(amount))
    throw new Error("Kwota musi być całkowitą liczbą groszy.");
  const absolute = Math.abs(amount);
  const whole = groupThousands(Math.floor(absolute / 100));
  const cents = String(absolute % 100).padStart(2, "0");
  return `${amount < 0 ? "−" : ""}${whole},${cents} zł`;
}
