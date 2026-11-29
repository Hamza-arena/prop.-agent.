"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { List, MapPin, Search, SlidersHorizontal } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface SearchResultItem {
  property_id: number;
  evidence_id: string;
  title: string;
  property_type: string;
  purpose: string;
  price_pkr: number;
  price_formatted: string;
  area_sqft: number;
  original_area_value: number;
  original_area_unit: string;
  bedrooms: number | null;
  bathrooms: number | null;
  location_name: string;
  canonical_code: string | null;
  latitude: number | null;
  longitude: number | null;
  relevance_score: number;
  match_explanation: string;
  is_synthetic: boolean;
  is_stale: boolean;
  is_outlier: boolean;
}

interface RelaxedSuggestion {
  description: string;
  filters: Record<string, unknown>;
}

interface SearchEnvelope {
  status: string;
  confidence: string;
  warnings: string[];
  result: {
    query: string;
    total_matches: number;
    items: SearchResultItem[];
    relaxed_suggestions: RelaxedSuggestion[];
  } | null;
}

export default function DiscoverPage() {
  const [query, setQuery] = useState("");
  const [propertyType, setPropertyType] = useState<string>("");
  const [purpose, setPurpose] = useState<"sale" | "rent">("sale");
  const [maxPriceCrore, setMaxPriceCrore] = useState<string>("");
  const [sortBy, setSortBy] = useState<string>("relevance");
  const [viewMode, setViewMode] = useState<"list" | "map">("list");
  const [offset, setOffset] = useState(0);
  const limit = 12;

  const [data, setData] = useState<SearchEnvelope | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runSearch = useCallback(
    async (customOffset = 0, overrideFilters?: Record<string, unknown>) => {
      setLoading(true);
      setError(null);
      try {
        const filters: Record<string, unknown> = overrideFilters ?? {
          purpose,
          ...(propertyType ? { property_type: propertyType } : {}),
          ...(maxPriceCrore
            ? { max_price_pkr: Math.round(Number(maxPriceCrore) * 10_000_000) }
            : {}),
        };
        const res = await fetch(`${API_BASE}/search`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            query,
            filters,
            limit,
            offset: customOffset,
            sort_by: sortBy,
          }),
        });
        if (!res.ok) {
          throw new Error(`Search failed (${res.status})`);
        }
        setData((await res.json()) as SearchEnvelope);
        setOffset(customOffset);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to search properties");
      } finally {
        setLoading(false);
      }
    },
    [query, purpose, propertyType, maxPriceCrore, sortBy]
  );

  useEffect(() => {
    void runSearch(0);
  }, [runSearch]);

  const items = data?.result?.items ?? [];
  const total = data?.result?.total_matches ?? 0;
  const relaxed = data?.result?.relaxed_suggestions ?? [];

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runSearch(0);
          }}
          className="flex flex-col sm:flex-row gap-2"
        >
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder='Try: "DHA Lahore mein 2 crore ke andar 10 marla ghar"'
              className="w-full pl-9 pr-3 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-navy"
            />
          </div>
          <button
            type="submit"
            className="bg-navy text-white px-5 py-2.5 rounded-lg text-sm font-medium hover:bg-navy-light shrink-0"
          >
            Search
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-500">Examples:</span>
          {[
            "DHA Lahore mein 2 crore ke andar 10 marla ghar",
            "10 marla house in DHA Phase 6 Lahore",
            "5 marla plot in Bahria Town Lahore",
          ].map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setQuery(ex)}
              className="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-slate-200 text-navy"
            >
              {ex}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
        <aside className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm h-fit space-y-4">
          <div className="flex items-center gap-2 font-semibold text-navy text-sm">
            <SlidersHorizontal className="h-4 w-4" />
            <span>Filters</span>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-600">Purpose</label>
            <select
              value={purpose}
              onChange={(e) => setPurpose(e.target.value as "sale" | "rent")}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            >
              <option value="sale">Buy (Sale)</option>
              <option value="rent">Rent</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-600">Property Type</label>
            <select
              value={propertyType}
              onChange={(e) => setPropertyType(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            >
              <option value="">All Residential</option>
              <option value="house">House</option>
              <option value="plot">Plot</option>
              <option value="apartment">Apartment</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-600">Max Budget (Crore PKR)</label>
            <input
              type="number"
              step="0.5"
              min="0"
              value={maxPriceCrore}
              onChange={(e) => setMaxPriceCrore(e.target.value)}
              placeholder="e.g. 5"
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>

          <button
            type="button"
            onClick={() => void runSearch(0)}
            className="w-full bg-navy text-white py-2 rounded-lg text-sm font-medium hover:bg-navy-light"
          >
            Apply Filters
          </button>
        </aside>

        <div className="lg:col-span-3 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">
              Showing <strong>{items.length}</strong> of <strong>{total}</strong> canonical listings
            </p>
            <div className="flex items-center gap-2">
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="px-3 py-1.5 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="relevance">Sort: Relevance</option>
                <option value="price_asc">Asking Price: Low to High</option>
                <option value="price_desc">Asking Price: High to Low</option>
                <option value="newest">Newest Observed</option>
              </select>
              <div className="inline-flex border border-slate-300 rounded-lg overflow-hidden bg-white">
                <button
                  type="button"
                  onClick={() => setViewMode("list")}
                  className={`px-2.5 py-1.5 text-xs flex items-center gap-1 ${
                    viewMode === "list" ? "bg-navy text-white" : "text-slate-700"
                  }`}
                >
                  <List className="h-3.5 w-3.5" /> List
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("map")}
                  className={`px-2.5 py-1.5 text-xs flex items-center gap-1 ${
                    viewMode === "map" ? "bg-navy text-white" : "text-slate-700"
                  }`}
                >
                  <MapPin className="h-3.5 w-3.5" /> Map
                </button>
              </div>
            </div>
          </div>

          {data?.warnings && data.warnings.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 text-amber-900 px-3.5 py-2.5 rounded-lg text-xs">
              {data.warnings.join(" ")}
            </div>
          )}

          {loading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {[1, 2, 3, 4].map((n) => (
                <div key={n} className="h-44 bg-white border border-slate-200 rounded-xl animate-pulse" />
              ))}
            </div>
          ) : error ? (
            <div className="bg-red-50 border border-red-200 text-red-800 p-4 rounded-xl text-sm flex items-center justify-between">
              <span>{error}</span>
              <button
                onClick={() => void runSearch(offset)}
                className="px-3 py-1 bg-white border border-red-300 rounded-lg text-xs font-medium"
              >
                Retry
              </button>
            </div>
          ) : items.length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-xl p-6 text-center space-y-3">
              <p className="text-sm font-medium text-navy">No matching properties found.</p>
              {relaxed.length > 0 && (
                <div className="flex flex-wrap justify-center gap-2">
                  {relaxed.map((s) => (
                    <button
                      key={s.description}
                      onClick={() => void runSearch(0, s.filters)}
                      className="px-3 py-1.5 bg-emeraldBrand-soft text-emeraldBrand border border-emeraldBrand-border rounded-lg text-xs font-medium"
                    >
                      {s.description}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : viewMode === "map" ? (
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <p className="text-sm font-medium text-navy">
                Lahore Coordinate Preview (OpenStreetMap-compatible coordinates)
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                {items.map((item) => (
                  <div key={item.property_id} className="p-3 border border-slate-200 rounded-lg">
                    <p className="font-semibold text-navy">{item.title}</p>
                    <p className="text-slate-600">{item.location_name}</p>
                    <p className="text-emeraldBrand font-medium mt-1">
                      Asking price: {item.price_formatted}
                    </p>
                    <p className="text-slate-500">
                      Lat/Lng: {item.latitude ?? "N/A"}, {item.longitude ?? "N/A"}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {items.map((item) => (
                <Link
                  key={item.property_id}
                  href={`/properties/${item.property_id}`}
                  className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:border-navy transition-colors flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-[11px] font-medium uppercase px-2 py-0.5 rounded bg-slate-100 text-navy">
                        {item.property_type}
                      </span>
                      <div className="flex gap-1">
                        {item.is_synthetic && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-900">
                            Illustrative
                          </span>
                        )}
                        {item.is_stale && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-200 text-slate-700">
                            Stale
                          </span>
                        )}
                      </div>
                    </div>
                    <h3 className="font-semibold text-navy text-sm line-clamp-2">{item.title}</h3>
                    <p className="text-xs text-slate-500 mt-1">{item.location_name}</p>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 flex items-end justify-between">
                    <div>
                      <p className="text-[11px] text-slate-500">Asking price</p>
                      <p className="text-base font-semibold text-emeraldBrand" title={`PKR ${item.price_pkr.toLocaleString()}`}>
                        {item.price_formatted}
                      </p>
                    </div>
                    <div className="text-right text-xs text-slate-600">
                      <p>
                        {item.original_area_value} {item.original_area_unit}
                      </p>
                      {item.bedrooms && <p>{item.bedrooms} Beds</p>}
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          )}

          {total > limit && (
            <div className="flex items-center justify-between pt-2">
              <button
                disabled={offset === 0}
                onClick={() => void runSearch(Math.max(0, offset - limit))}
                className="px-3 py-1.5 border border-slate-300 rounded-lg text-xs disabled:opacity-40 bg-white"
              >
                Previous
              </button>
              <button
                disabled={offset + limit >= total}
                onClick={() => void runSearch(offset + limit)}
                className="px-3 py-1.5 border border-slate-300 rounded-lg text-xs disabled:opacity-40 bg-white"
              >
                Next
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
