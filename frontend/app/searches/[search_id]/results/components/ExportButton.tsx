"use client";

import { useRef, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { downloadFile, buildExportUrl, buildExportFilename } from "@/lib/utils/downloadFile";

// ── Props ──────────────────────────────────────────────────────────────────────

interface ExportButtonProps {
  searchId: string;
  format: "csv" | "excel";
  /** Optional label filter: "hot" | "warm" | "low_priority" | "not_relevant" */
  label?: string;
  /** Extra CSS class names for the button wrapper. */
  className?: string;
}

// ── Icons ──────────────────────────────────────────────────────────────────────

function CSVIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
    </svg>
  );
}

function ExcelIcon() {
  return (
    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
    </svg>
  );
}

function SpinnerIcon() {
  return (
    <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  );
}

function showSuccessToast(message: string) {
  if (typeof document === "undefined") return;

  const container = document.createElement("div");
  container.setAttribute("role", "status");
  container.style.cssText = [
    "position:fixed",
    "bottom:24px",
    "right:24px",
    "z-index:9999",
    "display:flex",
    "align-items:center",
    "gap:12px",
    "padding:14px 18px",
    "background:#1E293B",
    "border:1px solid rgba(34,197,94,0.4)",
    "border-radius:12px",
    "color:#86EFAC",
    "font-size:13px",
    "font-family:inherit",
    "max-width:380px",
    "box-shadow:0 8px 32px rgba(0,0,0,0.4)",
  ].join(";");

  container.innerHTML = `
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="flex-shrink:0">
      <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/>
    </svg>
    <span>${message}</span>
    <button onclick="this.parentElement.remove()" style="background:none;border:none;color:#94A3B8;cursor:pointer;padding:0;margin-left:4px;font-size:16px;line-height:1">×</button>
  `;

  document.body.appendChild(container);
  setTimeout(() => { if (container.isConnected) container.remove(); }, 5000);
}

function showErrorToast(message: string) {
  if (typeof document === "undefined") return;

  const container = document.createElement("div");
  container.setAttribute("role", "alert");
  container.style.cssText = [
    "position:fixed",
    "bottom:24px",
    "right:24px",
    "z-index:9999",
    "display:flex",
    "align-items:center",
    "gap:12px",
    "padding:14px 18px",
    "background:#1E293B",
    "border:1px solid rgba(239,68,68,0.4)",
    "border-radius:12px",
    "color:#FCA5A5",
    "font-size:13px",
    "font-family:inherit",
    "max-width:380px",
    "box-shadow:0 8px 32px rgba(0,0,0,0.4)",
  ].join(";");

  container.innerHTML = `
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="flex-shrink:0">
      <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.962-.833-2.732 0L4.072 16.5c-.77.833.193 2.5 1.732 2.5z"/>
    </svg>
    <span>${message}</span>
    <button onclick="this.parentElement.remove()" style="background:none;border:none;color:#94A3B8;cursor:pointer;padding:0;margin-left:4px;font-size:16px;line-height:1">×</button>
  `;

  document.body.appendChild(container);
  setTimeout(() => { if (container.isConnected) container.remove(); }, 6000);
}


/**
 * ExportButton — triggers a file download without navigating away from the page.
 *
 * Uses the shared downloadFile() utility which sends the Authorization: Bearer
 * header via fetch(). Auth tokens are never exposed in the URL.
 *
 * Each button independently manages its own loading state — one downloading
 * does not block or disable the other.
 */
export function ExportButton({ searchId, format, label, className }: ExportButtonProps) {
  const [loading, setLoading] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const isCSV   = format === "csv";
  const label_  = isCSV ? "Export CSV" : "Export Excel";
  const buttonId = isCSV ? "export-csv-button" : "export-excel-button";

  async function handleClick() {
    // Cancel any in-flight request for this button and start fresh
    if (abortRef.current) {
      abortRef.current.abort();
    }

    // Retrieve the current Supabase session token
    const supabase = createClient();
    const { data: { session } } = await supabase.auth.getSession();
    const token = session?.access_token;

    if (!token) {
      showErrorToast("Session expired. Please sign in again.");
      return;
    }

    const controller = new AbortController();
    abortRef.current = controller;

    const url      = buildExportUrl(searchId, format, label);
    const filename = buildExportFilename(searchId, format);

    await downloadFile({
      url,
      filename,
      authToken: token,
      onStart:    () => setLoading(true),
      onComplete: () => {
        setLoading(false);
        abortRef.current = null;
        showSuccessToast("Your leads have been exported successfully.");
      },
      onError: (err) => {
        setLoading(false);
        abortRef.current = null;
        // Ignore abort errors (user cancelled by re-clicking)
        if (err.name !== "AbortError") {
          showErrorToast(err.message);
        }
      },
    });
  }

  return (
    <button
      id={buttonId}
      onClick={handleClick}
      disabled={loading}
      className={[
        "inline-flex items-center gap-2 px-3 py-2 rounded-lg border text-sm font-medium",
        "transition-all duration-150 active:scale-95",
        loading
          ? "border-slate-700 text-slate-500 bg-slate-900/60 cursor-wait"
          : "border-slate-700 text-slate-300 bg-slate-900/60 hover:bg-slate-800 hover:border-slate-600 hover:text-white",
        className ?? "",
      ].join(" ")}
    >
      {loading ? (
        <>
          <SpinnerIcon />
          <span>Preparing export…</span>
        </>
      ) : (
        <>
          {isCSV ? <CSVIcon /> : <ExcelIcon />}
          <span>{label_}</span>
        </>
      )}
    </button>
  );
}
