import { useEffect, useRef, useState } from "react";
import type { FocusEvent, FormEvent, KeyboardEvent, ReactNode } from "react";
import {
  ApiError,
  createExpense,
  createExpenseWithReceipt,
  createGroup,
  createParticipant,
  voidExpense,
  getExpenseSummary,
  listExpenses,
  listGroups,
  listParticipants,
  renameParticipant,
  retireParticipant,
  updateExpense,
  updateGroup,
} from "./api";
import type {
  ExpenseInput,
  ExpensePage,
  ExpenseParticipant,
  Group,
  ItemAssignment,
  Participant,
  ReceiptItem,
  SplitMode,
} from "./api";
import {
  GroupMenu,
  GroupSettings,
  NewGroupDialog,
  useGroupSwipe,
} from "./GroupControls";
import type { GroupDraft } from "./GroupControls";
import BalancesPanel from "./BalancesPanel";
import { ReceiptInput, ReceiptViewer } from "./ReceiptInput";
import {
  ReceiptItems,
  confirmedItems,
  receiptDifference,
} from "./ReceiptItems";
import type { ItemDraft } from "./ReceiptItems";
import { expenseCategoryAmounts } from "./expenseCategories";
import {
  SELECTED_GROUP_STORAGE_KEY,
  budgetSpentPercent,
  groupIndexAfterSwipe,
  groupKindLabel,
  selectedGroupId,
} from "./groups";
import { itemSplitShares, keptAssignees } from "./itemSplit";
import { equalAmounts, formatMoney, minorToInput, parseAmount } from "./money";
import {
  activeNameTaken,
  choosePayer,
  findParticipantByName,
  initialPayerField,
  normaliseParticipantName,
  participantNameKey,
} from "./names";
import {
  currentMonth,
  MONTH_NAMES,
  monthPeriod,
  periodParams,
  periodPresentation,
  periodYears,
} from "./period";
import type { ExpensePeriod } from "./period";

const categories = [
  { name: "Zakupy spożywcze", color: "#236c56", icon: "bag" },
  { name: "Dom i rachunki", color: "#a5ba9d", icon: "home" },
  { name: "Higiena i kosmetyki", color: "#c48c9f", icon: "bag" },
  { name: "Transport", color: "#dfa66c", icon: "car" },
  { name: "Przyjemności", color: "#b7aed1", icon: "cup" },
  { name: "Pozostałe", color: "#9baeb6", icon: "dots" },
] as const;
const EXPENSE_PAGE_SIZE = 200;
type Expense = {
  hasReceipt: boolean;
  items: ReceiptItem[];
  id: string;
  title: string;
  amount: number;
  category: string;
  date: string;
  payer: string;
  payerId: string;
  version: number;
  canEdit: boolean;
  paidByMe: boolean;
  participants: ExpenseParticipant[];
  splitMode: SplitMode;
  itemAssignments: ItemAssignment[];
};

function resolvedAssignees(row: ItemDraft, selected: string[]): string[] {
  const explicit = row.assignees?.filter((id) => selected.includes(id));
  if (explicit && explicit.length) return explicit;
  return [...selected];
}
function formatLocalDate(day: Date): string {
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
}

function polishPhrase(
  count: number,
  one: string,
  few: string,
  many: string,
): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (count === 1) return `1 ${one}`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) {
    return `${count} ${few}`;
  }
  return `${count} ${many}`;
}

function categoryMeta(name: string) {
  return (
    categories.find((item) => item.name === name) ?? {
      name,
      color: "#9baeb6",
      icon: "dots",
    }
  );
}

function peopleLabel(count: number): string {
  return polishPhrase(count, "osoba", "osoby", "osób");
}

function showMoney(amount: number | bigint | null): string {
  if (amount === null) return "—";
  try {
    return formatMoney(amount);
  } catch {
    return "—";
  }
}

function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message === "Failed to fetch") {
    return "Brak połączenia z API. Uruchom backend na tym komputerze.";
  }
  if (error instanceof Error && error.message) return error.message;
  return "Nie udało się połączyć z serwerem.";
}

function Icon({ name, size = 20 }: { name: string; size?: number }) {
  const paths: Record<string, ReactNode> = {
    home: (
      <>
        <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z" />
        <path d="M9 21v-8h6v8" />
      </>
    ),
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </>
    ),
    list: (
      <>
        <path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" />
      </>
    ),
    bag: (
      <>
        <path d="M4 7h16l1 14H3L4 7Z" />
        <path d="M8 8V6a4 4 0 0 1 8 0v2" />
      </>
    ),
    car: (
      <>
        <path d="m5 6-3 7v6h3v-3h14v3h3v-6l-3-7ZM3 12h18M6 13v2m12-2v2" />
      </>
    ),
    cup: (
      <>
        <path d="M3 8h13v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4ZM16 9h2a3 3 0 0 1 0 6h-2M6 2v2m5-2v2" />
      </>
    ),
    dots: (
      <>
        <circle cx="5" cy="12" r="1" />
        <circle cx="12" cy="12" r="1" />
        <circle cx="19" cy="12" r="1" />
      </>
    ),
    plus: <path d="M12 5v14M5 12h14" />,
    arrow: <path d="m9 5 7 7-7 7" />,
    search: (
      <>
        <circle cx="10" cy="10" r="6" />
        <path d="m15 15 6 6" />
      </>
    ),
    close: <path d="m6 6 12 12M6 18 18 6" />,
    wallet: (
      <>
        <rect x="3" y="5" width="18" height="15" rx="3" />
        <path d="M16 11h5v5h-5a2 2 0 0 1 0-5ZM3 8V5a2 2 0 0 1 2-2h12" />
      </>
    ),
    people: (
      <>
        <circle cx="9" cy="7" r="3" />
        <path d="M3 21v-3a6 6 0 0 1 12 0v3M16 4a3 3 0 0 1 0 6m2 4a5 5 0 0 1 3 5v2" />
      </>
    ),
    leaf: (
      <>
        <path d="M20 3C8 2 2 8 5 15s15 4 15-12ZM5 20l10-11" />
      </>
    ),
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] ?? paths.dots}
    </svg>
  );
}

function ExpenseForm({
  participants,
  initial,
  receiptMode,
  receiptCategories,
  groupId,
  onClose,
  onSave,
  unavailableMessage,
}: {
  participants: Participant[];
  initial: Expense | null;
  receiptMode: boolean;
  receiptCategories: boolean;
  groupId?: string;
  onClose: () => void;
  onSave: (
    expense: ExpenseInput,
    receipt?: File,
    items?: ReceiptItem[],
  ) => Promise<void>;
  unavailableMessage: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const busy = useRef(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [payerOpen, setPayerOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const localDate = formatLocalDate(new Date());
  const [receiptFile, setReceiptFile] = useState<File | null>(null);
  const canCategorize =
    initial?.hasReceipt || (receiptMode && receiptCategories);
  const [useItems, setUseItems] = useState(
    initial ? initial.items.length > 0 : Boolean(canCategorize),
  );
  const [splitMode, setSplitMode] = useState<SplitMode>(
    initial?.splitMode === "items" ? "items" : "equal",
  );
  const [items, setItems] = useState<ItemDraft[]>(
    () =>
      initial?.items.map((item, index) => ({
        ...item,
        amount: minorToInput(item.amount_minor, true),
        assignees: initial.itemAssignments.find((row) => row.position === index)
          ?.participant_ids,
      })) ?? [],
  );
  const [dateInput, setDateInput] = useState(
    initial?.date ?? (receiptMode ? "" : localDate),
  );
  const [titleInput, setTitleInput] = useState(initial?.title ?? "");
  const [categoryInput, setCategoryInput] = useState(
    initial?.category ?? categories[0].name,
  );
  const payerField = initialPayerField(
    participants,
    initial ? { payerId: initial.payerId, payer: initial.payer } : null,
  );
  const [payerId, setPayerId] = useState<string | null>(payerField.payerId);
  const [payerQuery, setPayerQuery] = useState(payerField.query);
  const [amountInput, setAmountInput] = useState(
    initial ? minorToInput(initial.amount) : "",
  );
  const [chosen, setChosen] = useState<string[] | null>(
    initial?.participants.map((person) => person.participant_id) ?? null,
  );
  const people = participants.map((person) => ({
    id: person.id,
    name: person.display_name,
  }));
  for (const saved of initial?.participants ?? []) {
    if (!people.some((person) => person.id === saved.participant_id)) {
      people.push({
        id: saved.participant_id,
        name: (saved.name_snapshot ?? "Uczestnik") + " (osoba wycofana)",
      });
    }
  }
  const names = new Map(people.map((person) => [person.id, person.name]));
  const selected =
    chosen?.filter((id) => names.has(id)) ?? people.map((person) => person.id);
  const itemSplit = useItems && items.length > 0 && splitMode === "items";
  let shares: number[] = [];
  if (!itemSplit && selected.length > 0) {
    try {
      shares = equalAmounts(parseAmount(amountInput), selected.length);
    } catch {
      // The amount may be incomplete while the user is typing.
    }
  }
  let itemPreview: { id: string; amount: number }[] = [];
  let itemGap: number | null = null;
  let itemPreviewError = "";
  if (itemSplit && selected.length > 0) {
    try {
      const amounts = items.map((row) => parseAmount(row.amount, true));
      const total = parseAmount(amountInput);
      itemGap = total - amounts.reduce((sum, amount) => sum + amount, 0);
      itemPreview = itemSplitShares(
        amounts,
        items.map((row) => resolvedAssignees(row, selected)),
        selected,
        total,
      ).map((amount, index) => ({ id: selected[index], amount }));
    } catch (err) {
      if (err instanceof Error && !err.message.startsWith("Wpisz kwotę")) {
        itemPreviewError = err.message;
      }
    }
  }
  function changeParticipants(next: string[]) {
    setChosen(next);
    setItems((rows) =>
      rows.map((row) => {
        if (!row.assignees) return row;
        const kept = row.assignees.filter((id) => next.includes(id));
        if (kept.length === row.assignees.length) return row;
        return { ...row, assignees: kept.length ? kept : [...next] };
      }),
    );
  }
  function toggleAssignee(index: number, personId: string, checked: boolean) {
    const row = items[index];
    if (!row) return;
    const current = resolvedAssignees(row, selected);
    const next = checked
      ? [...current, personId]
      : current.filter((id) => id !== personId);
    if (!next.length) {
      setError("Każda pozycja musi mieć co najmniej jedną osobę.");
      return;
    }
    setError("");
    setItems((rows) =>
      rows.map((item, rowIndex) =>
        rowIndex === index ? { ...item, assignees: next } : item,
      ),
    );
  }
  const pinnedId = payerField.payerId;
  const pinnedLabel = payerField.query;
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  function beginWork(): boolean {
    if (busy.current) return false;
    busy.current = true;
    setSaving(true);
    return true;
  }
  function endWork() {
    busy.current = false;
    setSaving(false);
  }
  const payerQueryKey = participantNameKey(payerQuery);
  const payerOptions = participants.filter((person) =>
    payerQueryKey
      ? participantNameKey(person.display_name).includes(payerQueryKey)
      : true,
  );
  const payerChoice = (() => {
    try {
      return choosePayer(participants, payerQuery, payerId, pinnedLabel);
    } catch {
      return null;
    }
  })();
  let payerHint = unavailableMessage || "Wskaż, kto zapłacił.";
  if (payerChoice && "payer_participant_id" in payerChoice) {
    const person = participants.find(
      (item) => item.id === payerChoice.payer_participant_id,
    );
    const label =
      person?.display_name ??
      (payerChoice.payer_participant_id === pinnedId ? pinnedLabel : "");
    payerHint = label ? `Wybrano: ${label}.` : "Wybrano istniejącą osobę.";
  } else if (payerChoice) {
    payerHint = `Nowa osoba: ${payerChoice.payer_name}. Zapisze się razem z wydatkiem.`;
  }
  const activeIndex =
    payerOptions.length === 0
      ? 0
      : Math.min(highlight, payerOptions.length - 1);
  function onPayerQuery(value: string) {
    setPayerQuery(value);
    const match = findParticipantByName(participants, value);
    if (match) {
      setPayerId(match.id);
    } else if (
      pinnedId &&
      participantNameKey(pinnedLabel) === participantNameKey(value)
    ) {
      setPayerId(pinnedId);
    } else {
      setPayerId(null);
    }
    setHighlight(0);
    setPayerOpen(true);
  }
  function pickPayer(person: Participant) {
    setPayerQuery(person.display_name);
    setPayerId(person.id);
    setPayerOpen(false);
  }
  function onPayerKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!payerOpen) {
        setPayerOpen(true);
        setHighlight(0);
      } else {
        setHighlight((index) =>
          Math.min(index + 1, Math.max(payerOptions.length - 1, 0)),
        );
      }
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      if (!payerOpen) {
        setPayerOpen(true);
        setHighlight(0);
      } else {
        setHighlight((index) => Math.max(index - 1, 0));
      }
    } else if (
      event.key === "Enter" &&
      payerOpen &&
      payerOptions[activeIndex]
    ) {
      event.preventDefault();
      pickPayer(payerOptions[activeIndex]);
    } else if (event.key === "Escape" && payerOpen) {
      event.preventDefault();
      event.stopPropagation();
      setPayerOpen(false);
    }
  }
  function onPayerBlur(event: FocusEvent<HTMLDivElement>) {
    const next = event.relatedTarget;
    if (next instanceof Node && event.currentTarget.contains(next)) return;
    setPayerOpen(false);
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!beginWork()) return;
    const data = new FormData(event.currentTarget);
    const today = formatLocalDate(new Date());
    try {
      const title = String(data.get("title")).trim();
      if (!title) throw new Error("Podaj nazwę wydatku.");
      const date = String(data.get("date"));
      if (!date || date > today) {
        throw new Error("Wybierz datę nie późniejszą niż dzisiaj.");
      }
      const amount = parseAmount(amountInput);
      if (selected.length === 0)
        throw new Error("Wybierz co najmniej jedną osobę do podziału.");
      const payer = choosePayer(participants, payerQuery, payerId, pinnedLabel);
      if (receiptMode && !receiptFile)
        throw new Error("Wybierz zdjęcie paragonu.");
      const confirmed = useItems ? confirmedItems(items) : [];
      const mode: SplitMode = itemSplit ? "items" : "equal";
      const difference = useItems ? receiptDifference(items, amountInput) : 0;
      if (mode === "equal" && difference)
        throw new Error(
          `Różnica wynosi ${difference} gr. Popraw pozycje lub wybierz jedną kategorię.`,
        );
      if (mode === "items") {
        itemSplitShares(
          confirmed.map((item) => item.amount_minor),
          items.map((row) => resolvedAssignees(row, selected)),
          selected,
          amount,
        );
      }
      await onSave(
        {
          title,
          total_minor: amount,
          purchase_date: date,
          category: String(data.get("category")),
          ...payer,
          split_mode: mode,
          participant_ids: selected,
          ...(mode === "items"
            ? {
                item_assignments: items.map((row) => ({
                  participant_ids: resolvedAssignees(row, selected),
                })),
              }
            : {}),
        },
        receiptFile ?? undefined,
        receiptMode || initial?.hasReceipt ? confirmed : undefined,
      );
      onClose();
    } catch (err) {
      setError(errorText(err));
    } finally {
      endWork();
    }
  }
  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        if (payerOpen) {
          event.preventDefault();
          setPayerOpen(false);
          return;
        }
        onClose();
      }}
      aria-labelledby="form-title"
    >
      <div className="dialog-heading">
        <div>
          <span className="eyebrow">MAŁY KROK, WIĘCEJ PORZĄDKU</span>
          <h2 id="form-title">
            {initial
              ? "Popraw wydatek"
              : receiptMode
                ? "Dodaj wydatek z paragonu"
                : "Dodaj wydatek"}
          </h2>
        </div>
        <button
          className="icon-button"
          onClick={onClose}
          aria-label="Zamknij formularz"
          type="button"
        >
          <Icon name="close" />
        </button>
      </div>
      <p className="muted">
        Kwota zapisze się w bazie na tym komputerze i zostanie po odświeżeniu.
      </p>
      <form onSubmit={(event) => void submit(event)}>
        {receiptMode && (
          <ReceiptInput
            file={receiptFile}
            disabled={saving}
            groupId={groupId}
            onFile={(file) => {
              setReceiptFile(file);
              setItems([]);
            }}
            suggestItems={receiptCategories}
            onApply={({
              totalMinor,
              date,
              items: suggested,
              title,
              category,
              replace,
            }) => {
              if (title) setTitleInput(title);
              if (category) setCategoryInput(category);
              if (suggested.length && (replace || items.length === 0)) {
                if (canCategorize) setUseItems(true);
                setItems(
                  suggested.map((item) => ({
                    name: item.name,
                    category: item.category,
                    amount:
                      item.amount_minor === null
                        ? ""
                        : minorToInput(item.amount_minor, true),
                    assignees: keptAssignees(items, item.name),
                  })),
                );
              }
              if (totalMinor !== undefined)
                setAmountInput(minorToInput(totalMinor));
              if (date && date <= localDate) setDateInput(date);
              else if (date)
                setError(
                  "Rozpoznana data jest w przyszłości. Wpisz poprawną datę.",
                );
            }}
          />
        )}
        <label>
          Nazwa wydatku
          <input
            name="title"
            placeholder="np. Zakupy na kolację"
            maxLength={200}
            value={titleInput}
            onChange={(event) => setTitleInput(event.target.value)}
            required
            autoFocus
          />
        </label>
        <div className="form-row">
          <label>
            Kwota (zł)
            <input
              name="amount"
              inputMode="decimal"
              placeholder="0,00"
              value={amountInput}
              onChange={(event) => setAmountInput(event.target.value)}
              required
            />
          </label>
          <label>
            Data
            <input
              name="date"
              type="date"
              value={dateInput}
              onChange={(event) => setDateInput(event.target.value)}
              max={localDate}
              required
            />
          </label>
        </div>
        {initial?.hasReceipt && groupId && (
          <details>
            <summary>Podgląd paragonu</summary>
            <img
              loading="lazy"
              className="receipt-image"
              alt="Zapisany paragon"
              src={`/api/groups/${groupId}/expenses/${initial.id}/receipt`}
            />
          </details>
        )}
        {canCategorize && (
          <label>
            Jak przypisać kategorie?
            <select
              value={useItems ? "items" : "whole"}
              onChange={(event) => {
                const next = event.target.value === "items";
                setUseItems(next);
                if (!next) setSplitMode("equal");
              }}
            >
              <option value="items">Osobno dla produktów</option>
              <option value="whole">Jedna kategoria dla całego paragonu</option>
            </select>
          </label>
        )}
        {useItems && (
          <ReceiptItems
            rows={items}
            setRows={setItems}
            total={amountInput}
            categories={categories.map((item) => item.name)}
          />
        )}
        <label>
          {useItems
            ? "Kategoria całego wydatku (używana bez pozycji)"
            : "Kategoria"}
          <select
            name="category"
            value={categoryInput}
            onChange={(event) => setCategoryInput(event.target.value)}
          >
            {categories.map((item) => (
              <option key={item.name}>{item.name}</option>
            ))}
          </select>
        </label>
        <div className="payer-field" onBlur={onPayerBlur}>
          <label>
            Kto zapłacił?
            <input
              role="combobox"
              aria-autocomplete="list"
              aria-expanded={payerOpen}
              aria-controls={payerOpen ? "payer-options" : undefined}
              aria-activedescendant={
                payerOpen && payerOptions[activeIndex]
                  ? `payer-option-${payerOptions[activeIndex].id}`
                  : undefined
              }
              aria-describedby="payer-hint"
              value={payerQuery}
              onChange={(event) => onPayerQuery(event.target.value)}
              onKeyDown={onPayerKeyDown}
              onFocus={() => setPayerOpen(true)}
              maxLength={100}
              placeholder="Wybierz albo wpisz imię"
              autoComplete="off"
              autoCapitalize="words"
              required
            />
          </label>
          {payerOpen && (
            <ul id="payer-options" className="payer-options" role="listbox">
              {payerOptions.length === 0 && (
                <li className="payer-empty">Brak takiej osoby na liście.</li>
              )}
              {payerOptions.map((person, index) => (
                <li key={person.id} role="presentation">
                  <button
                    id={`payer-option-${person.id}`}
                    type="button"
                    role="option"
                    aria-selected={index === activeIndex}
                    className={index === activeIndex ? "is-selected" : ""}
                    onPointerDown={(event) => event.preventDefault()}
                    onClick={() => pickPayer(person)}
                  >
                    {person.display_name}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p id="payer-hint" className="payer-hint" aria-live="polite">
            {payerHint}
          </p>
        </div>
        {itemSplit || (useItems && items.length > 0) ? (
          <label>
            Jak podzielić koszt?
            <select
              value={itemSplit ? "items" : "equal"}
              onChange={(event) =>
                setSplitMode(event.target.value === "items" ? "items" : "equal")
              }
            >
              <option value="equal">Równy podział</option>
              <option value="items">Podział według pozycji</option>
            </select>
          </label>
        ) : null}
        <fieldset className="expense-split" disabled={saving}>
          <legend>
            {itemSplit ? "Uczestnicy wydatku" : "Równy podział kosztu"}
          </legend>
          <p className="payer-hint">
            {itemSplit
              ? "Te osoby biorą udział w wydatku. Niżej wskaż, kto płaci za każdą pozycję. Płatnik może pozostać poza podziałem."
              : "Zaznacz osoby, które dzielą koszt. Płatnik może pozostać poza podziałem."}
          </p>
          {people.map((person) => (
            <label key={person.id}>
              <input
                type="checkbox"
                checked={selected.includes(person.id)}
                onChange={(event) =>
                  changeParticipants(
                    event.target.checked
                      ? [...selected, person.id]
                      : selected.filter((id) => id !== person.id),
                  )
                }
              />
              {person.name}
            </label>
          ))}
          {selected.length === 0 && (
            <p className="payer-hint">Wybierz co najmniej jedną osobę.</p>
          )}
          {shares.length > 0 && (
            <div className="split-preview">
              <strong>Kwota na osobę</strong>
              <ol>
                {selected.map((id, index) => (
                  <li key={id}>
                    {names.get(id)}:{" "}
                    <strong>{formatMoney(shares[index])}</strong>
                  </li>
                ))}
              </ol>
              <p className="payer-hint">
                Pozostałe grosze dostają po kolei osoby od początku tej listy.
              </p>
            </div>
          )}
        </fieldset>
        {itemSplit && (
          <fieldset className="expense-split" disabled={saving}>
            <legend>Podział według pozycji</legend>
            <p className="payer-hint">
              Zaznacz jedną lub kilka osób przy każdej pozycji. Na początku
              pozycja jest wspólna dla wszystkich uczestników wydatku.
            </p>
            {items.map((row, index) => {
              const chosenPeople = resolvedAssignees(row, selected);
              let amountLabel = "";
              try {
                amountLabel = formatMoney(parseAmount(row.amount, true));
              } catch {
                // The amount may be incomplete while the user is typing.
              }
              return (
                <div key={index} className="item-assignment">
                  <p>
                    <strong>{row.name.trim() || `Pozycja ${index + 1}`}</strong>
                    {amountLabel ? ` · ${amountLabel}` : ""}
                  </p>
                  <div className="item-assignees">
                    {selected.map((id) => (
                      <label key={id}>
                        <input
                          type="checkbox"
                          checked={chosenPeople.includes(id)}
                          onChange={(event) =>
                            toggleAssignee(index, id, event.target.checked)
                          }
                        />
                        {names.get(id)}
                      </label>
                    ))}
                  </div>
                </div>
              );
            })}
            {itemPreviewError && (
              <p className="form-error" role="alert">
                {itemPreviewError}
              </p>
            )}
            {itemPreview.length > 0 && (
              <div className="split-preview">
                <strong>Kwota na osobę</strong>
                <ol>
                  {itemPreview.map((share) => (
                    <li key={share.id}>
                      {names.get(share.id)}:{" "}
                      <strong>{formatMoney(share.amount)}</strong>
                    </li>
                  ))}
                </ol>
                {itemGap !== null && itemGap !== 0 && (
                  <p className="payer-hint">
                    {itemGap > 0
                      ? `Kwota wydatku jest większa od sumy pozycji o ${formatMoney(itemGap)}. Ta różnica jest doliczana proporcjonalnie do sumy pozycji każdej osoby.`
                      : `Suma pozycji jest większa od kwoty wydatku o ${formatMoney(-itemGap)}. Ta różnica jest odejmowana proporcjonalnie do sumy pozycji każdej osoby.`}
                  </p>
                )}
                <p className="payer-hint">
                  Pozycja dzieli się równo. Dodatkowe grosze dostają pierwsze
                  osoby na liście uczestników. Przy równej części ułamkowej
                  różnicy grosz dostaje wcześniejsza osoba.
                </p>
              </div>
            )}
          </fieldset>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <div className="form-actions">
          <button type="button" className="secondary" onClick={onClose}>
            Anuluj
          </button>
          <button className="primary" type="submit" disabled={saving}>
            {initial ? "Zapisz zmiany" : "Zapisz wydatek"}{" "}
            <Icon name="plus" size={17} />
          </button>
        </div>
      </form>
    </dialog>
  );
}

function PeoplePanel({
  participants,
  onAdd,
  onRename,
  onRetire,
}: {
  participants: Participant[];
  onAdd: (name: string) => Promise<void>;
  onRename: (id: string, name: string) => Promise<void>;
  onRetire: (id: string) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [draft, setDraft] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const request = useRef(false);

  function begin(): boolean {
    if (request.current) return false;
    request.current = true;
    setBusy(true);
    return true;
  }
  function finish() {
    request.current = false;
    setBusy(false);
  }

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!begin()) return;
    try {
      const next = normaliseParticipantName(name);
      if (!next) {
        setError("Podaj imię uczestnika.");
        return;
      }
      if (activeNameTaken(participants, next)) {
        setError("W tej grupie jest już osoba o takiej nazwie.");
        return;
      }
      await onAdd(next);
      setName("");
      setError("");
    } catch (err) {
      setError(errorText(err));
    } finally {
      finish();
    }
  }

  async function saveName(
    event: FormEvent<HTMLFormElement>,
    person: Participant,
  ) {
    event.preventDefault();
    if (!begin()) return;
    try {
      const next = normaliseParticipantName(draft);
      if (!next) {
        setError("Podaj imię uczestnika.");
        return;
      }
      if (activeNameTaken(participants, next, person.id)) {
        setError("W tej grupie jest już osoba o takiej nazwie.");
        return;
      }
      await onRename(person.id, next);
      setEditingId(null);
      setError("");
    } catch (err) {
      setError(errorText(err));
    } finally {
      finish();
    }
  }

  async function retire(person: Participant) {
    if (!begin()) return;
    try {
      if (participants.length <= 1) {
        setError("Nie można wycofać ostatniej aktywnej osoby w grupie.");
        return;
      }
      if (
        !window.confirm(
          `Wycofać „${person.display_name}”? Zostanie przy dotychczasowych wydatkach.`,
        )
      ) {
        return;
      }
      await onRetire(person.id);
      setError("");
    } catch (err) {
      setError(errorText(err));
    } finally {
      finish();
    }
  }

  return (
    <section className="panel people-panel" aria-labelledby="people-title">
      <div className="panel-heading">
        <div>
          <h2 id="people-title">Osoby</h2>
          <p>Aktywne imiona w tej grupie nie mogą się powtarzać.</p>
        </div>
        <span className="subtle-tag">{peopleLabel(participants.length)}</span>
      </div>
      <form className="people-add" onSubmit={(event) => void add(event)}>
        <label>
          Nowa osoba
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={100}
            placeholder="np. Gabi"
            autoComplete="off"
            autoCapitalize="words"
          />
        </label>
        <button className="primary" type="submit" disabled={busy}>
          Dodaj osobę
        </button>
      </form>
      {error && (
        <p className="form-error people-error" role="alert">
          {error}
        </p>
      )}
      <ul className="people-list">
        {participants.map((person) => (
          <li key={person.id} className="person-row">
            {editingId === person.id ? (
              <form onSubmit={(event) => void saveName(event, person)}>
                <input
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  maxLength={100}
                  aria-label={`Nowa nazwa dla ${person.display_name}`}
                  autoFocus
                />
                <button type="submit" className="secondary" disabled={busy}>
                  Zapisz
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setEditingId(null)}
                >
                  Anuluj
                </button>
              </form>
            ) : (
              <>
                <strong>{person.display_name}</strong>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    setEditingId(person.id);
                    setDraft(person.display_name);
                    setError("");
                  }}
                >
                  Zmień nazwę
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => void retire(person)}
                  disabled={busy}
                >
                  Wycofaj
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
      {participants.length === 0 && (
        <p className="people-empty">W tej grupie nie ma jeszcze osób.</p>
      )}
      <p className="people-note">
        Wycofanie zostawia osobę przy dawnych wydatkach. Nie usuwa historii.
      </p>
    </section>
  );
}

type AppPage = "overview" | "expenses" | "people" | "balances" | "settings";

export default function App() {
  const [groups, setGroups] = useState<Group[]>([]);
  const [group, setGroup] = useState<Group | null>(null);
  const [participants, setParticipants] = useState<Participant[]>([]);
  const [expensePage, setExpensePage] = useState<ExpensePage | null>(null);
  const [summary, setSummary] = useState<Awaited<
    ReturnType<typeof getExpenseSummary>
  > | null>(null);
  const [summaryError, setSummaryError] = useState("");
  const [page, setPage] = useState<AppPage>("overview");
  const [period, setPeriod] = useState<ExpensePeriod>(() => currentMonth());
  const [offset, setOffset] = useState(0);
  const [category, setCategory] = useState("all");
  const [query, setQuery] = useState("");
  const search = query.trim();
  const [showForm, setShowForm] = useState(false);
  const [receiptMode, setReceiptMode] = useState(false);
  const [viewReceipt, setViewReceipt] = useState<string | null>(null);
  const [showNewGroup, setShowNewGroup] = useState(false);
  const [editing, setEditing] = useState<Expense | null>(null);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadToken, setReloadToken] = useState(0);
  useEffect(() => {
    let cancelled = false;
    listGroups()
      .then((rows) => {
        if (cancelled) return;
        setGroups(rows);
        if (rows.length === 0) {
          setGroup(null);
          setLoading(false);
          return;
        }
        let stored: string | null = null;
        try {
          stored = window.localStorage.getItem(SELECTED_GROUP_STORAGE_KEY);
        } catch {
          // Private mode can throw. An empty value falls back to the first group.
        }
        const id = selectedGroupId(rows, stored);
        setGroup(rows.find((item) => item.id === id) ?? rows[0]);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(errorText(err));
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);
  useEffect(() => {
    if (!group) return;
    try {
      window.localStorage.setItem(SELECTED_GROUP_STORAGE_KEY, group.id);
    } catch {
      // Private mode can reject storage. The choice still lasts for this visit.
    }
  }, [group]);
  useEffect(() => {
    if (!group) {
      setParticipants([]);
      return;
    }
    let cancelled = false;
    setParticipants([]);
    listParticipants(group.id)
      .then((people) => {
        if (!cancelled) setParticipants(people);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(errorText(err));
      });
    return () => {
      cancelled = true;
    };
  }, [group?.id]);
  useEffect(() => {
    const groupId = group?.id;
    if (!groupId) return;
    const controller = new AbortController();
    setLoading(true);
    setExpensePage(null);
    setError("");
    const timer = window.setTimeout(
      () => {
        listExpenses(
          groupId,
          {
            ...periodParams(period),
            q: search,
            offset,
            limit: period.kind === "month" ? undefined : EXPENSE_PAGE_SIZE,
          },
          controller.signal,
        )
          .then((result) => {
            if (!controller.signal.aborted) setExpensePage(result);
          })
          .catch((err: unknown) => {
            if (!controller.signal.aborted) setError(errorText(err));
          })
          .finally(() => {
            if (!controller.signal.aborted) setLoading(false);
          });
      },
      search ? 250 : 0,
    );
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [group?.id, period, search, offset, reloadToken]);
  useEffect(() => {
    const groupId = group?.id;
    if (!groupId) return;
    const controller = new AbortController();
    setSummary(null);
    setSummaryError("");
    getExpenseSummary(groupId, periodParams(period), controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setSummary(result);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setSummaryError(errorText(err));
      });
    return () => controller.abort();
  }, [group?.id, period, reloadToken]);
  function selectPeriod(next: ExpensePeriod) {
    setPeriod(next);
    setOffset(0);
  }
  function updateQuery(next: string) {
    setQuery(next);
    if (next.trim() !== search) setOffset(0);
  }
  function selectGroup(next: Group) {
    const sameGroup = group?.id === next.id;
    setGroup(next);
    if (sameGroup) return;
    setExpensePage(null);
    setSummary(null);
    setParticipants([]);
    setCategory("all");
    setQuery("");
    setOffset(0);
    setNotice("");
    setError("");
    setShowForm(false);
    setViewReceipt(null);
    setEditing(null);
    setLoading(true);
  }
  const groupIndex = groups.findIndex((item) => item.id === group?.id);
  const swipeHandlers = useGroupSwipe((direction) => {
    if (page === "settings") return;
    const nextIndex = groupIndexAfterSwipe(
      groups.length,
      groupIndex,
      direction,
    );
    const next = groups[nextIndex];
    if (next && next.id !== group?.id) selectGroup(next);
  });
  async function addGroup(draft: GroupDraft) {
    const created = await createGroup(draft);
    setGroups((current) =>
      current.some((item) => item.id === created.id)
        ? current
        : [...current, created],
    );
    selectGroup(created);
    setPage("overview");
    setNotice(`Dodano grupę „${created.name}”.`);
  }
  async function saveGroup(draft: GroupDraft) {
    if (!group) throw new Error("Brak grupy.");
    try {
      const saved = await updateGroup(group.id, {
        ...draft,
        version: group.version,
      });
      setGroups((current) =>
        current.map((item) => (item.id === saved.id ? saved : item)),
      );
      setGroup(saved);
      setPage("overview");
      setNotice("Zapisano ustawienia grupy.");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const fresh = await listGroups();
        setGroups(fresh);
        setGroup(fresh.find((item) => item.id === group.id) ?? null);
        setError(err.message);
      }
      throw err;
    }
  }
  async function saveExpense(
    payload: ExpenseInput,
    receipt?: File,
    items?: ReceiptItem[],
  ) {
    if (!group) throw new Error("Brak grupy.");
    if (editing) {
      await updateExpense(group.id, editing.id, {
        ...payload,
        version: editing.version,
        items,
      });
      setNotice(`Zapisano „${payload.title}”.`);
    } else {
      if (receipt)
        await createExpenseWithReceipt(group.id, payload, receipt, items ?? []);
      else await createExpense(group.id, payload);
      setNotice(`Dodano „${payload.title}”.`);
    }
    selectPeriod(monthPeriod(payload.purchase_date));
    setPage("expenses");
    setCategory("all");
    setQuery("");
    setReloadToken((value) => value + 1);
    try {
      setParticipants(await listParticipants(group.id));
    } catch (err) {
      setError(errorText(err));
    }
  }
  function sortPeople(people: Participant[]): Participant[] {
    return [...people].sort(
      (a, b) =>
        a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id),
    );
  }
  async function addPerson(name: string) {
    if (!group) throw new Error("Brak grupy.");
    const created = await createParticipant(group.id, name);
    setParticipants((current) =>
      sortPeople([
        ...current.filter((person) => person.id !== created.id),
        created,
      ]),
    );
  }
  async function renamePerson(id: string, displayName: string) {
    if (!group) throw new Error("Brak grupy.");
    const person = participants.find((item) => item.id === id);
    if (!person) throw new Error("Nie znaleziono osoby.");
    const saved = await renameParticipant(
      group.id,
      id,
      displayName,
      person.version,
    );
    setParticipants((current) =>
      current.map((person) => (person.id === id ? saved : person)),
    );
    setOffset(0);
    setReloadToken((value) => value + 1);
  }
  async function retirePerson(id: string) {
    if (!group) throw new Error("Brak grupy.");
    const person = participants.find((item) => item.id === id);
    if (!person) throw new Error("Nie znaleziono osoby.");
    await retireParticipant(group.id, id, person.version);
    setParticipants((current) => current.filter((person) => person.id !== id));
  }
  async function removeExpense(expense: Expense) {
    if (!group) return;
    if (!window.confirm(`Anulować „${expense.title}”?`)) return;
    try {
      await voidExpense(group.id, expense.id, expense.version);
      setNotice(`Anulowano „${expense.title}”.`);
      setOffset(0);
      setReloadToken((value) => value + 1);
    } catch (err) {
      setError(errorText(err));
    }
  }
  const calendarMonth = currentMonth();
  const selectedYear = period.kind === "all" ? calendarMonth.year : period.year;
  const {
    label: periodLabel,
    summaryLabel,
    showBudget,
  } = periodPresentation(period);
  const total =
    expensePage && !search
      ? expensePage.totalMinor
      : summary
        ? BigInt(summary.total_minor)
        : null;
  const count = (search ? null : expensePage?.totalCount) ?? summary?.count;
  const paidByMe = summary ? BigInt(summary.paid_by_me_minor) : null;
  const budget = showBudget ? (group?.monthly_budget_minor ?? null) : null;
  const remaining =
    budget === null || total === null ? null : BigInt(budget) - total;
  const spentTowardBudget =
    remaining === null || budget === null
      ? 0
      : remaining < 0n
        ? budget
        : budget - Number(remaining);
  const budgetPercent =
    budget === null ? 0 : budgetSpentPercent(spentTowardBudget, budget);
  const categoryTotals = categories.map((c) => ({
    ...c,
    total: BigInt(summary?.category_totals[c.name] ?? 0),
  }));
  const expenses: Expense[] = (expensePage?.expenses ?? []).map((row) => ({
    id: row.id,
    title: row.title,
    amount: row.total_minor,
    category: row.category,
    date: row.purchase_date,
    payer: row.payer_display_name,
    payerId: row.payer_participant_id,
    hasReceipt: row.has_receipt,
    items: row.items,
    version: row.version,
    canEdit: row.can_edit,
    paidByMe: row.paid_by_me,
    participants: row.participants,
    splitMode: row.split_mode,
    itemAssignments: row.item_assignments,
  }));
  const visible =
    category === "all"
      ? expenses
      : expenses.filter((expense) =>
          expenseCategoryAmounts(expense).some(
            (part) => part.category === category,
          ),
        );
  const displayed = page === "overview" ? visible.slice(0, 5) : visible;
  const displayedRange =
    offset > 0 && category === "all" && displayed.length > 0
      ? `${offset + 1}–${offset + displayed.length}`
      : displayed.length;
  const hasMore =
    expensePage !== null && offset + expenses.length < expensePage.totalCount;
  const chartTotal = summary ? BigInt(summary.total_minor) : 0n;
  let categorySum = 0n;
  const percentage = (value: bigint) =>
    Number((value * 10000n) / (chartTotal || 1n)) / 100;
  const gradient = categoryTotals
    .filter((c) => c.total > 0n)
    .map((c) => {
      const start = percentage(categorySum);
      categorySum += c.total;
      return `${c.color} ${start}% ${percentage(categorySum)}%`;
    })
    .join(", ");
  const noParticipantMessage =
    participants.length === 0
      ? "W tej grupie nie ma uczestnika. Wpisz imię przy wydatku albo dodaj osobę w sekcji Osoby."
      : "";
  function navigate(next: AppPage) {
    setPage(next);
    setCategory("all");
    setQuery("");
    setOffset(0);
  }
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            navigate("overview");
          }}
        >
          <span className="brand-mark">
            <Icon name="home" size={23} />
          </span>
          <span>
            nasz dom<span className="brand-sub">WSPÓLNE FINANSE</span>
          </span>
        </a>
        <div className="household">
          <span className="household-icon">
            <Icon name="people" />
          </span>
          <div>
            <strong>{group?.name ?? "Grupa"}</strong>
            <span>
              {group ? groupKindLabel(group.kind) : "Grupa"}
              {" · "}
              {peopleLabel(participants.length)}
            </span>
          </div>
          <span className="status-dot" />
        </div>
        <span className="nav-label">TWOJA CODZIENNOŚĆ</span>
        <nav aria-label="Menu główne">
          <button
            className={page === "overview" ? "active" : ""}
            onClick={() => navigate("overview")}
          >
            <Icon name="grid" />
            Przegląd
          </button>
          <button
            className={page === "expenses" ? "active" : ""}
            onClick={() => navigate("expenses")}
          >
            <Icon name="list" />
            Wydatki<span className="nav-count">{expenses.length}</span>
          </button>
          <button
            className={page === "people" ? "active" : ""}
            onClick={() => navigate("people")}
          >
            <Icon name="people" />
            Osoby
          </button>
          <button
            className={page === "balances" ? "active" : ""}
            onClick={() => navigate("balances")}
          >
            <Icon name="wallet" />
            Rozliczenia
          </button>
        </nav>
        <div className="sidebar-note">
          <Icon name="leaf" size={26} />
          <h3>Razem jest prościej.</h3>
          <p>Małe wydatki, wspólne plany. Wszystko w jednym miejscu.</p>
        </div>
        <div className="profile">
          <span className="avatar">TY</span>
          <div>
            <strong>Twoja przestrzeń</strong>
          </div>
        </div>
      </aside>
      <main {...swipeHandlers}>
        <header className="topbar">
          <div className="breadcrumb">
            <GroupMenu
              groups={groups}
              group={group}
              onSelect={selectGroup}
              onCreate={() => setShowNewGroup(true)}
              onOpenSettings={() => {
                if (group) setPage("settings");
              }}
            />
            <Icon name="arrow" size={13} />
            <strong>
              {page === "overview"
                ? "Przegląd"
                : page === "expenses"
                  ? "Wydatki"
                  : page === "people"
                    ? "Osoby"
                    : page === "balances"
                      ? "Rozliczenia"
                      : "Ustawienia"}
            </strong>
          </div>
        </header>
        <div className="page-content">
          <div className="page-heading">
            <div>
              <span className="eyebrow">
                DOMOWY SPOKÓJ ZACZYNA SIĘ OD PORZĄDKU
              </span>
              <h1>
                {page === "overview"
                  ? "Wszystko pod kontrolą."
                  : page === "expenses"
                    ? "Każdy wydatek ma swoje miejsce."
                    : page === "people"
                      ? "Kto jest w tej grupie."
                      : page === "balances"
                        ? "Rozliczenia grupy"
                        : "Ustawienia tej grupy."}
              </h1>
              <p>
                {page === "people"
                  ? "Dodaj, zmień nazwę albo wycofaj osobę."
                  : page === "settings"
                    ? "Zmień nazwę, rodzaj albo budżet miesięczny."
                    : page === "balances"
                      ? "Saldo ze wszystkich zatwierdzonych wydatków grupy."
                      : "Wasze wydatki, jeden przejrzysty widok."}
              </p>
            </div>
            {group && (
              <div className="expense-create-actions">
                <button
                  className="primary"
                  onClick={() => {
                    setEditing(null);
                    setReceiptMode(false);
                    setShowForm(true);
                  }}
                >
                  <Icon name="plus" size={19} />
                  Dodaj wydatek
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    setEditing(null);
                    setReceiptMode(true);
                    setShowForm(true);
                  }}
                >
                  Dodaj z paragonu
                </button>
              </div>
            )}
          </div>
          {error && (
            <div className="banner-error" role="alert">
              {error}
            </div>
          )}
          {!group && !loading && !error && (
            <section className="panel empty-groups">
              <div className="empty-state">
                <h3>Nie ma jeszcze żadnej grupy</h3>
                <p>
                  Dodaj dom, wydatki osobiste albo wyjazd. Każda ma własne osoby
                  i wydatki.
                </p>
                <button
                  className="primary"
                  type="button"
                  onClick={() => setShowNewGroup(true)}
                >
                  Nowa grupa
                </button>
              </div>
            </section>
          )}
          {page === "people" && group && (
            <PeoplePanel
              participants={participants}
              onAdd={addPerson}
              onRename={renamePerson}
              onRetire={retirePerson}
            />
          )}
          {page === "settings" && group && (
            <GroupSettings group={group} onSave={saveGroup} />
          )}
          {page === "balances" && group && (
            <BalancesPanel
              key={group.id + ":" + reloadToken}
              groupId={group.id}
            />
          )}
          {group && (page === "overview" || page === "expenses") && (
            <>
              <div className="period-bar">
                <h2 className="period-title">{periodLabel}</h2>
                <div className="period-controls">
                  <div
                    className="period-shortcuts"
                    role="group"
                    aria-label="Skróty okresu"
                  >
                    <button
                      type="button"
                      className="secondary"
                      aria-pressed={
                        period.kind === "month" &&
                        period.year === calendarMonth.year &&
                        period.month === calendarMonth.month
                      }
                      onClick={() => selectPeriod(calendarMonth)}
                    >
                      Ten miesiąc
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      aria-pressed={
                        period.kind === "year" &&
                        period.year === calendarMonth.year
                      }
                      onClick={() =>
                        selectPeriod({ kind: "year", year: calendarMonth.year })
                      }
                    >
                      Ten rok
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      aria-pressed={period.kind === "all"}
                      onClick={() => selectPeriod({ kind: "all" })}
                    >
                      Wszystkie
                    </button>
                  </div>
                  <label>
                    Rok
                    <select
                      value={period.kind === "all" ? "" : selectedYear}
                      onChange={(event) => {
                        const year = event.target.value;
                        selectPeriod(
                          period.kind === "month"
                            ? { ...period, year }
                            : { kind: "year", year },
                        );
                      }}
                    >
                      <option value="" disabled>
                        Wybierz rok
                      </option>
                      {periodYears(calendarMonth.year, selectedYear).map(
                        (year) => (
                          <option key={year} value={year}>
                            {year}
                          </option>
                        ),
                      )}
                    </select>
                  </label>
                  <label>
                    Miesiąc
                    <select
                      value={period.kind === "month" ? period.month : ""}
                      onChange={(event) => {
                        const month = event.target.value;
                        selectPeriod(
                          month
                            ? { kind: "month", year: selectedYear, month }
                            : { kind: "year", year: selectedYear },
                        );
                      }}
                    >
                      <option value="" disabled={period.kind === "all"}>
                        {period.kind === "all" ? "Wybierz miesiąc" : "Cały rok"}
                      </option>
                      {MONTH_NAMES.map((month, index) => (
                        <option
                          key={month}
                          value={String(index + 1).padStart(2, "0")}
                        >
                          {month}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              </div>
              {summaryError && (
                <p className="banner-error" role="alert">
                  Nie udało się wczytać podsumowania. {summaryError}
                </p>
              )}
              {!loading && group && !error && participants.length === 0 && (
                <div className="banner-error" role="status">
                  {noParticipantMessage}
                </div>
              )}
              {loading && (
                <p className="loading-line" role="status">
                  Wczytywanie wydatków…
                </p>
              )}
              {notice && (
                <div className="notice" role="status">
                  {notice}
                  <button
                    className="icon-button"
                    aria-label="Zamknij powiadomienie"
                    onClick={() => setNotice("")}
                  >
                    <Icon name="close" size={15} />
                  </button>
                </div>
              )}
              <section className="stats-grid" aria-label={summaryLabel}>
                <article className="stat-card total-card">
                  <div className="stat-top">
                    <span>Łączne wydatki</span>
                    <Icon name="wallet" />
                  </div>
                  <strong className="stat-value">{showMoney(total)}</strong>
                  <div className="stat-foot">
                    <span className="light-dot" />
                    {count !== undefined &&
                      polishPhrase(count, "wydatek", "wydatki", "wydatków")}
                  </div>
                  <div className="card-decoration" />
                </article>
                {budget !== null && (
                  <article className="stat-card budget-card">
                    <div className="stat-top">
                      <span>Pozostało w budżecie</span>
                      <span className="mini-icon">
                        <Icon name="leaf" size={19} />
                      </span>
                    </div>
                    <strong
                      className={`stat-value ${remaining !== null && remaining < 0n ? "negative" : ""}`}
                    >
                      {showMoney(remaining)}
                    </strong>
                    {remaining !== null && (
                      <div
                        className="budget-track"
                        role="meter"
                        aria-label="Wykorzystanie budżetu"
                        aria-valuemin={0}
                        aria-valuemax={budget}
                        aria-valuenow={spentTowardBudget}
                      >
                        <span style={{ width: `${budgetPercent}%` }} />
                      </div>
                    )}
                    <div className="stat-foot">
                      Budżet miesięczny {showMoney(budget)}
                    </div>
                  </article>
                )}
                <article className="stat-card">
                  <div className="stat-top">
                    <span>Twój udział w płatnościach</span>
                    <span className="mini-icon lavender">
                      <Icon name="people" size={19} />
                    </span>
                  </div>
                  <strong className="stat-value">{showMoney(paidByMe)}</strong>
                  <div className="stat-foot">
                    <span className="small-avatar">TY</span>Opłacone przez
                    Ciebie · bez rozliczenia
                  </div>
                </article>
              </section>
              {page === "overview" && (
                <section className="insights-grid">
                  <article className="panel category-panel">
                    <div className="panel-heading">
                      <div>
                        <h2>Na co wydajecie?</h2>
                        <p>Wydatki według kategorii</p>
                      </div>
                      <span className="subtle-tag">
                        {categoryTotals.filter((c) => c.total).length} kategorii
                      </span>
                    </div>
                    <div className="category-body">
                      <div
                        className="donut"
                        style={{
                          background: gradient
                            ? `conic-gradient(${gradient})`
                            : "#edf0eb",
                        }}
                        role="img"
                        aria-label={`Wykres kategorii. Łącznie ${showMoney(total)}`}
                      >
                        <div>
                          <span>Łącznie</span>
                          <strong>{showMoney(total)}</strong>
                          <small className="period-title">{periodLabel}</small>
                        </div>
                      </div>
                      <div className="legend">
                        {categoryTotals.map((c) => (
                          <button
                            key={c.name}
                            onClick={() => {
                              setCategory(c.name);
                              setPage("expenses");
                            }}
                          >
                            <span
                              className="legend-color"
                              style={{ background: c.color }}
                            />
                            <span>{c.name}</span>
                            <strong>{showMoney(c.total)}</strong>
                          </button>
                        ))}
                      </div>
                    </div>
                  </article>
                  <article className="together-card">
                    <span className="eyebrow">DOBRZE MIEĆ WSPÓLNY PLAN</span>
                    <div className="plant-illustration" aria-hidden="true">
                      <span className="plant-ring ring-one" />
                      <span className="plant-ring ring-two" />
                      <Icon name="leaf" size={72} />
                      <span className="plant-spark">✦</span>
                    </div>
                    <h2>
                      Więcej na to,
                      <br />
                      co dla Was ważne.
                    </h2>
                    <p>
                      Przejrzyste wydatki pomagają znaleźć miejsce na wspólne
                      przyjemności.
                    </p>
                    <button onClick={() => navigate("expenses")}>
                      Przejrzyj wydatki <Icon name="arrow" size={15} />
                    </button>
                  </article>
                </section>
              )}
              <section className="panel transactions">
                <div className="panel-heading">
                  <div>
                    <h2>
                      {page === "overview" ? "Ostatnie wydatki" : "Wydatki"}
                    </h2>
                  </div>
                  {page === "overview" && (
                    <button
                      className="text-button"
                      onClick={() => navigate("expenses")}
                    >
                      Zobacz wszystkie <Icon name="arrow" size={14} />
                    </button>
                  )}
                </div>
                <div className="filters">
                  <label>
                    Szukaj wydatku
                    <span className="search">
                      <Icon name="search" size={18} />
                      <input
                        type="search"
                        value={query}
                        onChange={(e) => updateQuery(e.target.value)}
                        placeholder="Tytuł lub płatnik"
                        maxLength={200}
                      />
                    </span>
                  </label>
                  <label>
                    Filtruj kategorię
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                    >
                      <option value="all">Wszystkie kategorie</option>
                      {categories.map((c) => (
                        <option key={c.name}>{c.name}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>WYDATEK</th>
                        <th>KATEGORIA</th>
                        <th>DATA</th>
                        <th>KTO ZAPŁACIŁ</th>
                        <th className="amount-cell">KWOTA</th>
                        <th className="amount-cell">AKCJE</th>
                      </tr>
                    </thead>
                    <tbody>
                      {displayed.map((expense) => {
                        const names = [
                          ...new Set(
                            expenseCategoryAmounts(expense).map(
                              (part) => part.category,
                            ),
                          ),
                        ];
                        const c = categoryMeta(names[0]);
                        return (
                          <tr key={expense.id}>
                            <td>
                              <div className="expense-title">
                                <span
                                  className="expense-icon"
                                  style={{
                                    background: `${c.color}17`,
                                    color: c.color,
                                  }}
                                >
                                  <Icon name={c.icon} />
                                </span>
                                <strong>{expense.title}</strong>
                                {expense.splitMode === "items" && (
                                  <small className="split-note">
                                    Podział według pozycji
                                  </small>
                                )}
                              </div>
                            </td>
                            <td>
                              <span className="category-tag">
                                {names.join(" · ")}
                              </span>
                            </td>
                            <td className="date-cell">
                              {new Date(
                                `${expense.date}T12:00:00`,
                              ).toLocaleDateString("pl-PL", {
                                day: "2-digit",
                                month: "short",
                              })}
                            </td>
                            <td>
                              {/* TODO(accounts): same „Ja” stand-in as the payment total. */}
                              <span
                                className={`payer-avatar ${expense.paidByMe ? "" : "other"}`}
                              >
                                {expense.paidByMe
                                  ? "TY"
                                  : expense.payer.slice(0, 2).toUpperCase()}
                              </span>
                              <span className="payer-name">
                                {expense.payer}
                              </span>
                            </td>
                            <td className="amount-cell">
                              <strong>{showMoney(expense.amount)}</strong>
                            </td>
                            <td className="amount-cell">
                              <div className="row-actions">
                                {expense.hasReceipt && (
                                  <button
                                    type="button"
                                    className="text-button"
                                    onClick={() => setViewReceipt(expense.id)}
                                  >
                                    Paragon
                                  </button>
                                )}
                                <button
                                  type="button"
                                  className="text-button"
                                  disabled={!expense.canEdit}
                                  onClick={() => {
                                    setEditing(expense);
                                    setReceiptMode(false);
                                    setShowForm(true);
                                  }}
                                >
                                  Edytuj
                                </button>
                                <button
                                  type="button"
                                  className="text-button"
                                  disabled={!expense.canEdit}
                                  onClick={() => void removeExpense(expense)}
                                >
                                  Anuluj
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {expensePage && displayed.length === 0 && (
                  <div className="empty-state">
                    <Icon name="search" size={28} />
                    <h3>Tu jeszcze jest spokojnie.</h3>
                    <p>Brak wydatków pasujących do filtrów na tej stronie.</p>
                    <button
                      className="text-button"
                      onClick={() => {
                        setCategory("all");
                        updateQuery("");
                      }}
                    >
                      Wyczyść filtry
                    </button>
                  </div>
                )}
                <div className="table-footer">
                  <span role="status">
                    {expensePage &&
                      `Pokazano ${displayedRange} z ${expensePage.totalCount}`}
                    {expensePage &&
                      category !== "all" &&
                      " · Filtr kategorii obejmuje bieżącą stronę."}
                  </span>
                  {page === "expenses" && (offset > 0 || hasMore) && (
                    <nav
                      className="expense-pagination"
                      aria-label="Strony wydatków"
                    >
                      <button
                        type="button"
                        className="text-button"
                        disabled={loading || offset === 0}
                        onClick={() =>
                          setOffset(Math.max(0, offset - EXPENSE_PAGE_SIZE))
                        }
                      >
                        Poprzednia strona
                      </button>
                      <button
                        type="button"
                        className="text-button"
                        disabled={loading || !hasMore}
                        onClick={() => setOffset(offset + expenses.length)}
                      >
                        Następna strona
                      </button>
                    </nav>
                  )}
                  <span>Kwoty w PLN</span>
                </div>
              </section>
            </>
          )}
          <footer className="page-footer">
            <span>
              <Icon name="leaf" size={15} /> Mniej liczenia. Więcej wspólnego
              życia.
            </span>
            <span>Zapis w PostgreSQL na tym komputerze</span>
          </footer>
        </div>
      </main>
      {showNewGroup && (
        <NewGroupDialog
          onClose={() => setShowNewGroup(false)}
          onCreate={addGroup}
        />
      )}
      {showForm && (
        <ExpenseForm
          key={editing?.id ?? "new"}
          participants={participants}
          initial={editing}
          receiptMode={receiptMode}
          receiptCategories={group?.receipt_item_categories_enabled ?? false}
          groupId={group?.id}
          onClose={() => {
            setShowForm(false);
            setEditing(null);
          }}
          onSave={saveExpense}
          unavailableMessage={noParticipantMessage}
        />
      )}
      {group && viewReceipt && (
        <ReceiptViewer
          groupId={group.id}
          expenseId={viewReceipt}
          onClose={() => setViewReceipt(null)}
        />
      )}
    </div>
  );
}
