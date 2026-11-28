export const GROUP_MENU_LABELS = {
  empty: "Brak grupy",
  list: "Lista grup",
  create: "Nowa grupa",
  settings: "Ustawienia grupy",
  emptyList: "Nie masz jeszcze grupy.",
  open: "Otwórz listę grup",
} as const;

export type GroupMenuItem =
  | { type: "group"; id: string }
  | { type: "create" }
  | { type: "settings"; enabled: boolean };

export type GroupMenuEffect =
  | { type: "none" }
  | { type: "close" }
  | { type: "select"; id: string }
  | { type: "create" }
  | { type: "settings" };

/** Groups first, then the two actions. Settings stay visible but disabled without a group. */
export function buildGroupMenuItems(
  groupIds: readonly string[],
  hasCurrentGroup: boolean,
): GroupMenuItem[] {
  return [
    ...groupIds.map((id) => ({ type: "group" as const, id })),
    { type: "create" },
    { type: "settings", enabled: hasCurrentGroup },
  ];
}

export function groupMenuButtonLabel(
  name: string | null,
  kindLabel: string | null,
): string {
  if (!name || !kindLabel) {
    return `${GROUP_MENU_LABELS.empty}. ${GROUP_MENU_LABELS.open}`;
  }
  return `${name}, ${kindLabel}. ${GROUP_MENU_LABELS.open}`;
}

function isEnabled(item: GroupMenuItem | undefined): boolean {
  if (!item) return false;
  return item.type !== "settings" || item.enabled;
}

function mod(value: number, count: number): number {
  return ((value % count) + count) % count;
}

/** Next enabled row. Disabled settings are skipped. The search wraps. */
export function nextEnabledIndex(
  items: readonly GroupMenuItem[],
  index: number,
  direction: 1 | -1,
): number {
  const count = items.length;
  if (count === 0) return 0;
  for (let step = 1; step <= count; step += 1) {
    const next = mod(index + direction * step, count);
    if (isEnabled(items[next])) return next;
  }
  return index >= 0 ? index : 0;
}

/** Open the list on the current group, or on the first enabled row. */
export function initialGroupMenuIndex(
  items: readonly GroupMenuItem[],
  currentGroupId: string | null,
): number {
  if (currentGroupId) {
    const current = items.findIndex(
      (item) => item.type === "group" && item.id === currentGroupId,
    );
    if (current >= 0) return current;
  }
  return nextEnabledIndex(items, -1, 1);
}

export function activateGroupMenuItem(
  item: GroupMenuItem | undefined,
): GroupMenuEffect {
  if (!item) return { type: "none" };
  switch (item.type) {
    case "group":
      return { type: "select", id: item.id };
    case "create":
      return { type: "create" };
    case "settings":
      return item.enabled ? { type: "settings" } : { type: "none" };
  }
}

/**
 * Keyboard handling for the open list.
 * Up and left move backward, down and right move forward.
 */
export function groupMenuOnKey(
  items: readonly GroupMenuItem[],
  index: number,
  key: string,
): { index: number; effect: GroupMenuEffect } {
  if (key === "ArrowDown" || key === "ArrowRight") {
    return {
      index: nextEnabledIndex(items, index, 1),
      effect: { type: "none" },
    };
  }
  if (key === "ArrowUp" || key === "ArrowLeft") {
    return {
      index: nextEnabledIndex(items, index, -1),
      effect: { type: "none" },
    };
  }
  if (key === "Home") {
    return {
      index: nextEnabledIndex(items, -1, 1),
      effect: { type: "none" },
    };
  }
  if (key === "End") {
    return {
      index: nextEnabledIndex(items, 0, -1),
      effect: { type: "none" },
    };
  }
  if (key === "Escape") return { index, effect: { type: "close" } };
  if (key === "Enter" || key === " ") {
    return { index, effect: activateGroupMenuItem(items[index]) };
  }
  return { index, effect: { type: "none" } };
}

/**
 * Escape and choosing a row return focus to the menu button.
 * An outside click keeps focus when it lands on another control.
 */
export function focusAfterDismiss(
  reason: "escape" | "outside" | "activate",
  outsideHitsFocusable: boolean,
): "button" | "leave" {
  if (reason === "outside" && outsideHitsFocusable) return "leave";
  return "button";
}
