import { useEffect, useId, useMemo, useRef, useState } from "react";
import type {
  FocusEvent,
  FormEvent,
  KeyboardEvent,
  PointerEvent,
  ReactNode,
} from "react";
import type { Group } from "./api";
import {
  GROUP_MENU_LABELS,
  buildGroupMenuItems,
  focusAfterDismiss,
  groupMenuButtonLabel,
  groupMenuOnKey,
  initialGroupMenuIndex,
  type GroupMenuEffect,
} from "./groupMenu";
import {
  GROUP_KINDS,
  GROUP_KIND_LABELS,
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

function GroupIcon({ name, size = 20 }: { name: string; size?: number }) {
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
    down: <path d="m6 9 6 6 6-6" />,
    check: <path d="m5 12 5 5L20 7" />,
    close: <path d="m6 6 12 12M6 18 18 6" />,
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

const MENU_KEYS = new Set([
  "ArrowDown",
  "ArrowUp",
  "ArrowLeft",
  "ArrowRight",
  "Home",
  "End",
  "Escape",
  "Enter",
  " ",
]);

function outsideHitsFocusable(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    target.closest(
      "a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])",
    ) !== null
  );
}

export function GroupMenu({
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
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const menuId = useId();
  const items = useMemo(
    () =>
      buildGroupMenuItems(
        groups.map((item) => item.id),
        group != null,
      ),
    [groups, group],
  );
  const groupId = group?.id ?? null;

  function closeMenu(
    reason: "escape" | "outside" | "activate",
    focusableOutside = false,
  ) {
    setOpen(false);
    if (focusAfterDismiss(reason, focusableOutside) === "button") {
      buttonRef.current?.focus();
    }
  }

  function openMenu() {
    setActiveIndex(initialGroupMenuIndex(items, groupId));
    setOpen(true);
  }

  function applyEffect(effect: GroupMenuEffect) {
    if (effect.type === "none") return;
    if (effect.type === "select") {
      const next = groups.find((item) => item.id === effect.id);
      if (next) onSelect(next);
    } else if (effect.type === "create") {
      onCreate();
    } else if (effect.type === "settings") {
      onOpenSettings();
    }
    closeMenu(effect.type === "close" ? "escape" : "activate");
  }

  useEffect(() => {
    if (!open) return;
    const item = items[activeIndex];
    const enabled = item != null && (item.type !== "settings" || item.enabled);
    if (!enabled) setActiveIndex(initialGroupMenuIndex(items, groupId));
  }, [open, items, activeIndex, groupId]);

  useEffect(() => {
    if (!open) return;
    itemRefs.current[activeIndex]?.focus();
  }, [open, activeIndex]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: globalThis.PointerEvent) {
      const target = event.target;
      if (!(target instanceof Node) || rootRef.current?.contains(target)) {
        return;
      }
      closeMenu("outside", outsideHitsFocusable(target));
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  function onButtonKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (!open && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      openMenu();
    }
  }

  function onMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (!MENU_KEYS.has(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    const result = groupMenuOnKey(items, activeIndex, event.key);
    if (result.index !== activeIndex) setActiveIndex(result.index);
    applyEffect(result.effect);
  }

  function onWidgetBlur(event: FocusEvent<HTMLDivElement>) {
    if (!open) return;
    const next = event.relatedTarget;
    // Programmatic focus can report a null target. Pointer and Escape still close.
    if (!(next instanceof Node)) return;
    if (event.currentTarget.contains(next)) return;
    setOpen(false);
  }

  const buttonLabel = groupMenuButtonLabel(
    group?.name ?? null,
    group ? groupKindLabel(group.kind) : null,
  );

  function onWidgetKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (!open || event.key !== "Escape") return;
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    event.stopPropagation();
    closeMenu("escape");
  }

  return (
    <div
      className="group-menu"
      ref={rootRef}
      onBlur={onWidgetBlur}
      onKeyDown={onWidgetKeyDown}
    >
      <button
        ref={buttonRef}
        type="button"
        className="group-menu-button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label={buttonLabel}
        title={group?.name ?? GROUP_MENU_LABELS.empty}
        onClick={() => (open ? closeMenu("activate") : openMenu())}
        onKeyDown={onButtonKeyDown}
      >
        <span className="group-menu-icon" aria-hidden="true">
          <GroupIcon
            name={group ? groupKindIcon(group.kind) : "dots"}
            size={18}
          />
        </span>
        <span className="group-menu-name">
          {group?.name ?? GROUP_MENU_LABELS.empty}
        </span>
        <span className="group-menu-caret" aria-hidden="true">
          <GroupIcon name="down" size={16} />
        </span>
      </button>
      <p className="sr-only" aria-live="polite">
        {group
          ? `${group.name}, ${groupKindLabel(group.kind)}`
          : "Brak wybranej grupy."}
      </p>
      {open && (
        <div className="group-menu-panel" data-no-swipe>
          {groups.length === 0 && (
            <p className="group-menu-empty">{GROUP_MENU_LABELS.emptyList}</p>
          )}
          <div
            id={menuId}
            role="menu"
            aria-label={GROUP_MENU_LABELS.list}
            onKeyDown={onMenuKeyDown}
          >
            {items.map((item, index) => {
              if (item.type !== "group") return null;
              const entry = groups.find(
                (candidate) => candidate.id === item.id,
              );
              if (!entry) return null;
              const current = entry.id === groupId;
              return (
                <button
                  key={entry.id}
                  type="button"
                  role="menuitemradio"
                  className="group-menu-item"
                  aria-checked={current}
                  tabIndex={index === activeIndex ? 0 : -1}
                  ref={(node) => {
                    itemRefs.current[index] = node;
                  }}
                  onClick={() => applyEffect({ type: "select", id: entry.id })}
                >
                  <span className="group-menu-icon" aria-hidden="true">
                    <GroupIcon name={groupKindIcon(entry.kind)} size={18} />
                  </span>
                  <span className="group-menu-item-text">
                    <strong>{entry.name}</strong>
                    <span>{groupKindLabel(entry.kind)}</span>
                  </span>
                  {current && (
                    <span className="group-menu-check" aria-hidden="true">
                      <GroupIcon name="check" size={16} />
                    </span>
                  )}
                </button>
              );
            })}
            {groups.length > 0 && (
              <div className="group-menu-separator" role="separator" />
            )}
            {items.map((item, index) => {
              if (item.type === "group") return null;
              const disabled = item.type === "settings" && !item.enabled;
              const label =
                item.type === "create"
                  ? GROUP_MENU_LABELS.create
                  : GROUP_MENU_LABELS.settings;
              return (
                <button
                  key={item.type}
                  type="button"
                  role="menuitem"
                  className="group-menu-item group-menu-action"
                  disabled={disabled}
                  tabIndex={index === activeIndex ? 0 : -1}
                  ref={(node) => {
                    itemRefs.current[index] = node;
                  }}
                  onClick={() => {
                    if (item.type === "create") applyEffect({ type: "create" });
                    else if (!disabled) applyEffect({ type: "settings" });
                  }}
                >
                  <span className="group-menu-item-text">
                    <strong>{label}</strong>
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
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
