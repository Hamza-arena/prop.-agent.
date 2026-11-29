"use client";

import Link from "next/link";
import { useState } from "react";
import { ChevronDown, ChevronUp, Send, ThumbsDown, ThumbsUp } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface StepTrace {
  agent_name: string;
  status: string;
  latency_ms: number;
  confidence: string;
  warnings: string[];
  evidence_ids: string[];
}

interface Recommendation {
  rank: number;
  property_id: number;
  title: string;
  location_name: string;
  asking_price_formatted: string;
  estimated_value_formatted: string | null;
  net_yield_pct: number | null;
  score: number;
  reasons: string[];
  trade_offs: string[];
  evidence_ids: string[];
}

interface ResearchResponse {
  session_id: number | null;
  trace_id: string;
  intent: string;
  agents_invoked: string[];
  status: string;
  summary: string;
  confidence: string;
  warnings: string[];
  evidence_ids: string[];
  recommendations: Recommendation[];
  steps: StepTrace[];
  verifier_passed: boolean;
  verifier_notes: string[];
}

const STEPPER_STAGES = [
  "Searching",
  "Valuing",
  "Modeling Yield",
  "Analyzing Risk",
  "Verifying & Synthesizing",
];

export default function AssistantPage() {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ResearchResponse | null>(null);
  const [showTrace, setShowTrace] = useState(true);
  const [feedbackSent, setFeedbackSent] = useState<number | null>(null);

  async function runResearch(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    setFeedbackSent(null);
    try {
      const res = await fetch(`${API_BASE}/research`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      });
      if (!res.ok) throw new Error(`Research failed (${res.status})`);
      setData((await res.json()) as ResearchResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run research");
    } finally {
      setLoading(false);
    }
  }

  async function sendFeedback(rating: 1 | -1) {
    if (!data?.session_id) return;
    await fetch(`${API_BASE}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: data.session_id, rating }),
    });
    setFeedbackSent(rating);
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-navy">AI Research Assistant</h2>
        <p className="text-sm text-slate-600">
          Multi-agent research with conditional routing, evidence citations, and inspectable decision trace.
        </p>
      </div>

      <form onSubmit={runResearch} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm flex gap-2">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder='Ask e.g. "Find best 10 marla house in DHA Phase 6 with rental yield and valuation"'
          className="flex-1 px-3 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-navy"
        />
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 bg-navy text-white px-5 py-2.5 rounded-lg text-sm font-medium hover:bg-navy-light disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          <span>{loading ? "Researching..." : "Run Research"}</span>
        </button>
      </form>

      {(loading || data) && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap gap-2 items-center text-xs">
          {STEPPER_STAGES.map((stage) => (
            <span
              key={stage}
              className={`px-2.5 py-1 rounded-full font-medium ${
                loading
                  ? "bg-slate-100 text-slate-600 animate-pulse"
                  : "bg-emeraldBrand-soft text-emeraldBrand border border-emeraldBrand-border"
              }`}
            >
              {stage}
            </span>
          ))}
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 p-4 rounded-xl text-sm">
          {error}
        </div>
      )}

      {data && (
        <div className="space-y-4">
          <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs">
                <span className="px-2 py-0.5 rounded bg-slate-100 text-navy font-medium">
                  Intent: {data.intent}
                </span>
                <span className="px-2 py-0.5 rounded bg-emeraldBrand-soft text-emeraldBrand font-medium capitalize">
                  Confidence: {data.confidence}
                </span>
                <span className="text-slate-500">Trace: {data.trace_id}</span>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void sendFeedback(1)}
                  className={`p-1.5 rounded border ${
                    feedbackSent === 1 ? "bg-emeraldBrand-soft border-emeraldBrand" : "border-slate-200"
                  }`}
                  aria-label="Helpful"
                >
                  <ThumbsUp className="h-4 w-4 text-navy" />
                </button>
                <button
                  type="button"
                  onClick={() => void sendFeedback(-1)}
                  className={`p-1.5 rounded border ${
                    feedbackSent === -1 ? "bg-red-50 border-red-300" : "border-slate-200"
                  }`}
                  aria-label="Not helpful"
                >
                  <ThumbsDown className="h-4 w-4 text-navy" />
                </button>
              </div>
            </div>

            <p className="text-sm text-slate-800">{data.summary}</p>

            {data.warnings.length > 0 && (
              <div className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-xs">
                {data.warnings.join(" ")}
              </div>
            )}

            <div className="text-xs text-slate-500">
              Evidence IDs ({data.evidence_ids.length}): {data.evidence_ids.slice(0, 8).join(", ")}
            </div>
          </section>

          {data.recommendations.length > 0 && (
            <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3">
              <h3 className="font-semibold text-navy text-sm">Ranked Shortlist (&ldquo;Why this result?&rdquo;)</h3>
              <div className="space-y-3">
                {data.recommendations.map((rec) => (
                  <div key={rec.property_id} className="border border-slate-200 rounded-lg p-4">
                    <div className="flex flex-wrap justify-between gap-2">
                      <div>
                        <span className="text-xs font-semibold text-emeraldBrand">#{rec.rank} (Score {rec.score})</span>
                        <Link href={`/properties/${rec.property_id}`} className="block font-semibold text-navy text-sm hover:underline">
                          {rec.title}
                        </Link>
                        <p className="text-xs text-slate-500">{rec.location_name}</p>
                      </div>
                      <div className="text-right text-xs">
                        <p className="font-semibold text-navy">Asking: {rec.asking_price_formatted}</p>
                        {rec.estimated_value_formatted && (
                          <p className="text-slate-600">Estimate: {rec.estimated_value_formatted}</p>
                        )}
                        {rec.net_yield_pct !== null && (
                          <p className="text-emeraldBrand">Est. Net Yield: {rec.net_yield_pct}%</p>
                        )}
                      </div>
                    </div>
                    <ul className="mt-2 text-xs text-slate-700 list-disc list-inside">
                      {rec.reasons.map((r) => (
                        <li key={r}>{r}</li>
                      ))}
                    </ul>
                    {rec.trade_offs.length > 0 && (
                      <p className="mt-1 text-xs text-amber-800">Trade-offs: {rec.trade_offs.join(" ")}</p>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
            <button
              type="button"
              onClick={() => setShowTrace(!showTrace)}
              className="w-full flex items-center justify-between text-sm font-semibold text-navy"
            >
              <span>Agent Decision Trace ({data.steps.length} steps)</span>
              {showTrace ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
            {showTrace && (
              <div className="mt-3 space-y-2 text-xs">
                {data.steps.map((st, i) => (
                  <div key={`${st.agent_name}-${i}`} className="p-3 bg-slate-50 rounded-lg border border-slate-200 flex justify-between">
                    <div>
                      <span className="font-semibold text-navy uppercase">{st.agent_name}</span>
                      <span className="ml-2 text-slate-600">status: {st.status}</span>
                    </div>
                    <div className="text-slate-500">
                      {st.latency_ms} ms • conf: {st.confidence}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
