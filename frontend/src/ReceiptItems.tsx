import { useId } from "react";
import type { ReceiptItem } from "./api";
import { parseAmount } from "./money";

export type ItemDraft = {
  name: string;
  category: string;
  amount: string;
  assignees?: string[];
};

export function confirmedItems(rows: ItemDraft[]): ReceiptItem[] {
  if (!rows.length)
    throw new Error("Dodaj co najmniej jedną pozycję paragonu.");
  return rows.map(({ name, category, amount }, index) => {
    if (!name.trim() || !category)
      throw new Error(`Uzupełnij nazwę i kategorię pozycji ${index + 1}.`);
    return {
      name: name.trim(),
      category,
      amount_minor: parseAmount(amount, true),
    };
  });
}

export function receiptDifference(rows: ItemDraft[], total: string) {
  try {
    return (
      parseAmount(total) -
      rows.reduce((sum, row) => sum + parseAmount(row.amount, true), 0)
    );
  } catch {
    return null;
  }
}

export function ReceiptItems({
  rows,
  setRows,
  categories,
  total,
}: {
  rows: ItemDraft[];
  setRows: (rows: ItemDraft[]) => void;
  categories: readonly string[];
  total: string;
}) {
  const id = useId();
  const difference = receiptDifference(rows, total);
  function change(index: number, update: Partial<ItemDraft>) {
    setRows(rows.map((row, i) => (i === index ? { ...row, ...update } : row)));
  }
  return (
    <fieldset className="expense-split">
      <legend>Pozycje paragonu</legend>
      <p>Sprawdź odczyt i wybierz kategorie przed zapisem.</p>
      {rows.map((row, index) => (
        <div
          key={index}
          className="receipt-item"
          role="group"
          aria-labelledby={`${id}-${index}`}
        >
          <p id={`${id}-${index}`}>Pozycja {index + 1}</p>
          <label>
            Nazwa produktu
            <input
              value={row.name}
              maxLength={200}
              required
              onChange={(event) => change(index, { name: event.target.value })}
            />
          </label>
          <div className="form-row">
            <label>
              Kwota (zł)
              <input
                value={row.amount}
                inputMode="decimal"
                required
                onChange={(event) =>
                  change(index, { amount: event.target.value })
                }
              />
            </label>
            <label>
              Kategoria produktu
              <select
                value={row.category}
                required
                onChange={(event) =>
                  change(index, { category: event.target.value })
                }
              >
                <option value="">Wybierz kategorię</option>
                {categories.map((category) => (
                  <option key={category}>{category}</option>
                ))}
              </select>
            </label>
          </div>
          <button
            type="button"
            className="text-button"
            onClick={() => setRows(rows.filter((_, i) => i !== index))}
          >
            Usuń pozycję
          </button>
        </div>
      ))}
      <button
        type="button"
        className="secondary"
        disabled={rows.length >= 200}
        onClick={() =>
          setRows([...rows, { name: "", amount: "", category: "" }])
        }
      >
        Dodaj pozycję
      </button>
      {difference !== null && (
        <p aria-live="polite">
          Różnica między kwotą paragonu a sumą pozycji:{" "}
          {difference > 0 ? "+" : ""}
          {difference} gr.
        </p>
      )}
    </fieldset>
  );
}
