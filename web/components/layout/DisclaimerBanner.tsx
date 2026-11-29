import { AlertTriangle } from "lucide-react";

export function DisclaimerBanner() {
  return (
    <div
      role="note"
      className="bg-emeraldBrand-soft border border-emeraldBrand-border text-navy px-4 py-2.5 rounded-lg flex items-start gap-2.5 text-xs sm:text-sm"
    >
      <AlertTriangle className="h-4 w-4 text-emeraldBrand shrink-0 mt-0.5" />
      <p>
        <strong>Decision-support notice:</strong> Valuations and yields are
        assumption-based estimates, not confirmed transaction prices or
        guaranteed returns. Asking prices reflect seller listings.
      </p>
    </div>
  );
}
