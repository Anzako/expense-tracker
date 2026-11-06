import { parseAmount } from "./money.ts";

function productKey(name: string) {
  return name
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replaceAll("ł", "l");
}

export function suggestedCategory(name: string): string {
  const key = productKey(name);
  if (/\b(?:antypersp|dezodor|szampon|mydlo|pasta do zeb|kosmetyk)/.test(key))
    return "Higiena i kosmetyki";
  if (
    /\b(?:mieso|mielone|kurczak|mleko|chleb|bulka|jaj|maslo|ser\b|jablk|makaron|ryz\b)/.test(
      key,
    )
  )
    return "Zakupy spożywcze";
  if (/\b(?:proszek do prania|plyn do naczyn|tabletki do zmywarki)/.test(key))
    return "Dom i rachunki";
  return "";
}

export function receiptItems(text: string) {
  const lines = text.split(/\r?\n/);
  const fiscalHeader = lines.findIndex((line) =>
    /paragon\s+fiskalny/.test(productKey(line)),
  );
  const items = [];
  for (const line of lines.slice(fiscalHeader + 1)) {
    const key = productKey(line.trim());
    if (
      /^(?:suma|razem|do zaplaty|sprzedaz opodatkowana|podatek|platnosc|gotowka|karta|reszta)\b/.test(
        key,
      )
    )
      break;
    if (/^(?:rabat|opust|nip|nr|numer|stawka|ptu|vat|kaucja)\b/.test(key))
      continue;
    const match =
      /^(\p{L}.{1,199}?)\s+(\d{1,9}[,.]\d{2})\s*(?:[A-G]|PLN|zł)?$/iu.exec(
        line.trim(),
      );
    if (!match) continue;
    const name = match[1]
      .replace(
        /\s+\d+(?:[,.]\d+)?\s*(?:kg|szt\.?)?\s*[x×*]\s*\d+[,.]\d{2}\s*[A-G]?\s*$/iu,
        "",
      )
      .trim();
    items.push({
      name,
      amount_minor: parseAmount(match[2], true),
      category: suggestedCategory(name),
    });
    if (items.length === 200) break;
  }
  return items;
}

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
