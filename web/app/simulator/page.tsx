"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

interface Projection {
  year: number;
  projected_property_value_pkr: number;
  projected_annual_rent_pkr: number;
  cumulative_net_cash_flow_pkr: number;
  total_projected_return_pct: number;
}

interface InvestmentResult {
  purchase_price_pkr: number;
  estimated_monthly_rent_pkr: number;
  rent_estimation_method: string;
  rent_confidence: string;
  total_investment_pkr: number;
  transaction_costs_pkr: number;
  annual_gross_rent_pkr: number;
  effective_annual_rent_pkr: number;
  annual_expenses_pkr: number;
  gross_yield_pct: number;
  net_yield_pct: number;
  monthly_mortgage_payment_pkr: number;
  monthly_cash_flow_pkr: number;
  cash_on_cash_roi_pct: number;
  payback_years: number | null;
  break_even_occupancy_pct: number | null;
  projections: Projection[];
  limitation_note: string;
}

function formatPkr(amount: number): string {
  if (Math.abs(amount) >= 10_000_000) {
    return `PKR ${(amount / 10_000_000).toFixed(2)} Crore`;
  }
  if (Math.abs(amount) >= 100_000) {
    return `PKR ${(amount / 100_000).toFixed(2)} Lakh`;
  }
  return `PKR ${amount.toLocaleString()}`;
}

export default function SimulatorPage() {
  const [pricePkr, setPricePkr] = useState(40_000_000);
  const [monthlyRent, setMonthlyRent] = useState(180_000);
  const [txCostPct, setTxCostPct] = useState(8.0);
  const [renovation, setRenovation] = useState(500_000);
  const [annualMaint, setAnnualMaint] = useState(120_000);
  const [annualTax, setAnnualTax] = useState(30_000);
  const [vacancyPct, setVacancyPct] = useState(8.33);
  const [useFinancing, setUseFinancing] = useState(false);
  const [downPaymentPct, setDownPaymentPct] = useState(30);
  const [interestPct, setInterestPct] = useState(18);
  const [tenureYears, setTenureYears] = useState(15);
  const [appreciationPct, setAppreciationPct] = useState(8);
  const [rentGrowthPct, setRentGrowthPct] = useState(6);

  const [result, setResult] = useState<InvestmentResult | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  const simulate = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/investment/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          purchase_price_pkr: pricePkr,
          monthly_rent_pkr: monthlyRent,
          transaction_cost_pct: txCostPct,
          renovation_cost_pkr: renovation,
          annual_maintenance_pkr: annualMaint,
          annual_property_tax_pkr: annualTax,
          vacancy_rate_pct: vacancyPct,
          use_financing: useFinancing,
          down_payment_pct: downPaymentPct,
          annual_interest_rate_pct: interestPct,
          loan_tenure_years: tenureYears,
          annual_appreciation_pct: appreciationPct,
          annual_rent_growth_pct: rentGrowthPct,
        }),
      });
      if (!res.ok) throw new Error("Simulation failed");
      const envelope = await res.json();
      setResult(envelope.result as InvestmentResult);
      setWarnings((envelope.warnings as string[]) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to simulate");
    }
  }, [
    pricePkr,
    monthlyRent,
    txCostPct,
    renovation,
    annualMaint,
    annualTax,
    vacancyPct,
    useFinancing,
    downPaymentPct,
    interestPct,
    tenureYears,
    appreciationPct,
    rentGrowthPct,
  ]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void simulate();
    }, 150);
    return () => clearTimeout(timer);
  }, [simulate]);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-navy">Investment &amp; Rental Yield Simulator</h2>
        <p className="text-sm text-slate-600">
          Deterministic financial modeling with editable assumptions. Gross and net yields are always shown separately.
        </p>
      </div>

      <div className="bg-amber-50 border border-amber-200 text-amber-900 px-4 py-3 rounded-lg text-xs flex items-start gap-2">
        <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
        <span>
          <strong>Assumption-based estimates only — never guaranteed returns.</strong>{" "}
          Tax and transaction cost rates change by year and province; verify current rates before deciding.
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h3 className="font-semibold text-navy text-sm">Editable Assumptions</h3>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-600">Purchase Price (PKR)</label>
            <input
              type="number"
              value={pricePkr}
              onChange={(e) => setPricePkr(Math.max(100_000, Number(e.target.value)))}
              className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
            />
            <p className="text-[11px] text-slate-500">{formatPkr(pricePkr)}</p>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-600">Monthly Rent (PKR)</label>
            <input
              type="number"
              value={monthlyRent}
              onChange={(e) => setMonthlyRent(Math.max(0, Number(e.target.value)))}
              className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-xs font-medium text-slate-600">Tx Costs (%)</label>
              <input
                type="number"
                step="0.5"
                value={txCostPct}
                onChange={(e) => setTxCostPct(Math.max(0, Number(e.target.value)))}
                className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Vacancy (%)</label>
              <input
                type="number"
                step="0.5"
                value={vacancyPct}
                onChange={(e) => setVacancyPct(Math.min(100, Math.max(0, Number(e.target.value))))}
                className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-xs font-medium text-slate-600">Renovation (PKR)</label>
              <input
                type="number"
                value={renovation}
                onChange={(e) => setRenovation(Math.max(0, Number(e.target.value)))}
                className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Maint. / yr (PKR)</label>
              <input
                type="number"
                value={annualMaint}
                onChange={(e) => setAnnualMaint(Math.max(0, Number(e.target.value)))}
                className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-xs font-medium text-slate-600">Tax / yr</label>
              <input
                type="number"
                value={annualTax}
                onChange={(e) => setAnnualTax(Math.max(0, Number(e.target.value)))}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-lg text-xs"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Apprec. %</label>
              <input
                type="number"
                step="0.5"
                value={appreciationPct}
                onChange={(e) => setAppreciationPct(Number(e.target.value))}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-lg text-xs"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Rent Gr. %</label>
              <input
                type="number"
                step="0.5"
                value={rentGrowthPct}
                onChange={(e) => setRentGrowthPct(Number(e.target.value))}
                className="w-full px-2 py-1.5 border border-slate-300 rounded-lg text-xs"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs font-medium text-navy pt-2">
            <input
              type="checkbox"
              checked={useFinancing}
              onChange={(e) => setUseFinancing(e.target.checked)}
            />
            Include Mortgage Financing
          </label>

          {useFinancing && (
            <div className="grid grid-cols-3 gap-2 pt-1">
              <div>
                <label className="text-[11px] text-slate-600">Down %</label>
                <input
                  type="number"
                  value={downPaymentPct}
                  onChange={(e) => setDownPaymentPct(Number(e.target.value))}
                  className="w-full px-2 py-1 border border-slate-300 rounded text-xs"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-600">Rate %</label>
                <input
                  type="number"
                  value={interestPct}
                  onChange={(e) => setInterestPct(Number(e.target.value))}
                  className="w-full px-2 py-1 border border-slate-300 rounded text-xs"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-600">Years</label>
                <input
                  type="number"
                  value={tenureYears}
                  onChange={(e) => setTenureYears(Math.max(1, Number(e.target.value)))}
                  className="w-full px-2 py-1 border border-slate-300 rounded text-xs"
                />
              </div>
            </div>
          )}
        </section>

        <section className="lg:col-span-2 space-y-4">
          {error && (
            <div className="bg-red-50 border border-red-200 text-red-800 p-4 rounded-xl text-sm">
              {error}
            </div>
          )}

          {warnings.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 text-amber-900 p-3 rounded-lg text-xs">
              {warnings.join(" ")}
            </div>
          )}

          {result && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="bg-white border border-slate-200 rounded-xl p-4">
                  <p className="text-xs text-slate-500">Gross Yield (Est.)</p>
                  <p className="text-xl font-bold text-navy">{result.gross_yield_pct}%</p>
                </div>
                <div className="bg-white border border-emeraldBrand-border rounded-xl p-4 bg-emeraldBrand-soft/40">
                  <p className="text-xs text-slate-600">Net Yield (Est.)</p>
                  <p className="text-xl font-bold text-emeraldBrand">{result.net_yield_pct}%</p>
                </div>
                <div className="bg-white border border-slate-200 rounded-xl p-4">
                  <p className="text-xs text-slate-500">Monthly Cash Flow</p>
                  <p className="text-base font-bold text-navy">
                    {formatPkr(result.monthly_cash_flow_pkr)}
                  </p>
                </div>
                <div className="bg-white border border-slate-200 rounded-xl p-4">
                  <p className="text-xs text-slate-500">Payback / Break-even</p>
                  <p className="text-sm font-semibold text-navy">
                    {result.payback_years !== null ? `${result.payback_years} yrs` : "N/A"} •{" "}
                    {result.break_even_occupancy_pct !== null
                      ? `${result.break_even_occupancy_pct}% occ.`
                      : "N/A"}
                  </p>
                </div>
              </div>

              <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
                <h3 className="font-semibold text-navy text-sm">5 &amp; 10-Year Projections</h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="py-2 pr-3">Horizon</th>
                        <th className="py-2 pr-3">Projected Value</th>
                        <th className="py-2 pr-3">Annual Rent</th>
                        <th className="py-2 pr-3">Cumulative Net Cash Flow</th>
                        <th className="py-2">Total Return %</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.projections.map((p) => (
                        <tr key={p.year} className="border-b border-slate-100">
                          <td className="py-2 pr-3 font-medium text-navy">Year {p.year}</td>
                          <td className="py-2 pr-3">{formatPkr(p.projected_property_value_pkr)}</td>
                          <td className="py-2 pr-3">{formatPkr(p.projected_annual_rent_pkr)}</td>
                          <td className="py-2 pr-3">{formatPkr(p.cumulative_net_cash_flow_pkr)}</td>
                          <td className="py-2 font-semibold text-emeraldBrand">
                            {p.total_projected_return_pct}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="text-[11px] text-slate-500">{result.limitation_note}</p>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
