import { ShieldCheck } from "lucide-react";

export function TopBar() {
  return (
    <header className="bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between">
      <div>
        <h1 className="text-base sm:text-lg font-semibold text-navy">
          Pakistan Real-Estate Research &amp; Decision Support
        </h1>
        <p className="text-xs text-slate-500">
          Scope: Lahore Residential (Houses, Plots, Apartments)
        </p>
      </div>
      <div className="flex items-center gap-2 text-xs font-medium text-emeraldBrand bg-emeraldBrand-soft border border-emeraldBrand-border px-3 py-1.5 rounded-full">
        <ShieldCheck className="h-3.5 w-3.5" />
        <span>Evidence-First Mode</span>
      </div>
    </header>
  );
}
