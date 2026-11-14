import type { ReceiptAiDraft } from "./api.ts";

/** Same names as the expense form. Unknown model labels stay empty. */
const CATEGORIES = new Set([
  "Zakupy spożywcze",
  "Dom i rachunki",
  "Higiena i kosmetyki",
  "Transport",
  "Przyjemności",
  "Pozostałe",
]);

const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const MAX_RECEIPT_BYTES = 10 * 1024 * 1024;

export type DraftFormItem = {
  name: string;
  amount_minor: number | null;
  category: string;
};

export type DraftForm = {
  title?: string;
  totalMinor?: number;
  date?: string;
  category?: string;
  items: DraftFormItem[];
  warnings: string[];
};

export function receiptFileError(file: {
  size: number;
  type: string;
}): string | null {
  if (!IMAGE_TYPES.includes(file.type) || file.size === 0) {
    return "Wybierz poprawny obraz JPG, PNG lub WebP do 10 MB.";
  }
  return null;
}

/** Phone photos above the stored-file limit are reduced in the browser. */
export function shouldShrinkReceipt(file: {
  size: number;
  type: string;
}): boolean {
  return file.size > MAX_RECEIPT_BYTES && IMAGE_TYPES.includes(file.type);
}

function integerMinor(value: number | null): number | null {
  if (value === null || !Number.isSafeInteger(value) || value < 0) return null;
  return value;
}

function usableTitle(draft: ReceiptAiDraft): string | undefined {
  const raw = (draft.title || draft.merchant || "").replace(/\s+/g, " ").trim();
  if (!raw || /^paragon(?:\s+fiskalny)?$/i.test(raw)) return undefined;
  return raw.slice(0, 200);
}

/** Map an AI draft onto the editable form. Amounts stay integer grosze. */
export function draftForForm(draft: ReceiptAiDraft): DraftForm {
  const warnings = [...draft.warnings];
  const items: DraftFormItem[] = [];
  for (const item of draft.items) {
    const name = item.name?.replace(/\s+/g, " ").trim() ?? "";
    if (!name || /^paragon(?:\s+fiskalny)?$/i.test(name)) continue;
    const amount = integerMinor(item.amount_minor);
    if (item.amount_minor !== null && amount === null) {
      warnings.push(
        `Pominięto kwotę pozycji „${name}”, bo nie jest całkowitą liczbą groszy.`,
      );
    }
    const suggested = item.suggested_category ?? "";
    items.push({
      name,
      amount_minor: amount,
      category: CATEGORIES.has(suggested) ? suggested : "",
    });
  }
  const categories = new Set(
    items.map((item) => item.category).filter((category) => category),
  );
  let totalMinor: number | undefined;
  if (draft.total_minor === null) {
    totalMinor = undefined;
  } else if (Number.isSafeInteger(draft.total_minor) && draft.total_minor > 0) {
    totalMinor = draft.total_minor;
  } else {
    warnings.push("Suma paragonu nie jest dodatnią liczbą groszy.");
  }
  const date = /^\d{4}-\d{2}-\d{2}$/.test(draft.purchase_date ?? "")
    ? (draft.purchase_date ?? undefined)
    : undefined;
  return {
    title: usableTitle(draft),
    totalMinor,
    date,
    category: categories.size === 1 ? [...categories][0] : undefined,
    items,
    warnings: warnings.slice(0, 50),
  };
}

export async function shrinkReceiptFile(file: File): Promise<File> {
  const bitmap = await createImageBitmap(file);
  try {
    let edge = 1600;
    for (let attempt = 0; attempt < 3; attempt += 1) {
      const longest = Math.max(bitmap.width, bitmap.height, 1);
      const scale = Math.min(1, edge / longest);
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const context = canvas.getContext("2d");
      if (!context) throw new Error("Przeglądarka nie może odczytać zdjęcia.");
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      for (const quality of [0.82, 0.7, 0.55]) {
        const blob = await new Promise<Blob | null>((resolve) => {
          canvas.toBlob((result) => resolve(result), "image/jpeg", quality);
        });
        if (blob && blob.size > 0 && blob.size <= MAX_RECEIPT_BYTES) {
          return new File([blob], "paragon.jpg", { type: "image/jpeg" });
        }
      }
      edge = Math.round(edge * 0.75);
    }
  } finally {
    bitmap.close();
  }
  throw new Error("Zdjęcie jest za duże. Wybierz mniejszy obraz.");
}
