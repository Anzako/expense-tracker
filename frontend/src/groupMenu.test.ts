import assert from "node:assert/strict";
import test from "node:test";
import {
  GROUP_MENU_LABELS,
  activateGroupMenuItem,
  buildGroupMenuItems,
  focusAfterDismiss,
  groupMenuButtonLabel,
  groupMenuOnKey,
  initialGroupMenuIndex,
} from "./groupMenu.ts";

const items = buildGroupMenuItems(["home", "trip", "personal"], true);

test("menu lists groups before the two Polish actions", () => {
  assert.deepEqual(
    items.map((item) => item.type),
    ["group", "group", "group", "create", "settings"],
  );
  assert.equal(items[1]?.type === "group" && items[1].id, "trip");
  assert.equal(GROUP_MENU_LABELS.create, "Nowa grupa");
  assert.equal(GROUP_MENU_LABELS.settings, "Ustawienia grupy");
  assert.equal(GROUP_MENU_LABELS.empty, "Brak grupy");
  assert.equal(GROUP_MENU_LABELS.list, "Lista grup");
  assert.equal(GROUP_MENU_LABELS.emptyList, "Nie masz jeszcze grupy.");
  const settings = items[4];
  assert.equal(settings?.type === "settings" && settings.enabled, true);
});

test("without a current group, settings stay in the list but disabled", () => {
  const empty = buildGroupMenuItems([], false);
  assert.deepEqual(empty, [
    { type: "create" },
    { type: "settings", enabled: false },
  ]);
  assert.equal(initialGroupMenuIndex(empty, null), 0);
  assert.deepEqual(groupMenuOnKey(empty, 0, "ArrowDown").index, 0);
  assert.deepEqual(activateGroupMenuItem(empty[1]), { type: "none" });
});

test("the list opens on the current group", () => {
  assert.equal(initialGroupMenuIndex(items, "personal"), 2);
  assert.equal(initialGroupMenuIndex(items, "missing"), 0);
  assert.equal(initialGroupMenuIndex(items, null), 0);
  assert.equal(
    groupMenuButtonLabel("Dom nad jeziorem", "Dom"),
    "Dom nad jeziorem, Dom. Otwórz listę grup",
  );
  assert.equal(
    groupMenuButtonLabel(null, null),
    "Brak grupy. Otwórz listę grup",
  );
});

test("arrows move between groups and actions and wrap past disabled rows", () => {
  const moved = groupMenuOnKey(items, 0, "ArrowDown");
  assert.equal(moved.index, 1);
  assert.deepEqual(moved.effect, { type: "none" });
  assert.equal(groupMenuOnKey(items, 1, "ArrowRight").index, 2);
  assert.equal(groupMenuOnKey(items, 2, "ArrowUp").index, 1);
  assert.equal(groupMenuOnKey(items, 1, "ArrowLeft").index, 0);
  assert.equal(groupMenuOnKey(items, 0, "ArrowUp").index, 4);
  assert.equal(groupMenuOnKey(items, 4, "ArrowDown").index, 0);
  assert.equal(groupMenuOnKey(items, 2, "Home").index, 0);
  assert.equal(groupMenuOnKey(items, 0, "End").index, 4);

  const noGroup = buildGroupMenuItems(["home"], false);
  assert.equal(groupMenuOnKey(noGroup, 1, "ArrowDown").index, 0);
  assert.equal(groupMenuOnKey(noGroup, 0, "End").index, 1);
});

test("enter selects the highlighted group and escape only closes", () => {
  const highlighted = groupMenuOnKey(items, 0, "ArrowDown");
  const selected = groupMenuOnKey(items, highlighted.index, "Enter");
  assert.deepEqual(selected.effect, { type: "select", id: "trip" });
  assert.equal(selected.index, 1);

  const bySpace = groupMenuOnKey(items, 2, " ");
  assert.deepEqual(bySpace.effect, { type: "select", id: "personal" });

  const closed = groupMenuOnKey(items, highlighted.index, "Escape");
  assert.deepEqual(closed.effect, { type: "close" });
  assert.equal(closed.index, highlighted.index);
  assert.deepEqual(groupMenuOnKey(items, 1, "Tab").effect, { type: "none" });
});

test("enter on the actions opens create or settings", () => {
  assert.deepEqual(groupMenuOnKey(items, 3, "Enter").effect, {
    type: "create",
  });
  assert.deepEqual(groupMenuOnKey(items, 4, "Enter").effect, {
    type: "settings",
  });
  const disabled = buildGroupMenuItems(["home"], false);
  assert.deepEqual(groupMenuOnKey(disabled, 2, "Enter").effect, {
    type: "none",
  });
});

test("escape and a choice return focus to the button", () => {
  assert.equal(focusAfterDismiss("escape", false), "button");
  assert.equal(focusAfterDismiss("escape", true), "button");
  assert.equal(focusAfterDismiss("activate", false), "button");
  assert.equal(focusAfterDismiss("outside", false), "button");
  assert.equal(focusAfterDismiss("outside", true), "leave");
});
