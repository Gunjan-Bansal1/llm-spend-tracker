import type {
  BudgetStatusRow,
  ForecastResponse,
  PlaygroundGenerateRequest,
  PlaygroundGenerateResponse,
  PlaygroundStatus,
  PriceItem,
  PriceUpsertRequest,
  SpendFilters,
  SpendGroupBy,
  SpendRow,
  UsageHistoryQuery,
  UsageListResponse,
} from "../types/api";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8001"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (Array.isArray(payload.detail)) {
        detail = payload.detail
          .map((item) =>
            typeof item === "object" && item !== null && "msg" in item
              ? String((item as { msg: unknown }).msg)
              : JSON.stringify(item)
          )
          .join("; ");
      }
    } catch {
      // Keep generic HTTP error message if body is not JSON.
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export function fetchSpend(
  groupBy: SpendGroupBy,
  filters?: Partial<SpendFilters>
): Promise<SpendRow[]> {
  const params = new URLSearchParams({ group_by: groupBy });
  if (filters?.team) {
    params.set("team", filters.team);
  }
  if (filters?.project) {
    params.set("project", filters.project);
  }
  if (filters?.startDate) {
    params.set("start_date", filters.startDate);
  }
  if (filters?.endDate) {
    params.set("end_date", filters.endDate);
  }
  if (filters?.source) {
    params.set("source", filters.source);
  }
  return requestJson<SpendRow[]>(`/spend?${params.toString()}`);
}

export function fetchBudgetStatus(month?: string): Promise<BudgetStatusRow[]> {
  const params = new URLSearchParams();
  if (month) {
    params.set("month", month);
  }
  const query = params.toString();
  return requestJson<BudgetStatusRow[]>(
    query ? `/budgets/status?${query}` : "/budgets/status"
  );
}

export function fetchForecast(team: string): Promise<ForecastResponse> {
  const params = new URLSearchParams({ team });
  return requestJson<ForecastResponse>(`/forecast?${params.toString()}`);
}

export function fetchPrices(): Promise<PriceItem[]> {
  return requestJson<PriceItem[]>("/prices");
}

export function upsertPrice(payload: PriceUpsertRequest): Promise<PriceItem> {
  return requestJson<PriceItem>("/prices", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchUsageHistory(
  query: UsageHistoryQuery
): Promise<UsageListResponse> {
  const params = new URLSearchParams({
    limit: String(query.limit),
    offset: String(query.offset),
  });
  if (query.team) {
    params.set("team", query.team);
  }
  if (query.project) {
    params.set("project", query.project);
  }
  if (query.provider) {
    params.set("provider", query.provider);
  }
  if (query.source) {
    params.set("source", query.source);
  }
  return requestJson<UsageListResponse>(`/usage?${params.toString()}`);
}

export function fetchPlaygroundStatus(): Promise<PlaygroundStatus> {
  return requestJson<PlaygroundStatus>("/playground/status");
}

export function generatePlaygroundResponse(
  payload: PlaygroundGenerateRequest
): Promise<PlaygroundGenerateResponse> {
  return requestJson<PlaygroundGenerateResponse>("/playground/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
