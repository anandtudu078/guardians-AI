/**
 * Client-side error reporting.
 *
 * Reporting must never break the page it is trying to report about, so every
 * step is wrapped and the function returns silently. Set
 * `NEXT_PUBLIC_ERROR_REPORT_URL` to any collector that accepts a JSON POST
 * (Sentry tunnel, Logflare, a custom endpoint); with no URL configured the
 * error is only logged to the console.
 */
export interface ErrorReport {
  context: string;
  message: string;
  stack?: string;
  url?: string;
  timestamp: string;
}

export function buildErrorReport(error: unknown, context: string): ErrorReport {
  return {
    context,
    message: error instanceof Error ? error.message : String(error),
    stack: error instanceof Error ? error.stack : undefined,
    url: typeof window !== 'undefined' ? window.location.href : undefined,
    timestamp: new Date().toISOString(),
  };
}

export function reportError(error: unknown, context: string): void {
  const report = buildErrorReport(error, context);
  console.error(`[guardians] ${context}`, error);

  const endpoint = process.env.NEXT_PUBLIC_ERROR_REPORT_URL;
  if (!endpoint || typeof navigator === 'undefined' || !navigator.sendBeacon) {
    return;
  }

  try {
    navigator.sendBeacon(
      endpoint,
      new Blob([JSON.stringify(report)], { type: 'application/json' }),
    );
  } catch {
    // Telemetry is best-effort; never let it surface to the operator.
  }
}
