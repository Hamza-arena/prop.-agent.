/* Shared Chart.js theme for PropAgent AI (Direction A tokens + PKR formatting) */
(function () {
  function formatPkrShort(val) {
    const n = Number(val);
    if (!Number.isFinite(n)) return String(val);
    if (Math.abs(n) >= 10000000) return "PKR " + (n / 10000000).toFixed(2) + " Cr";
    if (Math.abs(n) >= 100000) return "PKR " + (n / 100000).toFixed(1) + " Lakh";
    return "PKR " + n.toLocaleString();
  }

  document.addEventListener("DOMContentLoaded", () => {
    const host = document.getElementById("dashboard-charts");
    if (!host || typeof Chart === "undefined") return;
    let charts = {};
    try {
      charts = JSON.parse(host.getAttribute("data-charts") || "{}");
    } catch {
      return;
    }

    const styles = getComputedStyle(document.documentElement);
    const primary = styles.getPropertyValue("--primary").trim() || "#0F5C4D";
    const signal = styles.getPropertyValue("--signal").trim() || "#D99A00";
    const info = styles.getPropertyValue("--info").trim() || "#2A5C8A";
    const ink3 = styles.getPropertyValue("--ink-3").trim() || "#5F6F77";
    const danger = styles.getPropertyValue("--danger").trim() || "#B3261E";
    const ok = styles.getPropertyValue("--ok").trim() || "#2E7D4F";

    const mk = (id, type, labels, datasets, isMoney) => {
      const el = document.getElementById("chart_" + id);
      if (!el || !labels) return;
      new Chart(el, {
        type,
        data: { labels, datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: datasets.length > 1 },
            tooltip: {
              callbacks: {
                label: (ctx) => {
                  const v = ctx.parsed.y !== undefined ? ctx.parsed.y : ctx.parsed;
                  return (ctx.dataset.label ? ctx.dataset.label + ": " : "") + (isMoney ? formatPkrShort(v) : v);
                },
              },
            },
          },
          scales:
            type === "doughnut"
              ? undefined
              : {
                  y: {
                    ticks: {
                      callback: (v) => (isMoney ? formatPkrShort(v) : v),
                    },
                  },
                },
        },
      });
    };

    if (charts.sales_trend) mk("sales_trend", "line", charts.sales_trend.labels, [{ label: "Sales", data: charts.sales_trend.counts, borderColor: primary, tension: 0.2 }], false);
    if (charts.sales_velocity) mk("sales_velocity", "bar", charts.sales_velocity.labels, [{ label: "Avg Days", data: charts.sales_velocity.avg_days, backgroundColor: info }], false);
    if (charts.inventory_donut) mk("inventory_donut", "doughnut", charts.inventory_donut.labels, [{ data: charts.inventory_donut.counts, backgroundColor: [ok, signal, info, primary, danger, ink3] }], false);
    if (charts.remaining_by_city_type) mk("remaining_by_city_type", "bar", charts.remaining_by_city_type.labels, [{ label: "Available", data: charts.remaining_by_city_type.counts, backgroundColor: primary }], false);
    if (charts.sales_by_type) mk("sales_by_type", "bar", charts.sales_by_type.labels, [{ label: "Sold", data: charts.sales_by_type.counts, backgroundColor: info }], false);
    if (charts.payments_aging) mk("payments_aging", "bar", charts.payments_aging.labels, [{ label: "PKR", data: charts.payments_aging.amounts_pkr, backgroundColor: [ok, signal, danger] }], true);
    if (charts.sales_funnel) mk("sales_funnel", "bar", charts.sales_funnel.labels, [{ label: "Count", data: charts.sales_funnel.counts, backgroundColor: primary }], false);
    if (charts.offers_per_property) mk("offers_per_property", "bar", charts.offers_per_property.labels, [{ label: "Offers", data: charts.offers_per_property.counts, backgroundColor: info }], false);
    if (charts.waiting_list_depth) mk("waiting_list_depth", "bar", charts.waiting_list_depth.labels, [{ label: "Waitlisted", data: charts.waiting_list_depth.counts, backgroundColor: signal }], false);
    if (charts.asking_vs_sold) {
      mk(
        "asking_vs_sold",
        "bar",
        charts.asking_vs_sold.labels,
        [
          { label: "Asking", data: charts.asking_vs_sold.asking_pkr, backgroundColor: ink3 },
          { label: "Sold", data: charts.asking_vs_sold.sold_pkr, backgroundColor: primary },
          { label: "AI Est", data: charts.asking_vs_sold.ai_estimate_pkr, backgroundColor: signal },
        ],
        true
      );
    }
    if (charts.agent_performance) mk("agent_performance", "bar", charts.agent_performance.labels, [{ label: "Sales", data: charts.agent_performance.counts, backgroundColor: ok }], false);
    if (charts.pending_work) mk("pending_work", "bar", charts.pending_work.labels, [{ label: "Items", data: charts.pending_work.counts, backgroundColor: danger }], false);
  });
})();
