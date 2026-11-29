import Link from "next/link";
import { ArrowRight, Calculator, Compass, FileSearch, MessageSquareText } from "lucide-react";
import { DisclaimerBanner } from "@/components/layout/DisclaimerBanner";

const MODULES = [
  {
    title: "Property Discovery",
    description: "Hybrid search across Lahore residential properties with English, Urdu, and Roman Urdu support.",
    href: "/discover",
    icon: Compass,
    phase: "Phase 2",
  },
  {
    title: "AI Research Assistant",
    description: "Evidence-backed multi-agent research with valuation, risk signals, and decision trace.",
    href: "/assistant",
    icon: MessageSquareText,
    phase: "Phase 5",
  },
  {
    title: "Investment Simulator",
    description: "Deterministic gross/net yield, cash flow, and payback modeling with editable assumptions.",
    href: "/simulator",
    icon: Calculator,
    phase: "Phase 4",
  },
  {
    title: "Document Completeness & Red-Flag Extraction",
    description: "OCR-assisted field extraction and completeness checks. Never claims legal verification.",
    href: "/documents",
    icon: FileSearch,
    phase: "Phase 6",
  },
];

export default function HomePage() {
  return (
    <div className="space-y-6">
      <DisclaimerBanner />

      <section className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <span className="inline-block text-xs font-medium px-2.5 py-0.5 rounded bg-slate-100 text-navy mb-2">
              Illustrative — not real market data
            </span>
            <h2 className="text-xl font-semibold text-navy">
              Welcome to PropAgent AI
            </h2>
            <p className="text-sm text-slate-600 mt-1 max-w-2xl">
              Research Lahore residential properties using deterministic financial math,
              evidence-linked valuations, and transparent uncertainty indicators.
            </p>
          </div>
          <Link
            href="/discover"
            className="inline-flex items-center gap-2 bg-navy text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-navy-light transition-colors shrink-0"
          >
            <span>Explore Discovery</span>
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {MODULES.map((mod) => {
          const Icon = mod.icon;
          return (
            <div
              key={mod.title}
              className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-3">
                  <div className="p-2 rounded-lg bg-emeraldBrand-soft text-emeraldBrand">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="text-xs font-medium text-slate-500 bg-slate-100 px-2 py-0.5 rounded">
                    {mod.phase}
                  </span>
                </div>
                <h3 className="font-semibold text-navy text-base">{mod.title}</h3>
                <p className="text-sm text-slate-600 mt-1">{mod.description}</p>
              </div>
            </div>
          );
        })}
      </section>
    </div>
  );
}
