"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, RefreshCw, Upload, XCircle } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface CoverageArea {
  area: string;
  canonical_code: string;
  property_type: string;
  total_count: number;
  canonical_count: number;
  stale_count: number;
  outlier_count: number;
  synthetic_count: number;
  coverage_level: string;
}

interface CoverageReport {
  total_properties: number;
  stale_properties: number;
  synthetic_properties: number;
  has_synthetic_data: boolean;
  areas: CoverageArea[];
}

interface ReviewItem {
  id: number;
  item_type: string;
  reference_id: string;
  confidence: number;
  reason: string;
  status: string;
}

export default function AdminPage() {
  const [coverage, setCoverage] = useState<CoverageReport | null>(null);
  const [reviewItems, setReviewItems] = useState<ReviewItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [manualTitle, setManualTitle] = useState("");
  const [manualType, setManualType] = useState("house");
  const [manualPrice, setManualPrice] = useState("");
  const [manualArea, setManualArea] = useState("");
  const [manualUnit, setManualUnit] = useState("marla");
  const [manualLocation, setManualLocation] = useState("");

  const loadAdminData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [covRes, revRes] = await Promise.all([
        fetch(`${API_BASE}/coverage`),
        fetch(`${API_BASE}/admin/review-queue?status=pending&limit=25`),
      ]);
      if (!covRes.ok || !revRes.ok) {
        throw new Error("Failed to load admin data from backend API");
      }
      setCoverage((await covRes.json()) as CoverageReport);
      setReviewItems((await revRes.json()) as ReviewItem[]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAdminData();
  }, [loadAdminData]);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setMessage(null);
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_BASE}/admin/ingestion/upload`, {
      method: "POST",
      body: form,
    });
    if (res.ok) {
      const data = await res.json();
      setMessage(
        `Ingested ${data.accepted_records} records (${data.flagged_records} flagged, ${data.rejected_records} rejected).`
      );
      await loadAdminData();
    } else {
      setError("File upload failed. Ensure valid CSV/JSON format.");
    }
  }

  async function handleManualSubmit(e: React.FormEvent) {
    e.preventDefault();
    setMessage(null);
    setError(null);
    const res = await fetch(`${API_BASE}/admin/ingestion/manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: manualTitle,
        property_type: manualType,
        price: manualPrice,
        area_value: manualArea,
        area_unit: manualUnit,
        location: manualLocation,
      }),
    });
    if (res.ok) {
      setMessage("Manual listing ingested and normalized.");
      setManualTitle("");
      setManualPrice("");
      setManualArea("");
      setManualLocation("");
      await loadAdminData();
    } else {
      setError("Failed to ingest manual listing. Check inputs.");
    }
  }

  async function resolveItem(id: number, decision: "approved" | "rejected") {
    const res = await fetch(`${API_BASE}/admin/review-queue/${id}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
    if (res.ok) {
      setReviewItems((prev) => prev.filter((item) => item.id !== id));
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-navy">Admin: Ingestion, Coverage &amp; Review Queue</h2>
          <p className="text-sm text-slate-600">
            Manage licensed/manual data ingestion, inspect market coverage, and review flagged records.
          </p>
        </div>
        <button
          onClick={() => void loadAdminData()}
          className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-medium bg-white border border-slate-300 rounded-lg hover:bg-slate-50"
        >
          <RefreshCw className="h-4 w-4" />
          <span>Refresh</span>
        </button>
      </div>

      {coverage?.has_synthetic_data && (
        <div className="bg-amber-50 border border-amber-200 text-amber-900 px-4 py-3 rounded-lg text-sm">
          <strong>Demo Data Notice:</strong> Dataset includes synthetic listings (
          {coverage.synthetic_properties} records) marked{" "}
          <em>Illustrative — not real market data</em>.
        </div>
      )}

      {message && (
        <div className="bg-emeraldBrand-soft border border-emeraldBrand-border text-navy px-4 py-3 rounded-lg text-sm">
          {message}
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <h3 className="font-semibold text-navy">Upload CSV / JSON Listings</h3>
          <label className="flex flex-col items-center justify-center border-2 border-dashed border-slate-300 rounded-lg p-6 cursor-pointer hover:border-navy">
            <Upload className="h-6 w-6 text-slate-500 mb-2" />
            <span className="text-sm font-medium text-navy">Select .csv or .json file</span>
            <span className="text-xs text-slate-500 mt-1">Max 10 MB</span>
            <input type="file" accept=".csv,.json" onChange={handleFileUpload} className="hidden" />
          </label>
        </section>

        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h3 className="font-semibold text-navy mb-3">Manual Property Entry</h3>
          <form onSubmit={handleManualSubmit} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              required
              placeholder="Title (e.g. 10 Marla House DHA Phase 6)"
              value={manualTitle}
              onChange={(e) => setManualTitle(e.target.value)}
              className="sm:col-span-2 px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <input
              required
              placeholder="Location (e.g. DHA Phase 6 Lahore)"
              value={manualLocation}
              onChange={(e) => setManualLocation(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <select
              value={manualType}
              onChange={(e) => setManualType(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            >
              <option value="house">House</option>
              <option value="plot">Plot</option>
              <option value="apartment">Apartment</option>
            </select>
            <input
              required
              placeholder="Asking Price (e.g. 4.5 crore)"
              value={manualPrice}
              onChange={(e) => setManualPrice(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <div className="flex gap-2">
              <input
                required
                placeholder="Area (e.g. 10)"
                value={manualArea}
                onChange={(e) => setManualArea(e.target.value)}
                className="w-1/2 px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
              <select
                value={manualUnit}
                onChange={(e) => setManualUnit(e.target.value)}
                className="w-1/2 px-3 py-2 border border-slate-300 rounded-lg text-sm"
              >
                <option value="marla">Marla</option>
                <option value="kanal">Kanal</option>
                <option value="sqft">Sq Ft</option>
              </select>
            </div>
            <button
              type="submit"
              className="sm:col-span-2 bg-navy text-white py-2 rounded-lg text-sm font-medium hover:bg-navy-light"
            >
              Ingest Listing
            </button>
          </form>
        </section>
      </div>

      <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h3 className="font-semibold text-navy mb-3">Market Coverage Indicator</h3>
        {loading ? (
          <p className="text-sm text-slate-500">Loading coverage...</p>
        ) : !coverage || coverage.areas.length === 0 ? (
          <p className="text-sm text-slate-500">No properties ingested yet. Run make seed or upload listings.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="border-b border-slate-200 text-slate-600">
                <tr>
                  <th className="py-2 pr-4">Area</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2 pr-4">Total</th>
                  <th className="py-2 pr-4">Canonical</th>
                  <th className="py-2 pr-4">Stale</th>
                  <th className="py-2 pr-4">Outliers</th>
                  <th className="py-2">Coverage</th>
                </tr>
              </thead>
              <tbody>
                {coverage.areas.map((row) => (
                  <tr key={`${row.canonical_code}-${row.property_type}`} className="border-b border-slate-100">
                    <td className="py-2 pr-4 font-medium text-navy">{row.area}</td>
                    <td className="py-2 pr-4 capitalize">{row.property_type}</td>
                    <td className="py-2 pr-4">{row.total_count}</td>
                    <td className="py-2 pr-4">{row.canonical_count}</td>
                    <td className="py-2 pr-4">{row.stale_count}</td>
                    <td className="py-2 pr-4">{row.outlier_count}</td>
                    <td className="py-2 capitalize">{row.coverage_level}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h3 className="font-semibold text-navy mb-3">Human Review Queue ({reviewItems.length})</h3>
        {reviewItems.length === 0 ? (
          <p className="text-sm text-slate-500">No pending items in review queue.</p>
        ) : (
          <div className="space-y-2">
            {reviewItems.map((item) => (
              <div
                key={item.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border border-slate-200 rounded-lg p-3"
              >
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wide text-navy bg-slate-100 px-2 py-0.5 rounded">
                    {item.item_type}
                  </span>
                  <p className="text-sm text-slate-800 mt-1">{item.reason}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => void resolveItem(item.id, "approved")}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium bg-emeraldBrand-soft text-emeraldBrand border border-emeraldBrand-border rounded-lg"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve
                  </button>
                  <button
                    onClick={() => void resolveItem(item.id, "rejected")}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium bg-red-50 text-red-700 border border-red-200 rounded-lg"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
