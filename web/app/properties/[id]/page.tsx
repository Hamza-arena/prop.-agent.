"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, Info } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface PropertyDetail {
  id: number;
  title: string;
  description: string;
  property_type: string;
  purpose: string;
  price_pkr: number;
  price_formatted: string;
  price_label: string;
  area_sqft: number;
  original_area_value: number;
  original_area_unit: string;
  price_per_sqft: number;
  bedrooms: number | null;
  bathrooms: number | null;
  is_synthetic: boolean;
  is_stale: boolean;
  is_outlier: boolean;
  outlier_reason: string | null;
  last_updated: string;
  location: {
    raw: string;
    canonical_code: string | null;
    city: string;
    society: string | null;
    phase: string | null;
  };
  price_history: Array<{
    price_formatted: string;
    status: string;
    observed_at: string;
  }>;
}

interface ValuationEnvelope {
  status: string;
  confidence: string;
  confidence_score: number;
  warnings: string[];
  result: {
    estimate_formatted: string;
    low_formatted: string;
    high_formatted: string;
    asking_vs_estimate_pct: number | null;
    range_badge: string;
    comparables_count: number;
    coverage_level: string;
    model_version: string;
    limitation_note: string;
    comparables: Array<{
      property_id: number;
      title: string;
      location_name: string;
      area_sqft: number;
      asking_price_formatted: string;
      price_per_sqft: number;
      similarity_score: number;
    }>;
    top_features: Array<{
      feature: string;
      value: string;
      impact_pkr: number;
    }>;
  } | null;
}

const BADGE_MAP: Record<string, { label: string; style: string }> = {
  above_range: { label: "Above estimated range", style: "bg-amber-100 text-amber-900" },
  within_range: { label: "Within estimated range", style: "bg-emeraldBrand-soft text-emeraldBrand" },
  below_range: { label: "Below estimated range", style: "bg-blue-100 text-blue-900" },
};

export default function PropertyDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;

  const [prop, setProp] = useState<PropertyDetail | null>(null);
  const [val, setVal] = useState<ValuationEnvelope | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [pRes, vRes] = await Promise.all([
          fetch(`${API_BASE}/properties/${id}`),
          fetch(`${API_BASE}/properties/${id}/valuation`),
        ]);
        if (!pRes.ok) throw new Error("Property not found");
        const pData = (await pRes.json()) as PropertyDetail;
        const vData = vRes.ok ? ((await vRes.json()) as ValuationEnvelope) : null;
        if (active) {
          setProp(pData);
          setVal(vData);
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load property");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [id]);

  if (loading) {
    return <div className="h-64 bg-white rounded-xl border border-slate-200 animate-pulse" />;
  }

  if (error || !prop) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-800 p-5 rounded-xl text-sm">
        {error ?? "Property not found"}
      </div>
    );
  }

  const vResult = val?.result;
  const badge = vResult ? BADGE_MAP[vResult.range_badge] : undefined;

  return (
    <div className="space-y-6">
      <Link href="/discover" className="inline-flex items-center gap-1.5 text-sm text-navy hover:underline">
        <ArrowLeft className="h-4 w-4" />
        <span>Back to Property Discovery</span>
      </Link>

      <section className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="text-xs font-semibold uppercase px-2 py-0.5 rounded bg-slate-100 text-navy">
                {prop.property_type} • {prop.purpose}
              </span>
              {prop.is_synthetic && (
                <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-900">
                  Illustrative — not real market data
                </span>
              )}
              {prop.is_stale && (
                <span className="text-xs px-2 py-0.5 rounded bg-slate-200 text-slate-700">
                  Stale listing
                </span>
              )}
            </div>
            <h2 className="text-xl font-semibold text-navy">{prop.title}</h2>
            <p className="text-sm text-slate-600 mt-1">
              {prop.location.society ?? prop.location.raw} {prop.location.phase ?? ""}, {prop.location.city}
            </p>
          </div>

          <div className="text-right">
            <p className="text-xs text-slate-500">{prop.price_label}</p>
            <p className="text-2xl font-bold text-navy">{prop.price_formatted}</p>
            <p className="text-xs text-slate-500">
              {prop.original_area_value} {prop.original_area_unit} ({prop.area_sqft.toLocaleString()} sq ft)
            </p>
          </div>
        </div>

        <p className="text-sm text-slate-700">{prop.description}</p>
      </section>

      {vResult && (
        <section className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-semibold text-navy text-base">Fair-Value Estimate</h3>
            {badge && (
              <span className={`text-xs font-medium px-3 py-1 rounded-full ${badge.style}`}>
                {badge.label}
                {vResult.asking_vs_estimate_pct !== null
                  ? ` (${vResult.asking_vs_estimate_pct > 0 ? "+" : ""}${vResult.asking_vs_estimate_pct}%)`
                  : ""}
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Point Estimate</p>
              <p className="text-lg font-semibold text-navy">{vResult.estimate_formatted}</p>
            </div>
            <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Estimated Range (80% Conformal)</p>
              <p className="text-sm font-semibold text-navy">
                {vResult.low_formatted} — {vResult.high_formatted}
              </p>
            </div>
            <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
              <p className="text-xs text-slate-500">Confidence &amp; Coverage</p>
              <p className="text-sm font-semibold text-navy capitalize">
                {val?.confidence} ({vResult.comparables_count} comparables, {vResult.coverage_level} coverage)
              </p>
              <p className="text-[11px] text-slate-500">Model: {vResult.model_version}</p>
            </div>
          </div>

          <div className="flex items-start gap-2 text-xs text-slate-600 bg-slate-50 p-3 rounded-lg">
            <Info className="h-4 w-4 text-navy shrink-0 mt-0.5" />
            <span>{vResult.limitation_note}</span>
          </div>

          {vResult.top_features.length > 0 && (
            <div>
              <h4 className="text-sm font-semibold text-navy mb-2">Why this estimate? (Top Drivers)</h4>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                {vResult.top_features.map((f) => (
                  <div key={f.feature} className="p-2.5 border border-slate-200 rounded-lg">
                    <p className="font-medium text-navy">{f.feature}</p>
                    <p className="text-slate-600">Value: {f.value}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {vResult.comparables.length > 0 && (
            <div>
              <h4 className="text-sm font-semibold text-navy mb-2">Comparable Asking Listings</h4>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="py-2 pr-3">Property</th>
                      <th className="py-2 pr-3">Location</th>
                      <th className="py-2 pr-3">Area (sq ft)</th>
                      <th className="py-2 pr-3">Asking Price</th>
                      <th className="py-2">Similarity</th>
                    </tr>
                  </thead>
                  <tbody>
                    {vResult.comparables.map((c) => (
                      <tr key={c.property_id} className="border-b border-slate-100">
                        <td className="py-2 pr-3 font-medium text-navy">{c.title}</td>
                        <td className="py-2 pr-3">{c.location_name}</td>
                        <td className="py-2 pr-3">{c.area_sqft.toLocaleString()}</td>
                        <td className="py-2 pr-3">{c.asking_price_formatted}</td>
                        <td className="py-2">{(c.similarity_score * 100).toFixed(0)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
