import { parseAmount } from "./money.ts";

export function receiptSuggestions(text: string): {
  totalMinor?: number;
  date?: string;
} {
  const totals = new Set<number>();
  for (const line of text.split(/\r?\n/)) {
    const match =
      /^(?:suma(?:\s+pln)?|razem(?:\s+pln)?|do\s+zapłaty)\s*[:=]?\s*(\d{1,9}[,.]\d{2})\s*(?:pln|zł)?$/iu.exec(
        line.trim(),
      );
    if (match) {
      try {
        totals.add(parseAmount(match[1]));
      } catch {
        // An invalid total is not a suggestion.
      }
    }
  }
  const dates = new Set<string>();
  for (const match of text.matchAll(
    /\b(?:(20\d{2})[-./](\d{2})[-./](\d{2})|(\d{2})[./-](\d{2})[./-](20\d{2}))\b/g,
  )) {
    const iso = [
      match[1] ?? match[6],
      match[2] ?? match[5],
      match[3] ?? match[4],
    ].join("-");
    const date = new Date(iso + "T00:00:00Z");
    if (!Number.isNaN(date.getTime()) && date.toISOString().startsWith(iso))
      dates.add(iso);
  }
  return {
    totalMinor: totals.size === 1 ? [...totals][0] : undefined,
    date: dates.size === 1 ? [...dates][0] : undefined,
  };
}
