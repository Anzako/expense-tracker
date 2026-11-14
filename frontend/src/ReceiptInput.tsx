import { useEffect, useRef, useState } from "react";
import { analyzeReceipt, ApiError, receiptAiCapabilities } from "./api";
import { formatMoney } from "./money";
import {
  draftForForm,
  receiptFileError,
  shrinkReceiptFile,
  shouldShrinkReceipt,
} from "./receiptAi";
import { receiptItems, receiptSuggestions } from "./receiptText";

type Suggestions = ReturnType<typeof receiptSuggestions> & {
  items: {
    name: string;
    amount_minor: number | null;
    category: string;
  }[];
  title?: string;
  category?: string;
  replace?: boolean;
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

function aiFailure(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return "Nie udało się odczytać paragonu przez AI.";
}

export function ReceiptInput({
  file,
  disabled,
  groupId,
  onFile,
  onApply,
  suggestItems,
}: {
  file: File | null;
  disabled: boolean;
  groupId?: string;
  onFile: (file: File | null) => void;
  onApply: (suggestions: Suggestions) => void;
  suggestItems: boolean;
}) {
  const [preview, setPreview] = useState("");
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  const [readingAi, setReadingAi] = useState(false);
  const [aiEnabled, setAiEnabled] = useState<boolean | null>(null);
  const [aiWarnings, setAiWarnings] = useState<string[]>([]);
  const task = useRef<AbortController | null>(null);
  const aiTask = useRef<AbortController | null>(null);
  const busy = reading || readingAi;
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(() => () => task.current?.abort(), []);
  useEffect(() => () => aiTask.current?.abort(), []);
  useEffect(() => {
    if (!groupId) {
      setAiEnabled(false);
      return;
    }
    const controller = new AbortController();
    void receiptAiCapabilities(controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setAiEnabled(result.receipt_ai_enabled);
      })
      .catch(() => {
        if (!controller.signal.aborted) setAiEnabled(false);
      });
    return () => controller.abort();
  }, [groupId]);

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

  async function readWithAi() {
    if (!file || !groupId || busy || aiEnabled !== true || aiTask.current)
      return;
    const controller = new AbortController();
    aiTask.current = controller;
    setReadingAi(true);
    setError("");
    setAiWarnings([]);
    try {
      const result = await analyzeReceipt(groupId, file, controller.signal);
      if (controller.signal.aborted) return;
      const applied = draftForForm(result);
      setAiWarnings(applied.warnings);
      onApply({
        totalMinor: applied.totalMinor,
        date: applied.date,
        items: suggestItems ? applied.items : [],
        title: applied.title,
        category: applied.category,
        replace: true,
      });
    } catch (err) {
      if (!controller.signal.aborted) setError(aiFailure(err));
    } finally {
      if (aiTask.current === controller) {
        aiTask.current = null;
        setReadingAi(false);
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
          disabled={busy}
          required
          onChange={(event) => {
            const input = event.currentTarget;
            const next = input.files?.[0];
            setText("");
            setError("");
            setAiWarnings([]);
            onFile(null);
            if (!next) return;
            const problem = receiptFileError(next);
            if (problem) {
              input.value = "";
              setError(problem);
              return;
            }
            if (!shouldShrinkReceipt(next)) {
              onFile(next);
              return;
            }
            void (async () => {
              setReading(true);
              try {
                onFile(await shrinkReceiptFile(next));
              } catch (err) {
                input.value = "";
                setError(
                  err instanceof Error
                    ? err.message
                    : "Zdjęcie jest za duże. Wybierz mniejszy obraz.",
                );
              } finally {
                setReading(false);
              }
            })();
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
        <div className="receipt-actions">
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() => void readImage()}
          >
            {reading ? "Odczytywanie…" : "Odczytaj paragon"}
          </button>
          <button
            type="button"
            className="secondary"
            disabled={busy || aiEnabled !== true}
            onClick={() => void readWithAi()}
          >
            {readingAi ? "Odczytywanie przez AI…" : "Odczytaj przez AI"}
          </button>
        </div>
      )}
      {file && aiEnabled === null && (
        <p className="payer-hint">Sprawdzam dostępność AI…</p>
      )}
      {file && aiEnabled === false && (
        <p className="payer-hint">
          Odczyt przez AI jest wyłączony na tym serwerze.
        </p>
      )}
      {file && aiEnabled === true && (
        <p className="payer-hint">
          Odczyt przez AI wyśle to zdjęcie do Anthropic. Wydatek zapisze się
          dopiero po Twoim zatwierdzeniu.
        </p>
      )}
      {busy && (
        <button
          type="button"
          className="text-button"
          onClick={() => {
            task.current?.abort();
            task.current = null;
            aiTask.current?.abort();
            aiTask.current = null;
            setReading(false);
            setReadingAi(false);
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
      {aiWarnings.length > 0 && (
        <ul aria-live="polite">
          {aiWarnings.map((warning, index) => (
            <li key={index}>{warning}</li>
          ))}
        </ul>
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
              disabled={busy}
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
