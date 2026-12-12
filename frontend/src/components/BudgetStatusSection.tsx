import type { BudgetStatusRow } from "../types/api";
import {
  compareDecimalStrings,
  formatPercentage,
  formatUsd,
} from "../utils/currency";
import { formatUtcMonthLabel } from "../utils/dates";
import { EmptyState, ErrorState, LoadingState } from "./StatusStates";

interface BudgetStatusSectionProps {
  rows: BudgetStatusRow[];
  loading: boolean;
  error: string | null;
  selectedMonth: string;
  onMonthChange?: (monthFirstDay: string) => void;
  onRetry: () => void;
}

function getBudgetStatusBadge(row: BudgetStatusRow): {
  label: string;
  className: string;
  barClass: string;
} {
  if (row.over_budget) {
    return {
      label: "Over Budget",
      className: "badge badge-danger",
      barClass: "progress-fill-danger",
    };
  }
  if (compareDecimalStrings(row.total_spend, "0") === 0) {
    return {
      label: "Zero Spend",
      className: "badge badge-neutral",
      barClass: "progress-fill-success",
    };
  }
  if (compareDecimalStrings(row.remaining_budget, "0") === 0) {
    return {
      label: "At Budget Limit",
      className: "badge badge-warning",
      barClass: "progress-fill-warning",
    };
  }
  if (compareDecimalStrings(row.utilization_percentage, "80") >= 0) {
    return {
      label: "Near Limit",
      className: "badge badge-warning",
      barClass: "progress-fill-warning",
    };
  }
  return {
    label: "Within Budget",
    className: "badge badge-success",
    barClass: "progress-fill-success",
  };
}

export function BudgetStatusSection({
  rows,
  loading,
  error,
  selectedMonth,
  onMonthChange,
  onRetry,
}: BudgetStatusSectionProps) {
  const monthValue = selectedMonth.slice(0, 7);

  return (
    <section className="card">
      <div className="card-header-row">
        <div>
          <div className="title-with-badge">
            <h3 className="card-title">Monthly Team Budget Utilization</h3>
            <span className="scope-pill">
              Whole-Team Scope · {formatUtcMonthLabel(`${monthValue}-01`)}
            </span>
          </div>
          <p className="card-subtitle">
            Budgets are evaluated monthly per team across all projects in that month.
          </p>
        </div>

        {onMonthChange && (
          <label className="inline-month-field">
            <span className="field-label">Budget Month</span>
            <input
              type="month"
              value={monthValue}
              onChange={(e) => {
                if (e.target.value) {
                  onMonthChange(`${e.target.value}-01`);
                }
              }}
            />
          </label>
        )}
      </div>

      {loading ? (
        <LoadingState label="Loading budget status..." />
      ) : error ? (
        <ErrorState message={error} onRetry={onRetry} />
      ) : rows.length === 0 ? (
        <EmptyState
          title="No monthly budgets configured"
          description={`No budgets were found for ${formatUtcMonthLabel(`${monthValue}-01`)}.`}
        />
      ) : (
        <div className="budget-list">
          {rows.map((row) => {
            const status = getBudgetStatusBadge(row);
            const numericPct = Number.parseFloat(row.utilization_percentage);
            const cappedWidth = Number.isFinite(numericPct)
              ? Math.max(0, Math.min(numericPct, 100))
              : 0;
            const negativeRemaining =
              compareDecimalStrings(row.remaining_budget, "0") < 0;

            return (
              <div key={`${row.team}-${row.month}`} className="budget-item">
                <div className="budget-item-top">
                  <div className="budget-team-wrap">
                    <span className="budget-team">{row.team}</span>
                    <span className={status.className}>{status.label}</span>
                  </div>
                  <div className="budget-pct mono">
                    {formatPercentage(row.utilization_percentage)} utilized
                  </div>
                </div>

                <div
                  className="progress-track"
                  role="progressbar"
                  aria-label={`${row.team} budget utilization`}
                  aria-valuenow={Math.round(cappedWidth)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <div
                    className={`progress-fill ${status.barClass}`}
                    style={{ width: `${cappedWidth}%` }}
                  />
                </div>

                <div className="budget-metrics">
                  <div>
                    <span className="metric-label">Spent</span>
                    <span className="metric-val mono">{formatUsd(row.total_spend)}</span>
                  </div>
                  <div>
                    <span className="metric-label">Monthly Limit</span>
                    <span className="metric-val mono">
                      {formatUsd(row.monthly_limit)}
                    </span>
                  </div>
                  <div>
                    <span className="metric-label">Remaining</span>
                    <span
                      className={`metric-val mono ${
                        negativeRemaining ? "text-danger" : ""
                      }`}
                    >
                      {formatUsd(row.remaining_budget)}
                    </span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
