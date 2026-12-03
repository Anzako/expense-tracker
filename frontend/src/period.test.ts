import assert from "node:assert/strict";
import test from "node:test";
import {
  currentMonth,
  monthPeriod,
  periodParams,
  periodPresentation,
  periodYears,
} from "./period.ts";

test("starts in the local calendar month, including at the turn of the year", () => {
  const month = currentMonth(new Date(2027, 0, 1, 0, 5));
  assert.deepEqual(month, { kind: "month", year: "2027", month: "01" });
  assert.deepEqual(periodParams(month), { month: "2027-01" });
});

test("uses a single scope and shows the budget only for a month", () => {
  const month = monthPeriod("2024-02-29");
  assert.deepEqual(periodParams(month), { month: "2024-02" });
  assert.deepEqual(periodPresentation(month), {
    label: "luty 2024",
    summaryLabel: "Podsumowanie wydatków (luty 2024)",
    showBudget: true,
  });

  const year = { kind: "year", year: "2024" } as const;
  assert.deepEqual(periodParams(year), { year: "2024" });
  assert.deepEqual(periodPresentation(year), {
    label: "2024",
    summaryLabel: "Podsumowanie wydatków (2024)",
    showBudget: false,
  });

  const all = { kind: "all" } as const;
  assert.deepEqual(periodParams(all), {});
  assert.deepEqual(periodPresentation(all), {
    label: "Cała historia",
    summaryLabel: "Podsumowanie wydatków (cała historia)",
    showBudget: false,
  });
});

test("offers descending calendar years and includes an older saved expense", () => {
  assert.deepEqual(periodYears("2002", "2001"), ["2002", "2001", "2000"]);
  assert.deepEqual(periodYears("2001", "1999"), ["2001", "2000", "1999"]);
});
