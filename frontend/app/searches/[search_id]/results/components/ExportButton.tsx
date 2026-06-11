"use client";

import { useRef, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { downloadFile, buildExportUrl, buildExportFilename } from "@/lib/utils/downloadFile";

interface ExportButtonProps {
  searchId: string;
  format: "csv" | "excel";
  label?: string;
  className?: string;
}

function showToast(message: string, role: "status" | "alert") {
  if (typeof document === "undefined") return;

  const container = document.createElement("div");
  container.setAttribute("role", role);
  container.style.cssText = [
    "position:fixed",
    "bottom:24px",
    "right:24px",
    "z-index:9999",
    "display:flex",
    "align-items:center",
    "gap:12px",
    "padding:14px 18px",
    "background:#253237",
    "border:1px solid rgba(118,159,205,0.5)",
    "border-radius:16px",
    "color:#F7FBFC",
    "font-size:13px",
    "font-weight:700",
    "font-family:inherit",
    "max-width:380px",
    "box-shadow:0 18px 45px rgba(37,50,55,0.24)",
  ].join(";");

  container.innerHTML = `
    <span style="display:inline-flex;width:22px;height:22px;border-radius:999px;background:#769FCD;color:#253237;align-items:center;justify-content:center;font-weight:900">${role === "status" ? "✓" : "!"}</span>
    <span>${message}</span>
    <button onclick="this.parentElement.remove()" style="background:none;border:none;color:#F7FBFC;cursor:pointer;padding:0;margin-left:4px;font-size:18px;line-height:1;font-weight:900">×</button>
  `;

  document.body.appendChild(container);
  setTimeout(() => { if (container.isConnected) container.remove(); }, role === "status" ? 5000 : 6000);
}

export function ExportButton({ searchId, format, label, className }: ExportButtonProps) {
  const [loading, setLoading] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const isCSV = format === "csv";
  const label_ = isCSV ? "CSV" : "Excel";
  const buttonId = isCSV ? "export-csv-button" : "export-excel-button";

  async function handleClick() {
    if (abortRef.current) abortRef.current.abort();

    const supabase = createClient();
    const { data: { session } } = await supabase.auth.getSession();
    const token = session?.access_token;

    if (!token) {
      showToast("Session expired. Please sign in again.", "alert");
      return;
    }

    const controller = new AbortController();
    abortRef.current = controller;

    const url = buildExportUrl(searchId, format, label);
    const filename = buildExportFilename(searchId, format);

    await downloadFile({
      url,
      filename,
      authToken: token,
      onStart: () => setLoading(true),
      onComplete: () => {
        setLoading(false);
        abortRef.current = null;
        showToast("Your leads have been exported successfully.", "status");
      },
      onError: (err) => {
        setLoading(false);
        abortRef.current = null;
        if (err.name !== "AbortError") showToast(err.message, "alert");
      },
    });
  }

  return (
    <button
      id={buttonId}
      onClick={handleClick}
      disabled={loading}
      className={[loading ? "btn-secondary cursor-wait" : "btn-secondary", "px-4 py-2.5 text-sm", className ?? ""].join(" ")}
    >
      {loading ? "Preparing…" : `Export ${label_}`}
    </button>
  );
}
