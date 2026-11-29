"use client";

import { useCallback, useEffect, useState } from "react";
import { Bell, Download, FileText } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface AlertItem {
  id: number;
  message: string;
  is_read: boolean;
  created_at: string;
}

interface ReportItem {
  id: number;
  title: string;
  format: string;
  created_at: string;
}

export default function SettingsPage() {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [reportTitle, setReportTitle] = useState("Lahore Property Research Summary");
  const [reportFormat, setReportFormat] = useState<"html" | "pdf">("pdf");
  const [message, setMessage] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [aRes, rRes] = await Promise.all([
        fetch(`${API_BASE}/alerts`),
        fetch(`${API_BASE}/reports`),
      ]);
      if (aRes.ok) setAlerts((await aRes.json()) as AlertItem[]);
      if (rRes.ok) setReports((await rRes.json()) as ReportItem[]);
    } catch {
      // ignore if backend offline
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function generateReport(e: React.FormEvent) {
    e.preventDefault();
    setMessage(null);
    const res = await fetch(`${API_BASE}/reports`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: reportTitle,
        summary: "Research summary generated from PropAgent AI workspace.",
        format: reportFormat,
        evidence_ids: ["prop:1", "model:xgb-conformal-v1"],
        assumptions: ["Vacancy 8.33%", "Transaction costs 8.0% (placeholder)"],
      }),
    });
    if (res.ok) {
      setMessage("Report generated with standard limitations section.");
      await loadData();
    }
  }

  async function markRead(id: number) {
    await fetch(`${API_BASE}/alerts/${id}/read`, { method: "POST" });
    setAlerts((prev) => prev.map((a) => (a.id === id ? { ...a, is_read: true } : a)));
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-navy">Watchlist, Alerts, Reports &amp; Settings</h2>
        <p className="text-sm text-slate-600">
          Manage saved-search alerts, download research reports (PDF/HTML), and review privacy controls.
        </p>
      </div>

      {message && (
        <div className="bg-emeraldBrand-soft border border-emeraldBrand-border text-navy px-4 py-3 rounded-lg text-sm">
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
          <div className="flex items-center gap-2 font-semibold text-navy text-sm">
            <Bell className="h-4 w-4 text-emeraldBrand" />
            <span>In-App Alerts ({alerts.length})</span>
          </div>
          {alerts.length === 0 ? (
            <p className="text-xs text-slate-500">No alerts yet. Saved searches trigger alerts when matching listings are ingested.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {alerts.map((a) => (
                <div
                  key={a.id}
                  className={`p-3 rounded-lg border flex items-center justify-between gap-2 ${
                    a.is_read ? "bg-slate-50 border-slate-200" : "bg-emeraldBrand-soft/40 border-emeraldBrand-border"
                  }`}
                >
                  <span>{a.message}</span>
                  {!a.is_read && (
                    <button
                      onClick={() => void markRead(a.id)}
                      className="px-2 py-1 bg-white border border-slate-300 rounded text-[11px]"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
          <div className="flex items-center gap-2 font-semibold text-navy text-sm">
            <FileText className="h-4 w-4 text-navy" />
            <span>Generate Research Report</span>
          </div>
          <form onSubmit={generateReport} className="flex flex-col sm:flex-row gap-2">
            <input
              value={reportTitle}
              onChange={(e) => setReportTitle(e.target.value)}
              className="flex-1 px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <select
              value={reportFormat}
              onChange={(e) => setReportFormat(e.target.value as "html" | "pdf")}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            >
              <option value="pdf">PDF</option>
              <option value="html">HTML</option>
            </select>
            <button
              type="submit"
              className="bg-navy text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-navy-light"
            >
              Generate
            </button>
          </form>

          {reports.length > 0 && (
            <div className="space-y-2 text-xs">
              {reports.map((r) => (
                <div key={r.id} className="flex items-center justify-between p-2.5 border border-slate-200 rounded-lg">
                  <span className="font-medium text-navy">
                    {r.title} ({r.format.toUpperCase()})
                  </span>
                  <a
                    href={`${API_BASE}/reports/${r.id}/download`}
                    className="inline-flex items-center gap-1 text-emeraldBrand font-medium hover:underline"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download
                  </a>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
