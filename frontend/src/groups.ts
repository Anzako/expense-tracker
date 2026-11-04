import { formatMoney, parseAmount } from "./money.ts";

export const GROUP_KINDS = ["home", "personal", "trip", "other"] as const;
export type GroupKind = (typeof GROUP_KINDS)[number];

export const SELECTED_GROUP_STORAGE_KEY = "expense-tracker.selected-group-id";

/** Minimum horizontal travel before a swipe changes the group. */
export const SWIPE_MIN_DISTANCE_PX = 48;

export type SwipeDirection = "next" | "previous";

export const GROUP_KIND_LABELS: Record<GroupKind, string> = {
  home: "Dom",
  personal: "Osobiste",
  trip: "Wyjazd",
  other: "Inne",
};

export function isGroupKind(value: string): value is GroupKind {
  return (GROUP_KINDS as readonly string[]).includes(value);
}

export function groupKindLabel(kind: string): string {
  return isGroupKind(kind) ? GROUP_KIND_LABELS[kind] : "Grupa";
}

export function groupKindIcon(kind: string): "home" | "user" | "trip" | "dots" {
  switch (kind) {
    case "home":
      return "home";
    case "personal":
      return "user";
    case "trip":
      return "trip";
    default:
      return "dots";
  }
}

/**
 * Phone home-screen swipe. A leftward move (negative dx) selects the next group.
 * Short and mostly vertical gestures return null so the page can still scroll.
 */
export function swipeDirection(
  dx: number,
  dy: number,
  minDistancePx = SWIPE_MIN_DISTANCE_PX,
): SwipeDirection | null {
  if (!Number.isFinite(dx) || !Number.isFinite(dy)) return null;
  const absX = Math.abs(dx);
  const absY = Math.abs(dy);
  if (absX < minDistancePx) return null;
  if (absX <= absY) return null;
  return dx < 0 ? "next" : "previous";
}

export function groupIndexAfterSwipe(
  length: number,
  index: number,
  direction: SwipeDirection,
): number {
  if (length <= 0 || index < 0 || index >= length) return index;
  const next = direction === "next" ? index + 1 : index - 1;
  if (next < 0 || next >= length) return index;
  return next;
}

/** Last stored group when it still exists, otherwise the first one. */
export function selectedGroupId(
  groups: readonly { id: string }[],
  storedId: string | null,
): string | null {
  if (groups.length === 0) return null;
  if (storedId && groups.some((group) => group.id === storedId))
    return storedId;
  return groups[0].id;
}

/** Empty input means no budget. Any other text is parsed as grosze. */
export function parseOptionalBudget(input: string): number | null {
  const trimmed = input.trim();
  if (!trimmed) return null;
  return parseAmount(trimmed);
}

export function formatOptionalBudget(minor: number | null): string {
  if (minor == null) return "";
  return formatMoney(minor);
}

/**
 * Whole percent of the budget already spent, for the bar width.
 * Uses integer division and never exceeds 100.
 */
export function budgetSpentPercent(
  spentMinor: number,
  budgetMinor: number,
): number {
  if (!Number.isSafeInteger(spentMinor) || !Number.isSafeInteger(budgetMinor)) {
    throw new Error("Kwoty budżetu muszą być całkowitymi groszami.");
  }
  if (budgetMinor <= 0) throw new Error("Budżet musi być większy od zera.");
  if (spentMinor <= 0) return 0;
  const percent = Math.floor((spentMinor * 100) / budgetMinor);
  return Math.min(100, percent);
}

export function budgetRemainingMinor(
  spentMinor: number,
  budgetMinor: number,
): number {
  if (!Number.isSafeInteger(spentMinor) || !Number.isSafeInteger(budgetMinor)) {
    throw new Error("Kwoty budżetu muszą być całkowitymi groszami.");
  }
  return budgetMinor - spentMinor;
}
