import type { BudgetStatusRow, ForecastResponse } from "../types/api";
import {
  compareDecimalStrings,
  formatUsd,
  subtractDecimalStrings,
} from "../utils/currency";
import { formatUtcMonthLabel } from "../utils/dates";
import { EmptyState, ErrorState, LoadingState } from "./StatusStates";

interface ForecastSectionProps {
  teams: string[];
  selectedTeam: string;
  onTeamChange: (team: string) => void;
  forecast: ForecastResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  currentMonthBudgets: BudgetStatusRow[];
}

export function ForecastSection({
  teams,
  selectedTeam,
  onTeamChange,
  forecast,
  loading,
  error,
  onRetry,
  currentMonthBudgets,
}: ForecastSectionProps) {
  const matchingBudget = currentMonthBudgets.find(
    (b) => b.team === selectedTeam
  );

  let budgetDelta: string | null = null;
  let projectedOverBudget = false;
  if (forecast && matchingBudget) {
    budgetDelta = subtractDecimalStrings(
      forecast.forecasted_spend,
      matchingBudget.monthly_limit
    );
    projectedOverBudget = compareDecimalStrings(budgetDelta, "0") > 0;
  }

  return (
    <section className="card">
      <div className="card-header-row">
        <div>
          <div className="title-with-badge">
            <h3 className="card-title">Month-End Run-Rate Forecast</h3>
            <span className="scope-pill">
              Current UTC Month · Whole-Team Scope
            </span>
          </div>
          <p className="card-subtitle">
            Arithmetic run-rate projection:{" "}
            <code>average_daily_spend = month_to_date_spend / days_elapsed</code>,{" "}
            <code>projected_month_end = average_daily_spend × days_in_month</code>.
          </p>
        </div>

        <label className="inline-month-field">
          <span className="field-label">Forecast Team</span>
          <select
            value={selectedTeam}
            onChange={(e) => onTeamChange(e.target.value)}
            disabled={teams.length === 0}
          >
            {teams.length === 0 ? (
              <option value="">No teams available</option>
            ) : (
              teams.map((team) => (
                <option key={team} value={team}>
                  {team}
                </option>
              ))
            )}
          </select>
        </label>
      </div>

      {teams.length === 0 ? (
        <EmptyState
          title="No teams available for forecasting"
          description="Submit usage or configure a team budget to view a run-rate forecast."
        />
      ) : loading ? (
        <LoadingState label="Calculating run-rate forecast..." />
      ) : error ? (
        <ErrorState message={error} onRetry={onRetry} />
      ) : !forecast ? (
        <EmptyState
          title="Select a team"
          description="Choose a team to inspect its current UTC month run-rate projection."
        />
      ) : (
        <div className="forecast-body">
          <div className="forecast-grid">
            <div className="forecast-stat">
              <span className="metric-label">Team & Month</span>
              <strong className="forecast-value">
                {forecast.team} · {formatUtcMonthLabel(forecast.month)}
              </strong>
            </div>

            <div className="forecast-stat">
              <span className="metric-label">
                Month-to-Date Spend ({forecast.days_elapsed} of {forecast.days_in_month} days)
              </span>
              <strong className="forecast-value mono">
                {formatUsd(forecast.total_spend)}
              </strong>
            </div>

            <div className="forecast-stat">
              <span className="metric-label">Average Daily Spend</span>
              <strong className="forecast-value mono">
                {formatUsd(forecast.average_daily_spend)} / day
              </strong>
            </div>

            <div className="forecast-stat">
              <span className="metric-label">Projected Month-End Spend</span>
              <strong className="forecast-value mono text-primary">
                {formatUsd(forecast.forecasted_spend)}
              </strong>
            </div>
          </div>

          {matchingBudget && budgetDelta !== null ? (
            <div
              className={`forecast-comparison ${
                projectedOverBudget ? "comparison-warn" : "comparison-ok"
              }`}
            >
              <span>
                Monthly Budget: <strong className="mono">{formatUsd(matchingBudget.monthly_limit)}</strong>
              </span>
              <span>
                {projectedOverBudget ? (
                  <>
                    Projected to exceed monthly budget by{" "}
                    <strong className="mono">{formatUsd(budgetDelta)}</strong>
                  </>
                ) : (
                  <>
                    Projected to stay within monthly budget (headroom:{" "}
                    <strong className="mono">
                      {formatUsd(
                        subtractDecimalStrings(
                          matchingBudget.monthly_limit,
                          forecast.forecasted_spend
                        )
                      )}
                    </strong>
                    )
                  </>
                )}
              </span>
            </div>
          ) : (
            <div className="forecast-comparison comparison-neutral">
              No monthly budget configured for {forecast.team} in{" "}
              {formatUtcMonthLabel(forecast.month)}.
            </div>
          )}
        </div>
      )}
    </section>
  );
}
