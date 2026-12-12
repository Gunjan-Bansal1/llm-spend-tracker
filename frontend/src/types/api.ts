export type SpendGroupBy = "team" | "model" | "day" | "project";
export type ProviderName = "openai" | "anthropic" | "gemini";
export type UsageSource = "unknown" | "manual" | "demo" | "playground";

export interface SpendRow {
  group: string;
  total_cost: string;
}

export interface BudgetStatusRow {
  team: string;
  month: string;
  monthly_limit: string;
  total_spend: string;
  remaining_budget: string;
  utilization_percentage: string;
  over_budget: boolean;
}

export interface ForecastResponse {
  team: string;
  month: string;
  total_spend: string;
  days_elapsed: number;
  days_in_month: number;
  average_daily_spend: string;
  forecasted_spend: string;
}

export interface SpendFilters {
  startDate: string;
  endDate: string;
  team: string;
  project: string;
  source: UsageSource | "";
}

export interface PriceItem {
  id: number;
  provider: string;
  model: string;
  input_price_per_million: string;
  output_price_per_million: string;
}

export interface PriceUpsertRequest {
  provider: string;
  model: string;
  input_price_per_million: string;
  output_price_per_million: string;
}

export interface UsageItem {
  id: number;
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  team: string;
  project: string;
  cost: string;
  timestamp: string;
  source: UsageSource;
}

export interface UsageListResponse {
  items: UsageItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface UsageHistoryQuery {
  limit: number;
  offset: number;
  team?: string;
  project?: string;
  provider?: string;
  source?: UsageSource | "";
}

export interface PlaygroundStatus {
  openai_configured: boolean;
  anthropic_configured: boolean;
  gemini_configured: boolean;
  max_output_tokens_limit: number;
}

export interface PlaygroundGenerateRequest {
  provider: ProviderName;
  model: string;
  team: string;
  project: string;
  prompt: string;
  max_output_tokens: number;
}

export interface PlaygroundGenerateResponse {
  usage_id: number;
  provider: string;
  model: string;
  team: string;
  project: string;
  response_text: string;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens?: number | null;
  total_tokens: number;
  cost: string;
  timestamp: string;
  source: "playground";
}

export type ActiveSection =
  | "overview"
  | "analytics"
  | "budgets"
  | "playground"
  | "pricing"
  | "history";
