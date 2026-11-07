import { useEffect, useRef, useState } from "react";
import { formatMoney } from "./money";
import { receiptItems, receiptSuggestions } from "./receiptText";

type Suggestions = ReturnType<typeof receiptSuggestions> & {
  items: ReturnType<typeof receiptItems>;
};

export function ReceiptViewer({
  groupId,
  expenseId,
  onClose,
}: {
  groupId: string;
  expenseId: string;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
  }, []);
  return (
    <dialog ref={dialog} onCancel={onClose} aria-label="Zdjęcie paragonu">
      <h2>Zdjęcie paragonu</h2>
      {failed ? (
        <p role="alert">Nie udało się pobrać zdjęcia.</p>
      ) : (
        <img
          className="receipt-image"
          alt="Zapisany paragon"
          src={"/api/groups/" + groupId + "/expenses/" + expenseId + "/receipt"}
          onError={() => setFailed(true)}
        />
      )}
      <button type="button" className="secondary" onClick={onClose}>
        Zamknij
      </button>
    </dialog>
  );
}

export function ReceiptInput({
  file,
  disabled,
  onFile,
  onApply,
  suggestItems,
}: {
  file: File | null;
  disabled: boolean;
  onFile: (file: File | null) => void;
  onApply: (suggestions: Suggestions) => void;
  suggestItems: boolean;
}) {
  const [preview, setPreview] = useState("");
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  const task = useRef<AbortController | null>(null);
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(() => () => task.current?.abort(), []);

  async function readImage() {
    if (!file || task.current) return;
    const controller = new AbortController();
    task.current = controller;
    setReading(true);
    setError("");
    try {
      const { recognizeReceipt } = await import("./receiptOcr");
      const signal = AbortSignal.any([
        controller.signal,
        AbortSignal.timeout(60_000),
      ]);
      const result = await recognizeReceipt(file, signal);
      if (!controller.signal.aborted) {
        setText(result.trim());
        if (!result.trim())
          setError(
            "Nie udało się odczytać tekstu. Możesz wypełnić formularz ręcznie.",
          );
      }
    } catch {
      if (!controller.signal.aborted)
        setError(
          "Nie udało się odczytać zdjęcia. Spróbuj użyć wyraźniejszego obrazu lub wpisz dane ręcznie.",
        );
    } finally {
      if (task.current === controller) {
        task.current = null;
        setReading(false);
      }
    }
  }

  const proposal = {
    ...receiptSuggestions(text),
    items: suggestItems ? receiptItems(text) : [],
  };
  return (
    <fieldset className="expense-split receipt-input" disabled={disabled}>
      <legend>Zdjęcie lub zrzut paragonu</legend>
      <label>
        Wybierz obraz JPG, PNG lub WebP (do 10 MB)
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          disabled={reading}
          required
          onChange={(event) => {
            const next = event.currentTarget.files?.[0];
            setText("");
            setError("");
            onFile(null);
            if (!next) return;
            if (
              !["image/jpeg", "image/png", "image/webp"].includes(next.type) ||
              next.size === 0 ||
              next.size > 10 * 1024 * 1024
            ) {
              event.currentTarget.value = "";
              setError("Wybierz poprawny obraz JPG, PNG lub WebP do 10 MB.");
              return;
            }
            onFile(next);
          }}
        />
      </label>
      {file && preview && (
        <img
          className="receipt-image"
          src={preview}
          alt="Podgląd wybranego paragonu"
        />
      )}
      {file && (
        <button
          type="button"
          className="secondary"
          disabled={reading}
          onClick={() => void readImage()}
        >
          {reading ? "Odczytywanie…" : "Odczytaj paragon"}
        </button>
      )}
      {reading && (
        <button
          type="button"
          className="text-button"
          onClick={() => {
            task.current?.abort();
            task.current = null;
            setReading(false);
          }}
        >
          Przerwij odczyt
        </button>
      )}
      {error && (
        <p role="alert" className="form-error">
          {error}
        </p>
      )}
      {text && (
        <>
          <details>
            <summary>Odczytany tekst</summary>
            <pre>{text}</pre>
          </details>
          <p>
            Kwota:{" "}
            {proposal.totalMinor === undefined
              ? "do wpisania"
              : formatMoney(proposal.totalMinor)}
            . Data: {proposal.date ?? "do wpisania"}.
          </p>
          {(proposal.totalMinor !== undefined ||
            proposal.date ||
            proposal.items.length > 0) && (
            <button
              type="button"
              className="secondary"
              disabled={reading}
              onClick={() => onApply(proposal)}
            >
              Wstaw rozpoznane dane
            </button>
          )}
        </>
      )}
      <p className="payer-hint">
        Sprawdź kwotę i datę przed zapisem. Zatwierdzenie zapisze zdjęcie razem
        z wydatkiem.
      </p>
    </fieldset>
  );
}
