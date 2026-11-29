"use client";

import { useState } from "react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface ComparedProperty {
  property_id: number;
  title: string;
  location_name: string;
  property_type: string;
  original_area_label: string;
  asking_price_formatted: string;
  price_per_sqft: number;
  estimated_value_formatted: string | null;
  asking_vs_estimate_pct: number | null;
  estimated_net_yield_pct: number | null;
  risk_status: string;
  is_stale: boolean;
  is_synthetic: boolean;
}

export default function ComparePage() {
  const [idsText, setIdsText] = useState("1, 2, 3");
  const [rows, setRows] = useState<ComparedProperty[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function runCompare(e: React.FormEvent) {
    e.preventDefault();
    const ids = idsText
      .split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isInteger(n) && n > 0);
    if (ids.length < 2 || ids.length > 4) {
      setError("Enter 2 to 4 property IDs separated by commas.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/compare`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ property_ids: ids }),
      });
      if (!res.ok) throw new Error(`Comparison failed (${res.status})`);
      const data = await res.json();
      setRows((data.properties as ComparedProperty[]) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compare");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-navy">Comparison Workspace</h2>
        <p className="text-sm text-slate-600">
          Compare 2–4 properties side-by-side across asking price, fair-value estimate, net yield, and risk status.
        </p>
      </div>

      <form onSubmit={runCompare} className="bg-white border border-slate-200 rounded-xl p-4 flex gap-2">
        <input
          value={idsText}
          onChange={(e) => setIdsText(e.target.value)}
          placeholder="Property IDs (e.g. 1, 2, 3)"
          className="flex-1 px-3 py-2 border border-slate-300 rounded-lg text-sm"
        />
        <button
          type="submit"
          disabled={loading}
          className="bg-navy text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-navy-light"
        >
          {loading ? "Comparing..." : "Compare"}
        </button>
      </form>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 p-4 rounded-xl text-sm">
          {error}
        </div>
      )}

      {rows.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl p-5 overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-slate-200 text-slate-600">
              <tr>
                <th className="py-2 pr-4">Metric</th>
                {rows.map((r) => (
                  <th key={r.property_id} className="py-2 pr-4 text-navy font-semibold">
                    #{r.property_id}: {r.title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              <tr>
                <td className="py-2 pr-4 font-medium">Location</td>
                {rows.map((r) => <td key={r.property_id} className="py-2 pr-4">{r.location_name}</td>)}
              </tr>
              <tr>
                <td className="py-2 pr-4 font-medium">Size</td>
                {rows.map((r) => <td key={r.property_id} className="py-2 pr-4">{r.original_area_label}</td>)}
              </tr>
              <tr>
                <td className="py-2 pr-4 font-medium">Asking Price</td>
                {rows.map((r) => <td key={r.property_id} className="py-2 pr-4 font-semibold">{r.asking_price_formatted}</td>)}
              </tr>
              <tr>
                <td className="py-2 pr-4 font-medium">Fair-Value Estimate</td>
                {rows.map((r) => <td key={r.property_id} className="py-2 pr-4">{r.estimated_value_formatted ?? "N/A"}</td>)}
              </tr>
              <tr>
                <td className="py-2 pr-4 font-medium">Asking vs Estimate</td>
                {rows.map((r) => (
                  <td key={r.property_id} className="py-2 pr-4">
                    {r.asking_vs_estimate_pct !== null ? `${r.asking_vs_estimate_pct}%` : "N/A"}
                  </td>
                ))}
              </tr>
              <tr>
                <td className="py-2 pr-4 font-medium">Est. Net Yield</td>
                {rows.map((r) => (
                  <td key={r.property_id} className="py-2 pr-4 text-emeraldBrand font-medium">
                    {r.estimated_net_yield_pct !== null ? `${r.estimated_net_yield_pct}%` : "N/A"}
                  </td>
                ))}
              </tr>
              <tr>
                <td className="py-2 pr-4 font-medium">Risk / Freshness</td>
                {rows.map((r) => (
                  <td key={r.property_id} className="py-2 pr-4">
                    {r.risk_status} {r.is_stale ? "• Stale" : ""}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
