/** Return YYYY-MM-DD for the current UTC date. */
export function getCurrentUtcDateString(): string {
  return new Date().toISOString().slice(0, 10);
}

/** Return YYYY-MM-01 for the first day of the current UTC month. */
export function getCurrentUtcMonthStartDate(): string {
  const today = getCurrentUtcDateString();
  return `${today.slice(0, 7)}-01`;
}

/** Format YYYY-MM-DD (first of month) as e.g. "December 2026 (UTC)". */
export function formatUtcMonthLabel(monthDate: string): string {
  const [yearStr, monthStr] = monthDate.split("-");
  const year = Number(yearStr);
  const monthIdx = Number(monthStr) - 1;
  if (!Number.isFinite(year) || !Number.isFinite(monthIdx) || monthIdx < 0 || monthIdx > 11) {
    return monthDate;
  }
  const dt = new Date(Date.UTC(year, monthIdx, 1));
  return `${dt.toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" })} (UTC)`;
}
