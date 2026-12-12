import type { SpendRow } from "../types/api";
import { compareDecimalStrings, formatUsd } from "../utils/currency";
import { EmptyState } from "./StatusStates";

export function ProjectSpendTable({
  rows,
  periodLabel,
}: {
  rows: SpendRow[];
  periodLabel: string;
}) {
  const sortedRows = [...rows].sort((a, b) =>
    compareDecimalStrings(b.total_cost, a.total_cost)
  );

  return (
    <section className="card">
      <div className="card-header-row">
        <div>
          <h3 className="card-title">Estimated Project Spend</h3>
          <p className="card-subtitle">{periodLabel}</p>
        </div>
      </div>

      {sortedRows.length === 0 ? (
        <EmptyState
          title="No project spend found"
          description="No project expenditure matched the current filter criteria."
        />
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Project</th>
                <th className="align-right">Estimated Spend (USD)</th>
              </tr>
            </thead>
            <tbody>
              {sortedRows.map((row) => (
                <tr key={row.group}>
                  <td className="font-medium">{row.group}</td>
                  <td className="align-right mono">{formatUsd(row.total_cost)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
