import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, PointerEvent, ReactNode } from "react";
import type { Group } from "./api";
import {
  GROUP_KINDS,
  GROUP_KIND_LABELS,
  groupIndexAfterSwipe,
  groupKindIcon,
  groupKindLabel,
  isGroupKind,
  parseOptionalBudget,
  swipeDirection,
  type GroupKind,
  type SwipeDirection,
} from "./groups";
import { minorToInput } from "./money";

export type GroupDraft = {
  name: string;
  kind: GroupKind;
  monthly_budget_minor: number | null;
  receipt_item_categories_enabled?: boolean;
};

function GroupIcon({ name }: { name: string }) {
  const paths: Record<string, ReactNode> = {
    home: (
      <>
        <path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z" />
        <path d="M9 21v-8h6v8" />
      </>
    ),
    user: (
      <>
        <circle cx="12" cy="8" r="3.2" />
        <path d="M5 19.5v-1a7 7 0 0 1 14 0v1" />
      </>
    ),
    trip: (
      <>
        <rect x="6" y="7" width="12" height="13" rx="2" />
        <path d="M9 7V5.5A2.5 2.5 0 0 1 11.5 3h1A2.5 2.5 0 0 1 15 5.5V7M6 12h12" />
      </>
    ),
    dots: (
      <>
        <circle cx="6" cy="12" r="1.2" />
        <circle cx="12" cy="12" r="1.2" />
        <circle cx="18" cy="12" r="1.2" />
      </>
    ),
    left: <path d="m15 5-7 7 7 7" />,
    right: <path d="m9 5 7 7-7 7" />,
    close: <path d="m6 6 12 12M6 18 18 6" />,
  };
  return (
    <svg
      width="20"
      height="20"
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

function isSwipeBlocked(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    target.closest(
      "input, textarea, select, button, a, label, dialog, [data-no-swipe]",
    ) !== null
  );
}

/** Horizontal swipe on the main content. Vertical scrolling is left alone. */
export function useGroupSwipe(onSwipe: (direction: SwipeDirection) => void) {
  const start = useRef<{
    x: number;
    y: number;
    pointerId: number;
    horizontal: boolean;
  } | null>(null);
  const onSwipeRef = useRef(onSwipe);
  onSwipeRef.current = onSwipe;

  function releaseSelection(event: PointerEvent<HTMLElement>) {
    event.currentTarget.style.userSelect = "";
  }

  function onPointerDown(event: PointerEvent<HTMLElement>) {
    if (!event.isPrimary) return;
    if (event.pointerType === "mouse" && event.button !== 0) return;
    if (isSwipeBlocked(event.target)) return;
    // The outer 32px belong to the system back gesture.
    if (event.clientX < 32 || event.clientX > window.innerWidth - 32) return;
    start.current = {
      x: event.clientX,
      y: event.clientY,
      pointerId: event.pointerId,
      horizontal: false,
    };
  }

  function onPointerMove(event: PointerEvent<HTMLElement>) {
    const origin = start.current;
    if (!origin || origin.pointerId !== event.pointerId || origin.horizontal) {
      return;
    }
    const dx = event.clientX - origin.x;
    const dy = event.clientY - origin.y;
    if (Math.abs(dy) > Math.abs(dx)) {
      start.current = null;
      return;
    }
    if (swipeDirection(dx, dy) == null) return;
    origin.horizontal = true;
    event.currentTarget.style.userSelect = "none";
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function onPointerUp(event: PointerEvent<HTMLElement>) {
    const origin = start.current;
    releaseSelection(event);
    if (!origin || origin.pointerId !== event.pointerId) return;
    start.current = null;
    const direction = swipeDirection(
      event.clientX - origin.x,
      event.clientY - origin.y,
    );
    if (direction) onSwipeRef.current(direction);
  }

  function onPointerCancel(event: PointerEvent<HTMLElement>) {
    releaseSelection(event);
    start.current = null;
  }

  return { onPointerDown, onPointerMove, onPointerUp, onPointerCancel };
}

export function GroupSwitcher({
  groups,
  group,
  onSelect,
  onCreate,
  onOpenSettings,
}: {
  groups: Group[];
  group: Group | null;
  onSelect: (group: Group) => void;
  onCreate: () => void;
  onOpenSettings: () => void;
}) {
  const index = group ? groups.findIndex((item) => item.id === group.id) : -1;

  function move(direction: SwipeDirection) {
    const nextIndex = groupIndexAfterSwipe(groups.length, index, direction);
    if (nextIndex === index) return;
    const next = groups[nextIndex];
    if (!next) return;
    onSelect(next);
    document.getElementById(`group-tab-${next.id}`)?.focus();
  }

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey)
      return;
    if (
      event.target instanceof Element &&
      event.target.closest("input, textarea, select")
    ) {
      return;
    }
    if (event.key === "ArrowRight") {
      event.preventDefault();
      move("next");
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      move("previous");
    }
  }

  const atStart = index <= 0;
  const atEnd = index < 0 || index >= groups.length - 1;

  return (
    <section
      className="group-switcher"
      aria-label="Wybór grupy"
      onKeyDown={onKeyDown}
    >
      <div className="group-switcher-row">
        <button
          type="button"
          className="group-arrow"
          aria-label="Poprzednia grupa"
          disabled={atStart}
          onClick={() => move("previous")}
        >
          <GroupIcon name="left" />
        </button>
        <div className="group-current">
          <span className="group-kind-icon" aria-hidden="true">
            <GroupIcon name={group ? groupKindIcon(group.kind) : "dots"} />
          </span>
          <span className="group-current-text">
            <strong>{group?.name ?? "Brak grupy"}</strong>
            <span className="group-kind">
              {group ? groupKindLabel(group.kind) : "Dodaj pierwszą grupę"}
            </span>
          </span>
        </div>
        <button
          type="button"
          className="group-arrow"
          aria-label="Następna grupa"
          disabled={atEnd}
          onClick={() => move("next")}
        >
          <GroupIcon name="right" />
        </button>
      </div>
      <div
        className="group-dots"
        role="tablist"
        aria-label="Pozycja na liście grup"
      >
        {groups.map((item, dotIndex) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`group-tab-${item.id}`}
            aria-selected={item.id === group?.id}
            aria-label={`${dotIndex + 1}. ${item.name}, ${groupKindLabel(item.kind)}`}
            onClick={() => onSelect(item)}
          />
        ))}
      </div>
      <p className="sr-only" aria-live="polite">
        {group
          ? `${group.name}, ${groupKindLabel(group.kind)}. ${index + 1} z ${groups.length}.`
          : "Brak wybranej grupy."}
      </p>
      <div className="group-switcher-actions">
        <button type="button" className="secondary" onClick={onCreate}>
          Nowa grupa
        </button>
        <button
          type="button"
          className="secondary"
          onClick={onOpenSettings}
          disabled={group == null}
        >
          Ustawienia grupy
        </button>
      </div>
    </section>
  );
}

function GroupFields({
  idPrefix,
  initialName,
  initialKind,
  initialBudget,
  initialReceiptCategories,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  idPrefix: string;
  initialName: string;
  initialKind: GroupKind;
  initialBudget: number | null;
  initialReceiptCategories?: boolean;
  submitLabel: string;
  onSubmit: (draft: GroupDraft) => Promise<void>;
  onCancel?: () => void;
}) {
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const busy = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current) return;
    busy.current = true;
    setSaving(true);
    const data = new FormData(event.currentTarget);
    try {
      const name = String(data.get("name") ?? "").trim();
      if (!name) throw new Error("Podaj nazwę grupy.");
      const kind = String(data.get("kind") ?? "");
      if (!isGroupKind(kind)) throw new Error("Wybierz rodzaj grupy.");
      const budget = parseOptionalBudget(String(data.get("budget") ?? ""));
      await onSubmit({
        name,
        kind,
        monthly_budget_minor: budget,
        receipt_item_categories_enabled:
          initialReceiptCategories === undefined
            ? undefined
            : data.has("receiptCategories"),
      });
      setError("");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Nie udało się zapisać grupy.",
      );
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <label>
        Nazwa grupy
        <input
          name="name"
          defaultValue={initialName}
          maxLength={100}
          required
          autoComplete="off"
          autoCapitalize="sentences"
        />
      </label>
      <label>
        Rodzaj
        <select name="kind" defaultValue={initialKind}>
          {GROUP_KINDS.map((kind) => (
            <option key={kind} value={kind}>
              {GROUP_KIND_LABELS[kind]}
            </option>
          ))}
        </select>
      </label>
      <label>
        Budżet miesięczny (zł)
        <input
          name="budget"
          inputMode="decimal"
          placeholder="Puste = brak budżetu"
          defaultValue={
            initialBudget == null ? "" : minorToInput(initialBudget)
          }
          aria-describedby={`${idPrefix}-budget-hint`}
          autoComplete="off"
        />
      </label>
      {initialReceiptCategories !== undefined && (
        <label>
          <span>
            <input
              type="checkbox"
              name="receiptCategories"
              defaultChecked={initialReceiptCategories}
            />
            Kategorie produktów na nowych paragonach
          </span>
        </label>
      )}
      <p id={`${idPrefix}-budget-hint`} className="payer-hint">
        Kwota w złotych, na przykład 800 lub 800,50. Puste pole kasuje budżet.
      </p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        {onCancel && (
          <button type="button" className="secondary" onClick={onCancel}>
            Anuluj
          </button>
        )}
        <button className="primary" type="submit" disabled={saving}>
          {submitLabel}
        </button>
      </div>
    </form>
  );
}

export function GroupSettings({
  group,
  onSave,
}: {
  group: Group;
  onSave: (draft: GroupDraft) => Promise<void>;
}) {
  const kind = isGroupKind(group.kind) ? group.kind : "other";
  return (
    <section
      className="panel group-settings"
      aria-labelledby="group-settings-title"
      data-no-swipe
    >
      <div className="panel-heading">
        <div>
          <h2 id="group-settings-title">Ustawienia grupy</h2>
          <p>Nazwa, rodzaj i opcjonalny budżet miesięczny.</p>
        </div>
      </div>
      <div className="group-settings-body">
        <GroupFields
          key={`${group.id}-${group.version}`}
          idPrefix={`budget-${group.id}`}
          initialName={group.name}
          initialKind={kind}
          initialBudget={group.monthly_budget_minor}
          initialReceiptCategories={group.receipt_item_categories_enabled}
          submitLabel="Zapisz grupę"
          onSubmit={onSave}
        />
      </div>
    </section>
  );
}

export function NewGroupDialog({
  onClose,
  onCreate,
}: {
  onClose: () => void;
  onCreate: (draft: GroupDraft) => Promise<void>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={onClose} aria-labelledby="new-group-title">
      <div className="dialog-heading">
        <div>
          <span className="eyebrow">KOLEJNA GRUPA</span>
          <h2 id="new-group-title">Nowa grupa</h2>
        </div>
        <button
          className="icon-button"
          onClick={onClose}
          aria-label="Zamknij formularz"
          type="button"
        >
          <GroupIcon name="close" />
        </button>
      </div>
      <p className="muted">
        Dom, wydatki osobiste albo wyjazd. Od razu pojawi się w niej osoba „Ja”.
      </p>
      <GroupFields
        idPrefix="new-group"
        initialName=""
        initialKind="home"
        initialBudget={null}
        submitLabel="Utwórz grupę"
        onCancel={onClose}
        onSubmit={async (draft) => {
          await onCreate(draft);
          onClose();
        }}
      />
    </dialog>
  );
}
