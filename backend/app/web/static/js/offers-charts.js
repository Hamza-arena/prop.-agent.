/* Charts for Offers & Waiting List page (Direction A tokens, zero inline scripts) */
(function () {
  document.addEventListener("DOMContentLoaded", () => {
    const host = document.getElementById("offers-charts");
    if (!host || typeof Chart === "undefined") return;
    let data = {};
    try {
      data = JSON.parse(host.getAttribute("data-offers-charts") || "{}");
    } catch {
      return;
    }

    const styles = getComputedStyle(document.documentElement);
    const primary = styles.getPropertyValue("--primary").trim() || "#0F5C4D";
    const signal = styles.getPropertyValue("--signal").trim() || "#D99A00";
    const info = styles.getPropertyValue("--info").trim() || "#2A5C8A";
    const ok = styles.getPropertyValue("--ok").trim() || "#2E7D4F";

    const ctx1 = document.getElementById("offerTrendChart");
    if (ctx1 && data.trend) {
      new Chart(ctx1, {
        type: "bar",
        data: {
          labels: data.trend.labels,
          datasets: [{ label: "Offers", data: data.trend.counts, backgroundColor: primary, borderRadius: 4 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } },
      });
    }

    const ctx2 = document.getElementById("rankChart");
    if (ctx2 && data.rank) {
      new Chart(ctx2, {
        type: "line",
        data: {
          labels: data.rank.labels,
          datasets: [{ label: "Rank", data: data.rank.ranks, borderColor: info, tension: 0.25 }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, reverse: true } } },
      });
    }

    const ctx3 = document.getElementById("propertyTypeChart");
    if (ctx3 && data.types) {
      new Chart(ctx3, {
        type: "doughnut",
        data: {
          labels: data.types.labels,
          datasets: [{ data: data.types.counts, backgroundColor: [primary, ok, signal, info], borderWidth: 0 }],
        },
        options: { responsive: true, maintainAspectRatio: false, cutout: "60%" },
      });
    }
  });
})();
