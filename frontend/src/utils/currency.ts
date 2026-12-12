const SCALE = 12;
const SCALE_FACTOR = 10n ** BigInt(SCALE);

function parseScaledDecimal(raw: string): bigint {
  const trimmed = raw.trim();
  if (!trimmed) {
    return 0n;
  }

  const negative = trimmed.startsWith("-");
  const unsigned = negative || trimmed.startsWith("+") ? trimmed.slice(1) : trimmed;
  const [intPartRaw, fracPartRaw = ""] = unsigned.split(".");
  const intPart = intPartRaw.replace(/^0+/, "") || "0";
  const fracPadded = fracPartRaw.slice(0, SCALE).padEnd(SCALE, "0");

  if (!/^\d+$/.test(intPart) || !/^\d+$/.test(fracPadded)) {
    return 0n;
  }

  const combined = BigInt(intPart) * SCALE_FACTOR + BigInt(fracPadded);
  return negative ? -combined : combined;
}

function formatScaledDecimal(scaled: bigint): string {
  const negative = scaled < 0n;
  const absVal = negative ? -scaled : scaled;
  const intPart = (absVal / SCALE_FACTOR).toString();
  const fracPart = (absVal % SCALE_FACTOR).toString().padStart(SCALE, "0");
  return `${negative ? "-" : ""}${intPart}.${fracPart}`;
}

/** Exact fixed-point addition for backend Decimal strings (no JS float drift). */
export function addDecimalStrings(values: string[]): string {
  let total = 0n;
  for (const val of values) {
    total += parseScaledDecimal(val);
  }
  return formatScaledDecimal(total);
}

/** Exact fixed-point subtraction (a - b) for backend Decimal strings. */
export function subtractDecimalStrings(a: string, b: string): string {
  return formatScaledDecimal(parseScaledDecimal(a) - parseScaledDecimal(b));
}

export function compareDecimalStrings(a: string, b: string): number {
  const diff = parseScaledDecimal(a) - parseScaledDecimal(b);
  if (diff < 0n) return -1;
  if (diff > 0n) return 1;
  return 0;
}

/**
 * Format a backend Decimal string as USD while preserving meaningful sub-cent digits.
 */
export function formatUsd(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) {
    return "$0.00";
  }

  const negative = trimmed.startsWith("-");
  const unsigned = negative || trimmed.startsWith("+") ? trimmed.slice(1) : trimmed;
  const [intRaw = "0", fracRaw = ""] = unsigned.split(".");

  const intFormatted = BigInt(intRaw || "0").toLocaleString("en-US");
  const fracTrimmed = fracRaw.replace(/0+$/, "");

  let fracDisplay: string;
  if (fracTrimmed.length <= 2) {
    fracDisplay = fracTrimmed.padEnd(2, "0");
  } else {
    // Preserve up to 8 decimal places when sub-cent precision is present.
    fracDisplay = fracTrimmed.slice(0, 8).replace(/0+$/, "");
    if (fracDisplay.length < 2) {
      fracDisplay = fracDisplay.padEnd(2, "0");
    }
  }

  return `${negative ? "-" : ""}$${intFormatted}.${fracDisplay}`;
}

export function formatPercentage(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "0.00%";
  const [intPart = "0", fracPart = "00"] = trimmed.split(".");
  return `${intPart}.${fracPart.slice(0, 2).padEnd(2, "0")}%`;
}

/** Convert a Decimal string to a JS number solely for Recharts visual rendering. */
export function toChartNumber(raw: string): number {
  const parsed = Number.parseFloat(raw);
  return Number.isFinite(parsed) ? parsed : 0;
}
