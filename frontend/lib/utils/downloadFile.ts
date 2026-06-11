/**
 * Shared file download utility for Phase 11 Export (FE-010).
 *
 * Uses fetch() with an Authorization: Bearer header so the auth token
 * is never exposed in the URL query string. Receives the response as a
 * Blob, creates a temporary object URL, programmatically clicks an anchor
 * element, then revokes the URL — all without navigating away from the page.
 *
 * Usage:
 *   await downloadFile({
 *     url: `/api/v1/searches/${searchId}/export/csv`,
 *     filename: `leads_${searchId.slice(0, 8)}_${today}.csv`,
 *     authToken: session.access_token,
 *     onStart: () => setLoading(true),
 *     onComplete: () => setLoading(false),
 *     onError: (err) => setError(err.message),
 *   });
 */

export interface DownloadFileOptions {
  /** Full URL to the export endpoint (e.g. http://localhost:8000/api/v1/searches/{id}/export/csv). */
  url: string;
  /** Suggested filename for the download dialog (e.g. leads_12345678_2026-06-05.csv). */
  filename: string;
  /** Supabase access_token from the current session. Sent via Authorization header. */
  authToken: string;
  /** Called immediately before the fetch starts — use to enter loading state. */
  onStart?: () => void;
  /** Called after the anchor.click() succeeds and the URL is revoked. */
  onComplete?: () => void;
  /** Called with an Error on any failure (network, non-2xx, blob error). */
  onError?: (err: Error) => void;
}

export async function downloadFile({
  url,
  filename,
  authToken,
  onStart,
  onComplete,
  onError,
}: DownloadFileOptions): Promise<void> {
  try {
    onStart?.();

    const response = await fetch(url, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${authToken}`,
      },
    });

    if (!response.ok) {
      // Attempt to parse a FastAPI detail error message
      const body = await response.json().catch(() => ({})) as { detail?: string };
      throw new Error(
        body.detail || `Export failed (HTTP ${response.status}: ${response.statusText})`
      );
    }

    const blob = await response.blob();

    // Create a temporary object URL and trigger the browser's save dialog
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    // Must be in the DOM for Firefox compatibility
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    // Revoke immediately — the browser has already queued the download
    URL.revokeObjectURL(objectUrl);

    onComplete?.();
  } catch (err) {
    const error = err instanceof Error ? err : new Error("Download failed. Please try again.");
    onError?.(error);
  }
}

/**
 * Build the export URL for a given search and format.
 *
 * @param searchId  - Full UUID string of the search.
 * @param format    - "csv" | "excel"
 * @param label     - Optional label filter: "hot" | "warm" | "low_priority" | "not_relevant"
 */
export function buildExportUrl(
  searchId: string,
  format: "csv" | "excel",
  label?: string
): string {
  const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const path = `/api/v1/searches/${searchId}/export/${format}`;
  const params = label ? `?label=${encodeURIComponent(label)}` : "";
  return `${base}${path}${params}`;
}

/**
 * Build the suggested download filename following the naming convention.
 *
 * @param searchId - Full UUID string.
 * @param format   - "csv" | "excel"
 */
export function buildExportFilename(searchId: string, format: "csv" | "excel"): string {
  const today = new Date().toISOString().slice(0, 10);
  const ext   = format === "excel" ? "xlsx" : "csv";
  return `leads_${searchId.slice(0, 8)}_${today}.${ext}`;
}
