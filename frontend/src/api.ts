import type { GroupKind } from "./groups";
import type { ExpensePeriodParams } from "./period";

export type Group = {
  id: string;
  name: string;
  kind: string;
  currency: string;
  monthly_budget_minor: number | null;
  receipt_item_categories_enabled: boolean;
  version: number;
  created_at: string;
  updated_at: string;
};

export type GroupInput = {
  name: string;
  kind: GroupKind;
  monthly_budget_minor: number | null;
};

export type GroupUpdateInput = GroupInput & {
  receipt_item_categories_enabled?: boolean;
  version: number;
};

export type Participant = {
  id: string;
  group_id: string;
  display_name: string;
  created_at: string;
  retired_at: string | null;
  version: number;
};

export type ExpenseParticipant = {
  participant_id: string;
  allocation_order: number;
  name_snapshot: string | null;
};

export type SplitMode = "equal" | "items";

export type ItemAssignment = {
  position: number;
  participant_ids: string[];
};

export type ReceiptItem = {
  name: string;
  category: string;
  amount_minor: number;
};

export type ExpenseRecord = {
  items: ReceiptItem[];
  has_receipt: boolean;
  can_edit: boolean;
  paid_by_me: boolean;
  split_mode: SplitMode;
  participants: ExpenseParticipant[];
  equal_shares: { participant_id: string; amount_minor: number }[];
  item_assignments: ItemAssignment[];
  id: string;
  group_id: string;
  title: string;
  total_minor: number;
  purchase_date: string;
  category: string;
  payer_participant_id: string;
  payer_display_name: string;
  currency: string;
  version: number;
  created_at: string;
  updated_at: string;
};

export type ExpenseInput = {
  title: string;
  total_minor: number;
  purchase_date: string;
  category: string;
  payer_participant_id?: string;
  payer_name?: string;
  split_mode?: SplitMode;
  participant_ids?: string[];
  item_assignments?: { participant_ids: string[] }[];
};

export type GroupBalances = {
  balances: {
    participant_id: string;
    display_name: string;
    retired: boolean;
    balance_minor: string;
  }[];
  transfers: {
    from_participant_id: string;
    to_participant_id: string;
    amount_minor: string;
  }[];
};

export function getGroupBalances(
  groupId: string,
  signal: AbortSignal,
): Promise<GroupBalances> {
  return request("/api/groups/" + groupId + "/balances", { signal });
}

export type EntryKind = "debt" | "settlement";

export type BalanceEntryParty = {
  participant_id: string;
  display_name: string;
  user_id: string | null;
  is_owner: boolean;
};

export type BalanceEntryRecord = {
  id: string;
  group_id: string;
  kind: EntryKind;
  from_participant_id: string;
  to_participant_id: string;
  from_display_name: string;
  to_display_name: string;
  amount_minor: string;
  settled_on: string;
  note: string | null;
  created_by_user_id: string;
  created_at: string;
  canceled_at: string | null;
  canceled_by_user_id: string | null;
  can_cancel: boolean;
};

export type BalanceEntryList = {
  actor_user_id: string;
  actor_is_owner: boolean;
  limit: number;
  participants: BalanceEntryParty[];
  entries: BalanceEntryRecord[];
};

export type BalanceEntryInput = {
  kind: EntryKind;
  from_participant_id: string;
  to_participant_id: string;
  amount_minor: number;
  settled_on: string;
  note?: string;
};

export function listBalanceEntries(
  groupId: string,
  signal?: AbortSignal,
): Promise<BalanceEntryList> {
  return request("/api/groups/" + groupId + "/balance-entries", { signal });
}

export function createBalanceEntry(
  groupId: string,
  payload: BalanceEntryInput,
): Promise<BalanceEntryRecord> {
  return request("/api/groups/" + groupId + "/balance-entries", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelBalanceEntry(
  groupId: string,
  entryId: string,
): Promise<BalanceEntryRecord> {
  return request(
    "/api/groups/" + groupId + "/balance-entries/" + entryId + "/cancel",
    { method: "POST" },
  );
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      const messages = body.detail
        .map((item) => {
          if (item && typeof item === "object" && "msg" in item) {
            return String(item.msg);
          }
          return "";
        })
        .filter(Boolean);
      if (messages.length > 0) return messages.join(" ");
    }
  } catch {
    // Response body was empty or not JSON.
  }
  return "Serwer odrzucił żądanie.";
}

export const SESSION_EXPIRED = "expense-session-expired";

async function requestResponse(
  path: string,
  init?: RequestInit,
): Promise<Response> {
  const isForm =
    typeof FormData !== "undefined" && init?.body instanceof FormData;
  const response = await fetch(path, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.method && init.method !== "GET"
        ? { "X-CSRF-Protection": "1" }
        : {}),
      ...(init?.body && !isForm ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/api/auth/"))
      window.dispatchEvent(new Event(SESSION_EXPIRED));
    throw new ApiError(response.status, await errorMessage(response));
  }
  return response;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await requestResponse(path, init);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function listGroups(): Promise<Group[]> {
  return request("/api/groups");
}

export function createGroup(payload: GroupInput): Promise<Group> {
  return request("/api/groups", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateGroup(
  groupId: string,
  payload: GroupUpdateInput,
): Promise<Group> {
  return request(`/api/groups/${groupId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listParticipants(groupId: string): Promise<Participant[]> {
  return request(`/api/groups/${groupId}/participants`);
}

export function createParticipant(
  groupId: string,
  displayName: string,
): Promise<Participant> {
  return request(`/api/groups/${groupId}/participants`, {
    method: "POST",
    body: JSON.stringify({ display_name: displayName }),
  });
}

export function renameParticipant(
  groupId: string,
  participantId: string,
  displayName: string,
  version: number,
): Promise<Participant> {
  return request(`/api/groups/${groupId}/participants/${participantId}`, {
    method: "PATCH",
    body: JSON.stringify({ display_name: displayName, version }),
  });
}

export function retireParticipant(
  groupId: string,
  participantId: string,
  version: number,
): Promise<Participant> {
  return request(
    `/api/groups/${groupId}/participants/${participantId}/retire?version=${version}`,
    {
      method: "POST",
    },
  );
}

export type ExpensePage = {
  expenses: ExpenseRecord[];
  totalCount: number;
  totalMinor: bigint;
};

type ExpenseListParams = ExpensePeriodParams & {
  q?: string;
  offset?: number;
  limit?: number;
};

type ExpenseSummary = {
  count: number;
  total_minor: string;
  paid_by_me_minor: string;
  category_totals: Record<string, string>;
};

function expenseParams(period: ExpensePeriodParams): URLSearchParams {
  const params = new URLSearchParams();
  if (period.month) params.set("month", period.month);
  if (period.year) params.set("year", period.year);
  return params;
}

export async function listExpenses(
  groupId: string,
  options: ExpenseListParams = {},
  signal?: AbortSignal,
): Promise<ExpensePage> {
  const params = expenseParams(options);
  const query = options.q?.trim();
  if (query) params.set("q", query);
  if (options.offset) params.set("offset", String(options.offset));
  if (options.limit) params.set("limit", String(options.limit));
  const response = await requestResponse(
    `/api/groups/${groupId}/expenses${params.size ? `?${params}` : ""}`,
    { signal },
  );
  const rows = (await response.json()) as ExpenseRecord[];
  const expenses = rows.map((expense) => ({
    ...expense,
    items: expense.items ?? [],
    split_mode: expense.split_mode ?? "equal",
    item_assignments: expense.item_assignments ?? [],
  }));
  const count = response.headers.get("X-Total-Count");
  const total = response.headers.get("X-Total-Minor");
  return {
    expenses,
    totalCount: count === null ? expenses.length : Number(count),
    totalMinor:
      total === null
        ? expenses.reduce(
            (sum, expense) => sum + BigInt(expense.total_minor),
            0n,
          )
        : BigInt(total),
  };
}

export function getExpenseSummary(
  groupId: string,
  period: ExpensePeriodParams,
  signal: AbortSignal,
): Promise<ExpenseSummary> {
  const params = expenseParams(period);
  return request(
    `/api/groups/${groupId}/expenses/summary${params.size ? `?${params}` : ""}`,
    { signal },
  );
}

export function createExpense(
  groupId: string,
  payload: ExpenseInput,
): Promise<ExpenseRecord> {
  return request(`/api/groups/${groupId}/expenses`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateExpense(
  groupId: string,
  expenseId: string,
  payload: ExpenseInput & { version: number; items?: ReceiptItem[] },
): Promise<ExpenseRecord> {
  return request(`/api/groups/${groupId}/expenses/${expenseId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function createExpenseWithReceipt(
  groupId: string,
  expense: ExpenseInput,
  file: File,
  items: ReceiptItem[],
): Promise<ExpenseRecord> {
  const image = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string")
        resolve(reader.result.slice(reader.result.indexOf(",") + 1));
      else reject(new Error("Nie udało się odczytać pliku."));
    };
    reader.onerror = () => reject(new Error("Nie udało się odczytać pliku."));
    reader.readAsDataURL(file);
  });
  return request("/api/groups/" + groupId + "/expenses/with-receipt", {
    method: "POST",
    body: JSON.stringify({ expense, image_base64: image, items }),
  });
}

export type ReceiptAiItem = {
  name: string | null;
  amount_minor: number | null;
  suggested_category: string | null;
};

export type ReceiptAiDraft = {
  title: string | null;
  merchant: string | null;
  purchase_date: string | null;
  total_minor: number | null;
  items: ReceiptAiItem[];
  warnings: string[];
};

export type AppCapabilities = {
  receipt_ai_enabled: boolean;
};

export function receiptAiCapabilities(
  signal?: AbortSignal,
): Promise<AppCapabilities> {
  return request("/api/capabilities", { signal });
}

export function analyzeReceipt(
  groupId: string,
  file: File,
  signal?: AbortSignal,
): Promise<ReceiptAiDraft> {
  const body = new FormData();
  body.append("image", file, file.name || "paragon.jpg");
  return request("/api/groups/" + groupId + "/receipts/analyze", {
    method: "POST",
    body,
    signal,
  });
}

export function voidExpense(
  groupId: string,
  expenseId: string,
  version: number,
): Promise<void> {
  return request(
    `/api/groups/${groupId}/expenses/${expenseId}?version=${version}`,
    {
      method: "DELETE",
    },
  );
}
