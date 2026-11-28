export type ExpensePeriod =
  | { kind: "month"; year: string; month: string }
  | { kind: "year"; year: string }
  | { kind: "all" };

export type ExpensePeriodParams = { month?: string; year?: string };

export const MONTH_NAMES = [
  "styczeń",
  "luty",
  "marzec",
  "kwiecień",
  "maj",
  "czerwiec",
  "lipiec",
  "sierpień",
  "wrzesień",
  "październik",
  "listopad",
  "grudzień",
] as const;

export function monthPeriod(
  date: string,
): Extract<ExpensePeriod, { kind: "month" }> {
  return { kind: "month", year: date.slice(0, 4), month: date.slice(5, 7) };
}

export function currentMonth(
  now = new Date(),
): Extract<ExpensePeriod, { kind: "month" }> {
  return {
    kind: "month",
    year: String(now.getFullYear()),
    month: String(now.getMonth() + 1).padStart(2, "0"),
  };
}

export function periodParams(period: ExpensePeriod): ExpensePeriodParams {
  switch (period.kind) {
    case "all":
      return {};
    case "year":
      return { year: period.year };
    case "month":
      return { month: `${period.year}-${period.month}` };
  }
}

export function periodPresentation(period: ExpensePeriod) {
  const label =
    period.kind === "all"
      ? "Cała historia"
      : period.kind === "year"
        ? period.year
        : `${MONTH_NAMES[Number(period.month) - 1]} ${period.year}`;
  return {
    label,
    summaryLabel: `Podsumowanie wydatków (${label.toLocaleLowerCase("pl-PL")})`,
    showBudget: period.kind === "month",
  };
}

export function periodYears(
  currentYear: string,
  selectedYear: string,
): string[] {
  const newest = Math.max(Number(currentYear), Number(selectedYear));
  const oldest = Math.min(2000, Number(selectedYear));
  return Array.from({ length: newest - oldest + 1 }, (_, index) =>
    String(newest - index).padStart(4, "0"),
  );
}
